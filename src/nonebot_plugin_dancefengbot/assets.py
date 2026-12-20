"""图片/字体素材自动下载。

素材仓库：https://github.com/DanceFengBot/dfb-miscellaneous

首次运行且本地缺少素材时，会依次尝试 GitHub 直连和镜像源下载仓库
ZIP，只解压其中的 ``Fonts/`` 与 ``Images/``，并且不会覆盖本地已有的
非空文件。下载、解压完成后会按 :data:`REQUIRED_ASSETS` 校验素材是否
齐全；全部源失败时在数据目录写入 ``ASSETS_DOWNLOAD_FAILED.txt``，
提示手动下载。之后再次启动并校验通过时，会自动清理这份失败说明和
残留的临时压缩包。

下载使用 :mod:`nonebot_plugin_dancefengbot.utils.http` 中的异步客户端，
由插件启动钩子调用，不会阻塞事件循环。
"""

from __future__ import annotations

import os
import uuid
import shutil
import zipfile
from pathlib import Path, PurePosixPath
from datetime import datetime

from .utils.http import download_file
from .core.logging import logger

REPO_URL = "https://github.com/DanceFengBot/dfb-miscellaneous"
ARCHIVE_PATH = "archive/refs/heads/main.zip"
REPO_ZIP_URL = f"{REPO_URL}/{ARCHIVE_PATH}"

# 依次尝试：GitHub 直连 -> 镜像（镜像前缀 + 原始地址）
ASSET_SOURCES: tuple[tuple[str, str], ...] = (
    ("GitHub", REPO_ZIP_URL),
    ("gh-proxy.org", f"https://gh-proxy.org/{REPO_ZIP_URL}"),
    ("gh-proxy.com", f"https://gh-proxy.com/{REPO_ZIP_URL}"),
    ("ghproxy.net", f"https://ghproxy.net/{REPO_ZIP_URL}"),
)

# 字体素材（相对数据目录的路径）
_FONT_ASSETS: tuple[str, ...] = (
    "Fonts/MSYHBD.TTC",
    "Fonts/PANGMENZHENGDAOBIAOTITI-1.TTF",
    "Fonts/PangMenZhengDaoBiaoTiTi.ttf",
    "Fonts/SmileySans-Oblique.ttf",
    "Fonts/SourceHanSans-Bold.otf",
    "Fonts/SourceHanSans.otf",
)

# 图片素材（相对数据目录的路径）
_IMAGE_ASSETS: tuple[str, ...] = (
    # 默认播放图
    "Images/LastPlayImage/A.png",
    "Images/LastPlayImage/AP.png",
    "Images/LastPlayImage/B.png",
    "Images/LastPlayImage/C.png",
    "Images/LastPlayImage/D.png",
    "Images/LastPlayImage/FC.png",
    "Images/LastPlayImage/S.png",
    "Images/LastPlayImage/S_AP.png",
    "Images/LastPlayImage/avatarBox.png",
    "Images/LastPlayImage/background.png",
    "Images/LastPlayImage/coverBox.png",
    "Images/LastPlayImage/newRec.png",
    "Images/LastPlayImage/songBanner.png",
    # 通用素材
    "Images/Material/A.png",
    "Images/Material/B.png",
    "Images/Material/Background1.png",
    "Images/Material/C.png",
    "Images/Material/Card1.png",
    "Images/Material/Card2.png",
    "Images/Material/Card3.png",
    "Images/Material/D.png",
    "Images/Material/S.png",
    "Images/Material/SS.png",
    "Images/Material/SSS.png",
    "Images/Material/SourceHanSansSC-Bold-2.otf",
    "Images/Material/result.png",
    # 用户信息图
    "Images/UserInfoImage/Background1.png",
    "Images/UserInfoImage/Background2.png",
    # 用户能力图
    "Images/UserRatioImage/A.png",
    "Images/UserRatioImage/AP.png",
    "Images/UserRatioImage/B.png",
    "Images/UserRatioImage/Background1.png",
    "Images/UserRatioImage/Background2.png",
    "Images/UserRatioImage/Background3.png",
    "Images/UserRatioImage/Background4.png",
    "Images/UserRatioImage/Background5.png",
    "Images/UserRatioImage/C.png",
    "Images/UserRatioImage/Card1.png",
    "Images/UserRatioImage/Card2.png",
    "Images/UserRatioImage/Card3.png",
    "Images/UserRatioImage/D.png",
    "Images/UserRatioImage/S.png",
    "Images/UserRatioImage/SS.png",
    "Images/UserRatioImage/SSS.png",
)

