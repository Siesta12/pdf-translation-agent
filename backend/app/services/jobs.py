"""任务执行管线与任务状态机（SQLite）。"""

import asyncio
import hashlib
import os
import shutil
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

import pymupdf

from app import config, db
from app.errors import AppError, TaskCancelled
from app.models import now_iso
from app.services import secrets, settings
from app.services.composition import (
    CompositionError, LayoutError, PageMismatchError, compose_pdfs)
from app.services.engine_adapter import EngineAdapter
from app.services.scope import apply_scope


@dataclass
class TaskOptions:
    translate_chart_table: bool = False
    translate_algorithms: bool = False
    translate_references: bool = False

    def to_dict(self):
        return asdict(self)


@dataclass
class TaskResult:
    dual_pdf_path: Path
    mono_pdf_path: Path
    engine_mono_pdf_path: Path
    pages: int
    engine_seconds: float
    token_usage: dict | None
    options: dict

    def to_dict(self):
        return {
            "dual_pdf_path": str(self.dual_pdf_path),
            "mono_pdf_path": str(self.mono_pdf_path),
            "engine_mono_pdf_path": str(self.engine_mono_pdf_path),
            "pages": self.pages,
            "engine_seconds": self.engine_seconds,
            "options": self.options,
        }


def validate_pdf(pdf_path):
    # 检查扩展名、文件头、可打开性、加密、页数和大大小上限，返回页数
    pdf_path = Path(pdf_path)
    if not pdf_path.is_file():
        raise AppError("INVALID_FILE", "PDF 文件不存在")
    if pdf_path.suffix.lower() != ".pdf":
        raise AppError("INVALID_FILE", "文件扩展名不是 .pdf")
    try:
        size = pdf_path.stat().st_size
        if size > config.get_max_upload_bytes():
            raise AppError("INVALID_FILE", "PDF 超过大小上限")
        with open(pdf_path, "rb") as fh:
            head = fh.read(5)
    except AppError:
        raise
    except OSError as e:
        raise AppError("INVALID_FILE", f"无法读取 PDF: {e}") from e
    if head != b"%PDF-":
        raise AppError("INVALID_FILE", "文件头不是 %PDF-")
    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception as e:
        raise AppError("INVALID_FILE", f"无法打开 PDF: {e}") from e
    try:
        if doc.needs_pass:
            raise AppError("ENCRYPTED_PDF", "PDF 已加密")
        page_count = doc.page_count
        if page_count < 1:
            raise AppError("INVALID_FILE", "PDF 没有页面")
        if page_count > config.get_max_pages():
            raise AppError("INVALID_FILE", "PDF 超过页数上限")
    finally:
        doc.close()
    return page_count


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _copy_file(src, dst):
    src = Path(src)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


# 功能：把成功任务的对照 PDF 另存一份到 output 目录；输入：任务 id、源 PDF、原文件名；输出：副本路径。
def export_dual_output(job_id, dual_pdf_path, original_filename):
    out_dir = config.get_output_dir()
    stem = Path(original_filename).stem or "document"
    target = out_dir / f"{stem}_dual.pdf"
    tmp = out_dir / f".{stem}_dual.{job_id}.tmp"
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dual_pdf_path, tmp)
        os.replace(tmp, target)
    except OSError as e:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise AppError("OUTPUT_STORAGE_ERROR", f"写入 output 目录失败: {e}") from e
    return target


