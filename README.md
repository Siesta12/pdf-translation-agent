# PDFTranslationAgent

把英文学术论文翻译成左英右中的双语 PDF。尽量保留原始排版、图片、表格和公式，并支持批量任务、翻译范围选择和任务管理。Windows 桌面应用。

![新建任务页](docs/images/new-task.png)

## 它能做什么

- 把 PDF 拖到新建任务页，或通过文件对话框多选；一次拖入多个文件时，每个文件创建一个任务，按顺序串行处理。
- 输出左英右中的左右对照 PDF，同时保留单语译文；成功的任务会自动在 `output/` 目录放一份 `<原文件名>_dual.pdf` 副本。
- 翻译范围可选：图表、算法、参考文献默认不翻译，图注和表题始终翻译；每个任务单独保存。
- 任务详情页展示全部任务，支持按状态筛选、取消、重试、删除，以及逐条下载双语 PDF。
- 设置页填写 Base URL 和 API Key 后，自动获取可用模型列表并选择；Key 不写入数据库，也不会在界面回显。
- 安装版数据、配置、引擎缓存和成品都在安装目录下，不依赖 C 盘用户目录。

## 双语 PDF 示例

![双语 PDF 示例](docs/images/example-dual.png)

图为项目生成的示例页，左侧是英文原文，右侧是中文译文。示例使用的是合成演示论文，内容仅用于展示版式；可以下载 [示例 PDF](docs/examples/demo-paper_dual.pdf) 查看实际文件。

## 界面预览

### 任务详情

所有任务集中显示，可按状态筛选；每条任务有时间、状态、模型、翻译范围和操作按钮。

![任务详情页](docs/images/task-list.png)

### 设置

填写 Base URL 和 API Key 后获取模型列表，并设置新建任务的默认翻译范围。

![设置页](docs/images/settings.png)

## 翻译范围

| 选项 | 覆盖内容 | 默认 |
| --- | --- | --- |
| 图表 | 图内文字、表内文字 | 不翻译 |
| 算法 | 整个算法块 | 不翻译 |
| 参考文献 | 整节参考文献 | 不翻译 |

图注和表题始终翻译。翻译范围按任务保存，新任务的初始值来自设置页。扫描图片里的文字不会被识别或翻译。

## 下载与安装

在 Windows 10/11 64 位系统上，从 [Releases](https://github.com/Siesta12/pdf-translation-agent/releases) 下载 `PDFTranslator-Setup-<版本>.exe`，双击安装并自行选择安装目录。安装程序默认优先选择非系统固定盘，例如 `D:\PDFTranslator`；升级或卸载默认保留 `data`、`output` 和 `config`。

如果 Releases 中暂时没有安装包，可以按 [开发说明](docs/DEVELOPMENT.md) 从源码运行。

安装后使用流程：

1. 打开「设置」，填写 Base URL 和 API Key，点「获取模型」选择模型后保存。
2. 打开「新建任务」，把 PDF 拖进来，或点击「选择 PDF…」多选文件；按需勾选翻译范围，点「开始翻译」。
3. 在「任务详情」查看进度；完成后可筛选任务、下载双语 PDF 或删除任务。
4. 成功的成品除了任务目录中的 `dual.pdf`，还会复制到 `<安装目录>\output\<原文件名>_dual.pdf`；同名文件默认覆盖。

翻译时，论文文本会发送到你在设置页配置的模型 API；API Key 只保存在 `<安装目录>\config\secrets.json`。

## 已知限制

- 只支持文本型 PDF；不提供 OCR，扫描件或纯图片文字无法翻译。
- 自动识别不是 100% 准确：版式模型可能漏掉图片，或把段落识别成表格；算法和参考文献按标题、区块规则识别，存在误判可能。
- 少数旋转 PDF 可能在引擎解析阶段失败；详见验收记录。
- 当前使用单个 worker 串行处理任务，不支持并行翻译和断点续跑；失败、取消或中断的任务可以在任务详情里重试。
- 自动术语表提取已关闭，用于节省 token。

更详细的测试与验收状态见 [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)。

## 开发、测试与打包

源码结构、命令行用法、测试命令，以及 Windows exe 和安装程序的构建方式见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。产品规格见 [docs/pdf_translation_spec.md](docs/pdf_translation_spec.md)。

## 许可证

本项目以 GNU Affero General Public License v3.0 发布，见 [LICENSE](LICENSE)。

使用的上游组件、字体和许可证说明见 [NOTICE](NOTICE)；PySide6、pypdf 和 Maple Mono 的许可证全文在 [LICENSES/](LICENSES/)。上游 Python 库未被本项目修改。
