"""Widget riusabili: vista diff, modello/delegate del grafo, dialog operazioni."""
from __future__ import annotations

import datetime as _dt
from typing import List, Optional

from PySide6.QtCore import (QAbstractTableModel, QModelIndex, QObject, QRect, QRunnable,
                            QSize, Qt, QThreadPool, QTimer, Signal, QPointF)
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QPainter, QPainterPath,
                           QPen, QSyntaxHighlighter, QTextCharFormat, QTextOption)
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
                               QPlainTextEdit, QProgressBar, QPushButton, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

from . import gitlib
from .graph import RowGraph, lane_color


def mono_font(size: int = 12) -> QFont:
    f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    f.setPointSize(size)
    return f


def human_date(ts: int) -> str:
    if not ts:
        return ""
    d = _dt.datetime.fromtimestamp(ts)
    today = _dt.date.today()
    if d.date() == today:
        return "oggi " + d.strftime("%H:%M")
    if d.date() == today - _dt.timedelta(days=1):
        return "ieri " + d.strftime("%H:%M")
    if d.year == today.year:
        return d.strftime("%d %b %H:%M")
    return d.strftime("%d/%m/%Y %H:%M")


# --------------------------------------------------------------------- thread

class TaskSignals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Task(QRunnable):
    """Esegue una funzione in un thread del pool."""

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = TaskSignals()

    def run(self):
        try:
            res = self.fn(*self.args, **self.kwargs)
        except Exception as exc:                       # noqa: BLE001
            self.signals.failed.emit(str(exc))
        else:
            self.signals.done.emit(res)


def submit(fn, on_done=None, on_fail=None, *args, **kwargs):
    t = Task(fn, *args, **kwargs)
    if on_done:
        t.signals.done.connect(on_done)
    if on_fail:
        t.signals.failed.connect(on_fail)
    QThreadPool.globalInstance().start(t)
    return t


# --------------------------------------------------------------------- diff

class DiffHighlighter(QSyntaxHighlighter):
    def __init__(self, doc, colors):
        super().__init__(doc)
        self.c = colors
        self.f_add = self._fmt(colors["addText"], colors["add"])
        self.f_del = self._fmt(colors["delText"], colors["del"])
        self.f_hunk = self._fmt(colors["hunkText"], colors["hunk"], bold=True)
        self.f_head = self._fmt(colors["dim"], None, bold=True)

    @staticmethod
    def _fmt(fg, bg, bold=False):
        f = QTextCharFormat()
        f.setForeground(QBrush(QColor(fg)))
        if bg:
            f.setBackground(QBrush(QColor(bg)))
        if bold:
            f.setFontWeight(QFont.DemiBold)
        return f

    def highlightBlock(self, text: str):
        if not text:
            return
        if text.startswith("@@"):
            self.setFormat(0, len(text), self.f_hunk)
        elif text.startswith(("diff --git", "index ", "--- ", "+++ ", "new file",
                              "deleted file", "similarity", "rename ", "old mode",
                              "new mode", "Binary files")):
            self.setFormat(0, len(text), self.f_head)
        elif text.startswith("+"):
            self.setFormat(0, len(text), self.f_add)
        elif text.startswith("-"):
            self.setFormat(0, len(text), self.f_del)


class DiffView(QPlainTextEdit):
    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFont(mono_font(11))
        self.setWordWrapMode(QTextOption.NoWrap)
        self.setFrameShape(QPlainTextEdit.NoFrame)
        self.setPlaceholderText("Seleziona un file per vederne le differenze")
        self.hl = DiffHighlighter(self.document(), colors)
        self.setTabStopDistance(32)

    def show_diff(self, text: str):
        if len(text) > 900_000:
            text = text[:900_000] + "\n\n[... diff troncato ...]"
        self.setPlainText(text)
        self.verticalScrollBar().setValue(0)


# --------------------------------------------------------------------- commit model

COL_GRAPH, COL_AUTHOR, COL_DATE, COL_SHA = range(4)


