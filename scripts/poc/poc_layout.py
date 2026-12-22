"""PoC-2：左右拼版命令行与自检。"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import pymupdf  # noqa: E402
from app.services.composition import (  # noqa: E402
    CompositionError, PageMismatchError, compose_pdfs)

LATIN = re.compile(r"[A-Za-z]")
CJK = re.compile(r"[\u4e00-\u9fff]")


def collect_page_images(doc, page):
    # 递归收集页面资源（含 Form XObject）里引用的图片 xref
    result = set()
    visited = set()

    def walk(res_type, res_val):
        if res_type == "xref":
            text = doc.xref_object(int(res_val.split()[0]), compressed=False)
        elif res_type == "dict":
            text = res_val
        else:
            return
        m = re.search(r"/XObject\s*<<(.*?)>>", text, re.S)
        if not m:
            return
        for name, num in re.findall(r"/([\w.]+)\s+(\d+)\s+0\s+R", m.group(1)):
            xref = int(num)
            if xref in visited:
                continue
            visited.add(xref)
            subtype = doc.xref_get_key(xref, "Subtype")[1]
            if subtype == "/Image":
                result.add(xref)
            elif subtype == "/Form":
                rt, rv = doc.xref_get_key(xref, "Resources")
                walk(rt, rv)

    walk(*doc.xref_get_key(page.xref, "Resources"))
    # 页面直接引用的图片也计入
    for item in page.get_images(full=True):
        result.add(item[0])
    return result


def fonts_embedded(doc):
    # 列出页面用到的字体及是否内嵌
    fonts = []
    seen = set()
    for pno in range(doc.page_count):
        for font in doc.get_page_fonts(pno, full=True):
            xref = font[0]
            if xref in seen:
                continue
            seen.add(xref)
            fonts.append({"x": font[1], "ext": font[2], "type": font[3],
                          "encoding": font[4], "embedded": font[1] != "n/a"})
    return fonts


def check(original_path, translated_path, output_path):
    orig = pymupdf.open(str(original_path))
    trans = pymupdf.open(str(translated_path))
    out = pymupdf.open(str(output_path))
    report = {
        "original": str(original_path),
        "translated": str(translated_path),
        "output": str(output_path),
        "original_pages": orig.page_count,
        "translated_pages": trans.page_count,
        "output_pages": out.page_count,
        "pages_match": orig.page_count == trans.page_count == out.page_count,
        "page_checks": [],
    }
    size_ok = True
    images = {"original": set(), "translated": set(), "output": set()}
    empty_pages = []
    no_cjk_pages = []
    no_latin_pages = []

    for i in range(out.page_count):
        op, tp, xp = orig[i], trans[i], out[i]
        w1, h1 = op.rect.width, op.rect.height
        w2, h2 = tp.rect.width, tp.rect.height
        expect_w, expect_h = w1 + w2, max(h1, h2)
        actual_w, actual_h = xp.rect.width, xp.rect.height
        ok = abs(actual_w - expect_w) <= 0.5 and abs(actual_h - expect_h) <= 0.5
        if not ok:
            size_ok = False

        left_text = xp.get_text("text", clip=pymupdf.Rect(0, 0, w1, xp.rect.height))
        right_text = xp.get_text("text", clip=pymupdf.Rect(w1, 0, w1 + w2, xp.rect.height))
        has_latin = bool(LATIN.search(left_text))
        has_cjk = bool(CJK.search(right_text))
        if not left_text.strip() and not right_text.strip():
            empty_pages.append(i + 1)
        if left_text.strip() and not has_latin:
            no_latin_pages.append(i + 1)
        if right_text.strip() and not has_cjk:
            no_cjk_pages.append(i + 1)

        oi = collect_page_images(orig, op)
        ti = collect_page_images(trans, tp)
        xi = collect_page_images(out, xp)
        images["original"] |= oi
        images["translated"] |= ti
        images["output"] |= xi
        report["page_checks"].append({
            "page": i + 1,
            "expected_size": [round(expect_w, 1), round(expect_h, 1)],
            "actual_size": [round(actual_w, 1), round(actual_h, 1)],
            "size_ok": ok,
            "left_chars": len(left_text),
            "right_chars": len(right_text),
            "left_has_latin": has_latin,
            "right_has_cjk": has_cjk,
            "orig_images": len(oi),
            "trans_images": len(ti),
            "out_images": len(xi),
        })

    report["sizes_ok"] = size_ok
    report["empty_pages"] = empty_pages
    report["left_pages_without_latin"] = no_latin_pages
    report["right_pages_without_cjk"] = no_cjk_pages
    report["image_xrefs"] = {k: len(v) for k, v in images.items()}
    report["out_images_grew"] = len(images["output"]) > len(images["original"]) + len(images["translated"])
    report["font_count"] = len(fonts_embedded(out))
    report["fonts"] = fonts_embedded(out)[:20]
    report["size_bytes"] = {
        "original": original_path.stat().st_size,
        "translated": translated_path.stat().st_size,
        "output": output_path.stat().st_size,
    }
    report["size_ratio"] = round(
        report["size_bytes"]["output"] /
        max(1, report["size_bytes"]["original"] + report["size_bytes"]["translated"]), 2)
    orig.close(); trans.close(); out.close()
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--translated", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args()

    if args.output is None:
        stem = args.original.stem
        args.output = ROOT / "data/poc/layout" / f"{stem}_dual.pdf"
    if args.report is None:
        args.report = args.output.parent / f"{args.output.stem}.check.json"
    args.output.parent.mkdir(parents=True, exist_ok=True)

    try:
        compose_pdfs(args.original, args.translated, args.output)
    except PageMismatchError as e:
        print(f"PAGE_MISMATCH: {e}", file=sys.stderr)
        sys.exit(2)
    except CompositionError as e:
        print(f"COMPOSITION_ERROR: {e}", file=sys.stderr)
        sys.exit(2)

    report = check(args.original, args.translated, args.output)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in (
        "output_pages", "pages_match", "sizes_ok", "empty_pages",
        "left_pages_without_latin", "right_pages_without_cjk",
        "image_xrefs", "out_images_grew", "size_bytes", "size_ratio")},
        ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
