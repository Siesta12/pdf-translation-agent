"""worker 子进程：从 SQLite 领取任务并串行执行。"""

import argparse
import logging
import multiprocessing
import sys
import threading
import time

from app import config, db
from app.errors import AppError, TaskCancelled
from app.services import jobs, secrets
from app.services.jobs import TaskOptions


def setup_logging():
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.WARNING)
    for name in ("httpx", "openai", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


class CancelWatchdog(threading.Thread):
    """取消请求超过阈值仍未结束，就终止本轮 worker 的引擎子进程。"""

    def __init__(self, job_id, cancel_check, timeout=15.0, poll_interval=0.5):
        super().__init__(daemon=True)
        self.job_id = job_id
        self.cancel_check = cancel_check
        self.timeout = timeout
        self.poll_interval = poll_interval
        self._stop_event = threading.Event()
        self._cancel_since = None
        self.killed = False

    def stop(self):
        self._stop_event.set()
        self.join(timeout=2)

    def kill_engine_children(self):
        children = multiprocessing.active_children()
        if not children:
            return 0
        for child in children:
            try:
                child.terminate()
            except Exception:
                pass
        deadline = time.time() + 2
        for child in children:
            try:
                child.join(timeout=max(0.1, deadline - time.time()))
            except Exception:
                pass
            if child.is_alive():
                try:
                    child.kill()
                except Exception:
                    pass
                try:
                    child.join(timeout=0.5)
                except Exception:
                    pass
        return len(children)

    def run(self):
        while not self._stop_event.wait(self.poll_interval):
            try:
                requested = bool(self.cancel_check())
            except Exception:
                requested = False
            if not requested:
                self._cancel_since = None
                continue
            if self._cancel_since is None:
                self._cancel_since = time.time()
            if time.time() - self._cancel_since < self.timeout:
                continue
            count = self.kill_engine_children()
            if count:
                self.killed = True
                jobs.append_job_log(
                    self.job_id,
                    f"cancel timeout: terminated {count} engine subprocess(es)")
                return


def _job_dir(job_id):
    return config.get_jobs_dir() / job_id


def _cancel_check(job_id):
    def check():
        conn = db.connect()
        try:
            row = conn.execute(
                "SELECT cancel_requested FROM jobs WHERE id = ?", (job_id,)).fetchone()
        finally:
            conn.close()
        return bool(row and row["cancel_requested"])
    return check


def process_job(job):
    job_id = job["id"]
    job_dir = _job_dir(job_id)
    source = job_dir / "original.pdf"
    options = TaskOptions(
        translate_chart_table=bool(job["translate_chart_table"]),
        translate_algorithms=bool(job["translate_algorithms"]),
        translate_references=bool(job["translate_references"]),
    )
    jobs.append_job_log(job_id, "worker: job started")
    print(f"[worker] start job {job_id}", file=sys.stderr, flush=True)

    cancel_check = _cancel_check(job_id)
    watchdog = CancelWatchdog(job_id, cancel_check)
    watchdog.start()
    last_progress = {"value": None}

    def progress(event):
        if cancel_check():
            raise TaskCancelled()
        pct = event.get("overall_progress")
        if pct is not None:
            value = round(float(pct), 1)
            if value != last_progress["value"]:
                jobs.set_job_progress(job_id, value)
                last_progress["value"] = value

    def stage_callback(stage):
        jobs.set_job_stage(job_id, stage)
        jobs.append_job_log(job_id, f"stage: {stage}")

    try:
        try:
            if not source.is_file():
                raise AppError("INVALID_FILE", "任务原始 PDF 不存在")
            api = secrets.load_api_config()
            if job["base_url"]:
                api["base_url"] = job["base_url"]
            if job["model_name"]:
                api["model"] = job["model_name"]
            result = jobs.run_translation(
                source, job_dir, api, options=options, progress=progress,
                stage_callback=stage_callback, cancel_check=cancel_check,
                dual_name="dual.pdf",
            )
        except AppError as e:
            jobs.cleanup_job_outputs(job_id)
            if e.code == "CANCELLED" or cancel_check():
                if e.code == "CANCELLED":
                    message = e.message
                elif watchdog.killed:
                    message = "用户取消（引擎无响应，已强制终止子进程）"
                else:
                    message = "用户取消"
                jobs.mark_job_cancelled(job_id, message)
                jobs.append_job_log(job_id, f"cancelled: {message}")
                print(f"[worker] cancelled job {job_id}", file=sys.stderr, flush=True)
            else:
                jobs.mark_job_failed(job_id, e.code, e.message)
                jobs.append_job_log(job_id, f"failed: {e.code} {e.message}")
                print(f"[worker] failed job {job_id}: {e.code}",
                      file=sys.stderr, flush=True)
        except Exception as e:
            jobs.cleanup_job_outputs(job_id)
            if cancel_check():
                message = ("用户取消（引擎无响应，已强制终止子进程）"
                           if watchdog.killed else "用户取消")
                jobs.mark_job_cancelled(job_id, message)
                jobs.append_job_log(job_id, f"cancelled: {message}")
            else:
                jobs.mark_job_failed(job_id, "ENGINE_ERROR", str(e))
                jobs.append_job_log(job_id, f"failed: ENGINE_ERROR {e}")
            print(f"[worker] failed job {job_id}: {type(e).__name__}",
                  file=sys.stderr, flush=True)
        else:
            if cancel_check():
                jobs.cleanup_job_outputs(job_id)
                jobs.mark_job_cancelled(job_id)
                jobs.append_job_log(job_id, "cancelled: 用户取消")
            else:
                try:
                    export_path = jobs.export_dual_output(
                        job_id, result.dual_pdf_path,
                        job["original_filename"])
                except AppError as e:
                    jobs.cleanup_job_outputs(job_id)
                    jobs.mark_job_failed(job_id, e.code, e.message)
                    jobs.append_job_log(job_id, f"failed: {e.code} {e.message}")
                    print(f"[worker] failed job {job_id}: {e.code}",
                          file=sys.stderr, flush=True)
                except Exception as e:
                    jobs.cleanup_job_outputs(job_id)
                    jobs.mark_job_failed(job_id, "OUTPUT_STORAGE_ERROR", str(e))
                    jobs.append_job_log(
                        job_id, f"failed: OUTPUT_STORAGE_ERROR {e}")
                    print(f"[worker] failed job {job_id}: {type(e).__name__}",
                          file=sys.stderr, flush=True)
                else:
                    jobs.mark_job_succeeded(job_id, result)
                    jobs.append_job_log(
                        job_id, f"finished: succeeded, output copy: {export_path}")
                    print(f"[worker] succeeded job {job_id}",
                          file=sys.stderr, flush=True)
    finally:
        watchdog.stop()


def run_worker(once=False, poll_interval=1.0):
    jobs.mark_interrupted_jobs()
    while True:
        job = jobs.claim_next_job()
        if job is None:
            if once:
                return
            time.sleep(poll_interval)
            continue
        process_job(job)
        if once:
            return


def main(argv=None):
    parser = argparse.ArgumentParser(description="PDF 翻译 worker 进程")
    parser.add_argument("--once", action="store_true", help="最多执行一个任务后退出")
    parser.add_argument("--poll-interval", type=float, default=1.0)
    args = parser.parse_args(argv)
    setup_logging()
    try:
        run_worker(once=args.once, poll_interval=args.poll_interval)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
