#!/usr/bin/env python3
"""Build a Windows-friendly source project snapshot, never a native app."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import zipfile
from datetime import datetime
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path.home() / "Downloads"
PACKAGE_STEM = "造梦舱_Windows项目版_2026-07-21"
EXCLUDED_DIRECTORIES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tmp",
    ".venv",
    "__pycache__",
    "node_modules",
    "tmp",
    "venv",
}
EXCLUDED_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".saving"}
SENSITIVE_NAME_PARTS = ("credential", "secret", "cookie", "private_key")


def should_ignore(_directory: str, names: list[str]) -> set[str]:
    ignored: set[str] = set()
    for name in names:
        if name in EXCLUDED_DIRECTORIES or name in EXCLUDED_FILES:
            ignored.add(name)
            continue
        if Path(name).suffix.lower() in EXCLUDED_SUFFIXES:
            ignored.add(name)
    return ignored


def next_output_folder(output_dir: Path) -> Path:
    revision = 1
    while True:
        candidate = output_dir / f"{PACKAGE_STEM}_r{revision}"
        archive = output_dir / f"{candidate.name}.zip"
        if not candidate.exists() and not archive.exists():
            return candidate
        revision += 1


def write_crlf(path: Path, content: str) -> None:
    with path.open("w", encoding="utf-8-sig", newline="\r\n") as handle:
        handle.write(content.strip() + "\n")


def windows_launcher(target: str) -> str:
    targets = {
        "canvas": ("http://127.0.0.1:8765/canvas", "造梦舱独立画布"),
        "create": ("http://127.0.0.1:8765/create", "造梦舱生成中心"),
        "workbench": ("http://127.0.0.1:8765/", "造梦舱工作台"),
    }
    url, title = targets.get(target, targets["workbench"])
    return rf"""
@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" || goto version_error
  start "{title}服务" cmd /k py -3 workflow_mvp\server.py
  timeout /t 2 /nobreak >nul
  start "" "{url}"
  exit /b 0
)

where python >nul 2>nul
if %errorlevel%==0 (
  python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" || goto version_error
  start "{title}服务" cmd /k python workflow_mvp\server.py
  timeout /t 2 /nobreak >nul
  start "" "{url}"
  exit /b 0
)

echo [错误] 未找到 Python。请安装 Python 3.11 或更高版本，并勾选 Add Python to PATH。
pause
exit /b 1

:version_error
echo [错误] 需要 Python 3.11 或更高版本。
pause
exit /b 1
"""


def windows_shutdown_launcher() -> str:
    return r"""
@echo off
chcp 65001 >nul
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/api/system/shutdown' -ContentType 'application/json' -Body '{}' | Out-Null; Write-Host '造梦舱本地服务已退出。' } catch { Write-Host '造梦舱服务当前没有运行，或已经退出。' }"
timeout /t 2 /nobreak >nul
exit /b 0
"""


def git_output(*args: str) -> str:
    try:
        return subprocess.check_output(
            ["git", *args], cwd=REPO_ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unavailable"


def package_readme() -> str:
    return """# 造梦舱 Windows 项目版

这是一份普通源代码与项目文件快照，不是 APP，不含 `.exe`、安装器或内置运行时。

## 最快启动

1. 在 Windows 安装 Python 3.11 或更高版本，并勾选 `Add Python to PATH`。
2. 双击 `启动造梦舱工作台.bat` 打开主工作台。
3. 双击 `启动造梦舱生成中心.bat` 可直接进入独立生成中心。
4. 双击 `启动造梦舱独立画布.bat` 可直接打开独立画布。
5. 使用结束后，可在网页右上角点击 `退出服务`，或双击 `退出造梦舱.bat`。

工作台地址：`http://127.0.0.1:8765/`

独立画布地址：`http://127.0.0.1:8765/canvas`

独立生成中心地址：`http://127.0.0.1:8765/create`

## 在 Agent 中使用

- Codex：把本文件夹作为项目目录打开，先读取 `AGENTS.md`。
- Claude Code：把本文件夹作为项目目录打开，先读取 `.claude/CLAUDE.md` 和 `AGENTS.md`。
- 其他支持项目指令或 Skills 的 Agent：读取 `AGENTS.md`、`Agent.md`、`.agents/skills/README.md`。

Windows 原生命令行可以运行工作台和 Python 脚本。少数旧流程仍是 `.sh` 文件，执行它们需要 Git for Windows 自带的 Git Bash 或 WSL；这不影响查看现有项目、剧本、资产、画布、视频提示词和审核记录。

## 包含内容

- 当前工作区代码和所有未提交的有效改动。
- GPT Image 2、Seedance 2.0、剧本、导演、分镜、资产与审核 Skills。
- 当前 Knowledge、研究成果、模板、测试和工作台。
- `work/` 中现有项目及媒体资产。

