"""Pannelli: dettaglio commit e area modifiche locali."""
from __future__ import annotations

import os
from typing import List, Optional

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QBrush, QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox,
                               QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout,
                               QWidget)

from . import dialogs, gitlib
from .gitlib import ChangedFile, STATUS_LABEL
from .widgets import DiffView, human_date, mono_font

STATUS_COLORS = {
    "M": "#e0a33a", "A": "#6bbf59", "D": "#e0603a", "R": "#4aa3df",
    "C": "#4aa3df", "U": "#d4607f", "?": "#8fa0b0", "T": "#c76bd4",
}


def file_item(f: ChangedFile) -> QListWidgetItem:
    it = QListWidgetItem(f"{f.status}   {f.display}")
    it.setForeground(QBrush(QColor(STATUS_COLORS.get(f.status, "#d8dce1"))))
    it.setData(Qt.UserRole, f)
    it.setToolTip(f"{STATUS_LABEL.get(f.status, f.status)} — {f.display}")
    it.setSizeHint(QSize(0, 22))
    return it


class CommitDetail(QWidget):
    """Intestazione del commit + elenco file + diff."""

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self.colors = colors
        self.repo: str = ""
        self.commit = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QWidget()
        head.setObjectName("detailHeader")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(12, 8, 12, 8)
        hl.setSpacing(2)
        self.subject = QLabel("")
        self.subject.setObjectName("title")
        self.subject.setWordWrap(True)
        self.meta = QLabel("")
        self.meta.setObjectName("dim")
        self.meta.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.body = QLabel("")
        self.body.setObjectName("dim")
        self.body.setWordWrap(True)
        self.body.setFont(mono_font(10))
        self.body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hl.addWidget(self.subject)
        hl.addWidget(self.meta)
        hl.addWidget(self.body)
        lay.addWidget(head)

        split = QSplitter(Qt.Horizontal)
        self.files = QListWidget()
        self.files.setAlternatingRowColors(True)
        self.files.setTextElideMode(Qt.ElideLeft)
        self.files.currentItemChanged.connect(self._file_selected)
        self.files.setContextMenuPolicy(Qt.CustomContextMenu)
        self.files.customContextMenuRequested.connect(self._file_menu)
        self.diff = DiffView(colors)
        split.addWidget(self.files)
        split.addWidget(self.diff)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([330, 900])
        lay.addWidget(split, 1)

    def clear(self):
        self.subject.setText("")
        self.meta.setText("")
        self.body.setText("")
        self.files.clear()
        self.diff.setPlainText("")

    def show_commit(self, repo: str, commit):
        self.repo, self.commit = repo, commit
        self.subject.setText(commit.subject)
        parents = " ".join(p[:8] for p in commit.parents) or "(nessuno)"
        self.meta.setText(
            f"{commit.author} <{commit.email}>   ·   {human_date(commit.timestamp)}"
            f"   ·   {commit.sha[:10]}   ·   genitori: {parents}")
        self.body.setText((commit.body or "").strip())
        self.files.clear()
        try:
            files = gitlib.commit_files(repo, commit.sha, commit.parents)
        except gitlib.GitError as exc:
            self.diff.show_diff(str(exc))
            return
        for f in files:
            self.files.addItem(file_item(f))
        n = len(files)
        self.files.insertItem(0, QListWidgetItem(""))
        hdr = self.files.item(0)
        hdr.setText(f"  {n} file modificati")
        hdr.setFlags(Qt.ItemIsEnabled)
        fnt = QFont()
        fnt.setBold(True)
        hdr.setFont(fnt)
        if n:
            self.files.setCurrentRow(1)
        else:
            self.diff.setPlainText("")

    def _file_selected(self, cur, _prev):
        if not cur or self.commit is None:
            return
        f = cur.data(Qt.UserRole)
        if not isinstance(f, ChangedFile):
            return
        self.diff.show_diff(gitlib.commit_diff(
            self.repo, self.commit.sha, self.commit.parents, f.path))

    def _file_menu(self, pos):
        it = self.files.itemAt(pos)
        if not it or not isinstance(it.data(Qt.UserRole), ChangedFile):
            return
        f = it.data(Qt.UserRole)
        menu = QMenu(self)
        a_copy = menu.addAction("Copia percorso")
        a_hist = menu.addAction("Cronologia del file...")
        act = menu.exec(self.files.mapToGlobal(pos))
        if act is a_copy:
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(f.path)
        elif act is a_hist:
            self.window().show_file_history(f.path)