def run_translation(pdf_path, job_dir, api_config, options=None, progress=None,
                    stage_callback=None, cancel_check=None, dual_name=None):
    pdf_path = Path(pdf_path)
    job_dir = Path(job_dir)
    options = options or TaskOptions()
    validate_pdf(pdf_path)

    if not all(api_config.get(k) for k in ("base_url", "model", "api_key")):
        raise AppError("ENGINE_ERROR", "缺少 API 配置")

    try:
        job_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise AppError("OUTPUT_STORAGE_ERROR", f"创建任务目录失败: {e}") from e

    if stage_callback:
        stage_callback("translating")
    adapter = EngineAdapter(
        api_config["base_url"], api_config["model"], api_config["api_key"])
    try:
        engine_result = asyncio.run(
            adapter.translate(pdf_path, job_dir / "engine",
                              work_dir=job_dir, progress=progress,
                              cancel_check=cancel_check))
    except AppError:
        raise
    except OSError as e:
        raise AppError("OUTPUT_STORAGE_ERROR", f"写入翻译文件失败: {e}") from e

    if cancel_check and cancel_check():
        raise TaskCancelled()
    if stage_callback:
        stage_callback("compositing")
    scope_pdf = apply_scope(
        pdf_path, engine_result.mono_pdf_path,
        job_dir / "scope_mono.pdf", options.to_dict())

    if cancel_check and cancel_check():
        raise TaskCancelled()
    try:
        dual_path = job_dir / (dual_name or f"{pdf_path.stem}_dual.pdf")
        compose_pdfs(pdf_path, scope_pdf, dual_path)
    except (PageMismatchError, LayoutError, CompositionError) as e:
        code = "PAGE_MISMATCH" if isinstance(e, PageMismatchError) else "LAYOUT_ERROR"
        raise AppError(code, str(e)) from e
    except OSError as e:
        raise AppError("OUTPUT_STORAGE_ERROR", f"写入成品文件失败: {e}") from e

    doc = pymupdf.open(str(dual_path))
    pages = doc.page_count
    doc.close()

    return TaskResult(
        dual_pdf_path=dual_path,
        mono_pdf_path=Path(scope_pdf),
        engine_mono_pdf_path=engine_result.mono_pdf_path,
        pages=pages,
        engine_seconds=engine_result.elapsed_seconds,
        token_usage=engine_result.token_usage,
        options=options.to_dict(),
    )


JOB_SELECT = """
SELECT j.*, d.original_filename, d.page_count AS document_page_count, d.sha256
FROM jobs j JOIN documents d ON d.id = j.document_id
"""


def get_job(job_id):
    conn = db.connect()
    try:
        row = conn.execute(JOB_SELECT + " WHERE j.id = ?", (job_id,)).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def list_jobs(limit=50, offset=0):
    conn = db.connect()
    try:
        rows = conn.execute(
            JOB_SELECT + " ORDER BY j.created_at DESC, j.rowid DESC LIMIT ? OFFSET ?",
            (limit, offset)).fetchall()
    finally:
        conn.close()
    return [dict(row) for row in rows]


def _require_api_settings():
    api = secrets.get_public_api_config()
    if not api["base_url"] or not api["model"]:
        raise AppError("ENGINE_ERROR", "请先配置 Base URL 和模型名")
    if not api["api_key_configured"]:
        raise AppError("ENGINE_ERROR", "请先配置 API Key")
    return api


def _insert_job(conn, job_id, document_id, options, api, now):
    conn.execute(
        """INSERT INTO jobs (
            id, document_id, status, stage, progress, model_name, base_url,
            created_at, translate_chart_table, translate_algorithms,
            translate_references, cancel_requested)
           VALUES (?, ?, 'queued', 'validating', NULL, ?, ?, ?, ?, ?, ?, 0)""",
        (job_id, document_id, api["model"], api["base_url"], now,
         int(bool(options.translate_chart_table)),
         int(bool(options.translate_algorithms)),
         int(bool(options.translate_references))),
    )


