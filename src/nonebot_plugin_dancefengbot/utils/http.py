"""异步 HTTP 工具，对应 Java 端 ``com.Tools.HttpUtil``。

基于 ``httpx.AsyncClient`` 实现，所有请求均为协程，调用方直接 ``await``，
不会阻塞事件循环。

调试日志（输出到 NoneBot 的 logger）：

* 每个请求都会打印 **请求链接**（含 method，敏感参数自动掩码）；
* 每个请求都会打印 **请求结果**：成功时为状态码 / 耗时 / 响应体大小，
  失败时为详细错误信息（超时、连接失败、DNS 解析失败、响应体读取失败等）。

状态码 >= 400 仍按原有约定返回 ``httpx.Response``（交由调用方判断），
但会额外打印一条告警日志，便于直接定位问题。
"""

from __future__ import annotations

import time
import asyncio
import urllib.parse
from typing import Any
from pathlib import Path
from collections.abc import Callable

import httpx

from ..core.logging import logger

_TIMEOUT = httpx.Timeout(30.0, connect=15.0)

# 全局共享的异步客户端：连接复用，避免每次请求重新握手
_client: httpx.AsyncClient | None = None

# 创建 `_client` 时的事件循环 id。
# httpx.AsyncClient 内部持有 anyio 绑定的 loop 引用，**不能跨事件循环复用**。
# AstrBot 重启插件时会新建事件循环，而模块级 `_client` 还留着上一个（已关闭）
# 循环创建的对象；此时 `is_closed` 仍为 False，首次请求就会抛
# `RuntimeError: Event loop is closed`。实测每次重启后第一次 GetQrCode 必失败、
# 第二次才成功，就是这个原因。所以这里额外记录 loop id，变了就重建。
_client_loop_id: int | None = None

# URL 中需要掩码的参数名（小写比较）
_SENSITIVE_QUERY_KEYS: frozenset[str] = frozenset(
    {
        "access_token",
        "refresh_token",
        "client_secret",
        "client_id",
        "token",
        "key",
        "secret",
        "password",
        "signature",
    }
)

_MASK = "***"


def get_client() -> httpx.AsyncClient:
    """返回全局 ``AsyncClient``，首次调用或事件循环变化时创建。

    httpx.AsyncClient 绑定创建时的事件循环。若当前 loop 与创建时不同
    （插件重启会新建 loop），旧 client 虽然 ``is_closed`` 为 False，
    但一用就抛 ``Event loop is closed``，因此必须重建。
    """
    global _client, _client_loop_id

    try:
        current_loop_id = id(asyncio.get_running_loop())
    except RuntimeError:
        # 没有运行中的 loop（理论上不该发生），保持原行为
        current_loop_id = _client_loop_id

    need_new = (
        _client is None or _client.is_closed or (current_loop_id is not None and _client_loop_id != current_loop_id)
    )
    if need_new:
        _client = httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True)
        _client_loop_id = current_loop_id
    client = _client
    assert client is not None  # 上面分支保证已赋值
    return client


def set_client(client: httpx.AsyncClient | None) -> None:
    """替换全局客户端（测试注入 mock transport 时使用）。"""
    global _client, _client_loop_id
    _client = client
    try:
        _client_loop_id = id(asyncio.get_running_loop())
    except RuntimeError:
        _client_loop_id = None


async def close_client() -> None:
    """关闭全局客户端，供插件停止时调用。"""
    global _client, _client_loop_id
    client, _client = _client, None
    _client_loop_id = None
    if client is not None and not client.is_closed:
        await client.aclose()


def _redact_query(url: str) -> str:
    """掩码 URL 查询串中的敏感参数，其它参数原样保留便于排查。"""
    try:
        parts = urllib.parse.urlsplit(url)
        if not parts.query:
            return url
        items = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        if not items:
            return url
        safe_items = [(key, _MASK if key.lower() in _SENSITIVE_QUERY_KEYS else value) for key, value in items]
        return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(safe_items)))
    except Exception:  # URL 解析失败时退回原串
        return url


def _headers_brief(headers: dict | None) -> str:
    """请求头摘要：不打印具体值，只提示是否携带鉴权信息。"""
    if not headers:
        return "无自定义请求头"
    names = ", ".join(str(k) for k in headers)
    auth = "含 Authorization" if any(str(k).lower() == "authorization" for k in headers) else "无 Authorization"
    return f"请求头={names}（{auth}）"


