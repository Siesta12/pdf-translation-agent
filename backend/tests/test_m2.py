import asyncio
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import pymupdf

from app import config, db, worker
from app.errors import AppError, TaskCancelled
from app.services import jobs, secrets
from app.services.engine_adapter import EngineAdapter
from app.services.settings import get_settings, save_settings


def make_pdf(path, encrypted=False):
    doc = pymupdf.open()
    page = doc.new_page(width=200, height=300)
    page.insert_text((30, 40), "test page", fontsize=12)
    if encrypted:
        doc.save(str(path), encryption=pymupdf.PDF_ENCRYPT_AES_256,
                 owner_pw="owner", user_pw="user")
    else:
        doc.save(str(path))
    doc.close()


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self._old_env = {
            k: os.environ.get(k) for k in
            ("PDF_TRANSLATOR_DATA_DIR", "PDF_TRANSLATOR_CONFIG_DIR")
        }
        os.environ["PDF_TRANSLATOR_DATA_DIR"] = str(base / "data")
        os.environ["PDF_TRANSLATOR_CONFIG_DIR"] = str(base / "conf")
        save_settings("https://example.com", "fake-model", "sk-fake-key")
        self.pdf = base / "sample.pdf"
        make_pdf(self.pdf)

    def tearDown(self):
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def test_settings_and_secret_file(self):
        save_settings("https://example.com", "fake-model", "sk-new",
                      translate_chart_table=True)
        settings = get_settings()
        self.assertTrue(settings["api_key_configured"])
        self.assertNotIn("sk-new", str(settings))
        self.assertTrue(settings["default_translate_chart_table"])
        path = config.get_config_dir() / "secrets.json"
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        save_settings("https://example.com", "fake-model", "")
        self.assertEqual(secrets.load_api_config()["api_key"], "sk-new")

    def test_validation_error_codes(self):
        bad = Path(self.tmp.name) / "bad.pdf"
        bad.write_text("not a pdf", encoding="utf-8")
        enc = Path(self.tmp.name) / "enc.pdf"
        make_pdf(enc, encrypted=True)
        with self.assertRaises(AppError) as ctx:
            jobs.create_job(bad)
        self.assertEqual(ctx.exception.code, "INVALID_FILE")
        with self.assertRaises(AppError) as ctx:
            jobs.create_job(enc)
        self.assertEqual(ctx.exception.code, "ENCRYPTED_PDF")

    def test_create_cancel_delete_flow(self):
        job = jobs.create_job(self.pdf)
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["stage"], "validating")
        self.assertFalse(job["translate_chart_table"])
        job_dir = config.get_jobs_dir() / job["id"]
        self.assertTrue((job_dir / "original.pdf").is_file())
        self.assertEqual(len(jobs.list_jobs()), 1)

        cancelled = jobs.cancel_job(job["id"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["error_code"], "CANCELLED")
        self.assertEqual(jobs.cancel_job(job["id"])["status"], "cancelled")

        upload = Path(db.connect().execute(
            "SELECT original_path FROM documents").fetchone()["original_path"])
        jobs.delete_job(job["id"])
        self.assertFalse(job_dir.exists())
        self.assertFalse(upload.exists())

    def test_restart_recovery_and_retry(self):
        job = jobs.create_job(self.pdf)
        conn = db.connect()
        with db.transaction(conn):
            conn.execute(
                "UPDATE jobs SET status='running', stage='translating' WHERE id=?",
                (job["id"],))
        conn.close()
        worker.run_worker(once=True)
        old = jobs.get_job(job["id"])
        self.assertEqual(old["status"], "interrupted")
        self.assertEqual(old["error_code"], "INTERRUPTED")

        new = jobs.retry_job(job["id"])
        self.assertNotEqual(new["id"], old["id"])
        self.assertEqual(new["document_id"], old["document_id"])
        self.assertEqual(new["status"], "queued")
        self.assertEqual(jobs.get_job(job["id"])["status"], "interrupted")
        jobs.cancel_job(new["id"])

    def test_worker_success_and_failure(self):
        job = jobs.create_job(self.pdf)
        running = jobs.claim_next_job()
        self.assertEqual(running["id"], job["id"])

        def fake_success(source, job_dir, api, options, progress,
                         stage_callback, cancel_check, dual_name):
            stage_callback("translating")
            progress({"type": "progress_update", "overall_progress": 30.0})
            stage_callback("compositing")
            (job_dir / "dual.pdf").write_bytes(b"%PDF-fake-dual")
            return jobs.TaskResult(
                job_dir / "dual.pdf", job_dir / "scope_mono.pdf",
                job_dir / "engine" / "x.mono.pdf", 1, 1.0, None,
                options.to_dict())

        with patch.object(jobs, "run_translation", fake_success):
            worker.process_job(running)
        finished = jobs.get_job(job["id"])
        self.assertEqual(finished["status"], "succeeded")
        self.assertEqual(finished["stage"], "done")
        self.assertEqual(finished["progress"], 100)
        self.assertEqual(finished["error_code"], None)
        copy_path = config.get_output_dir() / "sample_dual.pdf"
        self.assertEqual(copy_path.read_bytes(), b"%PDF-fake-dual")

        job2 = jobs.create_job(self.pdf)
        running2 = jobs.claim_next_job()
        job_dir2 = config.get_jobs_dir() / job2["id"]

        def fake_failure(*args, **kwargs):
            raise AppError("ENGINE_ERROR", "boom")

        with patch.object(jobs, "run_translation", fake_failure):
            worker.process_job(running2)
        failed = jobs.get_job(job2["id"])
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["error_code"], "ENGINE_ERROR")
        self.assertTrue((job_dir2 / "job.log").is_file())

    def test_worker_cancel_cleans_outputs(self):
        job = jobs.create_job(self.pdf)
        running = jobs.claim_next_job()
        job_dir = config.get_jobs_dir() / job["id"]
        (job_dir / "engine").mkdir()
        (job_dir / "engine" / "x").write_text("x")
        (job_dir / "scope_mono.pdf").write_text("x")
        (job_dir / "dual.pdf").write_text("x")

        def fake_cancel(*args, **kwargs):
            raise TaskCancelled()

        with patch.object(jobs, "run_translation", fake_cancel):
            worker.process_job(running)
        cancelled = jobs.get_job(job["id"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertFalse((job_dir / "engine").exists())
        self.assertFalse((job_dir / "scope_mono.pdf").exists())
        self.assertFalse((job_dir / "dual.pdf").exists())
        self.assertTrue((job_dir / "original.pdf").is_file())


    def test_export_dual_output_overwrites(self):
        first = Path(self.tmp.name) / "first.pdf"
        second = Path(self.tmp.name) / "second.pdf"
        first.write_bytes(b"first")
        second.write_bytes(b"second")
        out1 = jobs.export_dual_output("job-a", first, "paper.pdf")
        self.assertEqual(out1.read_bytes(), b"first")
        out2 = jobs.export_dual_output("job-b", second, "paper.pdf")
        self.assertEqual(out2, out1)
        self.assertEqual(out2.read_bytes(), b"second")

    def test_frozen_install_paths(self):
        install = Path(self.tmp.name) / "install"
        env = {k: v for k, v in os.environ.items()
               if k not in ("PDF_TRANSLATOR_DATA_DIR", "PDF_TRANSLATOR_CONFIG_DIR",
                            "PDF_TRANSLATOR_OUTPUT_DIR")}
        with patch.dict(os.environ, env, clear=True):
            with patch.object(sys, "frozen", True, create=True), \
                    patch.object(sys, "executable",
                                 str(install / "PDFTranslator.exe")):
                self.assertEqual(config.get_data_dir(), install / "data")
                self.assertEqual(config.get_config_dir(), install / "config")
                self.assertEqual(config.get_output_dir(), install / "output")
                self.assertEqual(config.get_engine_home(),
                                 install / "data" / "engine_home")

    def test_worker_env_points_to_install_dir(self):
        install = Path(self.tmp.name) / "install"
        env = {k: v for k, v in os.environ.items()
               if k not in ("PDF_TRANSLATOR_DATA_DIR", "PDF_TRANSLATOR_CONFIG_DIR",
                            "PDF_TRANSLATOR_OUTPUT_DIR")}
        from app.worker_manager import WorkerManager
        manager = WorkerManager()
        with patch.dict(os.environ, env, clear=True):
            with patch.object(sys, "frozen", True, create=True), \
                    patch.object(sys, "executable",
                                 str(install / "PDFTranslator.exe")), \
                    patch("app.worker_manager.subprocess.Popen") as popen:
                popen.return_value = MagicMock()
                manager.ensure_started()
        _, kwargs = popen.call_args
        worker_env = kwargs["env"]
        self.assertEqual(worker_env["PDF_TRANSLATOR_DATA_DIR"],
                         str(install / "data"))
        self.assertEqual(worker_env["PDF_TRANSLATOR_CONFIG_DIR"],
                         str(install / "config"))
        self.assertEqual(worker_env["HOME"],
                         str(install / "data" / "engine_home"))
        self.assertEqual(worker_env["USERPROFILE"],
                         str(install / "data" / "engine_home"))
        self.assertTrue((install / "data" / "tmp").is_dir())

    def test_engine_adapter_cancel_without_events(self):
        closed = []
        started = {"t": None}

        async def fake_stream(settings, path):
            try:
                await asyncio.sleep(3600)
                yield {"type": "finish"}
            finally:
                closed.append(True)

        def cancel_check():
            if started["t"] is None:
                started["t"] = time.time()
            return time.time() - started["t"] > 0.2

        adapter = EngineAdapter("https://example.com", "fake-model", "sk-fake")
        out = Path(self.tmp.name) / "engine_out"
        with patch("app.services.engine_adapter.do_translate_async_stream",
                   fake_stream):
            t0 = time.time()
            with self.assertRaises(TaskCancelled):
                asyncio.run(adapter.translate(
                    self.pdf, out, work_dir=out, cancel_check=cancel_check))
        self.assertLess(time.time() - t0, 5)
        self.assertEqual(closed, [True])

    def test_cancel_watchdog_force_kill(self):
        wd = worker.CancelWatchdog(
            "job-x", lambda: True, timeout=0.1, poll_interval=0.05)
        calls = []

        def fake_kill():
            calls.append(1)
            return 1

        wd.kill_engine_children = fake_kill
        with patch.object(jobs, "append_job_log"):
            wd.start()
            deadline = time.time() + 2
            while time.time() < deadline and not wd.killed:
                time.sleep(0.05)
            wd.stop()
        self.assertTrue(wd.killed)
        self.assertTrue(calls)


if __name__ == "__main__":
    unittest.main()
