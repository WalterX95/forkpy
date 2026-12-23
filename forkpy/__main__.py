import os
import sys

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont

from .mainwindow import MainWindow


def main():
    os.environ.setdefault("QT_QPA_PLATFORMTHEME", "")
    app = QApplication(sys.argv)
    app.setApplicationName("ForkPy")
    app.setApplicationDisplayName("ForkPy")
    f = app.font()
    f.setPointSize(max(f.pointSize(), 10))
    app.setFont(f)
    repo = sys.argv[1] if len(sys.argv) > 1 else None
    win = MainWindow(repo)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
