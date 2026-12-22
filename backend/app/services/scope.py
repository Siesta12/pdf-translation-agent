"""翻译范围区块：识别图内文字、表内文字、算法块和参考文献，并在单语 PDF 上恢复未勾选区块的原文。"""

import re
from pathlib import Path

import pymupdf

from app.errors import AppError

REF_HEADINGS = {"references", "bibliography", "参考文献"}
NON_CONTENT = {"page-header", "page-footer", "page-footer-number"}
ALGO_RE = re.compile(r"^\s*Algorithm\s+\d+\b", re.I)
KIND_OPTION = {
    "figure": "translate_chart_table",
    "table": "translate_chart_table",
    "algorithm": "translate_algorithms",
    "references": "translate_references",
}


def _layout_boxes(page):
    page.get_layout()
    return page.layout_information


def _text_in_box(page, box):
    return page.get_text("text", clip=pymupdf.Rect(box[:4])).strip()


def _two_columns(page, boxes):
    mid = page.rect.width / 2
    left = [b for b in boxes if b[0] < mid and b[2] <= mid + 5]
    right = [b for b in boxes if b[0] >= mid - 5]
    return bool(left and right)


def _reading_key(box, page_width, two_col):
    if not two_col:
        return (0, box[1])
    col = 0 if box[0] < page_width / 2 else 1
    return (col, box[1])


def _subtract_rect(rect, cutters):
    parts = [pymupdf.Rect(rect)]
    for cutter in cutters:
        nxt = []
        for r in parts:
            inter = r & cutter
            if inter.is_empty:
                nxt.append(r)
                continue
            if inter.y0 > r.y0:
                nxt.append(pymupdf.Rect(r.x0, r.y0, r.x1, inter.y0))
            if inter.y1 < r.y1:
                nxt.append(pymupdf.Rect(r.x0, inter.y1, r.x1, r.y1))
            if inter.x0 > r.x0:
                nxt.append(pymupdf.Rect(r.x0, inter.y0, inter.x0, inter.y1))
            if inter.x1 < r.x1:
                nxt.append(pymupdf.Rect(inter.x1, inter.y0, r.x1, inter.y1))
        parts = [r for r in nxt if r.width > 1 and r.height > 1]
    return parts


def detect_regions(pdf_path):
    """返回 [{page, kind, rect}]，rect 为 [x0, y0, x1, y1]。"""
    try:
        import pymupdf.layout  # noqa: F401
    except Exception as e:
        raise AppError("SCOPE_ERROR", f"PyMuPDF Layout 不可用: {e}") from e

    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception as e:
        raise AppError("SCOPE_ERROR", f"区块识别打开 PDF 失败: {e}") from e

    regions = []
    seen = set()

    def add(pno, kind, rect):
        key = (pno, kind, tuple(round(v, 1) for v in rect))
        if key not in seen:
            seen.add(key)
            regions.append({"page": pno, "kind": kind,
                            "rect": [round(v, 1) for v in rect]})

    try:
        for pno, page in enumerate(doc, 1):
            try:
                boxes = _layout_boxes(page)
            except Exception as e:
                raise AppError("SCOPE_ERROR", f"第 {pno} 页区块识别失败: {e}") from e
            if boxes is None:
                raise AppError("SCOPE_ERROR", f"第 {pno} 页没有版面识别结果")
            two_col = _two_columns(page, boxes)
            captions = [
                pymupdf.Rect(b[0] - 4, b[1] - 4, b[2] + 4, b[3] + 4)
                for b in boxes if b[4] == "caption"
            ]

            for box in boxes:
                label = box[4]
                if label == "picture":
                    for part in _subtract_rect(pymupdf.Rect(box[:4]), captions):
                        add(pno, "figure", part)
                elif label == "table":
                    first = _text_in_box(page, box)[:120]
                    kind = "algorithm" if ALGO_RE.match(first) else "table"
                    parts = ([pymupdf.Rect(box[:4])] if kind == "algorithm"
                             else _subtract_rect(pymupdf.Rect(box[:4]), captions))
                    for part in parts:
                        add(pno, kind, part)

            heading = None
            for box in boxes:
                if box[4] != "section-header":
                    continue
                text = " ".join(_text_in_box(page, box).split()).lower()
                if text in REF_HEADINGS:
                    heading = box
                    break
            if heading:
                add(pno, "references", heading[:4])
                hkey = _reading_key(heading, page.rect.width, two_col)
                for box in boxes:
                    if box is heading or box[4] in NON_CONTENT:
                        continue
                    if box[4] == "section-header":
                        if _reading_key(box, page.rect.width, two_col) > hkey:
                            break
                        continue
                    if _reading_key(box, page.rect.width, two_col) <= hkey:
                        continue
                    add(pno, "references", box[:4])
                for later in range(pno, doc.page_count):
                    lb = _layout_boxes(doc[later])
                    stop = False
                    for box in lb:
                        if box[4] in NON_CONTENT:
                            continue
                        if box[4] == "section-header":
                            text = " ".join(_text_in_box(doc[later], box).split()).lower()
                            if text not in REF_HEADINGS:
                                stop = True
                                break
                        add(later + 1, "references", box[:4])
                    if stop:
                        break
    finally:
        doc.close()
    return regions


def restore_regions(original_path, translated_path, output_path, regions):
    """把 regions 里的区块从原 PDF 以矢量方式恢复进单语中文 PDF。"""
    if not regions:
        return Path(translated_path)
    try:
        original = pymupdf.open(str(original_path))
        translated = pymupdf.open(str(translated_path))
    except Exception as e:
        raise AppError("SCOPE_ERROR", f"恢复区块时打开 PDF 失败: {e}") from e

    by_page = {}
    try:
        for region in regions:
            pno = region["page"]
            if pno < 1 or pno > translated.page_count:
                raise AppError("SCOPE_ERROR", f"区块页码越界: {pno}")
            by_page.setdefault(pno, []).append(pymupdf.Rect(region["rect"]))
        for pno, rects in by_page.items():
            page = translated[pno - 1]
            for rect in rects:
                page.add_redact_annot(rect)
            page.apply_redactions(
                images=pymupdf.PDF_REDACT_IMAGE_NONE,
                graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
            )
            for rect in rects:
                page.show_pdf_page(rect, original, pno - 1, clip=rect)
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        translated.save(str(output_path), garbage=3, deflate=True)
    except AppError:
        raise
    except Exception as e:
        raise AppError("SCOPE_ERROR", f"恢复区块失败: {e}") from e
    finally:
        translated.close()
        original.close()
    return output_path


def apply_scope(original_path, translated_path, output_path, options):
    """options: translate_chart_table / translate_algorithms / translate_references"""
    keys = ("translate_chart_table", "translate_algorithms", "translate_references")
    if all(options.get(k, False) for k in keys):
        return Path(translated_path)
    regions = detect_regions(original_path)
    todo = [
        r for r in regions
        if not options.get(KIND_OPTION[r["kind"]], False)
    ]
    if not todo:
        return Path(translated_path)
    return restore_regions(original_path, translated_path, output_path, todo)