def _body_brief(data: Any) -> str:
    """请求体摘要：只打印类型与长度，避免泄露验证码 / Token。"""
    if data is None:
        return "无请求体"
    if isinstance(data, dict):
        keys = ", ".join(str(k) for k in data)
        return f"表单参数={keys}（共 {len(data)} 项，值已省略）"
    if isinstance(data, (bytes, bytearray)):
        return f"请求体={len(data)} 字节"
    if isinstance(data, str):
        return f"请求体=字符串 {len(data)} 字符"
    return f"请求体类型={type(data).__name__}"


def _size_brief(resp: httpx.Response) -> int:
    try:
        return len(resp.content)
    except Exception:  # 流式响应读取失败
        return -1


def _describe_error(exc: BaseException) -> str:
    """把 httpx 异常翻译成可读的详细错误信息。"""
    if isinstance(exc, httpx.ConnectTimeout):
        kind = "连接超时（超过 15 秒未建立连接）"
    elif isinstance(exc, (httpx.ReadTimeout, httpx.WriteTimeout)):
        kind = "读写超时（超过 30 秒无响应）"
    elif isinstance(exc, httpx.PoolTimeout):
        kind = "连接池排队超时"
    elif isinstance(exc, httpx.TimeoutException):
        kind = "请求超时"
    elif isinstance(exc, httpx.ConnectError):
        kind = "连接失败（网络不可达 / DNS 解析失败 / 目标拒绝连接）"
    elif isinstance(exc, httpx.TooManyRedirects):
        kind = "重定向次数过多"
    elif isinstance(exc, httpx.HTTPStatusError):
        kind = "HTTP 状态码异常"
    elif isinstance(exc, httpx.ProtocolError):
        kind = "HTTP 协议错误（响应不符合 HTTP 规范或连接被中断）"
    elif isinstance(exc, httpx.DecodingError):
        kind = "响应内容解码失败"
    elif isinstance(exc, httpx.HTTPError):
        kind = "HTTP 请求异常"
    else:
        kind = type(exc).__name__
    detail = str(exc).strip() or "无附加信息"
    return f"{kind} | {type(exc).__name__}: {detail}"


def _log_request(method: str, url: str, context: str) -> None:
    label = f"[{context}] " if context else ""
    logger.info(f"→ HTTP {label}{method} {url}")


def _log_response(
    method: str,
    url: str,
    status: int | None,
    elapsed_ms: int | None = None,
    length: int | None = None,
    context: str = "",
) -> None:
    label = f"[{context}] " if context else ""
    detail = [f"状态码 {status}" if status is not None else "状态码 -"]
    if elapsed_ms is not None:
        detail.append(f"耗时 {elapsed_ms}ms")
    if length is not None:
        detail.append(f"响应体 {length} 字节")
    logger.info(f"← HTTP {label}{method} {url} | " + " | ".join(detail))


def _log_error(method: str, url: str, message: str, elapsed_ms: int | None = None, context: str = "") -> None:
    label = f"[{context}] " if context else ""
    suffix = f" (耗时 {elapsed_ms}ms)" if elapsed_ms is not None else ""
    logger.error(f"✗ HTTP {label}{method} {url} | 请求失败：{message}{suffix}")


async def _request(
    method: str,
    url: str,
    context: str,
    sender: Callable[[], Any],
    detail: str = "",
) -> httpx.Response | None:
    """统一的请求执行与日志记录：请求链接 + 请求结果（状态码 / 详细错误）。"""
    safe_url = _redact_query(url)
    _log_request(method, safe_url, context)

    start = time.perf_counter()
    try:
        resp = await sender()
    except Exception as exc:  # 任何网络异常都只返回 None
        elapsed = int((time.perf_counter() - start) * 1000)
        _log_error(method, safe_url, _describe_error(exc), elapsed, context)
        return None

    elapsed = int((time.perf_counter() - start) * 1000)
    size = _size_brief(resp)
    _log_response(method, safe_url, resp.status_code, elapsed, size if size >= 0 else None, context)

    # 仅在异常或重定向时才输出额外细节，避免正常请求刷屏
    notes: list[str] = []
    if resp.status_code >= 400:
        notes.append(f"响应异常内容（前 500 字符）：{_text(resp)[:500]}")
    if resp.history:
        hops = [str(r.url) for r in resp.history]
        notes.append(f"发生重定向 {len(hops)} 次 -> {_redact_query(str(resp.url))}")
    if detail:
        notes.append(detail)
    label = f"[{context}] " if context else ""
    for note in notes:
        logger.debug(f"{label}{note}")
    return resp


