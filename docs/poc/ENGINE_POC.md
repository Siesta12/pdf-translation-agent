# PoC-1 引擎链路验证报告

> 日期：2026-12-22  
> 范围：M0 的 PoC-1（pdf2zh-next 引擎链路）  
> 证据目录：`data/poc/engine/`（本地产物，不提交受限论文）

## 1. 结论摘要

- **通过**：S1–S4 四篇论文均用真实 DeepSeek 端点完成单语翻译；页数与原文一致、逐页对应关系未发现错位；未新增整页位图；输出含可提取中文和嵌入的中文字体；取消能中断并清理；扫描件/加密/非 PDF 失败行为可读；密钥未出现在日志、产物或进程命令行中。
- **有风险**：引擎直接处理带 `/Rotate` 的页面时会丢失内容或不做翻译（详见第 8 节）；可用 pypdf 预先把旋转页转成直立内容规避，其中一个样例修复成功，另一个样例仍失败，需要 M1 继续定界。
- **有风险**：引擎默认开启自动术语提取，4 篇样本中它占总 token 的约 35%–46%、耗时显著；MVP 不做术语表，是否在适配器关闭该项需在 M1 决定。
- **未测试**：Windows 实机与打包 exe、其他供应商端点兼容性、关闭自动术语提取后的质量、逐页人工目视全部页面。

## 2. 环境与版本

- 开发环境：WSL2，Ubuntu 26.04 LTS，无 GPU，CPU 路线。
- Python：3.12.13（uv 0.12.3 托管）。
- 依赖通过 `backend/pyproject.toml` + `backend/uv.lock` 锁定；实测安装版本：
  - `pdf2zh-next` 2.10.2
  - `babeldoc` 0.7.1（`pdf2zh-next` 解析到的版本，未手工升级）
  - `pymupdf` 1.28.2
  - `pypdf` 7.4.2（拼版模块的旋转页规范化用，见 LAYOUT_POC）
  - `pypdfium2` 5.16.0（开发依赖，第二查看器验证用）
- 翻译端点：用户提供的 DeepSeek OpenAI 兼容 API，Base URL `https://api.deepseek.com`，模型 `deepseek-flash`。
  - 用户口述模型名为 “deepseek v4.1flash”；调用 `/models` 实际返回 `deepseek-flash` 与 `deepseek-v4-pro`，本次使用 `deepseek-flash`。
- API Key 只保存在 `~/.config/pdf-translator/secrets.json`（文件 0600，目录 0700），未写入仓库。
- 首次运行引擎从网络下载资产到 `~/.cache/babeldoc`（约 326 MB：版面模型 75 MB + 字体等）；日志中出现 1 次网络连接失败重试后继续成功，未阻塞翻译。之后运行使用本地缓存。

## 3. 测试样例与 S1–S4 映射

`paper/` 下四篇论文由用户提供，本地保留，记录 SHA-256：

| 样例 | 文件 | 页数 | 页面尺寸 | 特征（实测粗判） | 图片对象数 | SHA-256 |
| --- | --- | --- | --- | --- | --- | --- |
| S1 | `paper/Mem-alpha.pdf` | 22 | 612×792 | 单栏、含图 | 5 | `2bfafef70d925be84bdf108d0617a65ef3b694db95318608fa094a26a4a6deb1` |
| S2 | `paper/H-Mem.pdf` | 11 | 612×792 | 双栏、公式/命题/算法 | 0 | `58cfce998df8e968d79b6132d891e0eafecd8e522738c4666109e9b4a5229a3e` |
| S3 | `paper/MemAgent.pdf` | 29 | 612×792 | 页数多、图多、长参考文献 | 15 | `690330cb239650f620b68b4b286d1ba6866bebb7d9291863bdf807cb94388322` |
| S4 | `paper/MemSearcher.pdf` | 13 | 595×842 | 双栏、公式、A4（其余三篇为 Letter） | 0 | `47d702cab8024bf8d083d5c37798c2ae2ce19eaa945a8a3d54aab8674e98da88` |

说明与偏差：

- 用户提供的四篇中没有“单栏短文”（S1 选了 22 页单栏的 Mem-alpha），也没有单篇内混合尺寸或含 `/Rotate` 的论文。
- 按任务书 9.1 的兜底要求，额外准备公开旋转页文档作 S4 补充：
  - `data/poc/samples/report-rotated.pdf`，4 页 A4，第 4 页 `/Rotate 90`，来源 <https://raw.githubusercontent.com/yamadashy/pdfvision/main/playground/cases/report-multipage/case.pdf>，SHA-256 `1026ae5aa8a363d695259024cc7687202e41469716fb9a23d0a12bffdb500d26`。
  - `data/poc/samples/rotated-page-90.pdf`，1 页 `/Rotate 90`，来源 <https://raw.githubusercontent.com/Unstructured-IO/unstructured-inference/250cfc0a72a0d67e8db05fd5f1d70320a21a24f9/sample-docs/rotated-page-90.pdf>，SHA-256 `167da1132005fcf8852c3b36061b4a67eb79ed78f2227bde0687478f30db3da6`。
  - 另下载 Poppler 的 `orientation.pdf`，被引擎判为 `Scanned PDF detected`，未进入翻译，仅记录该行为。

