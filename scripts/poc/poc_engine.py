"""PoC-1：用 pdf2zh_next 官方 Python API 翻译一篇 PDF，并记录指标。

用法示例：
  python scripts/poc/poc_engine.py --pdf paper/H-Mem.pdf
  python scripts/poc/poc_engine.py --pdf paper/H-Mem.pdf --dual
  python scripts/poc/poc_engine.py --pdf paper/H-Mem.pdf --cancel-after 20
"""

import argparse
import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path

SECRETS_PATH = Path.home() / ".config/pdf-translator/secrets.json"
ROOT = Path(__file__).resolve().parents[2]


def load_config():
    # API 配置：环境变量优先，其次 ~/.config/pdf-translator/secrets.json
    base_url = os.environ.get("PDF_TRANSLATOR_BASE_URL")
    model = os.environ.get("PDF_TRANSLATOR_MODEL")
    api_key = os.environ.get("PDF_TRANSLATOR_API_KEY")
    if SECRETS_PATH.exists():
        data = json.loads(SECRETS_PATH.read_text())
        base_url = base_url or data.get("base_url")
        model = model or data.get("model")
        api_key = api_key or data.get("api_key")
    if not (base_url and model and api_key):
        raise SystemExit("缺少 API 配置：请设置环境变量或 ~/.config/pdf-translator/secrets.json")
    return base_url, model, api_key


def clean(text, secret):
    # 把可能出现在异常文本里的 key 抹掉
    return str(text).replace(secret, "***")


def pdf_metrics(path):
    # 逐页记录文本量、中文数量、图片数和页面尺寸
    import pymupdf

    doc = pymupdf.open(str(path))
    pages = []
    for page in doc:
        text = page.get_text("text")
        cjk = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        pages.append({
            "size": [round(page.rect.width, 1), round(page.rect.height, 1)],
            "text_chars": len(text),
            "cjk_chars": cjk,
            "images": len(page.get_images(full=True)),
        })
    result = {"pages": doc.page_count, "page_metrics": pages}
    doc.close()
    return result


