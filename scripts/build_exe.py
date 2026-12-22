"""在 Windows 上把桌面应用打包成 PyInstaller exe。"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"


# 检查平台与 PyInstaller，输入无，输出 bool；不满足时打印原因。
def check_env():
    if sys.platform != "win32":
        print("只能在 Windows 上打包 Windows exe；当前平台:", sys.platform)
        return False
    r = subprocess.run([sys.executable, "-m", "PyInstaller", "--version"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("请先在 backend 目录执行 uv sync，安装 dev 依赖 PyInstaller")
        return False
    print("PyInstaller", r.stdout.strip())
    return True


# 组装 PyInstaller 参数，输入 onefile 开关，输出命令列表。
def build_command(onefile):
    assets = BACKEND / "app" / "ui" / "assets"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--windowed",
        "--name", "PDFTranslator",
        "--paths", str(BACKEND),
        "--collect-all", "pdf2zh_next",
        "--collect-all", "babeldoc",
        "--collect-all", "pymupdf",
        "--copy-metadata", "pdf2zh-next",
        "--copy-metadata", "babeldoc",
        "--copy-metadata", "pymupdf",
        "--copy-metadata", "pymupdf-layout",
        "--copy-metadata", "pypdf",
        "--copy-metadata", "PySide6",
        "--copy-metadata", "shiboken6",
        "--add-data", f"{assets}{os.pathsep}app/ui/assets",
        "--runtime-hook", str(ROOT / "scripts" / "pyinstaller_rth_stdio.py"),
    ]
    if onefile:
        cmd.append("--onefile")
    icon = BACKEND / "app" / "ui" / "assets" / "app_icon.ico"
    if sys.platform == "win32" and icon.is_file():
        cmd.extend(["--icon", str(icon)])
    cmd.append(str(BACKEND / "app" / "main.py"))
    return cmd


# 复制许可证和说明到产物目录，输入产物目录，输出无。
def copy_docs(out_dir):
    for name in ("LICENSE", "NOTICE", "README.md"):
        src = ROOT / name
        if src.exists():
            shutil.copyfile(src, out_dir / name)
    licenses = ROOT / "LICENSES"
    if licenses.is_dir():
        shutil.copytree(licenses, out_dir / "LICENSES", dirs_exist_ok=True)


# 主流程：打包并复制说明文件，输入命令行参数，输出退出码。
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--onefile", action="store_true",
                        help="打成单文件 exe；默认是目录版")
    args = parser.parse_args()
    if not check_env():
        return 1
    cmd = build_command(args.onefile)
    print("运行:", " ".join(cmd))
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        return r.returncode
    if args.onefile:
        out = ROOT / "dist" / "PDFTranslator.exe"
        copy_docs(ROOT / "dist")
        print("产物:", out)
    else:
        out_dir = ROOT / "dist" / "PDFTranslator"
        copy_docs(out_dir)
        print("产物:", out_dir / "PDFTranslator.exe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
