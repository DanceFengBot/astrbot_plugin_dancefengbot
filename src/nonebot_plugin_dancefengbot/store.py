"""全局内存状态：用户 Token 与登录状态。

对应 Java 端 ``com.DanceFengBot.config.AbstractConfig`` 中的
``userTokensMap`` 与 ``logStatus``。
"""

from __future__ import annotations

import os
import json
import threading
from pathlib import Path

from .token import Token, TokenBuilder
from .config import DATA_DIR
from .core.logging import logger

# QQ 号（字符串） -> Token，与 Java 端 HashMap<Long, Token> 一致（键为 QQ 号）
user_tokens_map: dict[str, Token] = {}

# 正在登录流程中的 QQ 号
log_status: set[str] = set()

USER_TOKENS_FILE: Path = DATA_DIR / "UserTokens.json"

# QQ 号 -> 最近一次登录成功的手机号。
# 只用于「下次免参数复用」：号码本身属于个人数据，只落运行数据目录、不进 Git；
# **日志里一律不出现号码**（连掩码形式也不留，见 utils/http._SENSITIVE_QUERY_KEYS）。
phone_bindings: dict[str, str] = {}

PHONE_BINDINGS_FILE: Path = DATA_DIR / "PhoneBindings.json"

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


def load_phone_bindings() -> dict[str, str]:
    """从磁盘加载「QQ -> 手机号」绑定，失败返回空表。"""
    try:
        raw = json.loads(PHONE_BINDINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        logger.warning(f"[手机号绑定] 文件格式不正确，已忽略：{PHONE_BINDINGS_FILE}")
        return {}
    bindings = {str(k): str(v).strip() for k, v in raw.items() if str(v).strip()}
    logger.info(f"[手机号绑定] 加载完成，共 {len(bindings)} 条")
    return bindings


def save_phone_bindings() -> int:
    """保存「QQ -> 手机号」绑定到磁盘，返回条数。"""
    with _save_lock:
        payload = {str(k): str(v) for k, v in phone_bindings.items() if v}
        PHONE_BINDINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PHONE_BINDINGS_FILE.with_suffix(PHONE_BINDINGS_FILE.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, PHONE_BINDINGS_FILE)
    logger.debug(f"[手机号绑定] 已写入 {PHONE_BINDINGS_FILE}，共 {len(phone_bindings)} 条")
    return len(phone_bindings)