class CommitModel(QAbstractTableModel):
    headers = ["Descrizione", "Autore", "Data", "Commit"]

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self.rows: List[object] = []
        self.graphs: List[RowGraph] = []
        self.colors = colors
        self.head_sha = ""

    def set_data(self, rows, graphs, head_sha=""):
        self.beginResetModel()
        self.rows, self.graphs, self.head_sha = rows, graphs, head_sha
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 4

    def commit(self, row: int):
        if 0 <= row < len(self.rows):
            return self.rows[row]
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.headers[section]
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        c = self.rows[index.row()]
        col = index.column()
        if role == Qt.DisplayRole:
            if col == COL_GRAPH:
                return c.subject
            if col == COL_AUTHOR:
                return c.author
            if col == COL_DATE:
                return human_date(c.timestamp)
            if col == COL_SHA:
                return c.short
            return None
        if role == Qt.ForegroundRole and col in (COL_AUTHOR, COL_DATE, COL_SHA):
            return QBrush(QColor(self.colors["dim"]))
        if role == Qt.FontRole and col == COL_SHA:
            return mono_font(10)
        if role == Qt.ToolTipRole:
            if c.sha is None:
                return "Modifiche non committate nella copia di lavoro"
            body = (c.body or "").strip()
            return f"{c.subject}\n\n{body}\n\n{c.sha}\n{c.author} <{c.email}>" if body \
                else f"{c.subject}\n\n{c.sha}\n{c.author} <{c.email}>"
        return None


REF_STYLES = {
    "head": ("#2f6fb5", "#ffffff"),
    "local": ("#3b6ea5", "#ffffff"),
    "remote": ("#6b6f78", "#ffffff"),
    "tag": ("#a07a2a", "#ffffff"),
    "stash": ("#7a4fa0", "#ffffff"),
}


def classify_ref(ref: str):
    r = ref.strip()
    if r.startswith("HEAD -> "):
        return "head", r[8:]
    if r == "HEAD":
        return "head", "HEAD"
    if r.startswith("tag: "):
        return "tag", r[5:]
    if r.startswith("refs/stash"):
        return "stash", "stash"
    if "/" in r and not r.startswith("refs/"):
        return "remote", r
    return "local", r


class GraphDelegate(QStyledItemDelegate):
    LANE_W = 14
    DOT_R = 4

    def __init__(self, model: CommitModel, colors, parent=None):
        super().__init__(parent)
        self.model = model
        self.colors = colors
        self.graph_cols = 1

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 25)

    def paint(self, painter: QPainter, option, index):
        if index.column() != COL_GRAPH:
            super().paint(painter, option, index)
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect: QRect = option.rect
        selected = bool(option.state & QStyle.State_Selected)
        if selected:
            painter.fillRect(rect, QColor(self.colors["sel"]))
        elif option.state & QStyle.State_MouseOver:
            painter.fillRect(rect, QColor(self.colors["hover"]))

        row = index.row()
        g = self.model.graphs[row] if row < len(self.model.graphs) else None
        commit = self.model.rows[row]
        top, bottom = rect.top(), rect.bottom() + 1
        cy = rect.center().y() + 1

        def lx(lane: int) -> float:
            return rect.left() + 8 + lane * self.LANE_W + self.LANE_W / 2

        if g is not None:
            pen_w = 1.8
            for lane in g.through:
                painter.setPen(QPen(QColor(lane_color(lane)), pen_w))
                painter.drawLine(QPointF(lx(lane), top), QPointF(lx(lane), bottom))
            for lane in g.incoming:
                col = QColor(lane_color(lane))
                painter.setPen(QPen(col, pen_w))
                if lane == g.node_lane:
                    painter.drawLine(QPointF(lx(lane), top), QPointF(lx(lane), cy))
                else:
                    path = QPainterPath(QPointF(lx(lane), top))
                    path.cubicTo(QPointF(lx(lane), cy - (cy - top) * 0.35),
                                 QPointF(lx(g.node_lane), top + (cy - top) * 0.45),
                                 QPointF(lx(g.node_lane), cy))
                    painter.drawPath(path)
            for lane, first in g.outgoing:
                col = QColor(lane_color(lane))
                painter.setPen(QPen(col, pen_w))
                if lane == g.node_lane:
                    painter.drawLine(QPointF(lx(lane), cy), QPointF(lx(lane), bottom))
                else:
                    path = QPainterPath(QPointF(lx(g.node_lane), cy))
                    path.cubicTo(QPointF(lx(g.node_lane), cy + (bottom - cy) * 0.45),
                                 QPointF(lx(lane), bottom - (bottom - cy) * 0.35),
                                 QPointF(lx(lane), bottom))
                    painter.drawPath(path)

            # nodo
            x = lx(g.node_lane)
            node_col = QColor(lane_color(g.node_lane))
            if commit.sha is None:
                painter.setPen(QPen(node_col, 1.8))
                painter.setBrush(QBrush(QColor(self.colors["bg"])))
                r = self.DOT_R + 1
                painter.drawRect(QRect(int(x - r), int(cy - r), int(r * 2), int(r * 2)))
            elif commit.is_merge:
                painter.setPen(QPen(node_col, 1.8))
                painter.setBrush(QBrush(QColor(self.colors["bg"])))
                painter.drawEllipse(QPointF(x, cy), self.DOT_R, self.DOT_R)
            else:
                painter.setPen(QPen(node_col.darker(130), 1.4))
                painter.setBrush(QBrush(node_col))
                painter.drawEllipse(QPointF(x, cy), self.DOT_R, self.DOT_R)
            if commit.sha and commit.sha == self.model.head_sha:
                painter.setPen(QPen(QColor(self.colors["text"]), 1.4))
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(QPointF(x, cy), self.DOT_R + 3, self.DOT_R + 3)

        # testo e badge dei riferimenti
        x = rect.left() + 8 + self.graph_cols * self.LANE_W + 6
        fm = painter.fontMetrics()
        painter.setFont(option.font)
        if commit.refs:
            for ref in commit.refs:
                kind, name = classify_ref(ref)
                bg, fg = REF_STYLES.get(kind, REF_STYLES["local"])
                w = fm.horizontalAdvance(name) + 14
                if x + w > rect.right() - 40:
                    break
                badge = QRect(int(x), int(cy - fm.height() / 2 - 2),
                              int(w), int(fm.height() + 4))
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(QColor(bg)))
                painter.drawRoundedRect(badge, 7, 7)
                painter.setPen(QPen(QColor(fg)))
                painter.drawText(badge, Qt.AlignCenter, name)
                x += w + 5
        if selected:
            text_col = QColor(self.colors["selText"])
        elif commit.sha is None:
            text_col = QColor(self.colors["accent"])
        else:
            text_col = QColor(self.colors["text"])
        painter.setPen(QPen(text_col))
        avail = rect.right() - x - 6
        if avail > 20:
            elided = fm.elidedText(commit.subject, Qt.ElideRight, int(avail))
            painter.drawText(QRect(int(x), rect.top(), int(avail), rect.height()),
                             Qt.AlignVCenter | Qt.AlignLeft, elided)
        painter.restore()


