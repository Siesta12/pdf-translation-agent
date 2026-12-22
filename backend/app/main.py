"""桌面应用入口；带 --worker 参数时以 worker 模式运行（供打包后的 exe 使用）。"""

import os
import sys
from multiprocessing import freeze_support

from app.worker_manager import WorkerManager


# 打包成无控制台 exe 后，sys.stdout/sys.stderr 可能是 None，先兜底
def _ensure_stdio():
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")


def main():
    _ensure_stdio()
    freeze_support()
    if "--worker" in sys.argv:
        from app import worker
        return worker.main([])

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from app.ui.main_window import MainWindow
    from app.ui.style import APP_ICON, apply_app_font, stylesheet

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(APP_ICON)))
    apply_app_font(app)
    app.setStyleSheet(stylesheet())
    manager = WorkerManager()
    try:
        manager.ensure_started()
    except Exception as e:
        print(f"worker 启动失败: {e}", file=sys.stderr)
    window = MainWindow(worker_manager=manager)
    window.show()
    code = app.exec()
    manager.stop()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