def create_job(pdf_path, options=None):
    pdf_path = Path(pdf_path)
    page_count = validate_pdf(pdf_path)
    api = _require_api_settings()
    if options is None:
        options = TaskOptions(**settings.get_default_options())

    doc_id = uuid.uuid4().hex
    job_id = uuid.uuid4().hex
    upload_path = None
    job_dir = None
    try:
        uploads_dir = config.get_uploads_dir()
        jobs_dir = config.get_jobs_dir()
        uploads_dir.mkdir(parents=True, exist_ok=True)
        jobs_dir.mkdir(parents=True, exist_ok=True)
        upload_path = uploads_dir / f"{doc_id}.pdf"
        job_dir = jobs_dir / job_id
        job_dir.mkdir(parents=True)
        _copy_file(pdf_path, upload_path)
        _copy_file(upload_path, job_dir / "original.pdf")
    except AppError:
        if job_dir is not None:
            shutil.rmtree(job_dir, ignore_errors=True)
        if upload_path is not None:
            try:
                upload_path.unlink()
            except OSError:
                pass
        raise
    except OSError as e:
        if job_dir is not None:
            shutil.rmtree(job_dir, ignore_errors=True)
        if upload_path is not None:
            try:
                upload_path.unlink()
            except OSError:
                pass
        raise AppError("OUTPUT_STORAGE_ERROR", f"保存任务文件失败: {e}") from e

    now = now_iso()
    try:
        digest = _sha256(pdf_path)
        conn = db.connect()
        try:
            with db.transaction(conn):
                conn.execute(
                    """INSERT INTO documents
                       (id, original_filename, sha256, size_bytes, page_count,
                        original_path, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (doc_id, pdf_path.name, digest, pdf_path.stat().st_size,
                     page_count, str(upload_path), now),
                )
                _insert_job(conn, job_id, doc_id, options, api, now)
        finally:
            conn.close()
    except BaseException:
        shutil.rmtree(job_dir, ignore_errors=True)
        try:
            upload_path.unlink()
        except OSError:
            pass
        raise
    return get_job(job_id)


def cancel_job(job_id):
    conn = db.connect()
    try:
        with db.transaction(conn):
            row = conn.execute(
                "SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                raise KeyError("任务不存在")
            status = row["status"]
            if status == "queued":
                conn.execute(
                    """UPDATE jobs SET status = 'cancelled', error_code = 'CANCELLED',
                       error_message = '用户取消', finished_at = ?,
                       cancel_requested = 1 WHERE id = ?""",
                    (now_iso(), job_id))
            elif status == "running":
                conn.execute(
                    "UPDATE jobs SET cancel_requested = 1 WHERE id = ?", (job_id,))
    finally:
        conn.close()
    return get_job(job_id)


def retry_job(job_id):
    old = get_job(job_id)
    if old is None:
        raise KeyError("任务不存在")
    if old["status"] not in ("failed", "interrupted"):
        raise ValueError("只有失败或中断的任务可以重试")
    api = _require_api_settings()
    options = TaskOptions(
        translate_chart_table=bool(old["translate_chart_table"]),
        translate_algorithms=bool(old["translate_algorithms"]),
        translate_references=bool(old["translate_references"]),
    )
    conn = db.connect()
    try:
        doc_row = conn.execute(
            "SELECT original_path FROM documents WHERE id = ?",
            (old["document_id"],)).fetchone()
    finally:
        conn.close()
    if doc_row is None or not Path(doc_row["original_path"]).is_file():
        raise AppError("INVALID_FILE", "原始 PDF 已不存在")

    job_id_new = uuid.uuid4().hex
    job_dir = config.get_jobs_dir() / job_id_new
    try:
        job_dir.mkdir(parents=True)
        _copy_file(doc_row["original_path"], job_dir / "original.pdf")
    except OSError as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise AppError("OUTPUT_STORAGE_ERROR", f"创建重试任务目录失败: {e}") from e

    now = now_iso()
    try:
        conn = db.connect()
        try:
            with db.transaction(conn):
                _insert_job(conn, job_id_new, old["document_id"], options, api, now)
        finally:
            conn.close()
    except BaseException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    return get_job(job_id_new)


def delete_job(job_id):
    conn = db.connect()
    upload_to_delete = None
    try:
        with db.transaction(conn):
            row = conn.execute(
                "SELECT document_id, status FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                raise KeyError("任务不存在")
            if row["status"] == "running":
                raise ValueError("任务正在运行，请先取消")
            document_id = row["document_id"]
            conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
            left = conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE document_id = ?",
                (document_id,)).fetchone()[0]
            if left == 0:
                doc_row = conn.execute(
                    "SELECT original_path FROM documents WHERE id = ?",
                    (document_id,)).fetchone()
                if doc_row:
                    upload_to_delete = doc_row["original_path"]
                conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    finally:
        conn.close()

    shutil.rmtree(config.get_jobs_dir() / job_id, ignore_errors=True)
    if upload_to_delete:
        try:
            Path(upload_to_delete).unlink()
        except OSError:
            pass


def claim_next_job():
    conn = db.connect()
    try:
        with db.transaction(conn):
            row = conn.execute(
                "SELECT id FROM jobs WHERE status = 'queued' "
                "ORDER BY created_at ASC, rowid ASC LIMIT 1").fetchone()
            if row is None:
                return None
            cur = conn.execute(
                "UPDATE jobs SET status = 'running', started_at = ? "
                "WHERE id = ? AND status = 'queued'",
                (now_iso(), row["id"]))
            if cur.rowcount != 1:
                return None
            job_id = row["id"]
    finally:
        conn.close()
    return get_job(job_id)


def mark_interrupted_jobs():
    conn = db.connect()
    try:
        with db.transaction(conn):
            cur = conn.execute(
                """UPDATE jobs SET status = 'interrupted', error_code = 'INTERRUPTED',
                   error_message = 'worker 退出导致任务中断', finished_at = ?
                   WHERE status = 'running'""",
                (now_iso(),))
    finally:
        conn.close()
    return cur.rowcount


def set_job_stage(job_id, stage):
    conn = db.connect()
    try:
        with db.transaction(conn):
            conn.execute(
                "UPDATE jobs SET stage = ?, progress = NULL "
                "WHERE id = ? AND status = 'running'", (stage, job_id))
    finally:
        conn.close()


def set_job_progress(job_id, progress):
    conn = db.connect()
    try:
        with db.transaction(conn):
            conn.execute(
                "UPDATE jobs SET progress = ? WHERE id = ? AND status = 'running'",
                (round(float(progress), 1), job_id))
    finally:
        conn.close()


def mark_job_succeeded(job_id, job_result):
    conn = db.connect()
    try:
        with db.transaction(conn):
            conn.execute(
                """UPDATE jobs SET status = 'succeeded', stage = 'done',
                   progress = 100, finished_at = ?, error_code = NULL,
                   error_message = NULL, mono_path = ?, scope_mono_path = ?,
                   output_path = ? WHERE id = ?""",
                (now_iso(), str(job_result.engine_mono_pdf_path),
                 str(job_result.mono_pdf_path), str(job_result.dual_pdf_path),
                 job_id))
    finally:
        conn.close()


def mark_job_failed(job_id, error_code, error_message):
    conn = db.connect()
    try:
        with db.transaction(conn):
            conn.execute(
                """UPDATE jobs SET status = 'failed', error_code = ?,
                   error_message = ?, finished_at = ?, mono_path = NULL,
                   scope_mono_path = NULL, output_path = NULL WHERE id = ?""",
                (error_code, str(error_message)[:1000], now_iso(), job_id))
    finally:
        conn.close()


def mark_job_cancelled(job_id, message="用户取消"):
    conn = db.connect()
    try:
        with db.transaction(conn):
            conn.execute(
                """UPDATE jobs SET status = 'cancelled', error_code = 'CANCELLED',
                   error_message = ?, finished_at = ?, cancel_requested = 1,
                   mono_path = NULL, scope_mono_path = NULL, output_path = NULL
                   WHERE id = ?""",
                (str(message)[:1000], now_iso(), job_id))
    finally:
        conn.close()


def cleanup_job_outputs(job_id):
    job_dir = config.get_jobs_dir() / job_id
    shutil.rmtree(job_dir / "engine", ignore_errors=True)
    for name in ("scope_mono.pdf", "dual.pdf"):
        try:
            (job_dir / name).unlink()
        except OSError:
            pass
    for path in job_dir.glob("*_upright.pdf"):
        try:
            path.unlink()
        except OSError:
            pass


def append_job_log(job_id, message):
    # 任务日志只写阶段和错误摘要，不写论文全文和密钥
    job_dir = config.get_jobs_dir() / job_id
    if not job_dir.exists():
        return
    try:
        with open(job_dir / "job.log", "a", encoding="utf-8") as fh:
            fh.write(f"{now_iso()} {message}\n")
    except OSError:
        pass
