"""DcConfig 图片/字体素材自动下载。

素材仓库：https://github.com/DanceFengBot/dfb-miscellaneous

首次运行且本地缺少关键素材时，会依次尝试 GitHub 直连和镜像源下载仓库
ZIP，只解压其中的 ``Fonts/`` 与 ``Images/``，并且不会覆盖本地已有文件。
全部源失败时写入 ``DcConfig/ASSETS_DOWNLOAD_FAILED.txt``，提示手动下载。
"""

from __future__ import annotations

import os
import shutil
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from .utils import logger

REPO_URL = "https://github.com/DanceFengBot/dfb-miscellaneous"
ARCHIVE_PATH = "archive/refs/heads/main.zip"
REPO_ZIP_URL = f"{REPO_URL}/{ARCHIVE_PATH}"

# 依次尝试：GitHub 直连 -> 镜像（镜像前缀 + 原始地址）
ASSET_SOURCES: tuple[tuple[str, str], ...] = (
    ("GitHub", REPO_ZIP_URL),
    ("ghfast.top", f"https://ghfast.top/{REPO_ZIP_URL}"),
    ("gh-proxy.com", f"https://gh-proxy.com/{REPO_ZIP_URL}"),
    ("ghproxy.net", f"https://ghproxy.net/{REPO_ZIP_URL}"),
)

# 只检查这些关键素材；缺任意一个就触发下载（不覆盖已有文件）
KEY_ASSETS: tuple[str, ...] = (
    "Fonts/SmileySans-Oblique.ttf",
    "Fonts/PANGMENZHENGDAOBIAOTITI-1.TTF",
    "Fonts/SourceHanSans-Bold.otf",
    "Fonts/MSYHBD.TTC",
    "Images/UserInfoImage/Background2.png",
    "Images/UserRatioImage/Background1.png",
    "Images/Material/Background1.png",
    "Images/LastPlayImage/background.png",
)

_MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024
_SKIP_ENV = "DCF_SKIP_ASSETS_DOWNLOAD"
_TRUTHY = {"1", "true", "yes", "on"}


def _missing_assets(config_path: Path) -> list[str]:
    return [rel for rel in KEY_ASSETS if not (config_path / rel).is_file()]


def _download(url: str, target: Path) -> None:
    """下载 URL 到 target，带简单的进度日志。"""
    logger.info(f"[素材] 开始下载：{url}")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "DanceFengBot/1.0 (+https://github.com/DanceFengBot)"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        status = getattr(response, "status", 200)
        if status != 200:
            raise RuntimeError(f"HTTP {status}")
        total = 0
        raw_length = response.headers.get("Content-Length")
        if raw_length and raw_length.isdigit():
            total = int(raw_length)
        downloaded = 0
        last_log = 0
        with target.open("wb") as handle:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                downloaded += len(chunk)
                if downloaded > _MAX_DOWNLOAD_BYTES:
                    raise RuntimeError("压缩包超过大小上限，已中止下载")
                if downloaded - last_log >= 10 * 1024 * 1024:
                    last_log = downloaded
                    suffix = f"/{total / 1024 / 1024:.1f} MB" if total else ""
                    logger.info(
                        f"[素材] 已下载 {downloaded / 1024 / 1024:.1f} MB{suffix}"
                    )
    if downloaded == 0:
        raise RuntimeError("下载内容为空")


def _extract(zip_path: Path, config_path: Path) -> int:
    """只解压 Fonts/ 与 Images/，返回新增文件数量。"""
    extracted = 0
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            parts = PurePosixPath(name).parts
            try:
                index = next(
                    i for i, part in enumerate(parts) if part in ("Fonts", "Images")
                )
            except StopIteration:
                continue
            rel = Path(*parts[index:])
            if ".." in rel.parts:
                continue
            target = config_path / rel
            if target.exists():
                continue
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                extracted += 1
            except OSError as exc:
                logger.warning(f"[素材] 解压文件失败，已跳过：{rel} | {exc}")
    return extracted


def _write_failure_help(
    config_path: Path, missing: list[str], errors: list[str]
) -> Path:
    help_path = config_path / "ASSETS_DOWNLOAD_FAILED.txt"
    lines = [
        "DanceFengBot 图片/字体素材自动下载失败",
        f"时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        f"配置目录：{config_path}",
        "",
        "缺失的关键素材：",
        *[f"  - {item}" for item in missing],
        "",
        "已尝试的下载源及错误：",
        *[f"  - {item}" for item in errors],
        "",
        "请手动下载并安装素材：",
        f"  1. 打开 {REPO_URL}",
        "  2. 点击 Code -> Download ZIP（或在镜像站下载同一仓库的 ZIP）",
        f"     镜像示例：https://ghfast.top/{REPO_ZIP_URL}",
        "  3. 解压 ZIP，把其中的 Fonts/ 和 Images/ 两个目录合并到：",
        f"     {config_path}",
        "  4. 确认以下文件存在（不区分大小写请按实际文件名）：",
        *[f"     {item}" for item in missing],
        "  5. 重新启动机器人；已有文件不会被覆盖。",
        "",
        "如果只是暂时无法访问 GitHub，也可以稍后重启机器人重试。",
    ]
    try:
        help_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        logger.warning(f"[素材] 无法写入手动下载说明：{help_path} | {exc}")
    return help_path


def ensure_assets(config_path: Path) -> bool:
    """确保关键图片/字体素材存在；返回是否已满足要求。

    失败不会抛出异常，也不会阻止机器人启动（文字功能仍可用）。
    """
    if os.environ.get(_SKIP_ENV, "").strip().lower() in _TRUTHY:
        logger.info(f"[素材] 已设置 {_SKIP_ENV}，跳过自动下载")
        return False

    missing = _missing_assets(config_path)
    if not missing:
        return True

    logger.info(
        f"[素材] 缺少 {len(missing)} 个关键素材，开始自动下载："
        f"{', '.join(missing[:3])}{' ...' if len(missing) > 3 else ''}"
    )
    errors: list[str] = []
    for name, url in ASSET_SOURCES:
        temp_zip = config_path / f".assets-download-{os.getpid()}.zip"
        try:
            _download(url, temp_zip)
            added = _extract(temp_zip, config_path)
            still_missing = _missing_assets(config_path)
            if not still_missing:
                logger.info(
                    f"[素材] 下载完成（来源：{name}），新增 {added} 个文件："
                    f"{config_path}"
                )
                return True
            errors.append(
                f"{name}: 压缩包不完整，仍缺少 {', '.join(still_missing[:5])}"
            )
            logger.warning(
                f"[素材] {name} 下载完成但素材仍不完整："
                f"{', '.join(still_missing[:5])}"
            )
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            RuntimeError,
            zipfile.BadZipFile,
        ) as exc:
            reason = f"{type(exc).__name__}: {exc}"
            errors.append(f"{name}: {reason}")
            logger.warning(f"[素材] 下载源 {name} 失败：{reason}")
        finally:
            try:
                temp_zip.unlink(missing_ok=True)
            except OSError:
                pass

    help_path = _write_failure_help(config_path, missing, errors)
    logger.error(
        "[素材] 所有下载源均失败，图片/字体功能暂不可用。\n"
        f"请手动下载 {REPO_URL} 并将 Fonts/、Images/ 合并到 {config_path}\n"
        f"详细说明已写入：{help_path}"
    )
    return False
