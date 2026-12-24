from __future__ import annotations

import io
import zipfile
from typing import Any
from pathlib import Path

import pytest

_ROOT = "dfb-miscellaneous-main/"
_PLACEHOLDER = _ROOT + "Fonts/配置文件后记得安装字体"


@pytest.fixture
def assets():
    # 延迟到 nonebot 初始化并加载插件之后再导入，避免包 __init__ 提前执行
    from nonebot_plugin_dancefengbot import assets as module

    return module


def _make_zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _complete_entries(assets: Any) -> dict[str, bytes]:
    entries: dict[str, bytes] = {
        _ROOT + "README.md": b"readme",
        _PLACEHOLDER: b"",
        _ROOT + "Images/Material/extra.png": b"extra",
    }
    for rel in assets.REQUIRED_ASSETS:
        entries[_ROOT + rel] = f"content:{rel}".encode()
    return entries


def _fill_assets(data_dir: Path, assets: Any) -> None:
    for rel in assets.REQUIRED_ASSETS:
        path = data_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"local")


class _FakeDownloader:
    """替代 assets.download_file：按 URL 返回预置压缩包或抛出预置异常。"""

    def __init__(self, responses: dict[str, Any]) -> None:
        self.responses = responses
        self.calls: list[str] = []

    async def __call__(
        self,
        url: str,
        target: Path,
        headers: dict | None = None,
        context: str = "",
        max_bytes: int | None = None,
        on_progress: Any = None,
    ) -> int:
        self.calls.append(url)
        item = self.responses[url]
        if isinstance(item, BaseException):
            raise item
        payload: bytes = item
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)  # noqa: ASYNC240 - 测试替身，文件极小
        if on_progress is not None:
            on_progress(len(payload), len(payload))
        return len(payload)


def _install(monkeypatch: pytest.MonkeyPatch, assets: Any, responses: dict[str, Any]) -> _FakeDownloader:
    fake = _FakeDownloader(responses)
    monkeypatch.setattr(assets, "download_file", fake)
    return fake


def _enable_downloads(monkeypatch: pytest.MonkeyPatch, assets: Any) -> None:
    monkeypatch.delenv(assets._SKIP_ENV, raising=False)


def test_manifest_has_no_duplicates(assets: Any) -> None:
    assert len(assets.REQUIRED_ASSETS) == len(set(assets.REQUIRED_ASSETS))
    assert all(rel.startswith(("Fonts/", "Images/")) for rel in assets.REQUIRED_ASSETS)


def test_extract_skips_unsafe_entries_and_keeps_existing(tmp_path: Path, assets: Any) -> None:
    data_dir = tmp_path / "data"
    (data_dir / "Images").mkdir(parents=True)
    (data_dir / "Images" / "keep.png").write_bytes(b"local")
    (data_dir / "Fonts").mkdir(parents=True)
    (data_dir / "Fonts" / "empty.ttf").write_bytes(b"")

    zip_path = tmp_path / "bundle.zip"
    zip_path.write_bytes(
        _make_zip(
            {
                _ROOT + "Images/ok.png": b"ok",
                _ROOT + "Images/keep.png": b"from-zip",
                _ROOT + "Fonts/empty.ttf": b"repaired",
                _ROOT + "Fonts/zero.ttf": b"",
                _ROOT + "Images/../../evil.png": b"evil",
                _ROOT + "Images/sub/../../../evil2.png": b"evil",
                _ROOT + "Images/evil.png:stream": b"evil",
                _ROOT + "Fonts/trailing.png.": b"evil",
                _ROOT + "README.md": b"readme",
            }
        )
    )

    assert assets._extract(zip_path, data_dir) == 2

    assert (data_dir / "Images" / "ok.png").read_bytes() == b"ok"
    assert (data_dir / "Images" / "keep.png").read_bytes() == b"local"
    assert (data_dir / "Fonts" / "empty.ttf").read_bytes() == b"repaired"
    assert not (data_dir / "Fonts" / "zero.ttf").exists()
    assert not (data_dir / "README.md").exists()
    assert not (data_dir / "Fonts" / "trailing.png.").exists()
    assert not (tmp_path / "evil.png").exists()
    assert not (tmp_path / "evil2.png").exists()
    assert not list(data_dir.rglob("*.part"))

    # 再次解压不会重复计数，也不会覆盖已写入的内容
    assert assets._extract(zip_path, data_dir) == 0
    assert (data_dir / "Images" / "ok.png").read_bytes() == b"ok"


def test_extract_rejects_oversized_archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, assets: Any) -> None:
    monkeypatch.setattr(assets, "_MAX_EXTRACT_BYTES", 10)
    zip_path = tmp_path / "bomb.zip"
    zip_path.write_bytes(_make_zip({_ROOT + "Fonts/big.ttf": b"x" * 11}))

    with pytest.raises(RuntimeError, match="大小上限"):
        assets._extract(zip_path, tmp_path / "data")

    assert not (tmp_path / "data" / "Fonts" / "big.ttf").exists()