class ChangesPanel(QWidget):
    """Area 'Modifiche locali': stage/unstage, scarta, commit."""

    changed = Signal()

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self.colors = colors
        self.repo = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(8, 8, 4, 8)
        ll.setSpacing(4)

        # --- non in stage
        row = QHBoxLayout()
        self.lbl_unstaged = QLabel("Modifiche non in stage")
        self.lbl_unstaged.setObjectName("title")
        row.addWidget(self.lbl_unstaged)
        row.addStretch(1)
        b_stage = QPushButton("Stage")
        b_stage_all = QPushButton("Stage tutto")
        b_discard = QPushButton("Scarta")
        for b in (b_stage, b_stage_all, b_discard):
            b.setFixedHeight(24)
            row.addWidget(b)
        ll.addLayout(row)
        self.unstaged = QListWidget()
        self.unstaged.setTextElideMode(Qt.ElideLeft)
        self.unstaged.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.unstaged.setAlternatingRowColors(True)
        ll.addWidget(self.unstaged, 1)

        # --- in stage
        row2 = QHBoxLayout()
        self.lbl_staged = QLabel("Modifiche in stage")
        self.lbl_staged.setObjectName("title")
        row2.addWidget(self.lbl_staged)
        row2.addStretch(1)
        b_unstage = QPushButton("Unstage")
        b_unstage_all = QPushButton("Unstage tutto")
        for b in (b_unstage, b_unstage_all):
            b.setFixedHeight(24)
            row2.addWidget(b)
        ll.addLayout(row2)
        self.staged = QListWidget()
        self.staged.setTextElideMode(Qt.ElideLeft)
        self.staged.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.staged.setAlternatingRowColors(True)
        ll.addWidget(self.staged, 1)

        # --- messaggio di commit
        self.msg = QPlainTextEdit()
        self.msg.setPlaceholderText("Messaggio del commit (Ctrl+Invio per confermare)")
        self.msg.setFixedHeight(84)
        ll.addWidget(self.msg)
        row3 = QHBoxLayout()
        self.chk_amend = QCheckBox("Correggi ultimo commit (amend)")
        self.chk_amend.toggled.connect(self._amend_toggled)
        row3.addWidget(self.chk_amend)
        row3.addStretch(1)
        self.btn_commit = QPushButton("Commit")
        self.btn_commit.setDefault(True)
        row3.addWidget(self.btn_commit)
        ll.addLayout(row3)

        self.diff = DiffView(colors)
        split.addWidget(left)
        split.addWidget(self.diff)
        split.setSizes([520, 760])
        lay.addWidget(split)

        b_stage.clicked.connect(lambda: self._stage(self._sel(self.unstaged)))
        b_stage_all.clicked.connect(self.stage_all)
        b_discard.clicked.connect(lambda: self._discard(self._sel(self.unstaged)))
        b_unstage.clicked.connect(lambda: self._unstage(self._sel(self.staged)))
        b_unstage_all.clicked.connect(self.unstage_all)
        self.btn_commit.clicked.connect(self.do_commit)
        self.unstaged.currentItemChanged.connect(
            lambda c, p: self._show(c, staged=False))
        self.staged.currentItemChanged.connect(
            lambda c, p: self._show(c, staged=True))
        self.unstaged.itemDoubleClicked.connect(lambda it: self._stage([it.data(Qt.UserRole)]))
        self.staged.itemDoubleClicked.connect(lambda it: self._unstage([it.data(Qt.UserRole)]))
        self.unstaged.setContextMenuPolicy(Qt.CustomContextMenu)
        self.unstaged.customContextMenuRequested.connect(self._menu_unstaged)
        self.staged.setContextMenuPolicy(Qt.CustomContextMenu)
        self.staged.customContextMenuRequested.connect(self._menu_staged)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.do_commit)
        QShortcut(QKeySequence("Ctrl+Enter"), self, activated=self.do_commit)

    # ------------------------------------------------------------- dati
    def refresh(self, repo: str):
        self.repo = repo
        keep_u = self.unstaged.currentRow()
        keep_s = self.staged.currentRow()
        try:
            staged, unstaged, conflicts = gitlib.status(repo)
        except gitlib.GitError as exc:
            self.diff.show_diff(str(exc))
            return
        self.unstaged.clear()
        self.staged.clear()
        for f in conflicts:
            self.unstaged.addItem(file_item(f))
        for f in unstaged:
            self.unstaged.addItem(file_item(f))
        for f in staged:
            self.staged.addItem(file_item(f))
        nu = len(unstaged) + len(conflicts)
        self.lbl_unstaged.setText(f"Modifiche non in stage ({nu})")
        self.lbl_staged.setText(f"Modifiche in stage ({len(staged)})")
        self.btn_commit.setEnabled(bool(staged) or self.chk_amend.isChecked())
        if 0 <= keep_u < self.unstaged.count():
            self.unstaged.setCurrentRow(keep_u)
        if 0 <= keep_s < self.staged.count():
            self.staged.setCurrentRow(keep_s)
        if not self.unstaged.count() and not self.staged.count():
            self.diff.setPlainText("")

    def _sel(self, lst: QListWidget) -> List[ChangedFile]:
        return [i.data(Qt.UserRole) for i in lst.selectedItems()
                if isinstance(i.data(Qt.UserRole), ChangedFile)]

    def _show(self, item, staged: bool):
        if not item:
            return
        f = item.data(Qt.UserRole)
        if not isinstance(f, ChangedFile):
            return
        if staged:
            self.staged.setCurrentItem(item)
        try:
            text = gitlib.worktree_diff(self.repo, f.path, staged=staged,
                                        untracked=(f.status == "?"))
        except gitlib.GitError as exc:
            text = str(exc)
        self.diff.show_diff(text or "(nessuna differenza testuale: file binario o solo permessi)")

    # ------------------------------------------------------------- azioni
    def _git(self, args, msg_err="Operazione non riuscita"):
        try:
            gitlib.run(self.repo, args)
            return True
        except gitlib.GitError as exc:
            QMessageBox.critical(self, msg_err, f"{exc.command()}\n\n{exc}")
            return False

    def _stage(self, files: List[ChangedFile]):
        if not files:
            return
        paths = [f.path for f in files]
        if self._git(["add", "--"] + paths):
            self.changed.emit()

    def stage_all(self):
        if self._git(["add", "-A"]):
            self.changed.emit()

    def _unstage(self, files: List[ChangedFile]):
        if not files:
            return
        paths = [f.path for f in files]
        if self._git(["restore", "--staged", "--"] + paths):
            self.changed.emit()

    def unstage_all(self):
        if self._git(["reset", "-q", "HEAD", "--"]):
            self.changed.emit()

    def _discard(self, files: List[ChangedFile]):
        if not files:
            return
        names = "\n".join(f.display for f in files[:12])
        extra = "" if len(files) <= 12 else f"\n... e altri {len(files) - 12}"
        if QMessageBox.question(
                self, "Scartare le modifiche?",
                f"Le modifiche di {len(files)} file verranno perse definitivamente:\n\n"
                f"{names}{extra}",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        tracked = [f.path for f in files if f.status != "?"]
        untracked = [f.path for f in files if f.status == "?"]
        ok = True
        if tracked:
            ok = self._git(["checkout", "--", *tracked], "Impossibile scartare")
        if untracked and ok:
            ok = self._git(["clean", "-fd", "--", *untracked], "Impossibile eliminare")
        if ok:
            self.changed.emit()

    def _amend_toggled(self, on: bool):
        if on and self.repo and not self.msg.toPlainText().strip():
            try:
                self.msg.setPlainText(gitlib.run(self.repo, ["log", "-1", "--pretty=%B"]).strip())
            except gitlib.GitError:
                pass
        self.btn_commit.setEnabled(on or self.staged.count() > 0)

    def do_commit(self):
        text = self.msg.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "Messaggio mancante",
                                    "Scrivi un messaggio per il commit.")
            self.msg.setFocus()
            return
        if not self.staged.count() and not self.chk_amend.isChecked():
            QMessageBox.information(self, "Niente in stage",
                                    "Metti almeno un file in stage prima di committare.")
            return
        if not dialogs.ensure_identity(self.repo, self):
            return
        args = ["commit", "-m", text]
        if self.chk_amend.isChecked():
            args.append("--amend")
        if self._git(args, "Commit non riuscito"):
            self.msg.clear()
            self.chk_amend.setChecked(False)
            self.changed.emit()

    def _menu_unstaged(self, pos):
        files = self._sel(self.unstaged)
        if not files:
            it = self.unstaged.itemAt(pos)
            if not it:
                return
            files = [it.data(Qt.UserRole)]
        menu = QMenu(self)
        a1 = menu.addAction("Metti in stage")
        a2 = menu.addAction("Scarta modifiche...")
        menu.addSeparator()
        a3 = menu.addAction("Apri nel file manager")
        a4 = menu.addAction("Copia percorso")
        a5 = menu.addAction("Cronologia del file...")
        act = menu.exec(self.unstaged.mapToGlobal(pos))
        self._common_action(act, a1, a2, a3, a4, a5, files, staged=False)

    def _menu_staged(self, pos):
        files = self._sel(self.staged)
        if not files:
            it = self.staged.itemAt(pos)
            if not it:
                return
            files = [it.data(Qt.UserRole)]
        menu = QMenu(self)
        a1 = menu.addAction("Togli dallo stage")
        menu.addSeparator()
        a3 = menu.addAction("Apri nel file manager")
        a4 = menu.addAction("Copia percorso")
        a5 = menu.addAction("Cronologia del file...")
        act = menu.exec(self.staged.mapToGlobal(pos))
        if act is a1:
            self._unstage(files)
        else:
            self._common_action(act, None, None, a3, a4, a5, files, staged=True)

    def _common_action(self, act, a1, a2, a3, a4, a5, files, staged):
        if act is None:
            return
        if a1 is not None and act is a1:
            self._stage(files)
        elif a2 is not None and act is a2:
            self._discard(files)
        elif act is a3:
            target = os.path.dirname(os.path.join(self.repo, files[0].path))
            win = self.window()
            if hasattr(win, "open_in_file_manager"):
                win.open_in_file_manager(target)
        elif act is a4:
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText("\n".join(f.path for f in files))
        elif act is a5:
            self.window().show_file_history(files[0].path)