# 上游仓库随包提供的全部素材；缺任意一个（或文件为空）就视为缺失
REQUIRED_ASSETS: tuple[str, ...] = _FONT_ASSETS + _IMAGE_ASSETS

_MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024
# 解压后的总大小上限，防止异常/恶意压缩包占满磁盘
_MAX_EXTRACT_BYTES = 512 * 1024 * 1024
_SKIP_ENV = "DCF_SKIP_ASSETS_DOWNLOAD"
_TRUTHY = {"1", "true", "yes", "on"}
_FAILURE_FILE = "ASSETS_DOWNLOAD_FAILED.txt"
_TEMP_PREFIX = ".assets-download-"
_ALLOWED_DIRS = {"fonts": "Fonts", "images": "Images"}

# 每下载 10 MB 输出一次进度日志
_PROGRESS_STEP = 10 * 1024 * 1024


def _brief(items: list[str], limit: int = 5) -> str:
    """把列表压缩成适合日志/错误信息的简短摘要。"""
    shown = ", ".join(items[:limit])
    if len(items) > limit:
        shown += f" 等共 {len(items)} 个"
    return shown


def _is_valid_asset(path: Path) -> bool:
    """素材存在、是普通文件且内容非空才算有效。"""
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _missing_assets(data_dir: Path) -> list[str]:
    return [rel for rel in REQUIRED_ASSETS if not _is_valid_asset(data_dir / rel)]


def _clear_failure_help(data_dir: Path) -> None:
    """素材已齐全时移除上一次留下的失败说明。"""
    try:
        (data_dir / _FAILURE_FILE).unlink(missing_ok=True)
    except OSError:
        pass


def _cleanup_temp_files(data_dir: Path) -> None:
    """清理上次异常退出残留的临时压缩包。"""
    try:
        leftovers = list(data_dir.glob(f"{_TEMP_PREFIX}*.zip"))
    except OSError:
        return
    for leftover in leftovers:
        try:
            leftover.unlink(missing_ok=True)
        except OSError:
            pass


async def _download(url: str, target: Path) -> int:
    """下载素材 ZIP 到 ``target``，带进度日志；返回写入的字节数。"""
    logger.info(f"[素材] 开始下载：{url}")
    last_log = 0

    def _progress(downloaded: int, total: int) -> None:
        nonlocal last_log
        if downloaded - last_log < _PROGRESS_STEP:
            return
        last_log = downloaded
        suffix = f"/{total / 1024 / 1024:.1f} MB" if total else ""
        logger.info(f"[素材] 已下载 {downloaded / 1024 / 1024:.1f} MB{suffix}")

    written = await download_file(
        url,
        target,
        headers={"User-Agent": "DanceFengBot/1.0 (+https://github.com/DanceFengBot)"},
        context="素材下载",
        max_bytes=_MAX_DOWNLOAD_BYTES,
        on_progress=_progress,
    )
    if written == 0:
        raise RuntimeError("下载内容为空")
    return written


def _parse_entry(name: str) -> tuple[str, tuple[str, ...]] | None:
    """把 ZIP 条目解析为 ``(Fonts|Images, 子路径分段)``；不安全或无关条目返回 ``None``。

    GitHub 的 ZIP 顶层带有仓库名目录，因此这里从路径中第一个
    ``Fonts`` / ``Images`` 目录开始截取，并把目录名规范成首字母大写。
    """
    parts = PurePosixPath(name.replace("\\", "/")).parts
    index = next((i for i, part in enumerate(parts) if part.lower() in _ALLOWED_DIRS), None)
    if index is None:
        return None
    top = _ALLOWED_DIRS[parts[index].lower()]
    tail = parts[index + 1 :]
    if not tail:
        return None
    for part in tail:
        # 拒绝路径穿越、NTFS 备用数据流（冒号）、控制字符以及 Windows 会吞掉的结尾
        if part in ("", ".", "..") or ":" in part or "\x00" in part or part.endswith((" ", ".")):
            return None
    return top, tail


