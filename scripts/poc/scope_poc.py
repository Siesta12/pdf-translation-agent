"""PoC-3：把未勾选翻译的区块在中文单语 PDF 中恢复为英文原文。

区块来自 regions JSON（由外部识别步骤给出）。本脚本只做后处理验证。
"""

import argparse
import json
from pathlib import Path

import pymupdf


def restore_pages(original_path, translated_path, output_path, regions, options):
    original = pymupdf.open(str(original_path))
    translated = pymupdf.open(str(translated_path))
    output_path = Path(output_path)

    by_page = {}
    for region in regions:
        kind = region["kind"]
        if options.get(kind):
            continue
        by_page.setdefault(region["page"], []).append(
            (kind, pymupdf.Rect(region["rect"])))

    for pno, items in by_page.items():
        page = translated[pno - 1]
        # 先把要恢复的区域里的译文文本删掉
        for _, rect in items:
            page.add_redact_annot(rect)
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
        )
        # 再把原 PDF 的同一区域以矢量方式叠加回来
        for _, rect in items:
            page.show_pdf_page(rect, original, pno - 1, clip=rect)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    translated.save(str(output_path), garbage=3, deflate=True)
    translated.close()
    original.close()
    return sorted(by_page)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--translated", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--regions", type=Path,
                        default=Path(__file__).with_name("scope_demo_regions.json"))
    parser.add_argument("--translate-chart-table", action="store_true")
    parser.add_argument("--translate-algorithm", action="store_true")
    parser.add_argument("--translate-references", action="store_true")
    args = parser.parse_args()

    regions = json.loads(args.regions.read_text(encoding="utf-8"))
    options = {
        "figure": args.translate_chart_table,
        "table": args.translate_chart_table,
        "algorithm": args.translate_algorithm,
        "references": args.translate_references,
    }
    pages = restore_pages(args.original, args.translated, args.output,
                          regions, options)
    print("restored pages:", pages, "->", args.output)


if __name__ == "__main__":
    main()
