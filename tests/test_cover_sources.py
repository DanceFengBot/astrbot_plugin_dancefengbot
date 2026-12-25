"""战力分析封面预取不访问 GitHub 封面索引的回归测试。"""

from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest


def _stub_official_lookups(monkeypatch, cover, goods, official_ranking) -> None:
    """让排行榜、自制谱与 GetInfo 都查不到封面，排除无关来源的干扰。"""

    async def no_single(_id: int):
        return None

    async def no_music(_id: int):
        return SimpleNamespace(cover_url="")

    monkeypatch.setattr(official_ranking, "get_cached_cover", lambda _id: "")
    monkeypatch.setattr(goods, "get_cover", lambda _id: "")
    monkeypatch.setattr(goods, "fetch_one", no_single)
    monkeypatch.setattr(cover, "is_official", lambda _id: True)
    monkeypatch.setattr(cover, "get_music", no_music)


async def test_resolve_cover_url_skips_github_when_disabled(monkeypatch) -> None:
    """禁用 GitHub 后不加载远端索引，缺失封面返回空串（绘制时用默认图）。"""
    from nonebot_plugin_dancefengbot.music import cover, goods, official_ranking

    async def unexpected_index(*args, **kwargs):
        raise AssertionError("禁用 GitHub 时不应加载远端封面索引")

    _stub_official_lookups(monkeypatch, cover, goods, official_ranking)
    monkeypatch.setattr(cover, "_load_cover_index", unexpected_index)
    monkeypatch.setattr(cover, "read_local_cover_index", lambda: {})

    assert await cover._resolve_cover_url(987654, allow_github=False) == ""


async def test_resolve_cover_url_uses_local_index_when_github_disabled(monkeypatch) -> None:
    """禁用 GitHub 时仍可使用本地 CoverData，且不触碰远端索引。"""
    from nonebot_plugin_dancefengbot.music import cover, goods, official_ranking

    async def unexpected_index(*args, **kwargs):
        raise AssertionError("禁用 GitHub 时不应加载远端封面索引")

    _stub_official_lookups(monkeypatch, cover, goods, official_ranking)
    monkeypatch.setattr(cover, "_load_cover_index", unexpected_index)
    monkeypatch.setattr(cover, "read_local_cover_index", lambda: {987654: "https://local.example/cover.jpg"})

    assert await cover._resolve_cover_url(987654, allow_github=False) == "https://local.example/cover.jpg"


async def test_resolve_cover_url_keeps_official_sources_when_github_disabled(monkeypatch) -> None:
    """禁用 GitHub 只移除第三方兜底，官方排行榜缓存仍然优先使用。"""
    from nonebot_plugin_dancefengbot.music import cover, goods, official_ranking

    async def unexpected_index(*args, **kwargs):
        raise AssertionError("禁用 GitHub 时不应加载远端封面索引")

    _stub_official_lookups(monkeypatch, cover, goods, official_ranking)
    official_url = "https://dancedemo.shenghuayule.com/cover/official.jpg"
    monkeypatch.setattr(official_ranking, "get_cached_cover", lambda _id: official_url)
    monkeypatch.setattr(cover, "_load_cover_index", unexpected_index)

    assert await cover._resolve_cover_url(987654, allow_github=False) == official_url


async def test_resolve_cover_url_keeps_github_enabled_by_default(monkeypatch) -> None:
    """其它调用方不传参数时保持原有 GitHub 索引兜底行为。"""
    from nonebot_plugin_dancefengbot.music import cover, goods, official_ranking

    _stub_official_lookups(monkeypatch, cover, goods, official_ranking)
    requested: list[bool] = []

    async def fake_index(official: bool, *, force: bool = False):
        requested.append(official)
        return {987654: "https://cdn.example/from-github-index.jpg"} if official else {}

    monkeypatch.setattr(cover, "_load_cover_index", fake_index)

    assert await cover._resolve_cover_url(987654) == "https://cdn.example/from-github-index.jpg"
    assert requested == [True]