## 4. 调用方式

脚本 `scripts/poc/poc_engine.py` 使用官方 Python API：

```python
from pdf2zh_next.config.model import SettingsModel
from pdf2zh_next.config.translate_engine_model import OpenAISettings
from pdf2zh_next.high_level import do_translate_async_stream

settings = SettingsModel(
    translation={"lang_in": "en", "lang_out": "zh-CN", "output": str(out_dir)},
    translate_engine_settings=OpenAISettings(
        openai_model=model, openai_base_url=base_url, openai_api_key=api_key),
    pdf={"no_dual": True, "no_mono": False},
)
settings.validate_settings()
async for event in do_translate_async_stream(settings, pdf):
    ...
```

- 主流程设置 `no_dual=True`，只请求单语输出；`--dual` 才生成原生 dual 供对照。
- 配置从环境变量或 `~/.config/pdf-translator/secrets.json` 读取，不放入命令行参数。
- 事件摘要写入 `events.jsonl`，结果与自检写入 `summary.json`；进入 `finish` 立即停止消费，异常时对错误文本做 Key 脱敏。
- 复现命令（以 H-Mem 为例）：

```text
$ backend/.venv/bin/python scripts/poc/poc_engine.py --pdf paper/H-Mem.pdf
```

对应输出（`data/poc/engine/H-Mem/summary.json` 节选）：

```json
{
  "elapsed_seconds": 487.59,
  "source_pages": 11,
  "mono_pages": 11,
  "page_count_match": true,
  "mono_size_bytes": 2237795,
  "result": {
    "mono_pdf_path": "data/poc/engine/H-Mem/H-Mem.zh-CN.mono.pdf",
    "dual_pdf_path": null,
    "auto_extracted_glossary_path": "data/poc/engine/H-Mem/H-Mem.zh-CN.glossary.csv"
  }
}
```

## 5. 单语输出结果

| 样例 | 原页数 | 单语页数 | 页数一致 | 每页有中文 | 图片数（原→单语） | 每页新增图片 | 耗时（秒） | 单语大小（字节） | 总 token |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1 Mem-alpha | 22 | 22 | 是 | 22/22 | 5→5 | 全为 0 | 514.3 | 2,532,155 | 560,659 |
| S2 H-Mem | 11 | 11 | 是 | 11/11 | 0→0 | 全为 0 | 487.6（首次含资产下载约 75 秒） | 2,237,795 | 458,279 |
| S3 MemAgent | 29 | 29 | 是 | 29/29 | 15→15 | 全为 0 | 690.7 | 7,430,778 | 803,429 |
| S4 MemSearcher | 13 | 13 | 是 | 13/13 | 0→0 | 全为 0 | 483.1 | 1,757,037 | 547,475 |

- **页面对应**：四篇页数一致。H-Mem、Mem-alpha、MemAgent 的每页页脚页码逐页比对一致（11/11、22/22、29/29）；MemSearcher 没有可见页码，未做逐页编号比对，只抽查了正文页序（人工未逐页目视全部页面）。
- **矢量与文本**：`mono_pdf_path` 均有效，中文可提取；页面图片对象数量与原文相同，没有整页栅格化新增。抽查了 H-Mem 第 1、6 页和 Mem-alpha 第 1、2 页的渲染图，版面与公式/表格基本保留，中文页可读。
- **字体与缺字**：输出嵌入 `Source Han Serif CN`（Type0/Identity-H）；四篇均无 U+FFFD 替换字符。H-Mem 文本中有 9 个 `□`，上下文是证明结束符，不是缺字。
- **双栏/公式/表格**：H-Mem 的双栏、编号公式和算法表格在抽查页保留；MemAgent 的 15 个图片对象全部保留；未做全量公式编译或表格单元格语义核对。
- **引擎错误文本**：成功路径没有错误；事件里 `stage_summary` 存在 1 次，进度字段与任务书 3.2 描述一致（见下）。
- **自动术语提取**：`translation.no_auto_extract_glossary` 默认为 False，四篇都生成了 `.glossary.csv`；该项在 token 中占 187,084 / 458,279（H-Mem，40.8%）、255,890 / 560,659（Mem-alpha，45.6%）、322,494 / 803,429（MemAgent，40.1%）、193,554 / 547,475（MemSearcher，35.4%）。MVP 不做术语表；关闭该项后的耗时/质量未验证。

### 事件流质量

以 H-Mem 的 `events.jsonl` 为例：

- 共 185 条：`progress_start` 12、`progress_update` 159、`progress_end` 12、`stage_summary` 1、`finish` 1。
- `overall_progress` 从 0 到 100 单调递增；每类进度事件带 `stage`、`stage_current`、`stage_total`、`part_index`、`total_parts`。
- 阶段顺序：Parse PDF and Create Intermediate Representation → DetectScannedFile → Parse Page Layout → Parse Paragraphs → Parse Formulas and Styles → Automatic Term Extraction → Translate Paragraphs → Typesetting → Add Fonts → Generate drawing instructions → Subset font → Save PDF。
- `finish` 的 `translate_result` 含 `mono_pdf_path`、`dual_pdf_path`、`auto_extracted_glossary_path` 和 token 用量；`error` 事件后异常也会被调用方捕获。

