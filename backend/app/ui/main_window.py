"""PySide6 桌面界面：新建任务、任务详情、设置三个页面。"""

import shutil
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox,
    QDialog, QFileDialog, QFormLayout, QFrame, QGraphicsDropShadowEffect,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QProgressBar,
    QPushButton, QScrollArea, QStackedWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget)

from app.errors import AppError
from app.services import jobs as job_service
from app.services.jobs import TaskOptions
from app.services.models import fetch_models
from app.services.secrets import load_api_config
from app.services.settings import get_settings, save_settings
from app.ui.style import APP_ICON, stylesheet

STATUS_TEXT = {
    "queued": "排队中",
    "running": "运行中",
    "succeeded": "已完成",
    "failed": "失败",
    "cancelled": "已取消",
    "interrupted": "已中断",
}
STAGE_TEXT = {
    "validating": "校验中",
    "translating": "翻译中",
    "compositing": "拼版中",
    "done": "完成",
}
STATUS_COLORS = {
    "queued": ("#B87900", "#FFF3DA"),
    "running": ("#2F6FED", "#E6F1FF"),
    "succeeded": ("#12805C", "#E3F8EE"),
    "failed": ("#D44A6A", "#FFE9EF"),
    "cancelled": ("#7A8BA6", "#EEF3FA"),
    "interrupted": ("#B87212", "#FFF1DD"),
}
PAGE_META = [
    ("新建任务", "选择论文，决定哪些内容翻译"),
    ("任务详情", "查看全部任务，按状态筛选"),
    ("设置", "模型连接与新建任务的默认范围"),
]
TASK_FILTERS = [
    ("all", "全部"),
    ("queued", "排队中"),
    ("running", "运行中"),
    ("succeeded", "已完成"),
    ("failed", "失败"),
    ("cancelled", "已取消"),
    ("interrupted", "已中断"),
]


def _fmt_time(value):
    if not value:
        return ""
    try:
        return datetime.fromisoformat(value).astimezone().strftime("%Y-%m-%d %H:%M")
    except Exception:
        return value


def _option_label(value):
    return "翻译" if value else "不翻译"


def _field_label(text):
    label = QLabel(text)
    label.setObjectName("fieldLabel")
    return label


class _ModelFetchBridge(QObject):
    done = Signal(list)
    failed = Signal(str)


def _pdf_paths_from_mime(mime):
    paths = []
    if not mime.hasUrls():
        return paths
    for url in mime.urls():
        if not url.isLocalFile():
            continue
        path = Path(url.toLocalFile())
        try:
            if path.is_file() and path.suffix.lower() == ".pdf":
                paths.append(path)
        except OSError:
            continue
    return paths