def _extract(zip_path: Path, data_dir: Path) -> int:
    """只解压 Fonts/ 与 Images/，返回新增（含修复空文件）的数量。

    - 已存在且非空的文件一律跳过，不覆盖用户文件；
    - 本地零字节文件视为上次中断的残留，允许用压缩包内的版本修复；
    - 先写同目录临时文件再原子替换，单个文件失败不影响其他文件；
    - 待解压总量超过 ``_MAX_EXTRACT_BYTES`` 时中止并抛出 ``RuntimeError``。
    """
    extracted = 0
    skipped_existing = 0
    failed = 0
    with zipfile.ZipFile(zip_path) as archive:
        members: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
        planned = 0
        for info in archive.infolist():
            if info.is_dir() or info.file_size <= 0:
                continue
            parsed = _parse_entry(info.filename)
            if parsed is None:
                continue
            top, tail = parsed
            members.append((info, PurePosixPath(top, *tail)))
            planned += info.file_size
            if planned > _MAX_EXTRACT_BYTES:
                raise RuntimeError(f"解压内容超过大小上限（{_MAX_EXTRACT_BYTES // 1024 // 1024} MB），已中止")

        if members:
            logger.info(f"[素材] 开始解压：{len(members)} 个文件，约 {planned / 1024 / 1024:.1f} MB")

        for info, rel in members:
            top = rel.parts[0]
            target = data_dir.joinpath(*rel.parts)
            try:
                base_resolved = (data_dir / top).resolve()
                target_resolved = target.resolve()
                if not target_resolved.is_relative_to(base_resolved):
                    logger.warning(f"[素材] 压缩包条目越界，已跳过：{info.filename}")
                    failed += 1
                    continue
            except OSError:
                failed += 1
                continue

            if target.exists():
                if not target.is_file():
                    logger.warning(f"[素材] 目标不是普通文件，已跳过：{rel}")
                    skipped_existing += 1
                    continue
                try:
                    if target.stat().st_size > 0:
                        skipped_existing += 1
                        continue
                except OSError:
                    failed += 1
                    continue

            part_path: Path | None = None
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                part_path = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.part")
                with archive.open(info) as src, part_path.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                # 必须在关闭文件、缓冲区落盘之后再取实际大小
                written = part_path.stat().st_size
                if written != info.file_size:
                    raise zipfile.BadZipFile(f"大小不一致（期望 {info.file_size}，实际 {written}）")
                # 写入期间若已有非空文件出现（例如用户同时放入），仍不覆盖
                if target.exists():
                    if not target.is_file() or target.stat().st_size > 0:
                        skipped_existing += 1
                        continue
                os.replace(part_path, target)
                part_path = None
                extracted += 1
            except (OSError, RuntimeError, NotImplementedError, zipfile.BadZipFile) as exc:
                failed += 1
                logger.warning(f"[素材] 解压文件失败，已跳过：{rel} | {type(exc).__name__}: {exc}")
            finally:
                if part_path is not None:
                    try:
                        part_path.unlink(missing_ok=True)
                    except OSError:
                        pass

    logger.info(f"[素材] 解压完成：新增/修复 {extracted} 个，已有跳过 {skipped_existing} 个，失败 {failed} 个")
    return extracted