# --------------------------------------------------------------------- dialog operazione

class OpDialog(QDialog):
    """Esegue un comando git mostrando l'output (fetch/pull/push/...)."""

    def __init__(self, repo: str, args: List[str], title: str, parent=None, colors=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(720, 400)
        self.repo, self.args = repo, args
        self.code: Optional[int] = None
        self.text: str = ""
        self.auto_close = True
        lay = QVBoxLayout(self)
        self.lbl = QLabel("git " + " ".join(args))
        self.lbl.setObjectName("dim")
        lay.addWidget(self.lbl)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        lay.addWidget(self.bar)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setFont(mono_font(11))
        lay.addWidget(self.out, 1)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Close)
        self.buttons.button(QDialogButtonBox.Close).setText("Chiudi")
        self.buttons.rejected.connect(self.reject)
        self.buttons.button(QDialogButtonBox.Close).setEnabled(False)
        lay.addWidget(self.buttons)
        submit(self._work, self._finished, self._failed)

    def reject(self):
        if self.buttons.button(QDialogButtonBox.Close).isEnabled():
            super().reject()

    def _work(self):
        return gitlib.run_full(self.repo, self.args)

    def _finished(self, res):
        code, text = res
        self.code = code
        self.text = text.strip()
        self.bar.setRange(0, 1)
        self.bar.setValue(1)
        self.out.setPlainText(self.text or ("Completato." if code == 0 else ""))
        if code == 0:
            self.lbl.setText("\u2713 Operazione completata")
            if self.auto_close:
                QTimer.singleShot(350, self.accept)
        else:
            self.lbl.setText(f"\u2717 git ha restituito il codice {code}")
        self.buttons.button(QDialogButtonBox.Close).setEnabled(True)
        self.buttons.button(QDialogButtonBox.Close).setFocus()

    def _failed(self, msg):
        self.code = -1
        self.bar.setRange(0, 1)
        self.out.setPlainText(msg)
        self.lbl.setText("\u2717 Errore")
        self.buttons.button(QDialogButtonBox.Close).setEnabled(True)
