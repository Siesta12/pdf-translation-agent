"""运行路径、上传限制等非敏感配置。"""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


# 功能：判断当前是否为打包后的程序；输入：无；输出：True/False。
def is_frozen():
    return bool(getattr(sys, "frozen", False))


# 功能：返回安装根目录；输入：无；输出：打包后为 exe 所在目录，开发期为项目根目录。
def get_install_dir():
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return PROJECT_ROOT


# 功能：返回运行数据目录；输入：无；输出：数据目录路径。
def get_data_dir():
    value = os.environ.get("PDF_TRANSLATOR_DATA_DIR")
    if value:
        return Path(value).expanduser().resolve()
    if is_frozen():
        return get_install_dir() / "data"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home())
        return Path(base) / "PDFTranslator"
    return PROJECT_ROOT / "data"


def get_db_path():
    return get_data_dir() / "app.db"


def get_uploads_dir():
    return get_data_dir() / "uploads"


def get_jobs_dir():
    return get_data_dir() / "jobs"


# 功能：返回成品副本目录；输入：无；输出：output 目录路径。
def get_output_dir():
    value = os.environ.get("PDF_TRANSLATOR_OUTPUT_DIR")
    if value:
        return Path(value).expanduser().resolve()
    if is_frozen():
        return get_install_dir() / "output"
    return get_data_dir() / "output"


# 功能：返回引擎缓存用的临时 HOME；输入：无；输出：目录路径。
def get_engine_home():
    return get_data_dir() / "engine_home"


# 功能：返回 worker 临时文件目录；输入：无；输出：目录路径。
def get_tmp_dir():
    return get_data_dir() / "tmp"


def get_max_upload_bytes():
    return int(os.environ.get("PDF_TRANSLATOR_MAX_UPLOAD_BYTES", 100 * 1024 * 1024))


def get_max_pages():
    return int(os.environ.get("PDF_TRANSLATOR_MAX_PAGES", 500))


# 功能：返回 API 配置目录；输入：无；输出：配置目录路径。
def get_config_dir():
    value = os.environ.get("PDF_TRANSLATOR_CONFIG_DIR")
    if value:
        return Path(value).expanduser()
    if is_frozen():
        return get_install_dir() / "config"
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "PDFTranslator"
    return Path.home() / ".config" / "pdf-translator"