def _write_failure_help(data_dir: Path, missing: list[str], errors: list[str]) -> Path:
    help_path = data_dir / _FAILURE_FILE
    manual_mirror = f"https://gh-proxy.org/{REPO_ZIP_URL}"
    lines = [
        "DanceFengBot 图片/字体素材自动下载失败",
        f"时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        f"数据目录：{data_dir}",
        "",
        f"当前仍缺失的素材（共 {len(missing)} 个）：",
        *[f"  - {item}" for item in missing],
        "",
        "已尝试的下载源及错误：",
        *[f"  - {item}" for item in errors],
        "",
        "请手动下载并安装素材：",
        f"  1. 打开 {REPO_URL}",
        "  2. 点击 Code -> Download ZIP（或在镜像站下载同一仓库的 ZIP）",
        f"     镜像示例：{manual_mirror}",
        "  3. 解压 ZIP，把其中的 Fonts/ 和 Images/ 两个目录合并到：",
        f"     {data_dir}",
        "  4. 确认上面列出的缺失文件都存在且不为空（文件名区分大小写）。",
        "  5. 重新启动机器人；已有文件不会被覆盖，下载成功后本说明会自动删除。",
        "",
        "如果只是暂时无法访问 GitHub，也可以稍后重启机器人重试。",
    ]
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        help_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        logger.warning(f"[素材] 无法写入手动下载说明：{help_path} | {exc}")
    return help_path


async def ensure_assets(data_dir: Path) -> bool:
    """确保 :data:`REQUIRED_ASSETS` 中的图片/字体素材齐全；返回是否已满足要求。

    - 素材已齐全时直接返回 ``True``，不再下载；
    - 缺少素材且设置了 ``DCF_SKIP_ASSETS_DOWNLOAD`` 时只记录日志并返回 ``False``；
    - 下载/解压失败不会抛出异常，也不会阻止机器人启动（文字功能仍可用）。
    """
    data_dir = Path(data_dir)
    missing = _missing_assets(data_dir)
    if not missing:
        # 素材已经齐全：顺手清理上次失败留下的说明和临时包
        _clear_failure_help(data_dir)
        _cleanup_temp_files(data_dir)
        return True

    if os.environ.get(_SKIP_ENV, "").strip().lower() in _TRUTHY:
        logger.info(f"[素材] 已设置 {_SKIP_ENV}，跳过自动下载（仍缺少 {len(missing)} 个素材：{_brief(missing, 3)}）")
        return False

    try:
        data_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.error(f"[素材] 无法创建数据目录 {data_dir}：{type(exc).__name__}: {exc}")
        return False

    _cleanup_temp_files(data_dir)
    logger.info(f"[素材] 缺少 {len(missing)} 个素材，开始自动下载：{_brief(missing)}")

    errors: list[str] = []
    for name, url in ASSET_SOURCES:
        temp_zip = data_dir / f"{_TEMP_PREFIX}{os.getpid()}-{uuid.uuid4().hex[:8]}.zip"
        try:
            written = await _download(url, temp_zip)
            added = _extract(temp_zip, data_dir)
            still_missing = _missing_assets(data_dir)
            if not still_missing:
                logger.info(
                    f"[素材] 下载完成（来源：{name}，{written / 1024 / 1024:.1f} MB），"
                    f"新增 {added} 个文件，素材已齐全：{data_dir}"
                )
                _clear_failure_help(data_dir)
                return True
            reason = f"压缩包不完整，仍缺少 {len(still_missing)} 个：{_brief(still_missing)}"
            errors.append(f"{name}: {reason}")
            logger.warning(f"[素材] {name} 下载完成但素材仍不完整：{reason}")
        except Exception as exc:  # 任何下载/解压异常都尝试下一个源
            reason = f"{type(exc).__name__}: {exc}"
            errors.append(f"{name}: {reason}")
            logger.warning(f"[素材] 下载源 {name} 失败：{reason}")
        finally:
            try:
                temp_zip.unlink(missing_ok=True)
            except OSError:
                pass

    remaining = _missing_assets(data_dir)
    help_path = _write_failure_help(data_dir, remaining, errors)
    logger.error(
        "[素材] 所有下载源均失败，图片/字体功能暂不可用。\n"
        f"仍缺少 {len(remaining)} 个素材：{_brief(remaining)}\n"
        f"请手动下载 {REPO_URL} 并将 Fonts/、Images/ 合并到 {data_dir}\n"
        f"详细说明已写入：{help_path}"
    )
    return False
