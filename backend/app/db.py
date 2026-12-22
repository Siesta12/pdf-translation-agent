"""SQLite 连接、事务与初始化。"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app import config
from app.models import SCHEMA_SQL

_initialized = set()


def connect(db_path=None):
    path = str(db_path) if db_path else str(config.get_db_path())
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
    if path not in _initialized:
        conn.executescript(SCHEMA_SQL)
        _initialized.add(path)
    return conn


@contextmanager
def transaction(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")
