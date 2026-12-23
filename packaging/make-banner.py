"""Crea le immagini di presentazione 1280x640 (icona, nome, descrizione, schermata).

Uso:
    .venv/bin/python packaging/make-banner.py          -> docs/banner.png (italiano)
    .venv/bin/python packaging/make-banner.py en       -> docs/banner-en.png (inglese)
    .venv/bin/python packaging/make-banner.py tutte    -> entrambe
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import (QGuiApplication, QImage, QPainter, QPainterPath, QColor,
                           QLinearGradient, QRadialGradient, QPen, QBrush, QFont,
                           QFontDatabase)
from PySide6.QtCore import Qt, QPointF, QRectF

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1280, 640
BLU, VERDE, AMBRA = "#4aa3df", "#6bbf59", "#e0a33a"

TESTI = {
    "it": {
        "file": "docs/banner.png",
        "sottotitolo": "Client git grafico per Linux, in stile Fork:\n"
                       "il grafo, il diff e il commit a portata di clic.",
        "voci": ["Grafo a corsie colorate, branch e tag",
                 "Stage, commit, merge, rebase, stash",
                 "Clona da GitHub e cambia repository al volo",
                 "Pacchetto .deb autonomo: niente pip"],
        "piede": "Python + PySide6 (Qt 6)   \u00b7   licenza MIT   \u00b7   Debian / Ubuntu",
    },
    "en": {
        "file": "docs/banner-en.png",
        "sottotitolo": "A graphical git client for Linux, Fork-style:\n"
                       "the commit graph, diffs and commits, one click away.",
        "voci": ["Colour-coded commit graph, branches and tags",
                 "Stage, commit, merge, rebase, stash",
                 "Clone from GitHub, switch repository in one click",
                 "Self-contained .deb package: no pip needed"],
        "piede": "Python + PySide6 (Qt 6)   \u00b7   MIT licence   \u00b7   Debian / Ubuntu",
    },
}


def famiglia():
    disponibili = set(QFontDatabase.families())
    for nome in ("Ubuntu", "Noto Sans", "DejaVu Sans", "Liberation Sans"):
        if nome in disponibili:
            return nome
    return QFontDatabase.systemFont(QFontDatabase.GeneralFont).family()


def ombra(p, rect: QRectF, raggio=14, passi=14):
    for i in range(passi, 0, -1):
        c = QColor(0, 0, 0, int(70 / passi))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(c))
        r = rect.adjusted(-i, -i + 4, i, i + 4)
        p.drawRoundedRect(r, raggio + i, raggio + i)


def disegna(lingua: str, fam: str) -> str:
    t = TESTI[lingua]
    img = QImage(W, H, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)

    g = QLinearGradient(0, 0, W, H)
    g.setColorAt(0, QColor("#232832"))
    g.setColorAt(0.55, QColor("#171b21"))
    g.setColorAt(1, QColor("#0e1114"))
    p.fillRect(0, 0, W, H, QBrush(g))

    halo = QRadialGradient(QPointF(170, 240), 420)
    halo.setColorAt(0, QColor(74, 163, 223, 46))
    halo.setColorAt(1, QColor(74, 163, 223, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(halo))
    p.drawRect(0, 0, W, H)

    # grafo decorativo sullo sfondo
    p.setBrush(Qt.NoBrush)
    for i, (x, col) in enumerate(((-30, BLU), (6, VERDE), (42, AMBRA))):
        c = QColor(col)
        c.setAlpha(20)
        p.setPen(QPen(c, 3))
        path = QPainterPath(QPointF(x, H))
        path.cubicTo(QPointF(x, H - 220), QPointF(x + 150 + i * 40, H - 180),
                     QPointF(x + 150 + i * 40, -20))
        p.drawPath(path)

    icona = QImage(os.path.join(HERE, "packaging/icons/256.png"))
    p.drawImage(QRectF(74, 72, 108, 108), icona)

    p.setPen(QColor("#f2f5f8"))
    f = QFont(fam, 56)
    f.setWeight(QFont.Bold)
    p.setFont(f)
    p.drawText(QRectF(200, 70, 500, 80), Qt.AlignVCenter | Qt.AlignLeft, "ForkPy")

    f = QFont(fam, 17)
    p.setFont(f)
    p.setPen(QColor("#9fb0c0"))
    p.drawText(QRectF(76, 202, 580, 90), Qt.TextWordWrap | Qt.AlignTop,
               t["sottotitolo"])

    voci = list(zip(t["voci"], (BLU, VERDE, AMBRA, BLU)))
    y = 318
    f = QFont(fam, 15)
    p.setFont(f)
    for testo, col in voci:
        p.setBrush(QBrush(QColor(col)))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(86, y + 9), 5.5, 5.5)
        p.setPen(QColor("#d6dee6"))
        p.drawText(QRectF(106, y - 2, 480, 28), Qt.AlignVCenter | Qt.AlignLeft, testo)
        y += 42

    f = QFont(fam, 13)
    p.setFont(f)
    p.setPen(QColor("#73808c"))
    p.drawText(QRectF(76, 520, 580, 30), Qt.AlignVCenter | Qt.AlignLeft, t["piede"])

    # schermata
    shot = QImage(os.path.join(HERE, "docs/screenshot.png"))
    if not shot.isNull():
        dest = QRectF(650, 118, 580, 404)
        ombra(p, dest)
        # ingrandita e ritagliata sulla parte più riconoscibile: il grafo
        fattore = 0.95
        scaled = shot.scaled(int(shot.width() * fattore), int(shot.height() * fattore),
                             Qt.KeepAspectRatio, Qt.SmoothTransformation)
        path = QPainterPath()
        path.addRoundedRect(dest, 12, 12)
        p.save()
        p.setClipPath(path)
        p.drawImage(dest.topLeft(), scaled,
                    QRectF(168, 58, dest.width(), dest.height()))
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 46), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
    p.end()

    out = os.path.join(HERE, t["file"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out)
    return out


def main():
    import sys
    scelta = (sys.argv[1] if len(sys.argv) > 1 else "it").lower()
    lingue = ["it", "en"] if scelta in ("tutte", "all", "both") else [scelta]
    app = QGuiApplication([])
    fam = famiglia()
    for lingua in lingue:
        if lingua not in TESTI:
            raise SystemExit(f"lingua sconosciuta: {lingua} (usa it, en o tutte)")
        print("creato", disegna(lingua, fam))


if __name__ == "__main__":
    main()
