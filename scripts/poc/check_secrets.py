"""PoC 密钥泄漏检查：扫描日志、产物、脚本与进程命令行是否出现 API Key。"""

import json
import os
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECRETS = Path.home() / ".config/pdf-translator/secrets.json"
TARGETS = [
    ROOT / "data/poc",
    ROOT / "docs",
    ROOT / "scripts",
    ROOT / "backend" / "app",
]


def main():
    key = json.loads(SECRETS.read_text())["api_key"]
    key_bytes = key.encode()
    hits = []
    scanned = 0
    for base in TARGETS:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or ".venv" in path.parts:
                continue
            try:
                data = path.read_bytes()
            except Exception:
                continue
            scanned += 1
            if key_bytes in data:
                hits.append({"kind": "file", "path": str(path)})

    # 进程命令行（运行中的引擎进程）。
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            cmdline = Path(f"/proc/{pid}/cmdline").read_bytes()
        except Exception:
            continue
        if key_bytes in cmdline:
            hits.append({"kind": "cmdline", "pid": pid})

    # 本进程环境变量（正常情况下 Key 不在其中）。
    env_hit = any(key in value for value in os.environ.values())

    mode_ok = None
    dir_mode_ok = None
    if SECRETS.exists():
        mode_ok = oct(stat.S_IMODE(SECRETS.stat().st_mode))
        dir_mode_ok = oct(stat.S_IMODE(SECRETS.parent.stat().st_mode))

    report = {
        "scanned_files": scanned,
        "key_in_project_files": [h for h in hits if h["kind"] == "file"],
        "key_in_cmdline": [h for h in hits if h["kind"] == "cmdline"],
        "key_in_env": env_hit,
        "secrets_file_mode": mode_ok,
        "secrets_dir_mode": dir_mode_ok,
        "leaked": bool(hits) or env_hit,
    }
    out = ROOT / "data/poc/secrets_check.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
