import os
import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QIcon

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


def _icona() -> QIcon:
    icon = QIcon.fromTheme("forkpy")
    if not icon.isNull():
        return icon
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidati = ["/usr/share/icons/hicolor/256x256/apps/forkpy.png",
                 os.path.join(base, "packaging", "icons", "256.png")]
    icon = QIcon()
    for path in candidati:
        if os.path.exists(path):
            for size in (16, 22, 24, 32, 48, 64, 128, 256, 512):
                alt = path.replace("256x256", f"{size}x{size}").replace("256.png",
                                                                        f"{size}.png")
                if os.path.exists(alt):
                    icon.addFile(alt)
            break
    return icon


def main():
    os.environ.setdefault("QT_QPA_PLATFORMTHEME", "")
    app = QApplication(sys.argv)
    app.setApplicationName("ForkPy")
    app.setApplicationDisplayName("ForkPy")
    _keep = _load_translations(app)
    icon = _icona()
    if not icon.isNull():
        app.setWindowIcon(icon)
    f = app.font()
    f.setPointSize(max(f.pointSize(), 10))
    app.setFont(f)
    repo = sys.argv[1] if len(sys.argv) > 1 else None
    win = MainWindow(repo)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
