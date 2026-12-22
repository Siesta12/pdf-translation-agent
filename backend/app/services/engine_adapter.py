"""pdf2zh-next 引擎适配器：唯一直接调用引擎 API 的模块。"""

import asyncio
import time
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.config.translate_engine_model import OpenAISettings
from pdf2zh_next.high_level import do_translate_async_stream
from pypdf import PdfReader, PdfWriter

from app.errors import AppError, TaskCancelled


@dataclass
class EngineResult:
    mono_pdf_path: Path
    elapsed_seconds: float
    token_usage: dict | None = None


class EngineAdapter:
    def __init__(self, base_url, model, api_key):
        self.base_url = base_url
        self.model = model
        self._api_key = api_key

    def _clean(self, text):
        return str(text).replace(self._api_key, "***")

    def _classify_error(self, message):
        low = message.lower()
        if "encrypted" in low:
            return "ENCRYPTED_PDF"
        if "scanned pdf" in low or "contains no paragraphs" in low:
            return "SCANNED_PDF"
        if "failed to open file" in low or "no such file" in low:
            return "INVALID_FILE"
        if ("authentication" in low or "unauthorized" in low or "api key" in low
                or "401" in low or "403" in low):
            return "API_AUTH_FAILED"
        if "rate limit" in low or "429" in low or "too many requests" in low:
            return "API_RATE_LIMITED"
        if "timeout" in low or "timed out" in low:
            return "API_TIMEOUT"
        return "ENGINE_ERROR"

    def _normalize_rotation(self, pdf_path, work_dir):
        # 引擎直接处理带 /Rotate 的页面会丢内容；先转成直立页面再送引擎
        doc = pymupdf.open(str(pdf_path))
        try:
            rotated = any(page.rotation % 360 for page in doc)
            page_count = doc.page_count
        finally:
            doc.close()
        if not rotated:
            return Path(pdf_path)

        out = Path(work_dir) / f"{Path(pdf_path).stem}_upright.pdf"
        try:
            reader = PdfReader(str(pdf_path))
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            for page in writer.pages:
                page.transfer_rotation_to_content()
            out.parent.mkdir(parents=True, exist_ok=True)
            with open(out, "wb") as fh:
                writer.write(fh)
            check = pymupdf.open(str(out))
            ok = check.page_count == page_count
            check.close()
            if not ok:
                raise ValueError("去旋转后页数改变")
        except Exception as e:
            raise AppError("LAYOUT_ERROR", f"旋转页预处理失败: {e}") from e
        return out

    async def translate(self, pdf_path, out_dir, work_dir=None, progress=None,
                        cancel_check=None):
        pdf_path = Path(pdf_path)
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        work_dir = Path(work_dir) if work_dir else out_dir
        if cancel_check and cancel_check():
            raise TaskCancelled()
        engine_input = self._normalize_rotation(pdf_path, work_dir)

        try:
            settings = SettingsModel(
                translation={"lang_in": "en", "lang_out": "zh-CN",
                             "output": str(out_dir),
                             "no_auto_extract_glossary": True},
                translate_engine_settings=OpenAISettings(
                    openai_model=self.model,
                    openai_base_url=self.base_url,
                    openai_api_key=self._api_key,
                ),
                pdf={"no_dual": True, "no_mono": False},
            )
            settings.validate_settings()
        except Exception as e:
            raise AppError("ENGINE_ERROR", self._clean(e)) from e

        t0 = time.time()
        gen = do_translate_async_stream(settings, str(engine_input))

        async def consume():
            try:
                async for event in gen:
                    if progress:
                        progress(event)
                    etype = event.get("type")
                    if etype == "finish":
                        return event
                    if etype == "error":
                        message = self._clean(
                            event.get("error", "unknown engine error"))
                        raise AppError(self._classify_error(message), message)
                raise AppError("ENGINE_ERROR", "引擎没有返回 finish 事件")
            finally:
                try:
                    await gen.aclose()
                except Exception:
                    pass

        task = asyncio.create_task(consume())
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=0.5)
                if task.done():
                    break
                if cancel_check and cancel_check():
                    task.cancel()
                    try:
                        await task
                    except BaseException:
                        pass
                    raise TaskCancelled()
            finish = task.result()
        except AppError:
            raise
        except asyncio.CancelledError:
            task.cancel()
            try:
                await task
            except BaseException:
                pass
            if cancel_check and cancel_check():
                raise TaskCancelled()
            raise AppError("ENGINE_ERROR", "翻译被中断")
        except Exception as e:
            message = self._clean(e)
            raise AppError(self._classify_error(message), message) from e
        finally:
            if not task.done():
                task.cancel()
                try:
                    await task
                except BaseException:
                    pass

        result = finish.get("translate_result")
        mono = getattr(result, "mono_pdf_path", None) if result else None
        if not mono or not Path(mono).exists():
            raise AppError("ENGINE_ERROR", "引擎没有生成单语 PDF")
        return EngineResult(
            mono_pdf_path=Path(mono),
            elapsed_seconds=round(time.time() - t0, 2),
            token_usage=finish.get("token_usage"),
        )