## 明确不包含

- Git 历史、临时缓存、Python 缓存和 macOS 元数据。
- Python、Codex、Claude Code、模型账号或 API Key。
- 原生 Windows APP、`.exe` 或后台常驻服务。

完整来源状态见 `SOURCE_SNAPSHOT_STATUS.txt`，文件校验见 `MANIFEST.sha256`。
"""


def copy_workspace(destination: Path) -> None:
    destination.mkdir(parents=True)
    for source in sorted(REPO_ROOT.iterdir(), key=lambda item: item.name.casefold()):
        if source.name in EXCLUDED_DIRECTORIES or source.name in EXCLUDED_FILES:
            continue
        target = destination / source.name
        if source.is_dir():
            shutil.copytree(source, target, ignore=should_ignore)
        elif source.suffix.lower() not in EXCLUDED_SUFFIXES:
            shutil.copy2(source, target)


def scan_sensitive_names(folder: Path) -> list[str]:
    findings: list[str] = []
    for path in folder.rglob("*"):
        lowered = path.name.casefold()
        if path.is_file() and (
            lowered.startswith(".env")
            or any(part in lowered for part in SENSITIVE_NAME_PARTS)
            or path.suffix.casefold() in {".pem", ".key", ".p12", ".pfx"}
        ):
            findings.append(path.relative_to(folder).as_posix())
    return findings


def write_manifest(folder: Path) -> None:
    lines: list[str] = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.name == "MANIFEST.sha256":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.relative_to(folder).as_posix()}")
    (folder / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")


def zip_folder(folder: Path) -> Path:
    archive = folder.parent / f"{folder.name}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as handle:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                handle.write(path, Path(folder.name) / path.relative_to(folder))
    return archive


def verify(folder: Path, archive: Path) -> None:
    required = (
        "AGENTS.md",
        ".agents/skills/README.md",
        "prompts/Seedance_2.0_GPT_Instructions_提示词主用.txt",
        "workflow_mvp/server.py",
        "workflow_mvp/static/canvas.js",
        "workflow_mvp/static/create.js",
        "workflow_mvp/static/create.css",
        "work",
        "启动造梦舱工作台.bat",
        "启动造梦舱生成中心.bat",
        "启动造梦舱独立画布.bat",
        "退出造梦舱.bat",
        "WINDOWS_README.md",
        "MANIFEST.sha256",
    )
    missing = [relative for relative in required if not (folder / relative).exists()]
    if missing:
        raise RuntimeError(f"package is missing required paths: {missing}")
    forbidden = [name for name in (".git", ".tmp", "tmp") if (folder / name).exists()]
    if forbidden:
        raise RuntimeError(f"package contains excluded paths: {forbidden}")
    if not archive.is_file() or archive.stat().st_size == 0:
        raise RuntimeError("zip archive was not created")
    with zipfile.ZipFile(archive) as handle:
        bad = handle.testzip()
        if bad:
            raise RuntimeError(f"corrupt zip entry: {bad}")


def build(output_dir: Path) -> tuple[Path, Path]:
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    folder = next_output_folder(output_dir)
    copy_workspace(folder)

    write_crlf(folder / "启动造梦舱工作台.bat", windows_launcher("workbench"))
    write_crlf(folder / "启动造梦舱生成中心.bat", windows_launcher("create"))
    write_crlf(folder / "启动造梦舱独立画布.bat", windows_launcher("canvas"))
    write_crlf(folder / "退出造梦舱.bat", windows_shutdown_launcher())
    (folder / "WINDOWS_README.md").write_text(package_readme(), encoding="utf-8")
    status = git_output("status", "--short", "--branch")
    snapshot = (
        "造梦舱 Windows 项目快照\n"
        f"构建时间：{datetime.now().astimezone().isoformat()}\n"
        f"来源分支：{git_output('branch', '--show-current')}\n"
        f"来源 HEAD：{git_output('rev-parse', 'HEAD')}\n"
        "说明：本包按当前工作区原样复制，包含未提交改动，不包含 Git 历史。\n\n"
        f"{status}\n"
    )
    (folder / "SOURCE_SNAPSHOT_STATUS.txt").write_text(snapshot, encoding="utf-8")

    findings = scan_sensitive_names(folder)
    if findings:
        shutil.rmtree(folder)
        raise RuntimeError(f"sensitive-looking files found; package removed: {findings}")

    write_manifest(folder)
    archive = zip_folder(folder)
    verify(folder, archive)
    return folder, archive


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a Windows source project folder and ZIP, not an APP.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    folder, archive = build(args.output)
    print(folder)
    print(archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