def _text(resp: httpx.Response) -> str:
    """安全读取响应文本，失败返回空串。"""
    try:
        return resp.text
    except Exception as exc:  # 编码 / 连接中断
        _log_error("(body)", "(响应体读取)", _describe_error(exc))
        return ""


async def http_get(
    url: str,
    headers: dict | None = None,
    context: str = "",
) -> httpx.Response | None:
    """GET 请求，失败返回 ``None``。"""
    return await _request(
        "GET",
        url,
        context,
        lambda: get_client().get(url, headers=headers),
        _headers_brief(headers),
    )


async def http_post(
    url: str,
    headers: dict | None = None,
    data=None,
    context: str = "",
) -> httpx.Response | None:
    """POST 请求，失败返回 ``None``。

    ``data`` 为 ``dict`` 时以 ``application/x-www-form-urlencoded`` 编码；
    为 ``str`` 时按原样作为请求体。
    """
    return await _request(
        "POST",
        url,
        context,
        lambda: get_client().post(url, headers=headers, data=data),
        f"{_headers_brief(headers)}；{_body_brief(data)}",
    )


async def http_put(
    url: str,
    headers: dict | None = None,
    data=None,
    context: str = "",
) -> httpx.Response | None:
    """PUT 请求，失败返回 ``None``。"""
    return await _request(
        "PUT",
        url,
        context,
        lambda: get_client().put(url, headers=headers, data=data),
        f"{_headers_brief(headers)}；{_body_brief(data)}",
    )


async def fetch_url(
    url: str,
    headers: dict | None = None,
    context: str = "",
) -> bytes | None:
    """流式下载二进制资源（图片等），失败返回 ``None``。

    流式下载避免把大文件整体读入内存；下载过程中若状态码非 200 或中途出错，
    会打印对应的调试日志。
    """
    safe_url = _redact_query(url)
    context = context or "资源下载"
    _log_request("GET", safe_url, context)

    start = time.perf_counter()
    try:
        async with get_client().stream("GET", url, headers=headers) as resp:
            if resp.status_code != 200:
                elapsed = int((time.perf_counter() - start) * 1000)
                _log_response("GET", safe_url, resp.status_code, elapsed, context=context)
                logger.debug(f"[{context}] 状态码非 200，放弃下载：{resp.status_code}")
                return None
            chunks: list[bytes] = []
            async for chunk in resp.aiter_bytes():
                chunks.append(chunk)
            payload = b"".join(chunks)
            elapsed = int((time.perf_counter() - start) * 1000)
            _log_response("GET", safe_url, resp.status_code, elapsed, len(payload), context)
            return payload
    except Exception as exc:  # 任何网络异常都只返回 None
        elapsed = int((time.perf_counter() - start) * 1000)
        _log_error("GET", safe_url, _describe_error(exc), elapsed, context)
        return None


async def download_file(
    url: str,
    target: Path,
    headers: dict | None = None,
    context: str = "",
    max_bytes: int | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> int:
    """流式下载到文件，返回写入字节数；失败时抛出异常。

    用于体积较大的素材包下载：边下边写，``on_progress(已下载, 总大小)``
    可用于输出进度日志（总大小未知时为 ``0``）。
    """
    safe_url = _redact_query(url)
    context = context or "资源下载"
    _log_request("GET", safe_url, context)

    start = time.perf_counter()
    written = 0
    target.parent.mkdir(parents=True, exist_ok=True)
    async with get_client().stream("GET", url, headers=headers) as resp:
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")
        raw_length = resp.headers.get("Content-Length")
        total = int(raw_length) if raw_length and raw_length.isdigit() else 0
        with target.open("wb") as handle:
            async for chunk in resp.aiter_bytes(1024 * 1024):
                handle.write(chunk)
                written += len(chunk)
                if max_bytes is not None and written > max_bytes:
                    raise RuntimeError("下载内容超过大小上限，已中止")
                if on_progress is not None:
                    on_progress(written, total)
    elapsed = int((time.perf_counter() - start) * 1000)
    _log_response("GET", safe_url, 200, elapsed, written, context)
    return written


async def get_bytes_from_url(url: str) -> bytes | None:
    """下载 URL 资源为字节，失败返回 ``None``。"""
    if not url:
        logger.debug("[资源下载] URL 为空，跳过下载")
        return None
    return await fetch_url(url, context="资源下载")


async def get_text(url: str) -> str:
    """下载 URL 资源为文本，失败返回空字符串。"""
    data = await get_bytes_from_url(url)
    if not data:
        return ""
    return data.decode("utf-8", errors="ignore")
