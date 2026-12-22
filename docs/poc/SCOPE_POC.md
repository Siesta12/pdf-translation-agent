# PoC-3 翻译范围区块验证报告

> 日期：2026-12-22  
> 范围：M0 的 PoC-3（图表内文字、算法块、参考文献默认不翻译，勾选后才翻译）  
> 证据目录：`data/poc/scope/`

## 1. 需求确认

- 新建任务提供 `图表`、`算法`、`参考文献` 三个勾选项，默认都不勾选（不翻译）。
- 不勾选时：图内文字、表内文字、整个算法块、整节参考文献在中文页保留英文原文。
- 图注（Figure caption）与表题（Table caption）不受 `图表` 勾选项控制，始终翻译。
- 勾选后对应区块按引擎默认翻译；每个任务的选项写入任务记录，重试沿用原选项。

## 2. 方案与做法

不改上游 `pdf2zh-next`/BabelDOC 源码。先按引擎默认流程得到单语中文 PDF，再做区块识别与后处理：

1. **区块识别**（`scripts/poc/scope_detect.py`）：用 PyMuPDF Layout（`pymupdf-layout==1.28.2` 的公开 `Page.get_layout()`）取页面布局标签。
   - `picture` → 图内文字区块；`table` → 表内文字区块；`table` 区块开头文本匹配 `Algorithm N` 时 → 算法块。
   - `caption` 是单独的标签，识别时从图/表区块中扣除，并向四周扩大 4 pt，防止后续 redaction 误删图注/表题。
   - 参考文献：找到 `section-header` 中等于 `References` / `Bibliography` / `参考文献` 的标题框，再按阅读顺序收集其后的内容框（含条目），遇到下一个节标题停止；标题页后按页继续收集，直到新的节标题或文档结束。
2. **后处理**（`scripts/poc/scope_poc.py`）：对未勾选的区块，在单语 PDF 上先用 `add_redact_annot` + `apply_redactions(images=PDF_REDACT_IMAGE_NONE, graphics=PDF_REDACT_LINE_ART_NONE)` 删掉译文文本，再用 `show_pdf_page(rect, original, pno, clip=rect)` 把原 PDF 的同一区域以矢量方式叠加回来。勾选的区块不处理，保持引擎译文。
3. 再用 `scripts/poc/poc_layout.py` 拼版并做页数、尺寸、左右文本、图片数量和文件大小检查。

```text
$ backend/.venv/bin/python scripts/poc/scope_detect.py \
    --pdf paper/H-Mem.pdf --out data/poc/scope/H-Mem_regions_auto.json
$ backend/.venv/bin/python scripts/poc/scope_poc.py \
    --original paper/H-Mem.pdf \
    --translated data/poc/engine/H-Mem/H-Mem.zh-CN.mono.pdf \
    --regions data/poc/scope/H-Mem_regions_auto.json \
    --output data/poc/scope/H-Mem_scope_auto.pdf
$ backend/.venv/bin/python scripts/poc/poc_layout.py \
    --original paper/H-Mem.pdf --translated data/poc/scope/H-Mem_scope_auto.pdf \
    --output data/poc/scope/H-Mem_scope_auto_dual.pdf
```

## 3. 识别结果与实测

### 3.1 H-Mem（完整覆盖图、表、算法、参考文献）

自动识别得到 51 个区块：图 6 个（Figure 1–6）、表 1 个（Table 1）、算法 1 个（Algorithm 1）、参考文献 43 个框（`References` 标题加条目）；图注/表题未包含在恢复区块中。

- 默认全不勾：6 个图区块、1 个表区块、1 个算法区块、43 个参考文献区块内的中文字符数都是 0；对应的引擎单语输出中文数分别是 348、39、257、772（说明默认输出确实把译文换回了英文原文）。
- 分别勾选：`chart` 时图区块中文 348、表 39，算法和参考文献为 0；`algorithm` 时算法中文 257，其他为 0；`references` 时参考文献中文 772，其他为 0；全勾时四类都有中文。数值与引擎单语一致。
- 图注/表题共 7 个，默认输出中与引擎单语完全一致（仍是翻译后的中文）。
- 文本可提取、可选中；H-Mem 原文无位图，没有新增图片对象；拼版 11 页、尺寸规则通过、无空白页、左右文本检查通过、文件大小比例 0.98。
- 文件大小：单语 + 后处理为 2,939,052 字节（引擎单语 2,237,795 字节）；最终拼版 4,223,880 字节（原文 1,364,571 + 处理后单语 2,939,052，比例 0.98）。

