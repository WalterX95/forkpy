import os
import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont

from .mainwindow import MainWindow


def _load_translations(app) -> list:
    """Traduce i pulsanti standard di Qt (Annulla, Chiudi, Sì/No...)."""
    keep = []
    path = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
    for name in ("qtbase", "qt"):
        tr = QTranslator(app)
        if tr.load(QLocale.system(), name, "_", path) or tr.load(f"{name}_it", path):
            app.installTranslator(tr)
            keep.append(tr)
    return keep


def main():
    os.environ.setdefault("QT_QPA_PLATFORMTHEME", "")
    app = QApplication(sys.argv)
    app.setApplicationName("ForkPy")
    app.setApplicationDisplayName("ForkPy")
    _keep = _load_translations(app)
    f = app.font()
    f.setPointSize(max(f.pointSize(), 10))
    app.setFont(f)
    repo = sys.argv[1] if len(sys.argv) > 1 else None
    win = MainWindow(repo)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