class PdfDropPage(QWidget):
    files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setProperty("dragActive", "false")

    def _set_drag(self, active):
        self.setProperty("dragActive", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event):
        if _pdf_paths_from_mime(event.mimeData()):
            self._set_drag(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if _pdf_paths_from_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        paths = _pdf_paths_from_mime(event.mimeData())
        if paths:
            self._set_drag(False)
            event.acceptProposedAction()
            self.files_dropped.emit(paths)
        else:
            event.ignore()


class PdfDropFrame(QFrame):
    files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setProperty("dragActive", "false")

    def _set_drag(self, active):
        self.setProperty("dragActive", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event):
        if _pdf_paths_from_mime(event.mimeData()):
            self._set_drag(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if _pdf_paths_from_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        paths = _pdf_paths_from_mime(event.mimeData())
        if paths:
            self._set_drag(False)
            event.acceptProposedAction()
            self.files_dropped.emit(paths)
        else:
            event.ignore()


class TitleBar(QFrame):
    def __init__(self, window):
        super().__init__(window)
        self._window = window
        self._drag_pos = None
        self.setObjectName("titleBar")
        self.setFixedHeight(40)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 12, 0)
        layout.setSpacing(4)
        layout.addStretch()
        self.min_btn = self._make_button("–", "最小化")
        self.max_btn = self._make_button("□", "最大化")
        self.close_btn = self._make_button("×", "关闭")
        self.close_btn.setObjectName("windowCloseButton")
        layout.addWidget(self.min_btn)
        layout.addWidget(self.max_btn)
        layout.addWidget(self.close_btn)
        self.min_btn.clicked.connect(window.showMinimized)
        self.max_btn.clicked.connect(window._toggle_maximize)
        self.close_btn.clicked.connect(window.close)

    def _make_button(self, text, tooltip):
        btn = QPushButton(text, self)
        btn.setObjectName("windowButton")
        btn.setToolTip(tooltip)
        btn.setFixedSize(36, 28)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return btn

    def set_maximized(self, maximized):
        self.max_btn.setText("❐" if maximized else "□")
        self.max_btn.setToolTip("还原" if maximized else "最大化")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self._window.windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
            self._drag_pos = (
                event.globalPosition().toPoint()
                - self._window.frameGeometry().topLeft())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self._drag_pos is not None
                and event.buttons() & Qt.MouseButton.LeftButton):
            self._window.move(
                event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._window._toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class ConfirmDialog(QDialog):
    def __init__(self, parent, title, message, confirm_text="确定",
                 show_cancel=True, danger=True):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        if parent is not None:
            self.setWindowIcon(parent.windowIcon())
            if parent.styleSheet():
                self.setStyleSheet(parent.styleSheet())
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        card = QFrame()
        card.setObjectName("dialogCard")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(70, 100, 150, 70))
        card.setGraphicsEffect(shadow)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(14)
        top = QHBoxLayout()
        top.setSpacing(10)
        icon = QLabel("!")
        icon.setObjectName("dialogIcon")
        icon.setFixedSize(36, 36)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label = QLabel(title)
        title_label.setObjectName("dialogTitle")
        top.addWidget(icon)
        top.addWidget(title_label)
        top.addStretch()
        layout.addLayout(top)
        text = QLabel(message)
        text.setObjectName("dialogText")
        text.setWordWrap(True)
        text.setMinimumWidth(360)
        layout.addWidget(text)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setDefault(True)
        buttons.addWidget(cancel_btn)
        ok_text = confirm_text
        ok_btn = QPushButton(ok_text)
        if danger:
            ok_btn.setProperty("role", "dangerSolid")
        else:
            ok_btn.setProperty("role", "primary")
        ok_btn.setAutoDefault(False)
        ok_btn.setDefault(False)
        ok_btn.clicked.connect(self.accept)
        if not show_cancel:
            cancel_btn.hide()
        buttons.addWidget(ok_btn)
        layout.addLayout(buttons)
        outer.addWidget(card)
        self.adjustSize()
        self._center_on_parent(parent)

    def _center_on_parent(self, parent):
        if parent is None:
            return
        window = parent.window()
        center = window.frameGeometry().center()
        self.move(center.x() - self.width() // 2,
                  center.y() - self.height() // 2)

    @classmethod
    def ask(cls, parent, title, message, confirm_text="删除任务"):
        dialog = cls(parent, title, message, confirm_text=confirm_text,
                     show_cancel=True, danger=True)
        return dialog.exec() == QDialog.DialogCode.Accepted

    @classmethod
    def show_error(cls, parent, title, message):
        dialog = cls(parent, title, message, confirm_text="知道了",
                     show_cancel=False, danger=False)
        dialog.exec()


class MainWindow(QMainWindow):
    def __init__(self, worker_manager=None):
        super().__init__()
        self.worker_manager = worker_manager
        self.selected_pdfs = []
        self._fetching_models = False
        self._model_bridge = None
        self.task_filter = "all"
        self._task_signature = None
        self._visible_job_ids = []
        self.filter_buttons = {}
        self.setWindowTitle("论文双语翻译")
        self.setWindowIcon(QIcon(str(APP_ICON)))
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setMinimumSize(980, 680)
        self.resize(1080, 760)
        self._build_ui()
        self.setStyleSheet(stylesheet())
        self._show_page(0)
        self._refresh_settings()
        self._update_pdf_display()
        self._refresh_tasks(force=True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_timer)
        self.timer.start(1000)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    # 构建外壳：自定义标题栏 + 侧边导航 + 页面
    def _build_ui(self):
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.title_bar = TitleBar(self)
        outer.addWidget(self.title_bar)
        body = QWidget()
        root = QHBoxLayout(body)
        root.setContentsMargins(16, 0, 16, 16)
        root.setSpacing(16)
        root.addWidget(self._build_sidebar())

        content = QFrame()
        content.setObjectName("content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(32, 10, 32, 26)
        content_layout.setSpacing(16)
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        self.page_title = QLabel("")
        self.page_title.setObjectName("pageTitle")
        self.page_subtitle = QLabel("")
        self.page_subtitle.setObjectName("pageSubtitle")
        title_col.addWidget(self.page_title)
        title_col.addWidget(self.page_subtitle)
        header.addLayout(title_col)
        header.addStretch()
        content_layout.addLayout(header)

        self.page_stack = QStackedWidget()
        self.page_stack.addWidget(self._build_new_tab())
        self.page_stack.addWidget(self._build_tasks_tab())
        self.page_stack.addWidget(self._build_settings_tab())
        content_layout.addWidget(self.page_stack, 1)
        root.addWidget(content, 1)
        outer.addWidget(body, 1)
        self.setCentralWidget(central)

    def _build_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(216)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 24, 0, 20)
        layout.setSpacing(4)

        brand = QHBoxLayout()
        brand.setContentsMargins(20, 0, 16, 22)
        brand.setSpacing(10)
        icon_label = QLabel()
        icon_label.setObjectName("brandIcon")
        icon_label.setFixedSize(46, 46)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_pixmap = QPixmap(str(APP_ICON)).scaled(
            46, 46, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        icon_label.setPixmap(icon_pixmap)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(2)
        brand_title = QLabel("论文双语翻译")
        brand_title.setObjectName("brandTitle")
        brand_text.addWidget(brand_title)
        brand.addWidget(icon_label)
        brand.addLayout(brand_text)
        brand.addStretch()
        layout.addLayout(brand)

        self.nav_buttons = []
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for index, (title, _) in enumerate(PAGE_META):
            btn = QPushButton(title)
            btn.setObjectName("navButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(42)
            btn.clicked.connect(lambda checked=False, i=index: self._show_page(i))
            self.nav_group.addButton(btn)
            self.nav_buttons.append(btn)
            layout.addWidget(btn)
        layout.addStretch()
        return sidebar

    # 新建任务页
    def _build_new_tab(self):
        page = PdfDropPage()
        page.files_dropped.connect(self._on_files_dropped)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        drop = PdfDropFrame()
        drop.setObjectName("dropZone")
        drop.files_dropped.connect(self._on_files_dropped)
        drop.setMinimumHeight(122)
        drop_layout = QHBoxLayout(drop)
        drop_layout.setContentsMargins(22, 18, 22, 18)
        drop_layout.setSpacing(16)
        badge = QLabel("PDF")
        badge.setObjectName("pdfBadge")
        badge.setFixedSize(52, 52)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_layout.addWidget(badge)
        text_col = QVBoxLayout()
        text_col.setSpacing(4)
        self.pdf_label = QLabel("还没有选择 PDF")
        self.pdf_label.setObjectName("dropTitle")
        self.pdf_subtitle = QLabel("把 PDF 拖到这里，或点击右侧按钮选择（可多选）")
        self.pdf_subtitle.setObjectName("dropSub")
        text_col.addWidget(self.pdf_label)
        text_col.addWidget(self.pdf_subtitle)
        drop_layout.addLayout(text_col, 1)
        self.choose_btn = QPushButton("选择 PDF…")
        self.choose_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.choose_btn.clicked.connect(self._choose_pdf)
        drop_layout.addWidget(self.choose_btn)
        layout.addWidget(drop)

        config_strip = QFrame()
        config_strip.setObjectName("configStrip")
        config_layout = QHBoxLayout(config_strip)
        config_layout.setContentsMargins(18, 12, 18, 12)
        config_layout.setSpacing(30)
        self.config_url_value = self._add_config_block(config_layout, "服务地址")
        self.config_model_value = self._add_config_block(config_layout, "模型")
        self.config_key_value = self._add_config_block(config_layout, "API Key")
        config_layout.addStretch()
        layout.addWidget(config_strip)

        heading = QHBoxLayout()
        section_title = QLabel("翻译范围")
        section_title.setObjectName("sectionTitle")
        hint = QLabel("不勾选的内容保持英文；图注和表题始终翻译")
        hint.setObjectName("hint")
        heading.addWidget(section_title)
        heading.addSpacing(10)
        heading.addWidget(hint)
        heading.addStretch()
        layout.addLayout(heading)

        panel = QFrame()
        panel.setObjectName("card")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(18, 4, 18, 4)
        panel_layout.setSpacing(0)
        options = [
            ("图表", "图内文字与表内文字；不勾选时保持英文"),
            ("算法", "Algorithm 标题、伪代码与注释"),
            ("参考文献", "整节 References 条目；默认保留英文"),
        ]
        self.chart_cb = None
        self.algorithm_cb = None
        self.references_cb = None
        for index, (title, desc) in enumerate(options):
            cb = QCheckBox(title)
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            if index == 0:
                self.chart_cb = cb
            elif index == 1:
                self.algorithm_cb = cb
            else:
                self.references_cb = cb
            desc_label = QLabel(desc)
            desc_label.setObjectName("optionDesc")
            row = QVBoxLayout()
            row.setContentsMargins(0, 12, 0, 12)
            row.setSpacing(3)
            row.addWidget(cb)
            row.addWidget(desc_label)
            panel_layout.addLayout(row)
            if index < len(options) - 1:
                line = QFrame()
                line.setObjectName("line")
                line.setFixedHeight(1)
                panel_layout.addWidget(line)
        layout.addWidget(panel)

        action_row = QHBoxLayout()
        self.create_status = QLabel("")
        self.create_status.setObjectName("hint")
        self.create_status.setWordWrap(True)
        action_row.addWidget(self.create_status, 1)
        self.create_btn = QPushButton("开始翻译")
        self.create_btn.setProperty("role", "primary")
        self.create_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.create_btn.setEnabled(False)
        self.create_btn.clicked.connect(self._create_task)
        action_row.addWidget(self.create_btn)
        layout.addLayout(action_row)
        layout.addStretch()
        return page

    def _add_config_block(self, layout, title):
        col = QVBoxLayout()
        col.setSpacing(2)
        key = QLabel(title)
        key.setObjectName("configKey")
        value = QLabel("—")
        value.setObjectName("configVal")
        col.addWidget(key)
        col.addWidget(value)
        layout.addLayout(col)
        return value

    # 任务详情页（合并原历史页）
    def _build_tasks_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.task_filter_group = QButtonGroup(self)
        self.task_filter_group.setExclusive(True)
        for key, label in TASK_FILTERS:
            btn = QPushButton(label)
            btn.setObjectName("filterButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda checked=False, k=key: self._set_task_filter(k))
            self.task_filter_group.addButton(btn)
            self.filter_buttons[key] = btn
            filter_row.addWidget(btn)
        filter_row.addStretch()
        self.task_count_label = QLabel("")
        self.task_count_label.setObjectName("hint")
        filter_row.addWidget(self.task_count_label)
        layout.addLayout(filter_row)
        self.filter_buttons["all"].setChecked(True)

        self.task_scroll = QScrollArea()
        self.task_scroll.setWidgetResizable(True)
        self.task_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.task_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.task_scroll, 1)
        return page

    # 设置页
    def _build_settings_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        card = QFrame()
        card.setObjectName("card")
        form = QFormLayout(card)
        form.setContentsMargins(20, 18, 20, 18)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)
        self.base_url_edit = QLineEdit()
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model_combo.lineEdit().setPlaceholderText("先获取模型，或输入模型名")
        self.fetch_models_btn = QPushButton("获取模型")
        self.fetch_models_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fetch_models_btn.clicked.connect(self._fetch_models)
        self.key_state_label = QLabel("")
        self.key_state_label.setObjectName("hint")
        form.addRow(_field_label("Base URL"), self.base_url_edit)
        form.addRow(_field_label("API Key"), self.api_key_edit)
        model_row = QHBoxLayout()
        model_row.addWidget(self.model_combo, 1)
        model_row.addWidget(self.fetch_models_btn)
        form.addRow(_field_label("模型"), model_row)
        form.addRow(_field_label("Key 状态"), self.key_state_label)
        layout.addWidget(card)
        model_hint = QLabel("填写 Base URL 和 API Key 后，点“获取模型”从返回列表中选择。")
        model_hint.setObjectName("hint")
        layout.addWidget(model_hint)

        defaults_card = QFrame()
        defaults_card.setObjectName("card")
        defaults_layout = QVBoxLayout(defaults_card)
        defaults_layout.setContentsMargins(20, 16, 20, 16)
        defaults_layout.setSpacing(10)
        defaults_title = QLabel("新建任务的默认翻译范围")
        defaults_title.setObjectName("sectionTitle")
        defaults_layout.addWidget(defaults_title)
        defaults_hint = QLabel("新建任务时三个选项的初始状态，默认都不勾选。")
        defaults_hint.setObjectName("hint")
        defaults_layout.addWidget(defaults_hint)
        self.default_chart_cb = QCheckBox("默认翻译图表（图内文字、表内文字）")
        self.default_algorithm_cb = QCheckBox("默认翻译算法块")
        self.default_references_cb = QCheckBox("默认翻译参考文献")
        defaults_layout.addWidget(self.default_chart_cb)
        defaults_layout.addWidget(self.default_algorithm_cb)
        defaults_layout.addWidget(self.default_references_cb)
        layout.addWidget(defaults_card)

        action_row = QHBoxLayout()
        self.save_settings_btn = QPushButton("保存设置")
        self.save_settings_btn.setProperty("role", "primary")
        self.save_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_settings_btn.clicked.connect(self._save_settings)
        self.settings_status = QLabel("")
        self.settings_status.setObjectName("hint")
        self.settings_status.setWordWrap(True)
        action_row.addWidget(self.save_settings_btn)
        action_row.addWidget(self.settings_status, 1)
        layout.addLayout(action_row)
        layout.addStretch()
        return page

    def _show_page(self, index):
        self.page_stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
        if 0 <= index < len(self.nav_buttons):
            self.nav_buttons[index].setFocus()
        title, subtitle = PAGE_META[index]
        self.page_title.setText(title)
        self.page_subtitle.setText(subtitle)
        if index == 1:
            self._refresh_tasks()

    def _update_pdf_display(self):
        count = len(self.selected_pdfs)
        if count == 0:
            self.pdf_label.setText("还没有选择 PDF")
            self.pdf_subtitle.setText("把 PDF 拖到这里，或点击右侧按钮选择（可多选）")
            self.pdf_label.setToolTip("")
            self.create_btn.setText("开始翻译")
            self.create_btn.setEnabled(False)
            return
        if count == 1:
            path = self.selected_pdfs[0]
            try:
                size_mb = path.stat().st_size / (1024 * 1024)
                size_text = f"{size_mb:.1f} MB"
            except OSError:
                size_text = ""
            self.pdf_label.setText(path.name)
            sub = "PDF"
            if size_text:
                sub += f" · {size_text}"
            self.pdf_subtitle.setText(sub + " · 拖入新文件会替换当前选择")
            self.pdf_label.setToolTip(str(path))
        else:
            shown = "、".join(p.name for p in self.selected_pdfs[:2])
            if count > 2:
                shown += f" 等 {count} 个文件"
            self.pdf_label.setText(f"已选择 {count} 个 PDF")
            self.pdf_subtitle.setText(shown + " · 将按顺序执行")
            self.pdf_label.setToolTip(
                "\n".join(str(p) for p in self.selected_pdfs))
        self.create_btn.setText("开始翻译" if count == 1 else f"开始翻译（{count} 个）")
        self.create_btn.setEnabled(True)

    def _choose_pdf(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择 PDF", "", "PDF 文件 (*.pdf)")
        if paths:
            self.selected_pdfs = [Path(path) for path in paths]
            self.create_status.setText("")
            self._update_pdf_display()

    def _on_files_dropped(self, paths):
        pdfs = []
        seen = set()
        for raw in paths:
            path = Path(raw)
            try:
                if not path.is_file() or path.suffix.lower() != ".pdf":
                    continue
                key = path.resolve()
            except OSError:
                continue
            if key in seen:
                continue
            seen.add(key)
            pdfs.append(path)
        if not pdfs:
            self.create_status.setText("只支持拖动 PDF 文件")
            return
        self.selected_pdfs = pdfs
        self.create_status.setText("")
        self._update_pdf_display()
        if len(pdfs) > 1:
            self.create_status.setText(
                f"已选择 {len(pdfs)} 个 PDF，点击“开始翻译”后按顺序执行")

    def _create_task(self):
        if not self.selected_pdfs:
            self.create_status.setText("请先选择 PDF")
            return
        options = TaskOptions(
            translate_chart_table=self.chart_cb.isChecked(),
            translate_algorithms=self.algorithm_cb.isChecked(),
            translate_references=self.references_cb.isChecked(),
        )
        created = []
        errors = []
        for path in list(self.selected_pdfs):
            try:
                job = job_service.create_job(path, options)
            except AppError as e:
                errors.append(f"{path.name}: {e.code} {e.message}")
            except Exception as e:
                errors.append(f"{path.name}: 创建任务失败: {e}")
            else:
                created.append(job)
        if not created:
            self.create_status.setText("\n".join(errors) or "创建任务失败")
            return
        if len(created) > 1:
            message = f"已创建 {len(created)} 个任务，将按顺序处理"
        else:
            message = "任务已创建"
        if errors:
            message += "\n" + "\n".join(errors)
        self.create_status.setText(message)
        if self.worker_manager is not None:
            try:
                self.worker_manager.ensure_started()
            except Exception as e:
                self.create_status.setText(
                    self.create_status.text() + f"\nworker 启动失败: {e}")
        self.selected_pdfs = []
        self._update_pdf_display()
        self._refresh_tasks(force=True)
        self._show_page(1)

    def _set_task_filter(self, key):
        self.task_filter = key
        btn = self.filter_buttons.get(key)
        if btn is not None:
            btn.setChecked(True)
        self._refresh_tasks(force=True)

    def _refresh_tasks(self, force=False):
        try:
            all_jobs = job_service.list_jobs(limit=1000)
        except Exception:
            return
        if self.task_filter == "all":
            visible = all_jobs
        else:
            visible = [job for job in all_jobs if job["status"] == self.task_filter]
        signature = (self.task_filter, tuple(
            (job["id"], job["status"], job["stage"], job["progress"],
             job["created_at"], job["error_code"], job["error_message"],
             job["model_name"], job["output_path"], job["cancel_requested"],
             job["translate_chart_table"], job["translate_algorithms"],
             job["translate_references"]) for job in visible))
        if not force and signature == self._task_signature:
            return
        self._task_signature = signature
        self._visible_job_ids = [job["id"] for job in visible]
        scroll_bar = self.task_scroll.verticalScrollBar()
        scroll_value = scroll_bar.value()
        old = self.task_scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        container = QWidget()
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(12)
        if visible:
            for job in visible:
                container_layout.addWidget(self._make_task_card(job))
        else:
            empty = QLabel("该状态下没有任务" if self.task_filter != "all"
                           else "还没有任务，先到“新建任务”添加 PDF。")
            empty.setObjectName("emptyState")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(240)
            container_layout.addWidget(empty)
        container_layout.addStretch()
        self.task_scroll.setWidget(container)
        if self.task_filter == "all":
            self.task_count_label.setText(f"{len(all_jobs)} 个任务")
        else:
            self.task_count_label.setText(
                f"显示 {len(visible)} / {len(all_jobs)} 个任务")
        QTimer.singleShot(
            0, lambda: self.task_scroll.verticalScrollBar().setValue(scroll_value))

    def _make_task_card(self, job):
        card = QFrame()
        card.setObjectName("card")
        row = QHBoxLayout(card)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(6)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        title = QLabel(job["original_filename"])
        title.setObjectName("taskTitle")
        status_text = STATUS_TEXT.get(job["status"], job["status"])
        if job["status"] == "running" and job["cancel_requested"]:
            status_text += "（取消中）"
        badge = QLabel(status_text)
        badge.setObjectName("statusBadge")
        badge.setProperty("state", job["status"])
        title_row.addWidget(title)
        title_row.addWidget(badge)
        title_row.addStretch()
        left.addLayout(title_row)
        meta_bits = [_fmt_time(job["created_at"])]
        if job["model_name"]:
            meta_bits.append(job["model_name"])
        meta = QLabel(" · ".join(meta_bits))
        meta.setObjectName("taskMeta")
        left.addWidget(meta)
        if job["status"] in ("queued", "running"):
            stage = STAGE_TEXT.get(job["stage"], job["stage"] or "")
            progress = job["progress"]
            stage_text = f"阶段：{stage}"
            if progress is not None:
                stage_text += f" · 进度 {progress:.0f}%"
            stage_label = QLabel(stage_text)
            stage_label.setObjectName("taskMeta")
            left.addWidget(stage_label)
            if progress is not None:
                bar = QProgressBar()
                bar.setRange(0, 100)
                bar.setValue(int(round(progress)))
                bar.setTextVisible(False)
                bar.setMaximumWidth(320)
                left.addWidget(bar)
        options = QLabel(
            f"图表：{_option_label(job['translate_chart_table'])}　"
            f"算法：{_option_label(job['translate_algorithms'])}　"
            f"参考文献：{_option_label(job['translate_references'])}")
        options.setObjectName("taskMeta")
        left.addWidget(options)
        if job["error_code"] and job["status"] in ("failed", "interrupted"):
            error = QLabel(
                f"[{job['error_code']}] {job['error_message'] or ''}")
            error.setObjectName("taskError")
            error.setWordWrap(True)
            left.addWidget(error)
        row.addLayout(left, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        download_btn = QPushButton("下载双语 PDF")
        download_btn.setProperty("role", "primary")
        download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        output_path = job["output_path"] or ""
        download_btn.setEnabled(
            job["status"] == "succeeded" and bool(output_path)
            and Path(output_path).is_file())
        download_btn.clicked.connect(
            lambda checked=False, jid=job["id"]: self._download_job(jid))
        actions.addWidget(download_btn)
        if job["status"] in ("queued", "running") and not job["cancel_requested"]:
            cancel_btn = QPushButton("取消")
            cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            cancel_btn.clicked.connect(
                lambda checked=False, jid=job["id"]: self._cancel_job(jid))
            actions.addWidget(cancel_btn)
        if job["status"] in ("failed", "interrupted"):
            retry_btn = QPushButton("重试")
            retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            retry_btn.clicked.connect(
                lambda checked=False, jid=job["id"]: self._retry_job(jid))
            actions.addWidget(retry_btn)
        delete_btn = QPushButton("删除任务")
        delete_btn.setProperty("role", "danger")
        delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        delete_btn.setEnabled(job["status"] != "running")
        delete_btn.clicked.connect(
            lambda checked=False, jid=job["id"]: self._delete_job(jid))
        actions.addWidget(delete_btn)
        row.addLayout(actions)
        return card

    def _download_job(self, job_id):
        job = job_service.get_job(job_id)
        if not job or not job["output_path"]:
            return
        source = Path(job["output_path"])
        if not source.is_file():
            ConfirmDialog.show_error(self, "下载失败", "成品文件不存在")
            return
        default_name = Path(job["original_filename"]).stem + "_dual.pdf"
        dest, _ = QFileDialog.getSaveFileName(
            self, "保存双语 PDF", default_name, "PDF 文件 (*.pdf)")
        if not dest:
            return
        try:
            shutil.copyfile(source, dest)
        except OSError as e:
            ConfirmDialog.show_error(self, "保存失败", str(e))

    def _cancel_job(self, job_id):
        try:
            job_service.cancel_job(job_id)
        except Exception as e:
            ConfirmDialog.show_error(self, "取消失败", str(e))
            return
        self._refresh_tasks(force=True)

    def _retry_job(self, job_id):
        try:
            job_service.retry_job(job_id)
        except Exception as e:
            ConfirmDialog.show_error(self, "重试失败", str(e))
            return
        if self.worker_manager is not None:
            try:
                self.worker_manager.ensure_started()
            except Exception as e:
                ConfirmDialog.show_error(self, "worker 启动失败", str(e))
        self._refresh_tasks(force=True)

    def _delete_job(self, job_id):
        if not ConfirmDialog.ask(
                self, "确认删除",
                "确定删除该任务？任务记录和任务目录会被清理，output 中的成品副本会保留。",
                "删除任务"):
            return
        try:
            job_service.delete_job(job_id)
        except Exception as e:
            ConfirmDialog.show_error(self, "删除失败", str(e))
            return
        self._refresh_tasks(force=True)

    def _refresh_settings(self):
        try:
            settings = get_settings()
        except Exception as e:
            self.settings_status.setText(f"读取设置失败: {e}")
            return
        self.base_url_edit.setText(settings["base_url"] or "")
        saved_model = settings["model"] or ""
        if saved_model:
            index = self.model_combo.findText(saved_model)
            if index < 0:
                self.model_combo.addItem(saved_model)
                index = self.model_combo.findText(saved_model)
            self.model_combo.setCurrentIndex(index)
        else:
            self.model_combo.setCurrentIndex(-1)
            self.model_combo.setCurrentText("")
        if settings["api_key_configured"]:
            self.api_key_edit.setPlaceholderText("已配置（留空保持不变）")
            self.key_state_label.setText("API Key 已配置")
        else:
            self.api_key_edit.setPlaceholderText("请输入 API Key")
            self.key_state_label.setText("API Key 未配置")
        self.config_url_value.setText(settings["base_url"] or "未配置")
        self.config_model_value.setText(settings["model"] or "未配置")
        self.config_key_value.setText(
            "已配置" if settings["api_key_configured"] else "未配置")
        self.default_chart_cb.setChecked(settings["default_translate_chart_table"])
        self.default_algorithm_cb.setChecked(settings["default_translate_algorithms"])
        self.default_references_cb.setChecked(settings["default_translate_references"])
        self.chart_cb.setChecked(settings["default_translate_chart_table"])
        self.algorithm_cb.setChecked(settings["default_translate_algorithms"])
        self.references_cb.setChecked(settings["default_translate_references"])

    def _save_settings(self):
        api_key = self.api_key_edit.text() or None
        try:
            save_settings(
                self.base_url_edit.text().strip(),
                self.model_combo.currentText().strip(),
                api_key=api_key,
                translate_chart_table=self.default_chart_cb.isChecked(),
                translate_algorithms=self.default_algorithm_cb.isChecked(),
                translate_references=self.default_references_cb.isChecked(),
            )
        except AppError as e:
            self.settings_status.setText(f"保存失败: {e.code} {e.message}")
            return
        except Exception as e:
            self.settings_status.setText(f"保存失败: {e}")
            return
        self.api_key_edit.setText("")
        self._refresh_settings()
        self.settings_status.setText("已保存")

    def _fetch_models(self):
        if self._fetching_models:
            return
        base_url = self.base_url_edit.text().strip()
        if not base_url:
            self.settings_status.setText("请先填写 Base URL")
            return
        api_key = self.api_key_edit.text().strip()
        if not api_key:
            try:
                api_key = load_api_config().get("api_key") or ""
            except AppError:
                api_key = ""
        if not api_key:
            self.settings_status.setText("请先填写 API Key")
            return
        self._fetching_models = True
        self.fetch_models_btn.setEnabled(False)
        self.fetch_models_btn.setText("获取中…")
        self.settings_status.setText("正在获取模型…")
        bridge = _ModelFetchBridge(self)
        self._model_bridge = bridge
        bridge.done.connect(self._on_models_fetched)
        bridge.failed.connect(self._on_models_failed)

        def run():
            try:
                models = fetch_models(base_url, api_key)
            except AppError as e:
                message = f"{e.code}: {e.message}"
            except Exception as e:
                message = str(e)
            else:
                try:
                    bridge.done.emit(models)
                except RuntimeError:
                    pass
                return
            try:
                bridge.failed.emit(message)
            except RuntimeError:
                pass

        threading.Thread(target=run, daemon=True).start()

    def _on_models_fetched(self, models):
        self._fetching_models = False
        self.fetch_models_btn.setText("获取模型")
        self.fetch_models_btn.setEnabled(True)
        current = self.model_combo.currentText().strip()
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(models)
        if current and current in models:
            self.model_combo.setCurrentText(current)
        else:
            self.model_combo.setCurrentIndex(0)
        self.model_combo.blockSignals(False)
        self.settings_status.setText(
            f"已获取 {len(models)} 个模型，请选择后保存")

    def _on_models_failed(self, message):
        self._fetching_models = False
        self.fetch_models_btn.setText("获取模型")
        self.fetch_models_btn.setEnabled(True)
        self.settings_status.setText(f"获取模型失败: {message}")

    def _on_timer(self):
        self._refresh_tasks()

    def _toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _window_edges_at(self, global_pos):
        pos = self.mapFromGlobal(global_pos)
        margin = 6
        edges = Qt.Edge(0)
        if pos.x() <= margin:
            edges |= Qt.Edge.LeftEdge
        elif pos.x() >= self.width() - margin:
            edges |= Qt.Edge.RightEdge
        if pos.y() <= margin:
            edges |= Qt.Edge.TopEdge
        elif pos.y() >= self.height() - margin:
            edges |= Qt.Edge.BottomEdge
        return edges

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.LeftButton
                and isinstance(obj, QWidget) and obj.window() is self):
            edges = self._window_edges_at(event.globalPosition().toPoint())
            if edges:
                handle = self.windowHandle()
                if handle is not None and handle.startSystemResize(edges):
                    return True
        return super().eventFilter(obj, event)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange:
            if getattr(self, "title_bar", None) is not None:
                self.title_bar.set_maximized(self.isMaximized())
        super().changeEvent(event)

    def closeEvent(self, event):
        self.timer.stop()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        if self.worker_manager is not None:
            self.worker_manager.stop()
        super().closeEvent(event)