async def translate(args, out_dir, base_url, model, api_key):
    from pdf2zh_next.config.model import SettingsModel
    from pdf2zh_next.config.translate_engine_model import OpenAISettings
    from pdf2zh_next.high_level import do_translate_async_stream

    if not args.pdf.exists():
        raise SystemExit(f"找不到 PDF：{args.pdf}")

    out_dir.mkdir(parents=True, exist_ok=True)
    settings = SettingsModel(
        translation={"lang_in": "en", "lang_out": "zh-CN",
                     "output": str(out_dir), "ignore_cache": args.ignore_cache},
        translate_engine_settings=OpenAISettings(
            openai_model=model,
            openai_base_url=base_url,
            openai_api_key=api_key,
        ),
        pdf={"no_dual": not args.dual, "no_mono": False},
    )
    settings.validate_settings()

    t0 = time.time()
    summary = {
        "pdf": str(args.pdf),
        "dual": args.dual,
        "model": model,
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    finish = None
    error = None
    cancelled = False
    last_progress = -1
    stage_enter = None
    events_file = out_dir / "events.jsonl"

    gen = do_translate_async_stream(settings, str(args.pdf))
    with events_file.open("w", encoding="utf-8") as fh:
        try:
            async for event in gen:
                t = round(time.time() - t0, 2)
                etype = event.get("type")
                rec = {"t": t, "type": etype}
                if etype in ("progress_start", "progress_update", "progress_end"):
                    rec.update({k: event.get(k) for k in (
                        "stage", "overall_progress", "stage_current", "stage_total",
                        "part_index", "total_parts")})
                    progress = int(event.get("overall_progress") or 0)
                    if etype != "progress_update" or progress // 5 != last_progress // 5:
                        print(f"[{t:7.1f}s] {etype} stage={event.get('stage')} "
                              f"overall={event.get('overall_progress')} "
                              f"part={event.get('part_index')}/{event.get('total_parts')} "
                              f"stage={event.get('stage_current')}/{event.get('stage_total')}",
                              flush=True)
                        last_progress = progress
                elif etype in ("error", "finish"):
                    print(f"[{t:7.1f}s] {etype}", flush=True)
                # 只把这个事件的摘要写进日志，不写整条 progress 数据
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

                if args.cancel_after and time.time() - t0 >= args.cancel_after:
                    print(f"[{time.time() - t0:7.1f}s] 到达取消时间，关闭事件流", flush=True)
                    cancelled = True
                    break
                if args.cancel_stage and event.get("stage") == args.cancel_stage:
                    if stage_enter is None:
                        stage_enter = time.time()
                    elif time.time() - stage_enter >= args.cancel_stage_after:
                        print(f"[{time.time() - t0:7.1f}s] 进入 {args.cancel_stage} "
                              f"{args.cancel_stage_after} 秒后取消，关闭事件流", flush=True)
                        cancelled = True
                        break
                elif args.cancel_stage and stage_enter is not None:
                    stage_enter = None
                if etype == "finish":
                    finish = event
                    break
                if etype == "error":
                    error = clean(event.get("error", "unknown"), api_key)
                    break
                if args.timeout and time.time() - t0 >= args.timeout:
                    print(f"[{time.time() - t0:7.1f}s] 到达超时时间，关闭事件流", flush=True)
                    args.timed_out = True
                    break
        except Exception as e:
            error = clean(f"{type(e).__name__}: {e}", api_key)
            print("ERROR:", error, flush=True)
        finally:
            try:
                await gen.aclose()
            except Exception as e:
                print("close error:", clean(e, api_key), flush=True)

    elapsed = round(time.time() - t0, 2)
    summary["elapsed_seconds"] = elapsed
    summary["cancelled"] = cancelled
    if error:
        summary["error"] = error
    if finish:
        result = finish.get("translate_result")
        summary["token_usage"] = finish.get("token_usage")
        summary["result"] = {}
        for key in ("original_pdf_path", "mono_pdf_path", "dual_pdf_path",
                    "auto_extracted_glossary_path"):
            value = getattr(result, key, None) if result is not None else None
            summary["result"][key] = str(value) if value else None
        summary["total_seconds_reported"] = getattr(result, "total_seconds", None)

        mono = summary["result"].get("mono_pdf_path")
        if mono and Path(mono).exists():
            try:
                src = pdf_metrics(args.pdf)
                out = pdf_metrics(mono)
                summary["source_pages"] = src["pages"]
                summary["mono_pages"] = out["pages"]
                summary["page_count_match"] = src["pages"] == out["pages"]
                summary["source_images"] = sum(p["images"] for p in src["page_metrics"])
                summary["mono_images"] = sum(p["images"] for p in out["page_metrics"])
                summary["mono_has_cjk"] = sum(1 for p in out["page_metrics"] if p["cjk_chars"] > 0)
                summary["mono_size_bytes"] = Path(mono).stat().st_size
                # 每页多出来的图片数，用来观察是否发生整页栅格化
                added = []
                if len(src["page_metrics"]) == len(out["page_metrics"]):
                    for i, (a, b) in enumerate(zip(src["page_metrics"], out["page_metrics"]), 1):
                        added.append(b["images"] - a["images"])
                summary["images_added_per_page"] = added
                summary["mono_page_metrics"] = out["page_metrics"]
            except Exception as e:
                summary["metrics_error"] = clean(f"{type(e).__name__}: {e}", api_key)
        dual = summary["result"].get("dual_pdf_path")
        if dual and Path(dual).exists():
            summary["dual_size_bytes"] = Path(dual).stat().st_size

    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary.get(k) for k in (
        "elapsed_seconds", "cancelled", "error", "source_pages", "mono_pages",
        "page_count_match", "mono_size_bytes", "dual_size_bytes", "result")},
        ensure_ascii=False, indent=2), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--dual", action="store_true", help="同时生成原生 dual")
    parser.add_argument("--ignore-cache", action="store_true")
    parser.add_argument("--cancel-after", type=float, default=0)
    parser.add_argument("--cancel-stage", default="")
    parser.add_argument("--cancel-stage-after", type=float, default=5)
    parser.add_argument("--timeout", type=float, default=0)
    args = parser.parse_args()
    args.timed_out = False
    if args.out is None:
        suffix = "-dual" if args.dual else ""
        args.out = ROOT / "data/poc/engine" / (args.pdf.stem + suffix)

    base_url, model, api_key = load_config()
    summary = asyncio.run(translate(args, args.out, base_url, model, api_key))
    if summary.get("error"):
        sys.exit(2)
    if summary.get("cancelled") or args.timed_out:
        sys.exit(1)


if __name__ == "__main__":
    main()
