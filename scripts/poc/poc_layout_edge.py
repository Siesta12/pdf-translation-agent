"""PoC-2 重点用例：旋转页、CropBox、不同页尺寸、空白页、纯图页、页数不匹配。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts/poc"))

import pymupdf
from app.services.composition import PageMismatchError, compose_pdfs
from poc_layout import check

OUT = ROOT / "data/poc/layout/edge_cases"


def add_text(page, text, x=30, y=40):
    # china-s 是 PyMuPDF 内置的中文字体，用来生成可提取中文的测试页
    page.insert_text((x, y), text, fontsize=12, fontname="china-s")


def make_pair(left_path, right_path, right_pages=None):
    left = pymupdf.open()
    right = pymupdf.open()

    # 1 普通页
    add_text(left.new_page(width=200, height=300), "EN normal 1")
    add_text(right.new_page(width=200, height=300), "中文普通一")

    # 2 旋转 90 度（显示尺寸 200x300）
    p = left.new_page(width=300, height=200)
    add_text(p, "EN rotated 90")
    p.set_rotation(90)
    p = right.new_page(width=300, height=200)
    add_text(p, "中文旋转九十")
    p.set_rotation(90)

    # 3 旋转 180 度
    p = left.new_page(width=200, height=300)
    add_text(p, "EN rotated 180")
    p.set_rotation(180)
    p = right.new_page(width=200, height=300)
    add_text(p, "中文旋转一百八十")
    p.set_rotation(180)

    # 4 CropBox 小于 MediaBox（显示 200x250）
    p = left.new_page(width=300, height=400)
    add_text(p, "EN cropbox", x=60, y=120)
    p.set_cropbox(pymupdf.Rect(50, 100, 250, 350))
    p = right.new_page(width=300, height=400)
    add_text(p, "中文裁剪", x=60, y=120)
    p.set_cropbox(pymupdf.Rect(50, 100, 250, 350))

    # 5 左右尺寸不同
    add_text(left.new_page(width=250, height=300), "EN size A")
    add_text(right.new_page(width=150, height=200), "中文尺寸不同")

    # 6 空白页
    left.new_page(width=200, height=300)
    right.new_page(width=200, height=300)

    # 7 纯图页
    src = pymupdf.open()
    sp = src.new_page(width=100, height=100)
    add_text(sp, "img")
    pix = sp.get_pixmap(dpi=48)
    src.close()
    for doc in (left, right):
        pg = doc.new_page(width=200, height=300)
        pg.insert_image(pymupdf.Rect(30, 30, 170, 170), pixmap=pix)

    if right_pages is not None:
        right.select(list(range(right_pages)))
    left.save(str(left_path))
    right.save(str(right_path))
    left.close()
    right.close()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    left_path = OUT / "left.pdf"
    right_path = OUT / "right.pdf"
    out_path = OUT / "dual.pdf"
    make_pair(left_path, right_path)

    compose_pdfs(left_path, right_path, out_path)
    report = check(left_path, right_path, out_path)
    out = pymupdf.open(str(out_path))
    report["output_rotations"] = [p.rotation for p in out]
    out.close()
    # 渲染旋转页与 CropBox 页供人工目视检查
    out = pymupdf.open(str(out_path))
    for pno in (1, 2, 3):
        out[pno].get_pixmap(dpi=60).save(str(OUT / f"dual_p{pno + 1}.png"))
    out.close()

    # 页数不匹配：右文件删掉两页
    bad_right = OUT / "right_short.pdf"
    make_pair(OUT / "left_tmp.pdf", bad_right, right_pages=5)
    (OUT / "left_tmp.pdf").unlink()
    mismatch_out = OUT / "should_not_exist.pdf"
    mismatch = {"raised": None}
    try:
        compose_pdfs(left_path, bad_right, mismatch_out)
    except PageMismatchError as e:
        mismatch["raised"] = type(e).__name__
        mismatch["message"] = str(e)
        mismatch["left_pages"] = e.left_pages
        mismatch["right_pages"] = e.right_pages
    mismatch["output_exists"] = mismatch_out.exists()
    report["page_mismatch"] = mismatch

    report_path = OUT / "edge_check.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report.get(k) for k in (
        "output_pages", "pages_match", "sizes_ok", "empty_pages",
        "left_pages_without_latin", "right_pages_without_cjk", "output_rotations",
        "page_mismatch")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