async def test_cover_download_chain_propagates_allow_github(monkeypatch) -> None:
    """ensure_covers -> ensure_cover -> download_cover 全程传递禁用开关。"""
    from nonebot_plugin_dancefengbot.music import cover

    calls: list[tuple[int, bool]] = []

    async def fake_download(music_id: int, url: str | None = None, *, allow_github: bool = True):
        calls.append((music_id, allow_github))

    monkeypatch.setattr(cover, "is_cover_absent", lambda _id: True)
    monkeypatch.setattr(cover, "download_cover", fake_download)

    done = await cover.ensure_covers([11, 22, 11], max_workers=2, allow_github=False)

    assert done == 2
    assert sorted(calls) == [(11, False), (22, False)]


async def test_download_cover_propagates_allow_github_to_resolver(monkeypatch) -> None:
    """download_cover 未显式传入 url 时把开关传给封面地址解析。"""
    from nonebot_plugin_dancefengbot.music import cover

    calls: list[tuple[int, bool]] = []

    async def fake_resolve(music_id: int, *, allow_github: bool = True):
        calls.append((music_id, allow_github))
        return ""

    monkeypatch.setattr(cover, "_resolve_cover_url", fake_resolve)

    with pytest.raises(RuntimeError, match="封面 url 无效"):
        await cover.download_cover(33, allow_github=False)
    assert calls == [(33, False)]


async def test_prefetch_covers_passes_allow_github(monkeypatch) -> None:
    """图片层预取封装需要把禁用开关传给封面下载层。"""
    from nonebot_plugin_dancefengbot.image import common

    calls: list[tuple[list[int], bool]] = []

    async def fake_ensure(ids, max_workers: int = 8, *, allow_github: bool = True):
        calls.append((list(ids), allow_github))
        return 0

    monkeypatch.setattr(common, "ensure_covers", fake_ensure)

    await common.prefetch_covers([SimpleNamespace(id=5), SimpleNamespace(id=6)], allow_github=False)
    assert calls == [([5, 6], False)]


@pytest.mark.parametrize(
    ("module_name", "class_name", "prefetch_count"),
    [
        ("user_ratio", "UserRatioImage", 2),
        ("user_ratio_b30", "UserRatioBest30Image", 1),
        ("user_ratio_ap30", "UserRatioAP30Image", 1),
        ("user_ratio_r30", "UserRatioRecent30Image", 1),
    ],
)
async def test_ratio_images_disable_github_prefetch(
    monkeypatch, module_name: str, class_name: str, prefetch_count: int
) -> None:
    """四张战力分析图在预取封面时都必须禁用 GitHub 索引。"""
    module = importlib.import_module(f"nonebot_plugin_dancefengbot.image.{module_name}")
    calls: list[bool] = []

    async def fake_prefetch(music_list, *, allow_github: bool = True):
        calls.append(allow_github)

    async def fake_prepare(token, background_name: str):
        return object(), {}, SimpleNamespace(user_id=token.user_id), 0, None

    class FakeHistory:
        @staticmethod
        async def get(token):
            return []

    async def empty_list(*args, **kwargs):
        return []

    monkeypatch.setattr(module, "prefetch_covers", fake_prefetch)
    monkeypatch.setattr(module, "prepare_ratio_card", fake_prepare)
    monkeypatch.setattr(module, "LvRatioHistory", FakeHistory)
    monkeypatch.setattr(module, "render_ratio_card", lambda *args, **kwargs: b"png")
    monkeypatch.setattr(module, "get_last_ratio", lambda *args: 0)
    monkeypatch.setattr(module, "average", lambda *args: 0.0)
    monkeypatch.setattr(module, "get_ratio_comment", lambda *args: "")
    for name in ("get_all_rank_list", "get_all_recent_list"):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, empty_list)

    token = SimpleNamespace(user_id=1, bearer_token="token")
    result = await getattr(module, class_name).generate(token)

    assert result == b"png"
    assert calls == [False] * prefetch_count