async def test_ensure_assets_downloads_complete_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, assets: Any
) -> None:
    _enable_downloads(monkeypatch, assets)
    entries = _complete_entries(assets)
    fake = _install(monkeypatch, assets, {assets.REPO_ZIP_URL: _make_zip(entries)})
    data_dir = tmp_path / "data"

    assert await assets.ensure_assets(data_dir) is True

    for rel in assets.REQUIRED_ASSETS:
        assert (data_dir / rel).read_bytes() == f"content:{rel}".encode()
    # GitHub ZIP 顶层目录被剥掉，额外素材也被解压，但没有把空占位文件当素材
    assert (data_dir / "Images" / "Material" / "extra.png").read_bytes() == b"extra"
    assert not (data_dir / "README.md").exists()
    assert not (data_dir / assets._FAILURE_FILE).exists()
    assert fake.calls == [assets.REPO_ZIP_URL]
    assert not list(data_dir.glob(f"{assets._TEMP_PREFIX}*.zip"))

    # 素材齐全后再次调用直接返回 True，不再触发下载
    assert await assets.ensure_assets(data_dir) is True
    assert fake.calls == [assets.REPO_ZIP_URL]


async def test_ensure_assets_complete_cleans_stale_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, assets: Any
) -> None:
    data_dir = tmp_path / "data"
    _fill_assets(data_dir, assets)
    (data_dir / assets._FAILURE_FILE).write_text("old failure", encoding="utf-8")
    (data_dir / f"{assets._TEMP_PREFIX}999.zip").write_bytes(b"stale")
    fake = _install(monkeypatch, assets, {})

    assert await assets.ensure_assets(data_dir) is True

    assert fake.calls == []
    assert not (data_dir / assets._FAILURE_FILE).exists()
    assert not list(data_dir.glob(f"{assets._TEMP_PREFIX}*.zip"))


async def test_ensure_assets_falls_back_and_removes_stale_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, assets: Any
) -> None:
    _enable_downloads(monkeypatch, assets)
    urls = [url for _, url in assets.ASSET_SOURCES]
    good = _complete_entries(assets)
    partial = dict(good)
    del partial[_ROOT + "Images/Material/result.png"]
    fake = _install(
        monkeypatch,
        assets,
        {
            urls[0]: RuntimeError("network down"),
            urls[1]: _make_zip(partial),
            urls[2]: _make_zip(good),
        },
    )
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    (data_dir / assets._FAILURE_FILE).write_text("old failure", encoding="utf-8")
    (data_dir / f"{assets._TEMP_PREFIX}999.zip").write_bytes(b"stale")

    assert await assets.ensure_assets(data_dir) is True

    assert fake.calls == urls[:3]
    for rel in assets.REQUIRED_ASSETS:
        assert (data_dir / rel).read_bytes() == f"content:{rel}".encode()
    assert not (data_dir / assets._FAILURE_FILE).exists()
    assert not list(data_dir.glob(f"{assets._TEMP_PREFIX}*.zip"))


async def test_ensure_assets_all_sources_fail_writes_help(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, assets: Any
) -> None:
    _enable_downloads(monkeypatch, assets)
    urls = [url for _, url in assets.ASSET_SOURCES]
    partial_zip = _make_zip({_ROOT + "Fonts/MSYHBD.TTC": b"only-font"})
    responses: dict[str, Any] = {url: TimeoutError("timed out") for url in urls}
    responses[urls[0]] = partial_zip
    responses[urls[1]] = b"not a zip"
    fake = _install(monkeypatch, assets, responses)
    data_dir = tmp_path / "data"

    assert await assets.ensure_assets(data_dir) is False

    # 每个源都尝试过；第一个源里已有的字体被保留，不会被后续失败删除
    assert fake.calls == urls
    assert (data_dir / "Fonts" / "MSYHBD.TTC").read_bytes() == b"only-font"
    assert not list(data_dir.glob(f"{assets._TEMP_PREFIX}*.zip"))
    assert not list(data_dir.rglob("*.part"))

    help_text = (data_dir / assets._FAILURE_FILE).read_text(encoding="utf-8")
    assert "当前仍缺失的素材" in help_text
    assert "  - Images/Material/result.png" in help_text
    # 已经从第一个源修复的文件不再列为缺失
    assert "  - Fonts/MSYHBD.TTC\n" not in help_text
    for name, _ in assets.ASSET_SOURCES:
        assert f"  - {name}:" in help_text
    # 第二个源返回了非 ZIP 内容，其余源超时；按当前源清单校验，不写死镜像名
    assert f"  - {assets.ASSET_SOURCES[1][0]}: BadZipFile" in help_text
    assert f"  - {assets.ASSET_SOURCES[2][0]}: TimeoutError: timed out" in help_text
    assert assets.REPO_URL in help_text


async def test_skip_env_with_missing_assets_does_not_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, assets: Any
) -> None:
    monkeypatch.setenv(assets._SKIP_ENV, "1")
    fake = _install(monkeypatch, assets, {})
    data_dir = tmp_path / "data"

    assert await assets.ensure_assets(data_dir) is False
    assert fake.calls == []
    assert not data_dir.exists()


async def test_skip_env_with_complete_assets_returns_true(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, assets: Any
) -> None:
    monkeypatch.setenv(assets._SKIP_ENV, "true")
    fake = _install(monkeypatch, assets, {})
    data_dir = tmp_path / "data"
    _fill_assets(data_dir, assets)

    assert await assets.ensure_assets(data_dir) is True
    assert fake.calls == []
