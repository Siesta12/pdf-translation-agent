"""M1 命令行：翻译一篇 PDF 并输出左右对照 PDF。"""

import argparse
import json
import logging
import sys
from pathlib import Path

from app.errors import AppError
from app.services.jobs import TaskOptions, run_translation
from app.services.secrets import load_api_config


def setup_logging():
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.WARNING)
    for name in ("httpx", "openai", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def print_progress(event):
    etype = event.get("type")
    stage = event.get("stage")
    pct = event.get("overall_progress")
    if etype in ("progress_start", "progress_end") and stage:
        print(f"[engine] {stage}", file=sys.stderr, flush=True)
    elif etype == "progress_update" and pct is not None:
        bucket = int(pct // 10)
        if bucket != print_progress.last_bucket:
            print(f"[engine] {stage} {pct:.0f}%", file=sys.stderr, flush=True)
            print_progress.last_bucket = bucket


print_progress.last_bucket = -1


def main(argv=None):
    parser = argparse.ArgumentParser(description="本地 PDF 双语翻译（M1 命令行）")
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True,
                        help="任务输出目录；成品为 <目录>/<原文件名去扩展名>_dual.pdf")
    parser.add_argument("--translate-chart-table", action="store_true",
                        help="翻译图内文字和表内文字（默认不翻译）")
    parser.add_argument("--translate-algorithms", action="store_true",
                        help="翻译算法块（默认不翻译）")
    parser.add_argument("--translate-references", action="store_true",
                        help="翻译参考文献（默认不翻译）")
    args = parser.parse_args(argv)
    setup_logging()

    options = TaskOptions(
        translate_chart_table=args.translate_chart_table,
        translate_algorithms=args.translate_algorithms,
        translate_references=args.translate_references,
    )
    try:
        api_config = load_api_config()
        result = run_translation(args.pdf, args.out, api_config,
                                 options=options, progress=print_progress)
    except AppError as e:
        print(json.dumps(e.to_dict(), ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