### 3.2 四篇样例的识别覆盖

| 样例 | 识别区块数（图/表/算法/参考文献框） | 默认输出区块内中文字符 | 图注/表题与单语一致 |
| --- | --- | --- | --- |
| S1 Mem-alpha | 0 / 9 / 0 / 59 | 全为 0 | 13/13 |
| S2 H-Mem | 6 / 1 / 1 / 43 | 全为 0 | 7/7 |
| S3 MemAgent | 11 / 11 / 0 / 79 | 全为 0 | 19/19 |
| S4 MemSearcher | 6 / 5 / 0 / 60 | 全为 0 | 8/8 |

- 四篇默认输出的区块内中文字符数均为 0，即未勾选区块都保留英文；图注/表题与引擎单语一致（没有被后处理改成英文）。
- 对这四篇的后处理单语再拼版，页数与尺寸检查通过。MemSearcher 第 10、11 页整页是参考文献，按默认设置整页没有中文，现有 `poc_layout.py` 的“右半页无中文”检查会报这两页，需在管线中把整页都属于未勾选区块的页面记为“未翻译页”而不是失败（本报告已确认这两页内容全部是参考文献）。
- 已知 PyMuPDF Layout 识别问题：Mem-alpha 的图是位图，没有 `picture` 标签（位图里的文字本来就不会被引擎翻译，也不受 `图表` 开关影响）；Mem-alpha 有 9 个 `table` 区块包含提示词类内容；MemAgent、MemSearcher 的识别数包含少量模型误判，尚未逐个人工复核。

### 3.3 目视检查

H-Mem 自动识别版本的拼版渲染图：`data/poc/scope/H-Mem_scope_auto_dual_p3.png`、`_p6.png`、`_p8.png`、`_p9.png`、`_p11.png`。抽查第 3、6、8、9、11 页：图内标签、表体、算法块、参考文献为英文，图注/表题与正文为中文；第 11 页右栏顶部的参考文献条目也被正确恢复为英文（早先人工矩形版本漏掉了这部分）。

## 4. 已知限制

- 区块识别依赖 `pymupdf-layout` 模型：可能把提示词等非表格内容标成 `table`；嵌入位图里的文字不会被标成 `picture`，也没有 OCR，因此位图内文字默认保持原样、勾选 `图表` 也不会翻译。
- 算法块目前要求 PyMuPDF Layout 把它标为 `table` 且文本开头是 `Algorithm N`；其他版式的算法可能漏检。
- 参考文献依赖 `section-header` 标题（References/Bibliography/参考文献）与阅读顺序，遇到论文使用其他标题、或参考文献后面还有附录时可能漏判/多收。
- 后处理会把原文区块作为 Form XObject 叠加，文件会增大（H-Mem 单语增加约 0.7 MB）；目前只在四篇样例上验证，未覆盖极端版式。

## 5. 结论

- **通过**：H-Mem 的自动识别 + 后处理在默认全不勾时保持四类区块英文、正文与图注/表题中文；分别勾选 `图表`、`算法`、`参考文献` 后对应区块能翻译。G3 在 H-Mem 上通过；四篇样例的默认输出区块检查和图注/表题检查通过。
- **有风险**：PyMuPDF Layout 的误判/漏判边界和位图文字限制如上，未做更大范围样本；MemSearcher 整页参考文献的自检豁免需要在管线中处理。
- 下一步：把 `scope_detect` / `scope_poc` 的逻辑整理进适配器与任务状态机，接入三个勾选项和 `SCOPE_ERROR`，并在 M1 的回归里覆盖四篇样例与处理失败的识别情况。
