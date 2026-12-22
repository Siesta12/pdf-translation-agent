"""获取 OpenAI 兼容接口的模型列表。"""

import json
import socket
import urllib.error
import urllib.request

from app.errors import AppError


# 功能：请求 {base_url}/models 并返回模型 id；输入：Base URL、API Key；输出：排好序的模型名列表。
def fetch_models(base_url, api_key, timeout=15):
    base = str(base_url or "").strip().rstrip("/")
    key = str(api_key or "").strip()
    if not base:
        raise AppError("MODEL_LIST_FAILED", "请先填写 Base URL")
    if not key:
        raise AppError("MODEL_LIST_FAILED", "请先填写 API Key")
    url = base + "/models"
    request = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + key,
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise AppError("API_AUTH_FAILED", "API Key 无效或没有权限") from e
        if e.code == 429:
            raise AppError("API_RATE_LIMITED", "请求过于频繁，请稍后重试") from e
        raise AppError("MODEL_LIST_FAILED", f"获取模型失败: HTTP {e.code}") from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, (TimeoutError, socket.timeout)):
            raise AppError("API_TIMEOUT", "获取模型超时") from e
        raise AppError("MODEL_LIST_FAILED", f"获取模型失败: {e.reason}") from e
    except (TimeoutError, socket.timeout) as e:
        raise AppError("API_TIMEOUT", "获取模型超时") from e
    except OSError as e:
        raise AppError("MODEL_LIST_FAILED", f"获取模型失败: {e}") from e
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise AppError("MODEL_LIST_FAILED", "接口返回的不是合法 JSON") from e
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise AppError("MODEL_LIST_FAILED", "接口没有返回模型列表")
    models = set()
    for item in payload["data"]:
        if isinstance(item, dict) and item.get("id"):
            models.add(str(item["id"]).strip())
    models.discard("")
    if not models:
        raise AppError("MODEL_LIST_FAILED", "接口没有返回可用模型")
    return sorted(models)