## 6. 原生 dual 对照（H-Mem）

- 命令：`backend/.venv/bin/python scripts/poc/poc_engine.py --pdf paper/H-Mem.pdf --dual`
- 结果：11 页，页面 1224×792，左英文右中文均可提取；24 个书签保留；文件 3,553,559 字节；第二次运行命中缓存（13.4 秒，token 计数仅 232）。
- 原生 dual 在 H-Mem 上符合“左英右中”，但仅用于对照，不作为正式产物；批注/表单等交互对象未在样本中出现。

## 7. 取消、失败场景与密钥泄漏

### 取消

- 命令：`backend/.venv/bin/python scripts/poc/poc_engine.py --pdf data/poc/samples/report-rotated.pdf --out data/poc/engine/cancel-test --ignore-cache --cancel-stage "Translate Paragraphs" --cancel-stage-after 3`
- 实测：在 `Translate Paragraphs` 阶段运行 3 秒后关闭事件流；脚本退出码 1，`summary.json` 中 `cancelled: true`，耗时 38.74 秒。
- 取消后立即检查 `ps`：无 `poc_engine`、`pdf2zh_next`、`multiprocessing` 残留进程；输出目录没有半成品 PDF，只有 `events.jsonl` 与 `summary.json`。
- 引擎日志末尾出现 `Log thread did not finish in time` / `Failure in listener_process` 警告，取消本身仍生效。

### 失败场景

| 文件 | 构造方式 | 耗时 | 引擎错误文本（节选） | 是否生成输出 |
| --- | --- | --- | --- | --- |
| `not_a_pdf.pdf` | 文本文件改名 `.pdf` | 4.0 秒 | `Failed to open file ... as type pdf` | 否 |
| `encrypted.pdf` | PyMuPDF AES-256 用户密码 | 4.1 秒 | `document closed or encrypted` | 否 |
| `scanned.pdf` | 只有位图、无文本层 | 6.5 秒 | `The document contains no paragraphs.` | 否 |

- 三者均在进入翻译前失败，可读错误返回；没有把部分输出当成功文件。MVP 校验层还需要在此基础上映射到 `INVALID_FILE`、`ENCRYPTED_PDF`、`SCANNED_PDF`。

### 密钥泄漏

- 运行 `scripts/poc/check_secrets.py`：扫描 `data/poc/`、`docs/`、`scripts/`、`backend/app/` 共 117 个文件（含输出 PDF 原字节），未发现 Key；检查所有 `/proc/*/cmdline` 未发现 Key；进程环境变量未发现 Key；`secrets.json` 权限 0600、目录 0700。
- 运行期间/结束后检查均无泄漏；SQLite 尚不存在（M2 才有），数据库检查记为未测试。

## 8. 旋转页问题（额外发现）

- 直接翻译 `report-rotated.pdf`：单语 4 页，但第 4 页（`/Rotate 90`）没有中文字符，`summary.json` 的 `mono_has_cjk=3`，文本从 882 字符降到 208 字符，渲染显示只剩部分表格列。引擎没有报错，输出了看似成功但内容残缺的文件。
- 直接翻译 `rotated-page-90.pdf`：单页 `/Rotate 90`，文本从 390 字符降到 102 字符，只翻译了部分行。
- 规避测试：先用 `pypdf` 的 `transfer_rotation_to_content()` 把旋转页转成直立内容（`scripts/poc/upright_pdf.py`），再送引擎：
  - `report-rotated-upright.pdf` 翻译后 4/4 页有中文，第 4 页文本 637 字符、中文 173 字符，拼版自检通过；
  - `rotated-page-90-upright.pdf` 反而报 `The document contains no paragraphs.`，未修复。
- 结论：旋转页是上游引擎的真实缺陷；预处理可能修复但覆盖不稳定，M1 需要在适配器或输入校验层明确处理（去旋转预处理或拒绝并给出错误码），不能静默当成功。

## 9. 未测试项

- Windows 实机运行与 PyInstaller 打包（M3/M4）。
- 关闭自动术语提取（`no_auto_extract_glossary=True`）后的速度与译文质量对照。
- 全量页面的逐页人工目视；只抽查了代表页。
- 多供应商 OpenAI 兼容端点、限流/重试/超时行为。
- `/proc/<pid>/cmdline` 检查只在运行期间做过一次快照；SQLite 泄漏检查待 M2。

## 10. 结论与下一步

- 结论：**通过（S1–S4 主链路）+ 有风险（旋转页引擎缺陷、自动术语提取开销）**。
- 下一步建议：
  1. M1 在送引擎前加入旋转页规范化（优先 pypdf 去旋转），并在去旋转后仍失败时返回明确错误码；管线在拼版自检发现某页中文侧无中文时不得标记成功。
  2. M1 决定是否关闭自动术语提取，并把该开关写入适配器配置与回归用例。
  3. M2 补做 SQLite 泄漏检查与重启恢复验证。
