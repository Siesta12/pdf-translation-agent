# 开发、测试与打包

## 环境

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- 打包 Windows 安装程序时需要 Windows 10/11 x64 和 [Inno Setup 6](https://jrsoftware.org/isdl.php)
- 图形界面使用 PySide6；翻译引擎使用 `pdf2zh-next` 和 BabelDOC

## 从源码运行

Linux/WSL2：

```bash
cd backend
uv sync
uv run python -m app.main
```

Windows：

```powershell
cd backend
uv sync
.venv\Scripts\python -m app.main
```

应用启动后会自动拉起 worker 子进程（开发模式为 `python -m app.worker`；打包后为 `PDFTranslator.exe --worker`）。worker 负责串行执行翻译任务。

命令行入口：

```bash
cd backend
.venv/bin/python -m app.cli --pdf ../paper/H-Mem.pdf --out ../data/jobs/demo
```

命令行支持 `--translate-chart-table`、`--translate-algorithms`、`--translate-references`，默认全部关闭。

## 模型配置

设置页填写 Base URL、API Key 后调用 `GET {base_url}/models` 获取模型列表；接口不支持时也可以手动输入模型名。API Key 保存在配置目录的 `secrets.json` 中，写入时使用临时文件加原子替换，POSIX 下目录权限 0700、文件权限 0600；Windows 下保存时尝试用 `icacls` 收紧到当前用户。

开发模式的默认目录：

- Linux/WSL2：数据在项目 `data/`，配置在 `~/.config/pdf-translator/`
- Windows：数据在 `%LOCALAPPDATA%\PDFTranslator`，配置在 `%APPDATA%\PDFTranslator\`

安装版的数据目录是 `<安装目录>\data\`，配置目录是 `<安装目录>\config\`，成品副本目录是 `<安装目录>\output\`；引擎缓存通过 worker 环境重定向到 `<安装目录>\data\engine_home\`，临时文件在 `<安装目录>\data\tmp\`。

可用环境变量覆盖：

- `PDF_TRANSLATOR_DATA_DIR`
- `PDF_TRANSLATOR_CONFIG_DIR`
- `PDF_TRANSLATOR_OUTPUT_DIR`
- `PDF_TRANSLATOR_BASE_URL`
- `PDF_TRANSLATOR_MODEL`
- `PDF_TRANSLATOR_API_KEY`
- `PDF_TRANSLATOR_MAX_UPLOAD_BYTES`（默认 100 MiB）
- `PDF_TRANSLATOR_MAX_PAGES`（默认 500）

## 测试

```bash
cd backend
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```

## 构建 Windows exe

在 Windows 上执行：

```powershell
cd backend
uv sync
.venv\Scripts\python ..\scripts\build_exe.py
```

产物默认是目录版：`dist\PDFTranslator\PDFTranslator.exe`。加 `--onefile` 可打成单文件；目录版启动更快，推荐目录版。构建会收集 `pdf2zh_next`、BabelDOC、PyMuPDF Layout 的运行时资源和应用界面资源，并把 `LICENSE`、`NOTICE`、`README.md`、`LICENSES/` 复制到产物目录。

## 构建安装程序

先安装 Inno Setup 6，然后在 Windows 上执行：

```powershell
cd backend
uv sync
.venv\Scripts\python ..\scripts\build_installer.py
```

脚本会先构建目录版 exe，再编译 `scripts\installer.iss`，产物是 `dist\installer\PDFTranslator-Setup-<版本>.exe`。安装脚本源码见仓库 `scripts/installer.iss`。

## 主要目录

```text
backend/
  app/
    main.py              桌面入口，以及打包后的 --worker 入口
    worker.py            SQLite 任务 worker，单 worker 串行执行
    worker_manager.py    拉起/停止 worker 子进程，设置安装目录环境
    cli.py               命令行入口
    services/            引擎适配、拼版、翻译范围、任务、模型列表、密钥、设置
    ui/                  主窗口、自绘标题栏、对话框、样式与字体资源
  tests/                 服务层、模型列表与界面测试
docs/
  pdf_translation_spec.md
  ACCEPTANCE.md
  DEVELOPMENT.md
  poc/                   引擎、版式、翻译范围的 PoC 报告
  images/                README 截图与示例
  examples/              合成演示 PDF
scripts/
  build_exe.py           PyInstaller 打包脚本
  build_installer.py     构建 Windows 安装程序
  installer.iss          Inno Setup 安装脚本
  pyinstaller_rth_stdio.py
  poc/                   PoC 可重跑脚本
```

## 说明

- 任务由单个 worker 按创建顺序串行执行，SQLite 队列状态为 `queued → running → succeeded/failed/cancelled/interrupted`。
- worker 启动时会把运行中的任务标记为 `interrupted`；重试会创建一个新任务并沿用原任务的翻译选项。
- 翻译范围的识别依赖 PyMuPDF Layout 的区块标签；图注、表题始终翻译，图表、算法、参考文献默认不翻译。
- 示例论文 `docs/examples/demo-paper.pdf` 是合成文本，不包含第三方论文内容；对应的双语示例由本项目生成。
