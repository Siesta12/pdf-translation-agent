"""PoC-3：用 PyMuPDF Layout 识别图内文字、表内文字、算法块和参考文献区块。

图、表、算法的区域来自 PyMuPDF Layout 的页面布局结果；图注/表题由布局标为
caption，不会被收进区块。参考文献按 References/Bibliography 标题后阅读顺序收集。
"""

import argparse
import json
import re
from pathlib import Path

import pymupdf
import pymupdf.layout  # noqa: F401  激活 pymupdf 的 get_layout()

REF_HEADINGS = {"references", "bibliography", "参考文献"}
NON_CONTENT = {"page-header", "page-footer", "page-footer-number"}
ALGO_RE = re.compile(r"^\s*Algorithm\s+\d+\b", re.I)


def layout_boxes(page):
    # 返回 [[x0,y0,x1,y1,label], ...]，坐标是左上角原点的页面坐标
    page.get_layout()
    return page.layout_information or []


def text_in_box(page, box):
    return page.get_text("text", clip=pymupdf.Rect(box[:4])).strip()


def reading_key(box, two_col):
    x0, y0, x1, y1 = box[:4]
    if not two_col:
        return (0, y0)
    mid = box[-1] if False else None
    # 两栏页用栏号作第一关键字
    col = 0 if x0 < page_half[0] else 1
    return (col, y0)


def is_two_col(page, boxes):
    mid = page.rect.width / 2
    left = [b for b in boxes if b[0] < mid and b[2] <= mid + 5]
    right = [b for b in boxes if b[0] >= mid - 5]
    return bool(left and right)


def subtract_rect(rect, cutters):
    # 从 rect 里扣掉 caption 区域，保证图注/表题不被恢复成英文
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
    global page_half
    doc = pymupdf.open(str(pdf_path))
    regions = []
    page_half = [0]
    for pno, page in enumerate(doc, 1):
        boxes = layout_boxes(page)
        mid = page.rect.width / 2
        page_half[0] = mid
        two_col = is_two_col(page, boxes)
        captions = []
        for b in boxes:
            if b[4] == "caption":
                # 放大几 pt，避免后续 redaction 误删相邻的图注/表题文字
                captions.append(pymupdf.Rect(b[0] - 4, b[1] - 4, b[2] + 4, b[3] + 4))

        # 图、表、算法
        for box in boxes:
            x0, y0, x1, y1, label = box
            if label == "picture":
                for part in subtract_rect(pymupdf.Rect(box[:4]), captions):
                    regions.append({"page": pno, "kind": "figure",
                                    "rect": [round(v, 1) for v in part]})
            elif label == "table":
                first = text_in_box(page, box)[:120]
                kind = "algorithm" if ALGO_RE.match(first) else "table"
                if kind == "algorithm":
                    parts = [pymupdf.Rect(box[:4])]
                else:
                    parts = subtract_rect(pymupdf.Rect(box[:4]), captions)
                for part in parts:
                    regions.append({"page": pno, "kind": kind,
                                    "rect": [round(v, 1) for v in part]})

        # 参考文献：从参考文献标题开始，按阅读顺序收集后面的内容
        heading_box = None
        for box in boxes:
            if box[4] != "section-header":
                continue
            text = text_in_box(page, box)
            line = " ".join(text.split()).strip().lower()
            if line in REF_HEADINGS:
                heading_box = box
                break
        if heading_box:
            regions.append({"page": pno, "kind": "references",
                            "rect": [round(v, 1) for v in heading_box[:4]]})
            hkey = reading_key(heading_box, two_col)
            for box in boxes:
                if box is heading_box:
                    continue
                if box[4] in NON_CONTENT:
                    continue
                if box[4] == "section-header":
                    # 参考文献之后遇到新的节标题就停止（如 Appendix）
                    if reading_key(box, two_col) > hkey:
                        break
                    continue
                if reading_key(box, two_col) <= hkey:
                    continue
                regions.append({"page": pno, "kind": "references",
                                "rect": [round(v, 1) for v in box[:4]]})
            # 后续页从参考文献节继续到文档末尾；遇到新的节标题时停止
            for later in range(pno, doc.page_count):
                lb = layout_boxes(doc[later])
                stop = False
                for box in lb:
                    if box[4] in NON_CONTENT:
                        continue
                    if box[4] == "section-header":
                        first = text_in_box(doc[later], box)[:80]
                        if first.strip().lower() not in REF_HEADINGS:
                            stop = True
                            break
                    regions.append({"page": later + 1, "kind": "references",
                                    "rect": [round(v, 1) for v in box[:4]]})
                if stop:
                    break
    doc.close()
    return regions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    regions = detect_regions(args.pdf)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(regions, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    from collections import Counter
    print("regions:", len(regions), dict(Counter(r["kind"] for r in regions)),
          "pages:", sorted(set(r["page"] for r in regions)))


if __name__ == "__main__":
    main()
