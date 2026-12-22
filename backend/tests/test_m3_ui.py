import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog

from app import config
from app.services import jobs
from app.services.settings import get_settings, save_settings
from app.ui.main_window import MainWindow


class UiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self._old_env = {
            k: os.environ.get(k) for k in
            ("PDF_TRANSLATOR_DATA_DIR", "PDF_TRANSLATOR_CONFIG_DIR")
        }
        os.environ["PDF_TRANSLATOR_DATA_DIR"] = str(base / "data")
        os.environ["PDF_TRANSLATOR_CONFIG_DIR"] = str(base / "conf")
        save_settings("https://example.com", "fake-model", "sk-ui-secret")
        self.pdf = base / "sample.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=200, height=300)
        page.insert_text((30, 40), "test page", fontsize=12)
        doc.save(str(self.pdf))
        doc.close()
        self.window = MainWindow(worker_manager=None)

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def test_pages_and_key_not_echoed(self):
        w = self.window
        self.assertEqual(w.page_stack.count(), 3)
        self.assertEqual(
            [btn.text() for btn in w.nav_buttons],
            ["新建任务", "任务详情", "设置"])
        self.assertEqual(
            [w.filter_buttons[key].text() for key in
             ("all", "queued", "running", "succeeded", "failed",
              "cancelled", "interrupted")],
            ["全部", "排队中", "运行中", "已完成", "失败", "已取消", "已中断"])
        self.assertTrue(
            bool(w.windowFlags() & Qt.WindowType.FramelessWindowHint))
        self.assertEqual(
            [w.title_bar.min_btn.text(), w.title_bar.max_btn.text(),
             w.title_bar.close_btn.text()],
            ["–", "□", "×"])
        self.assertEqual(w.config_url_value.text(), "https://example.com")
        self.assertEqual(w.config_model_value.text(), "fake-model")
        self.assertEqual(w.config_key_value.text(), "已配置")
        self.assertEqual(w.api_key_edit.text(), "")
        self.assertIn("已配置", w.api_key_edit.placeholderText())
        self.assertNotIn("sk-ui-secret", w.config_url_value.text())
        self.assertNotIn("sk-ui-secret", w.config_model_value.text())
        self.assertNotIn("sk-ui-secret", w.config_key_value.text())

    def test_create_task_appears_in_task_list(self):
        w = self.window
        w.selected_pdfs = [self.pdf]
        w.chart_cb.setChecked(True)
        w._create_task()
        self.assertEqual(w.page_stack.currentIndex(), 1)
        self.assertEqual(len(w._visible_job_ids), 1)
        job = jobs.get_job(w._visible_job_ids[0])
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["translate_chart_table"], 1)
        self.assertEqual(job["translate_algorithms"], 0)
        self.assertIn("1 个任务", w.task_count_label.text())
        w._cancel_job(job["id"])
        self.assertEqual(jobs.get_job(job["id"])["status"], "cancelled")

    def test_drop_multiple_pdfs_creates_serial_tasks(self):
        w = self.window
        second = Path(self.tmp.name) / "second.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=200, height=300)
        page.insert_text((30, 40), "second page", fontsize=12)
        doc.save(str(second))
        doc.close()
        txt = Path(self.tmp.name) / "notes.txt"
        txt.write_text("not a pdf", encoding="utf-8")
        self.assertTrue(w.page_stack.widget(0).acceptDrops())
        w._on_files_dropped([self.pdf, second, txt, self.pdf])
        self.assertEqual(len(w.selected_pdfs), 2)
        self.assertIn("2 个 PDF", w.pdf_label.text())
        self.assertTrue(w.create_btn.isEnabled())
        w._create_task()
        rows = jobs.list_jobs(limit=10)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["status"] == "queued" for row in rows))
        self.assertEqual(len(w.selected_pdfs), 0)
        self.assertIn("已创建 2 个任务", w.create_status.text())
        self.assertEqual(len(w._visible_job_ids), 2)
        self.assertIn("2 个任务", w.task_count_label.text())

    def test_task_filter_download_and_delete(self):
        w = self.window
        first = jobs.create_job(self.pdf)
        second = jobs.create_job(self.pdf)
        jobs.cancel_job(second["id"])
        w._refresh_tasks(force=True)
        self.assertEqual(set(w._visible_job_ids),
                         {first["id"], second["id"]})
        w._set_task_filter("cancelled")
        self.assertEqual(w._visible_job_ids, [second["id"]])
        self.assertIn("显示 1 / 2", w.task_count_label.text())
        w._set_task_filter("all")

        job_dir = config.get_jobs_dir() / first["id"]
        (job_dir / "dual.pdf").write_bytes(b"%PDF-ui-test")
        jobs.mark_job_succeeded(first["id"], jobs.TaskResult(
            job_dir / "dual.pdf", job_dir / "scope_mono.pdf",
            job_dir / "engine" / "x.mono.pdf", 1, 1.0, None, {}))
        w._refresh_tasks(force=True)
        dest = Path(self.tmp.name) / "download.pdf"
        with patch.object(QFileDialog, "getSaveFileName",
                          return_value=(str(dest), "")):
            w._download_job(first["id"])
        self.assertEqual(dest.read_bytes(), b"%PDF-ui-test")
        with patch("app.ui.main_window.ConfirmDialog.ask", return_value=True):
            w._delete_job(first["id"])
        self.assertIsNone(jobs.get_job(first["id"]))
        self.assertNotIn(first["id"], w._visible_job_ids)

    def test_save_settings_and_defaults(self):
        w = self.window
        w.base_url_edit.setText("https://example.org")
        w.model_combo.setCurrentText("new-model")
        w.api_key_edit.setText("sk-new-secret")
        w.default_algorithm_cb.setChecked(True)
        w._save_settings()
        self.assertEqual(w.settings_status.text(), "已保存")
        self.assertEqual(w.api_key_edit.text(), "")
        settings = get_settings()
        self.assertEqual(settings["base_url"], "https://example.org")
        self.assertEqual(settings["model"], "new-model")
        self.assertTrue(settings["default_translate_algorithms"])
        self.assertTrue(w.algorithm_cb.isChecked())
        self.assertEqual(w.config_model_value.text(), "new-model")
        self.assertNotIn("sk-new-secret", w.config_model_value.text())

    def test_fetch_models_from_settings(self):
        w = self.window
        w.base_url_edit.setText("https://example.com")
        with patch("app.ui.main_window.fetch_models",
                   return_value=["model-b", "model-a"]) as fetch:
            w._fetch_models()
            deadline = time.time() + 3
            while time.time() < deadline and w.model_combo.count() < 2:
                self.app.processEvents()
                time.sleep(0.02)
            self.app.processEvents()
        self.assertEqual(
            [w.model_combo.itemText(i) for i in range(w.model_combo.count())],
            ["model-b", "model-a"])
        self.assertEqual(w.model_combo.currentText(), "model-b")
        self.assertIn("已获取 2 个模型", w.settings_status.text())
        fetch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
