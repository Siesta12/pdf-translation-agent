# MVP 验收记录

记录日期：2026-12-22。对应 `docs/pdf_translation_spec.md` 第 11 节 A1–A13。

总体状态：A1–A11、A13 已有可复现或实测证据；A12 的 Linux PyInstaller 冒烟验证已覆盖安装目录数据方案，但 **Windows 实机 exe/安装程序全流程尚未完成**，需要在 Windows 上构建并人工验收。

| 编号 | 结果 | 证据 |
| --- | --- | --- |
| A1 | 通过 | `backend/tests/test_m2.py` 的 `test_validation_error_codes` 覆盖非 PDF（`INVALID_FILE`）和加密 PDF（`ENCRYPTED_PDF`）；`data/jobs/m1-scanned.err` 记录扫描件返回 `SCANNED_PDF`。 |
| A2 | 通过 | `docs/poc/ENGINE_POC.md`：S1–S4 用真实 DeepSeek 端点完成单语翻译，页数分别为 22/11/29/13 且与原文一致；产物在 `data/poc/engine/`。 |
| A3 | 通过 | `docs/poc/LAYOUT_POC.md`：四篇拼版页数、尺寸、左右文本和图片检查通过，产物在 `data/poc/layout/`。 |
| A4 | 通过（抽查） | `docs/poc/ENGINE_POC.md` 与 `docs/poc/LAYOUT_POC.md` 记录：图片对象数未增加、中文文本可提取、字体嵌入、渲染抽查通过；未逐页人工目视全部页面。 |
| A5 | 通过 | 页数不匹配在 `docs/poc/LAYOUT_POC.md` 中抛 `PAGE_MISMATCH` 且不写目标文件；扫描件、加密、非 PDF、API 失败由 `EngineAdapter`/worker 映射为错误码并清理半成品；`test_worker_success_and_failure`、`test_worker_cancel_cleans_outputs` 覆盖 worker 失败/取消清理。 |
| A6 | 通过 | `test_create_cancel_delete_flow`、`test_restart_recovery_and_retry`、`test_worker_success_and_failure` 覆盖进度、取消、重试、删除、重启后保留历史与 `interrupted` 标记；另做过真实 worker 运行、取消和重启恢复验证。 |
| A7 | 通过（Windows ACL 待实机） | Linux/POSIX 已验证；Windows 安装版的 `config` 目录新增了 `icacls` 收紧逻辑，但未在 Windows 实机验证。`scripts/poc/check_secrets.py` 最近结果：扫描 216 个文件、`key_in_project_files=[]`、`key_in_cmdline=[]`、`key_in_env=false`，`secrets.json` 权限 `0600`、目录 `0700`。另做了全项目（排除 `.venv` 等缓存）24761 个文件的扫描，无命中。界面 Key 字段不回显，M2 测试检查 DB/job.log 不含 Key。 |
| A8 | 通过（代码核对） | `backend/app` 没有 HTTP/监听端口代码；`main.py` 启动后直接显示主窗口，不自动打开浏览器；`openUrl` 只绑定在用户点击“打开成品”时。真实 Windows 窗口启动仍需在 A12 实机验收。 |
| A9 | 通过（离屏 UI 实测） | 2026-12-22 用离屏 Qt 走通：界面选 H-Mem.pdf → 创建任务 → worker 自动启动 → 真实 DeepSeek 翻译 18.7 秒 → 详情显示“已完成”和 `H-Mem_dual.pdf` → 另存为成功（4,226,855 字节）。设置页 UI 测试通过（含获取模型列表、模型选择、Key 输入框不回显）；多文件拖放测试通过：一次放入 2 个 PDF，创建 2 个 `queued` 任务，当前由单 worker 串行处理；合并后的任务页测试通过：状态筛选、单条任务下载双语 PDF、删除任务；无边框窗口和自绘标题栏按钮测试通过。 |
| A10 | 通过 | 已创建 `LICENSE`（AGPL-3.0）、`NOTICE`、`README.md`、`LICENSES/`；README 包含 exe 启动/构建方式、外部 API 数据流向、已知限制和不支持范围；NOTICE 列出上游版本、链接、许可证和修改说明。 |
| A11 | 通过（Windows 构建待实跑） | `backend/uv.lock` 锁定依赖；样例论文来源和 SHA-256 记录在 `docs/poc/ENGINE_POC.md`；PoC 脚本、单元/界面测试、`scripts/build_exe.py` 均可通过命令重跑；构建脚本在非 Windows 上会明确退出。 |
| A12 | **Windows 待验收** | Linux 冒烟构建已用同一套 PyInstaller 参数验证：冻结后的 worker 用真实 API 完成 H-Mem（20.0 秒），数据写入安装目录 `data/`、配置读取 `config/secrets.json`、引擎缓存落在 `data/engine_home/`、成品副本写入 `output/H-Mem_dual.pdf`（4.1 MB）。`scripts/installer.iss` 和 `scripts/build_installer.py` 已写好但尚未在 Windows 上编译；还需在 Windows 上运行 `scripts/build_installer.py`，用安装程序选择安装路径并完成全流程。 |
| A13 | 通过 | `docs/poc/SCOPE_POC.md`：四篇论文默认三个选项全不勾时区块内中文数为 0、图注/表题与正文已翻译；H-Mem 分别勾选算法、图表+参考文献时对应区块被翻译；产物在 `data/jobs/m1-hmem*` 与 `data/poc/scope/`。 |

## 复现命令

```bash
cd backend
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v

cd ..
backend/.venv/bin/python scripts/poc/check_secrets.py
python3 scripts/build_exe.py   # Windows 上运行；WSL 会提示不能构建
```

## 遗留风险

1. Windows exe/安装程序还没有在真机上构建和双击验收；虽然 Linux 冒烟构建已验证收集结果、冻结 worker、安装目录数据路径和 output 副本，Windows 上的 Qt 插件、multiprocessing、无控制台行为、Inno Setup 脚本以及 `icacls` 配置权限仍需实跑确认。目录版体积较大（Linux 842 MB）。
2. 旋转页仍有样例无法处理（`rotated-page-90.pdf` 预处理后引擎报 `no paragraphs`）；`report-rotated.pdf` 预处理后可成功。
3. 版式识别存在误判/漏判，位图内文字不翻译；四篇样例未做全量人工复核。
4. 一页正文全部属于未勾选区块时（如 MemSearcher 第 10、11 页整页参考文献），右侧没有中文是预期行为；PoC 的逐页自检脚本会把这种页标出来，生产管线不以此判失败。
