"""启动和停止后台 worker 子进程。"""

import os
import subprocess
import sys
from pathlib import Path

from app import config


class WorkerManager:
    def __init__(self):
        self.process = None

    def is_running(self):
        return self.process is not None and self.process.poll() is None

    def ensure_started(self):
        if self.is_running():
            return self.process
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--worker"]
            env = os.environ.copy()
            data_dir = config.get_data_dir()
            engine_home = config.get_engine_home()
            tmp_dir = config.get_tmp_dir()
            engine_home.mkdir(parents=True, exist_ok=True)
            tmp_dir.mkdir(parents=True, exist_ok=True)
            env["PDF_TRANSLATOR_DATA_DIR"] = str(data_dir)
            env["PDF_TRANSLATOR_CONFIG_DIR"] = str(config.get_config_dir())
            env["HOME"] = str(engine_home)
            env["USERPROFILE"] = str(engine_home)
            env["XDG_CACHE_HOME"] = str(engine_home / ".cache")
            env["HF_HOME"] = str(engine_home / "huggingface")
            env["TMP"] = str(tmp_dir)
            env["TEMP"] = str(tmp_dir)
            self.process = subprocess.Popen(
                cmd, cwd=None, env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            backend_dir = Path(__file__).resolve().parents[1]
            cmd = [sys.executable, "-m", "app.worker"]
            cwd = str(backend_dir)
            self.process = subprocess.Popen(cmd, cwd=cwd)
        return self.process

    def stop(self):
        proc = self.process
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        self.process = None
