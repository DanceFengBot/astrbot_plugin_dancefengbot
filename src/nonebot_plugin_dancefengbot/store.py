"""全局内存状态：用户 Token 与登录状态。

对应 Java 端 ``com.DanceFengBot.config.AbstractConfig`` 中的
``userTokensMap`` 与 ``logStatus``。
"""

from __future__ import annotations

import threading
from pathlib import Path

from .token import Token, TokenBuilder
from .config import CONFIG_DIR
from .core.logging import logger

# QQ 号（字符串） -> Token，与 Java 端 HashMap<Long, Token> 一致（键为 QQ 号）
user_tokens_map: dict[str, Token] = {}

# 正在登录流程中的 QQ 号
log_status: set[str] = set()

USER_TOKENS_FILE: Path = CONFIG_DIR / "UserTokens.json"

# 定时刷新、手动 #save、停机保存可能并发写同一个文件
_save_lock = threading.Lock()


def load_tokens() -> dict[str, Token]:
    """从磁盘加载 Token。"""
    logger.debug(f"[Token存储] 从 {USER_TOKENS_FILE} 加载 Token")
    tokens = TokenBuilder.tokens_from_file(USER_TOKENS_FILE)
    logger.info(f"[Token存储] 加载完成，共 {len(tokens)} 条")
    return tokens


def save_tokens() -> int:
    """保存 Token 到磁盘，返回条数。"""
    with _save_lock:
        TokenBuilder.tokens_to_file(dict(user_tokens_map), USER_TOKENS_FILE)
    logger.debug(f"[Token存储] 已写入 {USER_TOKENS_FILE}，共 {len(user_tokens_map)} 条")
    return len(user_tokens_map)


def get_token(qq: str | int) -> Token | None:
    """按 QQ 号取 Token。"""
    return user_tokens_map.get(str(qq))
