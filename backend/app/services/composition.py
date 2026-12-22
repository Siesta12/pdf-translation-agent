"""左右拼版模块：输入原英文 PDF 与单语中文 PDF，输出一页左英文右中文的 PDF。"""

import os
import tempfile
from io import BytesIO
from pathlib import Path

import pymupdf
from pypdf import PdfReader, PdfWriter


class CompositionError(Exception):
    """拼版失败的基类。"""


class PageMismatchError(CompositionError):
    """两份输入的页数不一致。"""

    def __init__(self, left_pages, right_pages):
        super().__init__(f"PAGE_MISMATCH: left={left_pages}, right={right_pages}")
        self.left_pages = left_pages
        self.right_pages = right_pages


class LayoutError(CompositionError):
    """输入无法打开、已加密，或输出校验失败。"""


def display_size(page):
    # 返回页面在显示方向上的宽高（已计入旋转与 CropBox）
    rect = page.rect
    return rect.width, rect.height


def compose_page(out_doc, original, translated, page_no):
    # 把两侧的第 page_no 页并排放到一张新页里（不缩放、顶部对齐）
    w1, h1 = display_size(original[page_no])
    w2, h2 = display_size(translated[page_no])
    page = out_doc.new_page(width=w1 + w2, height=max(h1, h2))
    page.show_pdf_page(pymupdf.Rect(0, 0, w1, h1), original, page_no)
    page.show_pdf_page(pymupdf.Rect(w1, 0, w1 + w2, h2), translated, page_no)
    return page


def _open_pdf(path, name):
    try:
        doc = pymupdf.open(str(path))
    except Exception as e:
        raise LayoutError(f"{name} 无法打开: {e}") from e
    if doc.needs_pass:
        doc.close()
        raise LayoutError(f"{name} 已加密，无法拼版")
    if doc.page_count < 1:
        doc.close()
        raise LayoutError(f"{name} 没有页面")
    return doc


def _normalized_pdf(path):
    # 用 pypdf 把旋转页转成直立内容，之后再交给 PyMuPDF 拼版
    try:
        reader = PdfReader(str(path))
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        for page in writer.pages:
            page.transfer_rotation_to_content()
        buf = BytesIO()
        writer.write(buf)
    except Exception as e:
        raise LayoutError(f"旋转页规范化失败: {e}") from e
    return pymupdf.open(stream=buf.getvalue(), filetype="pdf")


def _check_output(path, expected_pages, sizes):
    # 重新打开输出文件，核对页数与每页尺寸
    try:
        doc = pymupdf.open(str(path))
    except Exception as e:
        raise LayoutError(f"输出无法打开: {e}") from e
    try:
        if doc.page_count != expected_pages:
            raise LayoutError(
                f"输出页数不符: {doc.page_count} != {expected_pages}")
        for i in range(expected_pages):
            rect = doc[i].rect
            w, h = sizes[i]
            if abs(rect.width - w) > 0.5 or abs(rect.height - h) > 0.5:
                raise LayoutError(f"输出第 {i + 1} 页尺寸不符: {rect} != ({w}, {h})")
    finally:
        doc.close()


def compose_pdfs(original_path, translated_path, output_path):
    # 整份文件拼版：先写同目录临时文件，校验通过后再替换为正式文件
    original_path = Path(original_path)
    translated_path = Path(translated_path)
    output_path = Path(output_path)

    original = _open_pdf(original_path, "原 PDF")
    translated = None
    norm_original = None
    norm_translated = None
    try:
        translated = _open_pdf(translated_path, "翻译 PDF")
        if original.page_count != translated.page_count:
            raise PageMismatchError(original.page_count, translated.page_count)

        norm_original = _normalized_pdf(original_path)
        norm_translated = _normalized_pdf(translated_path)

        out = pymupdf.open()
        sizes = []
        try:
            for i in range(original.page_count):
                w1, h1 = display_size(original[i])
                w2, h2 = display_size(translated[i])
                sizes.append((w1 + w2, max(h1, h2)))
                compose_page(out, norm_original, norm_translated, i)

            output_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=output_path.stem + ".", suffix=".tmp.pdf",
                dir=str(output_path.parent))
            os.close(fd)
            tmp_path = Path(tmp_name)
            try:
                out.save(str(tmp_path), garbage=3, deflate=True)
            finally:
                out.close()
        except BaseException:
            out.close()
            raise

        try:
            _check_output(tmp_path, original.page_count, sizes)
            os.replace(tmp_path, output_path)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
    finally:
        for doc in (norm_translated, norm_original, translated, original):
            if doc is not None:
                doc.close()

    return output_path
