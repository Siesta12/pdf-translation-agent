"""非敏感配置与 API 配置的统一服务层入口。"""

from app import db
from app.errors import AppError
from app.services import secrets

OPTION_KEYS = (
    "default_translate_chart_table",
    "default_translate_algorithms",
    "default_translate_references",
)


def get_default_options(db_path=None):
    conn = db.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT key, value FROM app_settings WHERE key LIKE 'default_translate_%'"
        ).fetchall()
    finally:
        conn.close()
    values = {row["key"]: row["value"] for row in rows}
    return {
        "translate_chart_table": values.get(OPTION_KEYS[0], "0") == "1",
        "translate_algorithms": values.get(OPTION_KEYS[1], "0") == "1",
        "translate_references": values.get(OPTION_KEYS[2], "0") == "1",
    }


def get_settings(db_path=None):
    api = secrets.get_public_api_config()
    defaults = get_default_options(db_path)
    return {
        "base_url": api["base_url"],
        "model": api["model"],
        "api_key_configured": api["api_key_configured"],
        "default_translate_chart_table": defaults["translate_chart_table"],
        "default_translate_algorithms": defaults["translate_algorithms"],
        "default_translate_references": defaults["translate_references"],
    }


def save_settings(base_url, model, api_key=None, translate_chart_table=None,
                  translate_algorithms=None, translate_references=None,
                  db_path=None):
    if not base_url or not model:
        raise AppError("ENGINE_ERROR", "Base URL 和模型名不能为空")
    secrets.save_api_config(base_url, model, api_key if api_key else None)

    values = {}
    if translate_chart_table is not None:
        values[OPTION_KEYS[0]] = "1" if translate_chart_table else "0"
    if translate_algorithms is not None:
        values[OPTION_KEYS[1]] = "1" if translate_algorithms else "0"
    if translate_references is not None:
        values[OPTION_KEYS[2]] = "1" if translate_references else "0"
    if values:
        conn = db.connect(db_path)
        try:
            with db.transaction(conn):
                for key, value in values.items():
                    conn.execute(
                        "INSERT INTO app_settings(key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, value),
                    )
        finally:
            conn.close()
    return get_settings(db_path)
