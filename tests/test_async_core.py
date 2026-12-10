"""异步 HTTP 层与 ``#update official`` 分支的回归测试。"""

from __future__ import annotations

from pathlib import Path

import httpx


async def test_http_async_roundtrip(tmp_path: Path) -> None:
    """http_get / get_bytes_from_url / download_file 均可用异步客户端完成。"""
    from nonebot_plugin_dancefengbot.utils import http as httpmod

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/text"):
            return httpx.Response(200, content=b"hello")
        return httpx.Response(200, json={"ok": True})

    httpmod.set_client(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    try:
        resp = await httpmod.http_get("https://example.com/json")
        assert resp is not None
        assert resp.json() == {"ok": True}

        data = await httpmod.get_bytes_from_url("https://example.com/text")
        assert data == b"hello"

        target = tmp_path / "out.bin"
        written = await httpmod.download_file("https://example.com/text", target)
        assert written == 5
        assert target.read_bytes() == b"hello"
    finally:
        await httpmod.close_client()


async def test_update_official_calls_update_function(monkeypatch) -> None:
    """#update official 必须调用官谱 ID 更新函数并回复结果。"""
    from nonebot.adapters.onebot.v11 import Message

    from nonebot_plugin_dancefengbot.commands import misc

    calls: list[int] = []

    async def fake_update() -> bool:
        calls.append(1)
        return True

    monkeypatch.setattr(misc, "update_ids_from_api", fake_update)
    monkeypatch.setattr(misc, "OFFICIAL_IDS", {1, 2, 3})

    class FakeMatcher:
        def __init__(self) -> None:
            self.sent: list[str] = []

        async def send(self, message) -> None:
            self.sent.append(str(message))

    matcher = FakeMatcher()
    await misc._hot_update(matcher, Message("official"))  # type: ignore[arg-type]

    assert calls == [1]
    assert matcher.sent == ["官谱 ID 已更新，共 3 个。"]
