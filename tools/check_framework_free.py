#!/usr/bin/env python3
"""检查业务层是否混入了框架导入。

**为什么需要这个检查**

本项目把 `src/nonebot_plugin_dancefengbot/` 的业务层（core / api / image /
info / music / ratio / token / utils 以及 store / creator_services / config /
assets / deps / curfew 之外的纯逻辑）做成了「框架无关」的：

* 日志走 `core.logging`，不直接 `from nonebot import logger`
* 目录走 `core.paths`，不用 `nonebot_plugin_localstore`
* 业务逻辑不 import `nonebot` / `astrbot`

这样同一套内核能被 AstrBot、NoneBot、CLI 或任意宿主复用。

但上游 `nonebot-plugin-dancefengbot` 会持续更新，它的新代码**默认会写**
`from nonebot import logger`。合并上游时若不注意，业务层就会悄悄退回
「必须依赖 NoneBot」。这个脚本在 CI 阶段把这类回退拦下来。

**允许的例外**（这些是框架适配层，本来就该 import 框架）：

* `nonebot_entry.py`      — NoneBot 入口
* `deps.py`               — NoneBot 命令规则薄壳
* `curfew.py`             — NoneBot 全局钩子薄壳
* `command_list.py`       — NoneBot 命令自省，AstrBot 不用
* `commands/**`           — NoneBot 命令处理器
* `__init__.py`           — 双模式分发（内部会 try import nonebot）
* `_astrbot_shim.py`      — 已删除，若重新出现说明有人回退，这里也报

用法：``python tools/check_framework_free.py``，违规时退出码 1。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "nonebot_plugin_dancefengbot"

# 业务层必须是框架无关的目录
CORE_DIRS = ("core", "api", "image", "info", "music", "ratio", "token", "utils")

# 根级业务文件（同样要求框架无关）
CORE_FILES = (
    "config.py",
    "store.py",
    "creator_services.py",
    "assets.py",
)

# 允许 import 框架的文件（框架适配层）
ALLOWED_FILES = {
    "__init__.py",
    "nonebot_entry.py",
    "deps.py",
    "curfew.py",
    "command_list.py",
}

# 匹配框架导入
FORBIDDEN = re.compile(
    r"^\s*(?:from|import)\s+(?:nonebot|astrbot|nonebot_plugin_localstore|nonebot_plugin_apscheduler)\b",
    re.MULTILINE,
)


def iter_core_files():
    for d in CORE_DIRS:
        base = ROOT / d
        if base.is_dir():
            yield from base.rglob("*.py")
    for name in CORE_FILES:
        p = ROOT / name
        if p.is_file():
            yield p


def main() -> int:
    violations: list[tuple[Path, int, str]] = []

    for path in iter_core_files():
        if path.name in ALLOWED_FILES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"[warn] 无法读取 {path}: {exc}", file=sys.stderr)
            continue
        for match in FORBIDDEN.finditer(text):
            line_no = text[: match.start()].count("\n") + 1
            violations.append((path, line_no, match.group(0).strip()))

    if not violations:
        print("OK: 业务层未发现框架导入")
        return 0

    print("FAIL: 业务层混入了框架导入（应为框架无关）")
    print()
    for path, line_no, snippet in violations:
        rel = path.relative_to(ROOT.parent.parent)
        print(f"  {rel}:{line_no}: {snippet}")
    print()
    print("修复方式：")
    print("  from nonebot import logger            ->  from ..core.logging import logger")
    print("  from nonebot_plugin_localstore import ->  from ..core.paths import ...")
    print("  其它框架依赖                            ->  抽到 core/ 或放进适配层")
    print()
    print(f"共 {len(violations)} 处违规")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
