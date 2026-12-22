"""桌面界面的字体、图标与样式表。"""

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

ASSETS = Path(__file__).resolve().parent / "assets"
FONTS = ASSETS / "fonts"
APP_ICON = ASSETS / "app_icon.png"

STYLESHEET = """
QWidget {
    color: #243756;
    font-size: 13px;
}
QMainWindow {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #F2F8FF, stop:0.55 #F7FBFF, stop:1 #FFF8F3);
}
QFrame#content {
    background: transparent;
}
QFrame#titleBar {
    background: transparent;
    border: none;
}
QPushButton#windowButton, QPushButton#windowCloseButton {
    background: #FFFFFF;
    border: 1px solid #E1ECFA;
    border-radius: 10px;
    color: #5C7190;
    font-size: 16px;
    padding: 0;
}
QPushButton#windowButton:hover {
    background: #EAF3FF;
    border-color: #D7E6FA;
    color: #2F6FED;
}
QPushButton#windowButton:pressed {
    background: #DCEBFF;
}
QPushButton#windowCloseButton:hover {
    background: #FFE4EA;
    border-color: #FFD0DC;
    color: #D94363;
}
QPushButton#windowCloseButton:pressed {
    background: #FFD3DE;
}
QFrame#sidebar {
    background: #FFFFFF;
    border: 1px solid #DFEAFB;
    border-radius: 20px;
}
QLabel#brandTitle {
    color: #233754;
    font-size: 16px;
    font-weight: 600;
}
QPushButton#navButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
    color: #607895;
    font-size: 14px;
    margin: 2px 10px;
    padding: 10px 14px;
    text-align: left;
}
QPushButton#navButton:hover {
    background: #F2F8FF;
    color: #2F6FED;
}
QPushButton#navButton:checked {
    background: #EAF3FF;
    color: #2F6FED;
    font-weight: 600;
}
QPushButton#navButton:focus {
    border: 1.5px solid #A9CCFF;
}
QLabel#pageTitle {
    color: #1E3454;
    font-size: 24px;
    font-weight: 700;
}
QLabel#pageSubtitle {
    color: #8396B0;
    font-size: 13px;
}
QFrame#card {
    background: #FFFFFF;
    border: 1px solid #E1ECFA;
    border-radius: 18px;
}
QFrame#dropZone {
    background: #FFFFFF;
    border: 2px dashed #B8D5FF;
    border-radius: 20px;
}
QFrame#dropZone[dragActive="true"] {
    background: #F1F8FF;
    border: 2px solid #7FB2FF;
}
QLabel#pdfBadge {
    background: #FFF0E3;
    color: #FF8A4C;
    border-radius: 14px;
    font-size: 15px;
    font-weight: 700;
}
QLabel#dropTitle {
    color: #1E3454;
    font-size: 17px;
    font-weight: 600;
}
QLabel#dropSub {
    color: #8396B0;
    font-size: 12px;
}
QLabel#sectionTitle {
    color: #1E3454;
    font-size: 15px;
    font-weight: 600;
}
QLabel#hint {
    color: #8396B0;
    font-size: 12px;
}
QLabel#fieldLabel {
    color: #7E93AE;
    font-size: 12px;
}
QLabel#detailTitle {
    color: #1E3454;
    font-size: 20px;
    font-weight: 700;
}
QLabel#detailValue {
    color: #243756;
    font-size: 13px;
}
QLabel#taskTitle {
    color: #1E3454;
    font-size: 15px;
    font-weight: 600;
}
QLabel#taskMeta {
    color: #8396B0;
    font-size: 12px;
}
QLabel#taskError {
    color: #D14868;
    font-size: 12px;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QFrame#configStrip {
    background: #FFFFFF;
    border: 1px solid #E1ECFA;
    border-radius: 14px;
}
QLabel#configKey {
    color: #8798B0;
    font-size: 11px;
}
QLabel#configVal {
    color: #1E3454;
    font-size: 13px;
    font-weight: 600;
}
QFrame#errorBox {
    background: #FFF1F4;
    border: 1px solid #FFD9E2;
    border-radius: 12px;
}
QLabel#errorText {
    color: #D14868;
    font-size: 12px;
}
QPushButton {
    background: #FFFFFF;
    border: 1px solid #CFE0F5;
    border-radius: 12px;
    color: #2B4566;
    font-size: 13px;
    padding: 8px 16px;
}
QPushButton:hover {
    background: #F5FAFF;
    border-color: #9CC4FF;
}
QPushButton:focus {
    border: 1.5px solid #4F8DFF;
}
QPushButton:disabled {
    background: #F4F8FD;
    border-color: #E4EDF8;
    color: #AAB9CC;
}
QPushButton[role="primary"] {
    background: #4F8DFF;
    border: 1px solid #4F8DFF;
    color: #FFFFFF;
    font-weight: 600;
    padding: 10px 22px;
}
QPushButton[role="primary"]:hover {
    background: #3B7DF5;
    border-color: #3B7DF5;
}
QPushButton[role="primary"]:focus {
    border: 1.5px solid #1F5EDB;
}
QPushButton[role="primary"]:disabled {
    background: #BBD7FF;
    border-color: #BBD7FF;
    color: #FFFFFF;
}
QPushButton[role="danger"] {
    background: transparent;
    border: 1px solid transparent;
    color: #E05A77;
}
QPushButton[role="danger"]:hover {
    background: #FFF0F4;
    border-color: #FFD6E1;
}
QPushButton[role="danger"]:disabled {
    background: transparent;
    border-color: transparent;
    color: #D8BFC6;
}
QPushButton#filterButton {
    background: #FFFFFF;
    border: 1px solid #D7E6FA;
    border-radius: 14px;
    color: #6E84A3;
    font-size: 12px;
    padding: 6px 14px;
}
QPushButton#filterButton:hover {
    background: #F4F9FF;
    border-color: #A7C8FF;
    color: #2F6FED;
}
QPushButton#filterButton:checked {
    background: #EAF3FF;
    border: 1px solid #A7C8FF;
    color: #2F6FED;
    font-weight: 600;
}
QPushButton#filterButton:focus {
    border: 1.5px solid #7FB2FF;
}
QLineEdit {
    background: #FFFFFF;
    border: 1px solid #CFE0F5;
    border-radius: 12px;
    color: #243756;
    padding: 9px 12px;
    selection-background-color: #DCEBFF;
}
QLineEdit:focus {
    border: 1.5px solid #4F8DFF;
}
QComboBox {
    background: #FFFFFF;
    border: 1px solid #CFE0F5;
    border-radius: 12px;
    color: #243756;
    padding: 8px 12px;
}
QComboBox:focus {
    border: 1.5px solid #4F8DFF;
}
QComboBox:disabled {
    background: #F4F8FD;
    color: #AAB9CC;
}
QComboBox::drop-down {
    border: none;
    width: 30px;
}
QComboBox::down-arrow {
    image: url(__ASSETS__/arrow_down.png);
    width: 12px;
    height: 12px;
}
QComboBox QAbstractItemView {
    background: #FFFFFF;
    border: 1px solid #DFEAFB;
    border-radius: 10px;
    color: #243756;
    outline: none;
    padding: 6px;
    selection-background-color: #EAF3FF;
    selection-color: #2F6FED;
}
QComboBox QLineEdit {
    background: transparent;
    border: none;
    padding: 0;
}
QComboBox QLineEdit:focus {
    border: none;
}
QCheckBox {
    spacing: 10px;
    color: #243756;
    font-size: 13px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 1.5px solid #BBD0EA;
    border-radius: 6px;
    background: #FFFFFF;
}
QCheckBox::indicator:hover {
    border-color: #4F8DFF;
}
QCheckBox::indicator:checked {
    background: #4F8DFF;
    border-color: #4F8DFF;
    image: url(__ASSETS__/check.png);
}
QLabel#optionDesc {
    color: #8396B0;
    font-size: 12px;
    padding-left: 28px;
}
QFrame#line {
    background: #EDF4FC;
    max-height: 1px;
    border: none;
}
QLabel#statusBadge {
    border-radius: 12px;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 12px;
}
QLabel#statusBadge[state="running"] {
    background: #E6F1FF;
    color: #2F6FED;
}
QLabel#statusBadge[state="succeeded"] {
    background: #E3F8EE;
    color: #12805C;
}
QLabel#statusBadge[state="failed"] {
    background: #FFE9EF;
    color: #D44A6A;
}
QLabel#statusBadge[state="queued"] {
    background: #FFF3DA;
    color: #B87900;
}
QLabel#statusBadge[state="cancelled"] {
    background: #EEF3FA;
    color: #7A8BA6;
}
QLabel#statusBadge[state="interrupted"] {
    background: #FFF1DD;
    color: #B87212;
}
QLabel#statusBadge[state="none"] {
    background: transparent;
    color: #8396B0;
}
QFrame#dialogCard {
    background: #FFFFFF;
    border: 1px solid #DFEAFA;
    border-radius: 18px;
}
QLabel#dialogIcon {
    background: #FFE6EC;
    color: #E05A77;
    border-radius: 18px;
    font-size: 20px;
    font-weight: 700;
}
QLabel#dialogTitle {
    color: #1E3454;
    font-size: 16px;
    font-weight: 600;
}
QLabel#dialogText {
    color: #5F7695;
    font-size: 13px;
}
QPushButton[role="dangerSolid"] {
    background: #F06A8A;
    border: 1px solid #F06A8A;
    color: #FFFFFF;
    font-weight: 600;
    padding: 10px 20px;
}
QPushButton[role="dangerSolid"]:hover {
    background: #E25579;
    border-color: #E25579;
}
QPushButton[role="dangerSolid"]:disabled {
    background: #F7C7D3;
    border-color: #F7C7D3;
    color: #FFFFFF;
}
QProgressBar {
    background: #E8F2FF;
    border: none;
    border-radius: 5px;
    max-height: 10px;
    min-height: 10px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #59A7FF, stop:1 #7B88FF);
    border-radius: 5px;
}
QTableWidget {
    background: #FFFFFF;
    alternate-background-color: #FBFDFF;
    border: 1px solid #E1ECFA;
    border-radius: 16px;
    gridline-color: transparent;
    outline: none;
    selection-background-color: #E7F1FF;
    selection-color: #1E3454;
}
QHeaderView::section {
    background: #F4F9FF;
    color: #7388A5;
    border: none;
    border-bottom: 1px solid #E1ECFA;
    font-size: 12px;
    font-weight: 600;
    padding: 10px 12px;
}
QHeaderView::section:first {
    border-top-left-radius: 14px;
}
QHeaderView::section:last {
    border-top-right-radius: 14px;
}
QTableWidget::item {
    border-bottom: 1px solid #F0F5FC;
    padding: 6px 12px;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 2px;
}
QScrollBar::handle:vertical {
    background: #C9DFF8;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px 4px;
}
QScrollBar::handle:horizontal {
    background: #C9DFF8;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
QLabel#emptyState {
    color: #8396B0;
    font-size: 13px;
}
"""


def stylesheet():
    return STYLESHEET.replace("__ASSETS__", ASSETS.as_posix())


# 功能：加载随应用打包的 Maple Mono 字体；输入：无；输出：加载到的字体族名集合。
def load_ui_fonts():
    families = set()
    for name in ("MapleMono-NF-CN-Regular.ttf",
                 "MapleMono-NF-CN-Bold.ttf"):
        path = FONTS / name
        if not path.is_file():
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            families.update(QFontDatabase.applicationFontFamilies(font_id))
    return families


# 功能：设置应用默认字体；输入：QApplication；输出：无。
def apply_app_font(app):
    families = load_ui_fonts()
    font = QFont()
    if "Maple Mono NF CN" in families:
        font.setFamilies([
            "Maple Mono NF CN", "Microsoft YaHei UI", "Noto Sans CJK SC",
            "Ubuntu", "DejaVu Sans",
        ])
    else:
        font.setFamilies([
            "Microsoft YaHei UI", "Noto Sans CJK SC", "Ubuntu", "DejaVu Sans",
        ])
    font.setPointSize(10)
    app.setFont(font)
