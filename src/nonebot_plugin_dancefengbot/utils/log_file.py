"""把 NoneBot 日志按日期落盘到插件数据目录下的 ``logs`` 子目录。

NoneBot 默认只把日志输出到控制台。本模块在 NoneBot 使用的 loguru logger 上
**追加**一个文件 sink，不删除、不修改 NoneBot 原有的控制台 sink：

* 日志目录：``<插件数据目录>/logs``，即
  ``<bot 运行目录>/data/nonebot_plugin_dancefengbot/logs``；
* 可通过环境变量 ``DANCEFENG_LOG_DIR`` 指定其它目录，
  设为 ``0`` / ``false`` / ``no`` / ``off`` 可关闭文件日志；
* 文件名 ``YYYY-MM-DD.log``，UTF-8 编码，每天 0 点轮转，自动清理 30 天前的旧日志；
* 记录级别沿用 NoneBot 的 ``default_filter``（由 ``LOG_LEVEL`` 控制），
  不会改变控制台输出。
"""

from __future__ import annotations

import os
import sys
from typing import Any, cast
from pathlib import Path

from nonebot import logger
from nonebot.log import default_filter

from ..config import DATA_DIR

# 环境变量：日志文件目录（默认 <插件数据目录>/logs）；设为 0/false/off 关闭文件日志
_LOG_DIR_ENV = "DANCEFENG_LOG_DIR"

# 作为子目录放在插件数据目录下：<运行目录>/data/nonebot_plugin_dancefengbot/logs
LOG_DIR_NAME = "logs"

# 日志文件名（按日期命名）
_LOG_FILE_FORMAT = "{time:YYYY-MM-DD}.log"

# 日志保留天数
_LOG_RETENTION = "30 days"

# 文件 sink 的格式：纯文本、不带上色标记，便于检索与长期保存
_FILE_FORMAT = "{time:YYYY-MM-DD HH:mm:ss.SSS} [{level: <8}] {name} | {message}"

# 已注册的文件 sink id；None 表示尚未注册
_sink_id: int | None = None


def resolve_log_dir() -> Path | None:
    """解析日志目录，默认 ``<插件数据目录>/logs``。

    * 环境变量 ``DANCEFENG_LOG_DIR`` 可指定任意目录（相对路径按运行目录解析）；
    * 设为 ``0`` / ``false`` / ``no`` / ``off`` 时返回 ``None``（不写文件日志）。
    """
    raw = (os.environ.get(_LOG_DIR_ENV) or "").strip()
    if raw.lower() in ("0", "false", "no", "off"):
        return None
    path = Path(raw) if raw else DATA_DIR / LOG_DIR_NAME
    try:
        return path.expanduser().resolve()
    except Exception:  # 解析失败时退回默认目录
        return (DATA_DIR / LOG_DIR_NAME).resolve()


def current_log_file() -> Path | None:
    """返回当前日期对应的日志文件路径（``logs/YYYY-MM-DD.log``）。"""
    from datetime import datetime

    log_dir = resolve_log_dir()
    if log_dir is None:
        return None
    return log_dir / f"{datetime.now():%Y-%m-%d}.log"


def setup_file_logger() -> Path | None:
    """注册按日期落盘的日志文件 sink，返回日志目录；关闭或失败时返回 ``None``。

    * 记录范围与 NoneBot 控制台日志一致（消息收发、事件、适配器、uvicorn、
      apscheduler 以及本插件的日志），级别门槛沿用 NoneBot 的 ``LOG_LEVEL``；
    * 幂等：重复调用不会重复注册；
    * 目录不可用或注册失败时不影响机器人运行，仅在 stderr 提示一次。
    """
    global _sink_id
    log_dir = resolve_log_dir()
    if log_dir is None or _sink_id is not None:
        return log_dir

    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        sink_id = cast(
            int,
            cast(Any, logger).add(
                str(log_dir / _LOG_FILE_FORMAT),
                level=0,
                filter=default_filter,
                format=_FILE_FORMAT,
                # 按天轮转：每天 0 点开新文件；文件名中的 {time:YYYY-MM-DD} 随之更新
                rotation="00:00",
                retention=_LOG_RETENTION,
                encoding="utf-8",
                # 同步写入：日志量不大，且能保证进程退出/崩溃前日志已落盘
                enqueue=False,
                backtrace=False,
                diagnose=False,
                colorize=False,
            ),
        )
    except Exception as exc:  # 文件日志失败不应影响启动
        try:
            sys.stderr.write(
                f"[DanceFengBot] 文件日志注册失败，已跳过：{type(exc).__name__}: {exc}\n"
            )
        except Exception:
            pass
        return None

    _sink_id = sink_id
    return log_dir
