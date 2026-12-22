"""API 配置读写：只保存到配置目录，不进入数据库或日志。"""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from app import config
from app.errors import AppError


def secrets_path():
    return config.get_config_dir() / "secrets.json"


# 功能：Windows 下把目录/文件权限收紧到当前用户；输入：路径、是否目录；输出：无。
def _restrict_windows_acl(path, is_dir):
    if os.name != "nt":
        return
    user = os.environ.get("USERNAME")
    domain = os.environ.get("USERDOMAIN")
    account = f"{domain}\\{user}" if domain and user else user
    if not account:
        return
    grant = f"{account}:(OI)(CI)F" if is_dir else f"{account}:F"
    try:
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", grant],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        pass


def _read_file():
    path = secrets_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        raise AppError("ENGINE_ERROR", f"无法读取本地 API 配置: {e}") from e
    return data if isinstance(data, dict) else {}


def load_api_config():
    data = _read_file()
    base_url = os.environ.get("PDF_TRANSLATOR_BASE_URL") or data.get("base_url")
    model = os.environ.get("PDF_TRANSLATOR_MODEL") or data.get("model")
    api_key = os.environ.get("PDF_TRANSLATOR_API_KEY") or data.get("api_key")
    if not (base_url and model and api_key):
        raise AppError("ENGINE_ERROR", "缺少 API 配置：请设置环境变量或本地 secrets 文件")
    return {"base_url": base_url, "model": model, "api_key": api_key}


def get_public_api_config():
    data = _read_file()
    base_url = os.environ.get("PDF_TRANSLATOR_BASE_URL") or data.get("base_url")
    model = os.environ.get("PDF_TRANSLATOR_MODEL") or data.get("model")
    api_key = os.environ.get("PDF_TRANSLATOR_API_KEY") or data.get("api_key")
    return {
        "base_url": base_url,
        "model": model,
        "api_key_configured": bool(api_key),
    }


def save_api_config(base_url, model, api_key=None):
    data = _read_file()
    data["base_url"] = base_url
    data["model"] = model
    if api_key:
        data["api_key"] = api_key

    path = secrets_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(path.parent, 0o700)
        else:
            _restrict_windows_acl(path.parent, True)
        fd, tmp_name = tempfile.mkstemp(
            prefix="secrets.", suffix=".tmp", dir=str(path.parent))
        os.close(fd)
        try:
            if os.name != "nt":
                os.chmod(tmp_name, 0o600)
            Path(tmp_name).write_text(json.dumps(data), encoding="utf-8")
            os.replace(tmp_name, path)
            if os.name == "nt":
                _restrict_windows_acl(path, False)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError as e:
        raise AppError("OUTPUT_STORAGE_ERROR", f"保存 API 配置失败: {e}") from e
