"""在 Windows 上构建 PyInstaller 目录版并调用 Inno Setup 生成安装程序。"""

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"


# 功能：读取后端项目版本号；输入：无；输出：版本字符串。
def get_version():
    data = tomllib.loads((BACKEND / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["version"]


# 功能：查找 Inno Setup 编译器；输入：无；输出：ISCC.exe 路径，找不到返回 None。
def find_iscc():
    candidates = [
        shutil.which("ISCC"),
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Inno Setup 6" / "ISCC.exe",
    ]
    for item in candidates:
        if item and Path(item).is_file():
            return Path(item)
    return None


# 功能：检查 Windows 环境与 Inno Setup；输入：无；输出：bool。
def check_env():
    if sys.platform != "win32":
        print("只能在 Windows 上构建安装程序；当前平台:", sys.platform)
        return False
    iscc = find_iscc()
    if iscc is None:
        print("未找到 Inno Setup 6，请先安装并确保 iscc 在 PATH 或默认安装目录")
        return False
    print("ISCC:", iscc)
    return True


# 功能：主流程：构建目录版 exe，再编译安装程序；输入：无；输出：退出码。
def main():
    if not check_env():
        return 1
    version = get_version()
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_exe.py")], cwd=ROOT)
    if r.returncode != 0:
        return r.returncode
    iscc = find_iscc()
    r = subprocess.run(
        [str(iscc), f"/DMyAppVersion={version}",
         str(ROOT / "scripts" / "installer.iss")], cwd=ROOT)
    if r.returncode != 0:
        return r.returncode
    out = ROOT / "dist" / "installer" / f"PDFTranslator-Setup-{version}.exe"
    print("安装程序:", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
