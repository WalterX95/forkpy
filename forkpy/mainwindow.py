"""Finestra principale: sidebar, grafo dei commit, pannelli e azioni git."""
from __future__ import annotations

import json
import os
import subprocess
from typing import List, Optional

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QBrush, QColor, QFont, QKeySequence
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFileDialog,
                               QToolButton,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMainWindow,
                               QMenu, QMessageBox, QPlainTextEdit, QSplitter,
                               QStackedWidget, QTableView, QToolBar, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget, QAbstractItemView)

from . import dialogs, gitlib, graph, theme
from .gitlib import GitError, WipRow
from .panels import ChangesPanel, CommitDetail
from .widgets import (COL_AUTHOR, COL_DATE, COL_GRAPH, COL_SHA, CommitModel,
                      GraphDelegate, OpDialog, mono_font, submit)

APP_NAME = "ForkPy"
CONFIG_DIR = os.path.expanduser("~/.config/forkpy")
CONFIG_FILE = os.path.join(CONFIG_DIR, "settings.json")
MAX_COMMITS = 20000


def load_settings() -> dict:
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_settings(data: dict):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, CONFIG_FILE)


class MainWindow(QMainWindow):
    def __init__(self, repo: Optional[str] = None):
        super().__init__()
        self.settings = load_settings()
        self.colors = theme.LIGHT if self.settings.get("theme") == "light" else theme.DARK
        self.repo: str = ""
        self.commits: List = []
        self.all_rows: List = []
        self.head_name = None
        self.head_sha = ""
        self.detached = False
        self.branch_info: List[gitlib.Branch] = []
        self.remote_info: List[gitlib.Branch] = []
        self.loading = False
        self.filter_text = ""
        self.data = {"remotes": []}
        self._keep_sha = None
        self._reload_pending = False
        self._flash = ""

        self.setWindowTitle(APP_NAME)
        self.resize(*self.settings.get("size", [1420, 880]))
        self._build_ui()
        self._build_menu()
        self.apply_theme()

        start = repo or self.settings.get("last_repo")
        if start and os.path.isdir(start):
            QTimer.singleShot(0, lambda: self.open_repo(start))
        else:
            QTimer.singleShot(0, self.action_open)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        tb = QToolBar("Principale")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)
        self.tb = tb

        def act(text, slot, tip="", shortcut=None):
            a = QAction(text, self)
            a.triggered.connect(slot)
            if tip:
                a.setToolTip(tip)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            tb.addAction(a)
            return a

        self.a_open = act("\U0001F4C1  Apri", self.action_open, "Apri un repository", "Ctrl+O")
        tb.addSeparator()
        self.a_fetch = act("\u2193  Fetch", self.action_fetch,
                           "Scarica i riferimenti dal remote", "Ctrl+Shift+F")
        self.a_pull = act("\u21E3  Pull", self.action_pull, "Fetch + merge", "Ctrl+Shift+L")
        self.a_push = act("\u21E1  Push", self.action_push, "Invia i commit al remote",
                          "Ctrl+Shift+P")
        tb.addSeparator()
        self.a_branch = act("\u2387  Branch", self.action_new_branch,
                            "Crea un nuovo branch", "Ctrl+B")
        self.a_merge = act("\u2944  Merge", self.action_merge_dialog, "Unisci un branch")
        self.a_stash = act("\U0001F4E6  Stash", self.action_stash,
                           "Metti da parte le modifiche", "Ctrl+Shift+S")
        self.a_pop = act("\u2934  Pop", self.action_stash_pop, "Riprendi l'ultimo stash")
        tb.addSeparator()
        self.a_refresh = act("\u21BB  Aggiorna", self.reload, "Rileggi il repository", "Ctrl+R")

        spacer = QWidget()
        spacer.setSizePolicy(spacer.sizePolicy().horizontalPolicy().Expanding,
                             spacer.sizePolicy().verticalPolicy().Preferred)
        tb.addWidget(spacer)

        self.repo_btn = QToolButton()
        self.repo_btn.setText("Repository  \u25BE")
        self.repo_btn.setPopupMode(QToolButton.InstantPopup)
        self.repo_btn.setToolTip("Passa a un altro repository memorizzato")
        self.repo_menu = QMenu(self)
        self.repo_menu.setToolTipsVisible(True)
        self.repo_menu.aboutToShow.connect(self._rebuild_repo_menu)
        self.repo_btn.setMenu(self.repo_menu)
        tb.addWidget(self.repo_btn)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filtra i commit...")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(260)
        self.search.textChanged.connect(self._filter_changed)
        tb.addWidget(self.search)

        # --- corpo
        self.sidebar = QTreeWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setHeaderHidden(True)
        self.sidebar.setIndentation(12)
        self.sidebar.setMinimumWidth(190)
        self.sidebar.itemClicked.connect(self._sidebar_clicked)
        self.sidebar.itemDoubleClicked.connect(self._sidebar_double)
        self.sidebar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sidebar.customContextMenuRequested.connect(self._sidebar_menu)

        self.model = CommitModel(self.colors, self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setMouseTracking(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(25)
        self.table.horizontalHeader().setHighlightSections(False)
        self.delegate = GraphDelegate(self.model, self.colors, self.table)
        self.table.setItemDelegate(self.delegate)
        hh = self.table.horizontalHeader()
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hh.setSectionResizeMode(COL_GRAPH, QHeaderView.Stretch)
        for col, w in ((COL_AUTHOR, 170), (COL_DATE, 140), (COL_SHA, 90)):
            hh.setSectionResizeMode(col, QHeaderView.Interactive)
            self.table.setColumnWidth(col, w)
        self.table.selectionModel().currentRowChanged.connect(self._commit_selected)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._commit_menu)

        self.detail = CommitDetail(self.colors)
        self.changes = ChangesPanel(self.colors)
        self.changes.changed.connect(self.reload)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.detail)
        self.stack.addWidget(self.changes)

        right = QSplitter(Qt.Vertical)
        right.addWidget(self.table)
        right.addWidget(self.stack)
        right.setSizes([420, 460])
        self.vsplit = right

        main = QSplitter(Qt.Horizontal)
        main.addWidget(self.sidebar)
        main.addWidget(right)
        main.setStretchFactor(1, 1)
        main.setSizes([250, 1170])
        self.hsplit = main
        self.setCentralWidget(main)

        sb = self.statusBar()
        self.lbl_status = QLabel("")
        sb.addWidget(self.lbl_status, 1)
        self.lbl_repo = QLabel("")
        sb.addPermanentWidget(self.lbl_repo)

    def _build_menu(self):
        m = self.menuBar()
        fm = m.addMenu("&Repository")
        a = QAction("Nuovo repository...", self)
        a.setShortcut(QKeySequence("Ctrl+N"))
        a.triggered.connect(self.action_init)
        fm.addAction(a)
        fm.addAction(self.a_open)
        a = QAction("Clona repository...", self)
        a.setShortcut(QKeySequence("Ctrl+Shift+N"))
        a.triggered.connect(self.action_clone)
        fm.addAction(a)
        fm.addSeparator()
        a = QAction("Repository memorizzati...", self)
        a.triggered.connect(self.action_bookmarks)
        fm.addAction(a)
        fm.addSeparator()
        a = QAction("Identità per i commit...", self)
        a.triggered.connect(self.action_identity)
        fm.addAction(a)
        fm.addSeparator()
        a = QAction("Apri nel terminale", self)
        a.triggered.connect(self.action_terminal)
        fm.addAction(a)
        a = QAction("Apri la cartella in locale", self)
        a.setShortcut(QKeySequence("Ctrl+E"))
        a.triggered.connect(lambda: self.open_in_file_manager())
        fm.addAction(a)
        fm.addSeparator()
        a = QAction("Esci", self)
        a.setShortcut(QKeySequence("Ctrl+Q"))
        a.triggered.connect(self.close)
        fm.addAction(a)

        gm = m.addMenu("&Git")
        for text, slot, sc in (
            ("Fetch", self.action_fetch, "Ctrl+Shift+F"),
            ("Pull", self.action_pull, "Ctrl+Shift+L"),
            ("Push", self.action_push, "Ctrl+Shift+P"),
            (None, None, None),
            ("Nuovo branch...", self.action_new_branch, "Ctrl+B"),
            ("Merge...", self.action_merge_dialog, None),
            ("Rebase su...", self.action_rebase_dialog, None),
            ("Nuovo tag...", self.action_new_tag, None),
            (None, None, None),
            ("Remote del repository...", self.action_remotes, None),
            (None, None, None),
            ("Stash delle modifiche", self.action_stash, "Ctrl+Shift+S"),
            ("Pop dell'ultimo stash", self.action_stash_pop, None),
            (None, None, None),
            ("Annulla merge/rebase in corso", self.action_abort, None),
        ):
            if text is None:
                gm.addSeparator()
                continue
            a = QAction(text, self)
            a.triggered.connect(slot)
            if sc:
                a.setShortcut(QKeySequence(sc))
            gm.addAction(a)

        vm = m.addMenu("&Vista")
        a = QAction("Impostazioni...", self)
        a.setShortcut(QKeySequence("Ctrl+,"))
        a.triggered.connect(self.action_settings)
        vm.addAction(a)
        vm.addSeparator()
        a = QAction("Tema chiaro/scuro", self)
        a.setShortcut(QKeySequence("Ctrl+T"))
        a.triggered.connect(self.toggle_theme)
        vm.addAction(a)
        a = QAction("Aggiorna", self)
        a.setShortcut(QKeySequence("Ctrl+R"))
        a.triggered.connect(self.reload)
        vm.addAction(a)
        a = QAction("Modifiche locali", self)
        a.setShortcut(QKeySequence("Ctrl+1"))
        a.triggered.connect(self.show_changes)
        vm.addAction(a)
        hm = m.addMenu("&?")
        a = QAction("Scorciatoie", self)
        a.triggered.connect(self.show_help)
        hm.addAction(a)

    def apply_theme(self):
        _apply_palette(self.colors)
        self.setStyleSheet(theme.stylesheet(self.colors))
        self.model.colors = self.colors
        self.delegate.colors = self.colors

    def toggle_theme(self):
        self._set_theme("dark" if self.colors is theme.LIGHT else "light")

    def _set_theme(self, nome: str):
        self.colors = theme.LIGHT if nome == "light" else theme.DARK
        self.settings["theme"] = nome
        save_settings(self.settings)
        self.apply_theme()
        from .widgets import DiffHighlighter
        for view in (self.detail.diff, self.changes.diff):
            view.hl = DiffHighlighter(view.document(), self.colors)
            view.hl.rehighlight()
        self.detail.colors = self.changes.colors = self.colors
        if self.repo:
            self.reload()

    # ------------------------------------------------------------------ repo
    # ------------------------------------------------------------- segnalibri
    def bookmarks(self) -> List[dict]:
        bms = self.settings.setdefault("bookmarks", [])
        if not bms and self.settings.get("recent"):
            for path in self.settings["recent"]:
                bms.append({"kind": "local", "path": path,
                            "name": os.path.basename(path.rstrip("/"))})
        return bms

    def _remember(self, path: str):
        """Aggiunge o aggiorna il repository nell'elenco memorizzato."""
        bms = self.bookmarks()
        try:
            origin = gitlib.run(path, ["remote", "get-url", "origin"],
                                check=False).strip()
        except Exception:
            origin = ""
        for b in bms:
            if b.get("kind") == "local" and b.get("path") == path:
                b.setdefault("name", os.path.basename(path.rstrip("/")))
                if origin:
                    b["remote"] = origin
                bms.remove(b)
                bms.insert(0, b)
                break
        else:
            entry = {"kind": "local", "path": path,
                     "name": os.path.basename(path.rstrip("/"))}
            if origin:
                entry["remote"] = origin
            bms.insert(0, entry)
        del bms[24:]
        save_settings(self.settings)

    def _rebuild_repo_menu(self):
        m = self.repo_menu
        m.clear()
        bms = self.bookmarks()
        locals_ = [b for b in bms if b.get("kind") == "local"]
        remotes = [b for b in bms if b.get("kind") == "remote"]
        if locals_:
            m.addSection("Locali")
            for b in locals_:
                path = b.get("path", "")
                exists = os.path.isdir(path)
                label = b.get("name") or os.path.basename(path.rstrip("/"))
                if b.get("remote"):
                    label += "   \u2197"
                a = QAction(label, self)
                a.setToolTip(path + (f"\n{b['remote']}" if b.get("remote") else "")
                             + ("" if exists else "\n(cartella non trovata)"))
                a.setCheckable(True)
                a.setChecked(os.path.normpath(path) == os.path.normpath(self.repo or ""))
                a.setEnabled(exists)
                a.triggered.connect(lambda _=False, p=path: self.open_repo(p))
                m.addAction(a)
        if remotes:
            m.addSection("Remoti da clonare")
            for b in remotes:
                url = b.get("url", "")
                a = QAction(b.get("name") or url, self)
                a.setToolTip(url)
                a.triggered.connect(lambda _=False, u=url: self.action_clone(u))
                m.addAction(a)
        m.addSection("Altro")
        a = QAction("Apri la cartella in locale", self)
        a.setToolTip(self.repo or "")
        a.setEnabled(bool(self.repo) and os.path.isdir(self.repo or ""))
        a.triggered.connect(lambda: self.open_in_file_manager())
        m.addAction(a)
        a = QAction("Apri una cartella...", self)
        a.triggered.connect(self.action_open)
        m.addAction(a)
        a = QAction("Clona da URL...", self)
        a.triggered.connect(lambda: self.action_clone())
        m.addAction(a)
        a = QAction("Nuovo repository...", self)
        a.triggered.connect(self.action_init)
        m.addAction(a)
        m.addSeparator()
        a = QAction("Gestisci l'elenco...", self)
        a.triggered.connect(self.action_bookmarks)
        m.addAction(a)

    def action_bookmarks(self):
        dlg = dialogs.BookmarksDialog(self.bookmarks(), self)
        dlg.exec()
        self.settings["bookmarks"] = dlg.items
        save_settings(self.settings)

    def action_clone(self, url: str = ""):
        start = os.path.dirname(self.repo) if self.repo else os.path.expanduser("~")
        dlg = dialogs.CloneDialog(start, self, url or "")
        if dlg.exec() != QDialog.Accepted:
            return
        args = ["clone", "--progress"]
        if dlg.submodules:
            args.append("--recurse-submodules")
        args += [dlg.url, dlg.dest]
        os.makedirs(dlg.parent_dir, exist_ok=True)
        if self.op(args, f"Clonazione di {os.path.basename(dlg.dest)}",
                   cwd=dlg.parent_dir) == 0:
            self.open_repo(dlg.dest)

    def action_open(self):
        start = self.settings.get("last_repo") or os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(self, "Scegli la cartella del repository",
                                                start)
        if path:
            self.open_repo(path)

    def open_repo(self, path: str):
        root = gitlib.find_repo_root(path)
        if not root:
            QMessageBox.warning(self, "Non è un repository",
                                f"{path}\n\nnon contiene un repository git.")
            return
        self.repo = root
        recent = [r for r in self.settings.get("recent", []) if r != root]
        self.settings["recent"] = [root] + recent[:19]
        self.settings["last_repo"] = root
        self._remember(root)
        name = os.path.basename(root.rstrip("/")) or root
        self.repo_btn.setText(f"{name}  \u25BE")
        self.setWindowTitle(f"{name} — {APP_NAME}")
        self.lbl_repo.setText(root)
        self.reload()

    def reload(self):
        if not self.repo:
            return
        if self.loading:
            # un caricamento è già in corso: ne faremo un altro appena finisce
            self._reload_pending = True
            return
        self.loading = True
        self._reload_pending = False
        cur = self.model.commit(self.table.currentIndex().row()) \
            if self.table.currentIndex().isValid() else None
        self._keep_sha = cur.sha if cur is not None else None
        self.lbl_status.setText("Lettura del repository...")
        submit(self._collect, self._loaded, self._load_failed, self.repo,
               int(self.settings.get("max_commits", MAX_COMMITS)))

    @staticmethod
    def _collect(repo: str, limite: int = MAX_COMMITS) -> dict:
        head_name, head_sha, detached = gitlib.head_info(repo)
        try:  # noqa: SIM105
            commits = gitlib.log(repo, limit=limite)
        except gitlib.GitError:
            commits = []          # repository senza commit
        staged, unstaged, conflicts = gitlib.status(repo)
        return {
            "repo": repo,
            "head_name": head_name, "head_sha": head_sha, "detached": detached,
            "commits": commits,
            "branches": gitlib.branches(repo), "remotes_b": gitlib.branches(repo, True),
            "tags": gitlib.tags(repo), "stashes": gitlib.stashes(repo),
            "remotes": gitlib.remotes(repo),
            "n_staged": len(staged), "n_unstaged": len(unstaged) + len(conflicts),
            "conflicts": len(conflicts),
            "state": _repo_state(repo),
        }

    def _after_load(self):
        self.loading = False
        if self._reload_pending:
            self._reload_pending = False
            QTimer.singleShot(0, self.reload)

    def _load_failed(self, msg: str):
        self._after_load()
        self.lbl_status.setText("Errore: " + msg.splitlines()[0] if msg else "Errore")
        QMessageBox.critical(self, "Errore di lettura", msg)

    def _loaded(self, d: dict):
        if d.get("repo") and self.repo and \
                os.path.normpath(d["repo"]) != os.path.normpath(self.repo):
            # risultato di un repository che nel frattempo è stato cambiato
            self.loading = False
            self.reload()
            return
        self._after_load()
        self.data = d
        self.head_name = d["head_name"]
        self.head_sha = d["head_sha"]
        self.detached = d["detached"]
        self.branch_info = d["branches"]
        self.remote_info = d["remotes_b"]
        self.commits = d["commits"]

        rows = list(self.commits)
        if d["n_staged"] or d["n_unstaged"]:
            wip = WipRow(parents=[d["head_sha"]] if d["head_sha"] else [])
            wip.staged, wip.unstaged = d["n_staged"], d["n_unstaged"]
            parts = []
            if d["n_unstaged"]:
                parts.append(f"{d['n_unstaged']} non in stage")
            if d["n_staged"]:
                parts.append(f"{d['n_staged']} in stage")
            wip.subject = "Modifiche non committate (" + ", ".join(parts) + ")"
            rows.insert(0, wip)
        self.all_rows = rows
        self._apply_filter()
        self._build_sidebar(d)
        self._update_status(d)
        self.changes.refresh(self.repo)
        if self.stack.currentWidget() is self.detail and self.table.currentIndex().isValid():
            self._commit_selected(self.table.currentIndex(), None)

    def flash(self, testo: str):
        """Messaggio di esito che resta visibile anche dopo il ricaricamento."""
        self._flash = testo
        self.lbl_status.setText(testo)

    def _update_status(self, d: dict):
        cur = self.current_branch()
        bits = []
        if not d["head_sha"]:
            name = self.head_name or "main"
            self.lbl_status.setText(
                f"Branch: {name}   ·   nessun commit: metti dei file in stage e "
                "fai il primo commit")
            self.a_pull.setText("\u21E3  Pull")
            self.a_push.setText("\u21E1  Push")
            has_remote = bool(d["remotes"])
            for a in (self.a_fetch, self.a_pull, self.a_push):
                a.setEnabled(has_remote)
            return
        if self.detached:
            bits.append(f"HEAD scollegato su {d['head_sha'][:8]}")
        else:
            bits.append(f"Branch: {self.head_name}")
        if cur and cur.upstream:
            bits.append(f"upstream {cur.upstream}")
            if cur.ahead:
                bits.append(f"\u2191{cur.ahead} da inviare")
            if cur.behind:
                bits.append(f"\u2193{cur.behind} da scaricare")
            if not cur.ahead and not cur.behind:
                bits.append("allineato")
        elif not self.detached:
            bits.append("nessun upstream")
        bits.append(f"{len(self.commits)} commit")
        if d["state"]:
            bits.append("\u26A0 " + d["state"])
        testo = "   ·   ".join(bits)
        if self._flash:
            testo = self._flash + "   ·   " + testo
            self._flash = ""
        self.lbl_status.setText(testo)
        label_pull = "\u21E3  Pull"
        label_push = "\u21E1  Push"
        if cur:
            if cur.behind:
                label_pull += f" {cur.behind}"
            if cur.ahead:
                label_push += f" {cur.ahead}"
        self.a_pull.setText(label_pull)
        self.a_push.setText(label_push)
        has_remote = bool(d["remotes"])
        for a in (self.a_fetch, self.a_pull, self.a_push):
            a.setEnabled(has_remote)

    def current_branch(self) -> Optional[gitlib.Branch]:
        for b in self.branch_info:
            if b.is_head:
                return b
        return None

    # ------------------------------------------------------------------ grafo
    def _filter_changed(self, text: str):
        self.filter_text = text.strip().lower()
        self._apply_filter()

    def _apply_filter(self):
        rows = self.all_rows
        if self.filter_text:
            t = self.filter_text
            rows = [c for c in rows
                    if t in c.subject.lower() or t in (c.author or "").lower()
                    or (c.sha or "").startswith(t) or t in (c.body or "").lower()]
        if self.filter_text:
            graphs = [graph.RowGraph(0, 1, [], [], []) for _ in rows]
            self.delegate.graph_cols = 1
        else:
            graphs = graph.compute(rows)
            self.delegate.graph_cols = min(graph.max_width(graphs), 14)
        self.model.set_data(rows, graphs, self.head_sha)
        if not rows:
            return
        target = 0
        if self._keep_sha:
            target = next((i for i, c in enumerate(rows) if c.sha == self._keep_sha), 0)
        idx = self.model.index(target, 0)
        self.table.setCurrentIndex(idx)
        self.table.scrollTo(idx, QAbstractItemView.EnsureVisible)

    def _commit_selected(self, cur, _prev):
        if not cur.isValid():
            return
        c = self.model.commit(cur.row())
        if c is None:
            return
        if c.sha is None:
            self.show_changes()
            return
        self.stack.setCurrentWidget(self.detail)
        self.detail.show_commit(self.repo, c)

    def show_changes(self):
        self.stack.setCurrentWidget(self.changes)
        self.changes.refresh(self.repo)
        if self.model.rows and self.model.rows[0].sha is None:
            idx = self.model.index(0, 0)
            if self.table.currentIndex().row() != 0:
                self.table.setCurrentIndex(idx)

    def selected_commits(self):
        rows = {i.row() for i in self.table.selectionModel().selectedRows()}
        return [self.model.commit(r) for r in sorted(rows)
                if self.model.commit(r) is not None and self.model.commit(r).sha]

    # ------------------------------------------------------------------ sidebar
    def _add_section(self, title: str, data=None) -> QTreeWidgetItem:
        it = QTreeWidgetItem(self.sidebar, [title])
        if data is not None:
            it.setData(0, Qt.UserRole, data)
        f = QFont()
        f.setBold(True)
        f.setPointSize(f.pointSize() - 1)
        it.setFont(0, f)
        it.setForeground(0, QBrush(QColor(self.colors["dim"])))
        it.setFlags(Qt.ItemIsEnabled)
        it.setExpanded(True)
        return it

    def _build_sidebar(self, d: dict):
        expanded = {self.sidebar.topLevelItem(i).text(0):
                    self.sidebar.topLevelItem(i).isExpanded()
                    for i in range(self.sidebar.topLevelItemCount())}
        self.sidebar.clear()

        wt = self._add_section("COPIA DI LAVORO")
        n = d["n_staged"] + d["n_unstaged"]
        label = "Modifiche locali" + (f"  ({n})" if n else "")
        it = QTreeWidgetItem(wt, [label])
        it.setData(0, Qt.UserRole, ("changes", None))
        if d["conflicts"]:
            it.setForeground(0, QBrush(QColor("#d4607f")))
        elif n:
            it.setForeground(0, QBrush(QColor(self.colors["accent"])))

        bs = self._add_section("BRANCH")
        for b in sorted(d["branches"], key=lambda x: x.name):
            txt = b.name
            tr = []
            if b.ahead:
                tr.append(f"\u2191{b.ahead}")
            if b.behind:
                tr.append(f"\u2193{b.behind}")
            if tr:
                txt += "  " + " ".join(tr)
            node = QTreeWidgetItem(bs, [txt])
            node.setData(0, Qt.UserRole, ("branch", b))
            node.setToolTip(0, f"{b.name}\nupstream: {b.upstream or '(nessuno)'}\n{b.sha[:10]}")
            if b.is_head:
                f = QFont()
                f.setBold(True)
                node.setFont(0, f)
                node.setText(0, "\u2714 " + txt)

        for remote in d["remotes"]:
            rs = self._add_section(remote.upper(), ("remotesection", remote))
            for b in sorted(d["remotes_b"], key=lambda x: x.name):
                if not b.name.startswith(remote + "/"):
                    continue
                node = QTreeWidgetItem(rs, [b.name[len(remote) + 1:]])
                node.setData(0, Qt.UserRole, ("remote", b))
                node.setForeground(0, QBrush(QColor(self.colors["dim"])))

        if not d["remotes"]:
            rs = self._add_section("REMOTE")
            node = QTreeWidgetItem(rs, ["Aggiungi remote..."])
            node.setData(0, Qt.UserRole, ("addremote", None))
            node.setForeground(0, QBrush(QColor(self.colors["accent"])))

        if d["tags"]:
            ts = self._add_section("TAG")
            for name, sha in d["tags"]:
                node = QTreeWidgetItem(ts, [name])
                node.setData(0, Qt.UserRole, ("tag", (name, sha)))

        ss = self._add_section(f"STASH ({len(d['stashes'])})" if d["stashes"] else "STASH")
        for ref, sha, subject in d["stashes"]:
            node = QTreeWidgetItem(ss, [f"{ref}  {subject}"])
            node.setData(0, Qt.UserRole, ("stash", (ref, sha, subject)))

        for i in range(self.sidebar.topLevelItemCount()):
            top = self.sidebar.topLevelItem(i)
            top.setExpanded(expanded.get(top.text(0), True))

    def _sidebar_clicked(self, item, _col):
        data = item.data(0, Qt.UserRole)
        if not data:
            return
        kind, payload = data
        if kind == "changes":
            self.show_changes()
        elif kind == "addremote":
            self.action_remotes(add_now=True)
        elif kind in ("branch", "remote"):
            self.select_sha(payload.sha)
        elif kind == "tag":
            self.select_sha(payload[1])
        elif kind == "stash":
            self.show_stash(payload)

    def _sidebar_double(self, item, _col):
        data = item.data(0, Qt.UserRole)
        if not data:
            return
        kind, payload = data
        if kind == "branch" and not payload.is_head:
            self.checkout(payload.name)
        elif kind == "remote":
            self.checkout_remote(payload)

    def select_sha(self, sha: str):
        for row, c in enumerate(self.model.rows):
            if c.sha == sha:
                idx = self.model.index(row, 0)
                self.table.setCurrentIndex(idx)
                self.table.scrollTo(idx, QAbstractItemView.PositionAtCenter)
                return
        self.lbl_status.setText(f"Commit {sha[:8]} non presente tra quelli caricati")

    def _sidebar_menu(self, pos):
        item = self.sidebar.itemAt(pos)
        if not item:
            return
        data = item.data(0, Qt.UserRole)
        if not data:
            return
        kind, payload = data
        menu = QMenu(self)
        acts = {}
        if kind == "branch":
            b: gitlib.Branch = payload
            if not b.is_head:
                acts["co"] = menu.addAction(f"Checkout di {b.name}")
                acts["merge"] = menu.addAction(f"Merge di {b.name} in {self.head_name}")
                acts["rebase"] = menu.addAction(f"Rebase di {self.head_name} su {b.name}")
                menu.addSeparator()
            acts["push"] = menu.addAction("Push di questo branch")
            acts["ren"] = menu.addAction("Rinomina...")
            if not b.is_head:
                acts["del"] = menu.addAction("Elimina branch...")
            menu.addSeparator()
            acts["copy"] = menu.addAction("Copia nome")
        elif kind == "remote":
            b = payload
            acts["cor"] = menu.addAction("Checkout come branch locale")
            acts["merge"] = menu.addAction(f"Merge di {b.name} in {self.head_name}")
            acts["delr"] = menu.addAction("Elimina dal remote...")
            menu.addSeparator()
            acts["copy"] = menu.addAction("Copia nome")
        elif kind == "tag":
            acts["co"] = menu.addAction("Checkout del tag")
            acts["pusht"] = menu.addAction("Push del tag")
            acts["delt"] = menu.addAction("Elimina tag...")
            acts["copy"] = menu.addAction("Copia nome")
        elif kind == "stash":
            acts["apply"] = menu.addAction("Applica (mantieni lo stash)")
            acts["pop"] = menu.addAction("Pop (applica ed elimina)")
            acts["show"] = menu.addAction("Mostra contenuto")
            acts["dropst"] = menu.addAction("Elimina stash...")
        elif kind == "remotesection":
            acts["fetchone"] = menu.addAction(f"Fetch da {payload}")
            acts["editremote"] = menu.addAction("Modifica URL...")
            acts["delremote"] = menu.addAction("Rimuovi remote...")
            menu.addSeparator()
            acts["addremote"] = menu.addAction("Aggiungi un altro remote...")
        elif kind == "addremote":
            acts["addremote"] = menu.addAction("Aggiungi remote...")
        elif kind == "changes":
            acts["stash"] = menu.addAction("Stash delle modifiche...")
            acts["stageall"] = menu.addAction("Stage di tutto")
        if not acts:
            return
        chosen = menu.exec(self.sidebar.mapToGlobal(pos))
        if chosen is None:
            return
        key = next((k for k, v in acts.items() if v is chosen), None)
        self._run_sidebar_action(key, kind, payload)

    def _run_sidebar_action(self, key, kind, payload):
        if key == "copy":
            name = payload.name if kind in ("branch", "remote") else payload[0]
            QApplication.clipboard().setText(name)
        elif key == "co":
            self.checkout(payload.name if kind == "branch" else payload[0])
        elif key == "cor":
            self.checkout_remote(payload)
        elif key == "merge":
            self.merge(payload.name)
        elif key == "rebase":
            self.rebase(payload.name)
        elif key == "push":
            self.push(branch=payload.name)
        elif key == "ren":
            new, ok = QInputDialog.getText(self, "Rinomina branch", "Nuovo nome:",
                                           QLineEdit.Normal, payload.name)
            if ok and new.strip():
                self.git(["branch", "-m", payload.name, new.strip()])
        elif key == "del":
            self.delete_branch(payload)
        elif key == "delr":
            self.delete_remote_branch(payload)
        elif key == "pusht":
            remote = (self.data["remotes"] or ["origin"])[0]
            self.op(["push", remote, "refs/tags/" + payload[0]], f"Push del tag {payload[0]}")
        elif key == "delt":
            if self.confirm(f"Eliminare il tag {payload[0]}?"):
                self.git(["tag", "-d", payload[0]])
        elif key == "apply":
            self.git(["stash", "apply", payload[0]])
        elif key == "pop":
            self.git(["stash", "pop", payload[0]])
        elif key == "show":
            self.show_stash(payload)
        elif key == "dropst":
            if self.confirm(f"Eliminare {payload[0]}?\n\n{payload[2]}"):
                self.git(["stash", "drop", payload[0]])
        elif key == "stash":
            self.action_stash()
        elif key == "stageall":
            self.changes.stage_all()
        elif key == "fetchone":
            self.op(["fetch", "--prune", payload], f"Fetch da {payload}")
        elif key == "addremote":
            self.action_remotes(add_now=True)
        elif key == "editremote":
            self._edit_remote(payload)
        elif key == "delremote":
            self._remove_remote(payload)

    # ------------------------------------------------------------------ menu commit
    def _commit_menu(self, pos):
        idx = self.table.indexAt(pos)
        if not idx.isValid():
            return
        c = self.model.commit(idx.row())
        if c is None:
            return
        menu = QMenu(self)
        if c.sha is None:
            a_open = menu.addAction("Mostra modifiche locali")
            a_stash = menu.addAction("Stash delle modifiche...")
            chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
            if chosen is a_open:
                self.show_changes()
            elif chosen is a_stash:
                self.action_stash()
            return
        sel = self.selected_commits()
        a_co = menu.addAction(f"Checkout di {c.short}")
        a_br = menu.addAction("Crea branch qui...")
        a_tag = menu.addAction("Crea tag qui...")
        menu.addSeparator()
        a_cp = menu.addAction("Cherry-pick" + (f" ({len(sel)} commit)" if len(sel) > 1 else ""))
        a_rev = menu.addAction("Revert")
        reset = menu.addMenu(f"Reset di {self.head_name or 'HEAD'} qui")
        a_soft = reset.addAction("Soft (mantiene stage e file)")
        a_mixed = reset.addAction("Mixed (mantiene i file)")
        a_hard = reset.addAction("Hard (scarta tutto)")
        menu.addSeparator()
        a_diffwt = menu.addAction("Confronta con la copia di lavoro")
        if len(sel) == 2:
            a_diff2 = menu.addAction(f"Confronta {sel[0].short} con {sel[1].short}")
        else:
            a_diff2 = None
        menu.addSeparator()
        a_sha = menu.addAction("Copia SHA")
        a_msg = menu.addAction("Copia messaggio")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen is a_co:
            if self.confirm(f"Checkout del commit {c.short}?\n\n"
                            "HEAD risulterà scollegato (detached)."):
                self.git(["checkout", c.sha])
        elif chosen is a_br:
            name, ok = QInputDialog.getText(self, "Nuovo branch",
                                            f"Nome del branch su {c.short}:")
            if ok and name.strip():
                self.git(["checkout", "-b", name.strip(), c.sha])
        elif chosen is a_tag:
            name, ok = QInputDialog.getText(self, "Nuovo tag", f"Nome del tag su {c.short}:")
            if ok and name.strip():
                self.git(["tag", name.strip(), c.sha])
        elif chosen is a_cp:
            shas = [x.sha for x in sel] or [c.sha]
            self.git(["cherry-pick"] + shas)
        elif chosen is a_rev:
            self.git(["revert", "--no-edit", c.sha])
        elif chosen in (a_soft, a_mixed, a_hard):
            mode = {a_soft: "--soft", a_mixed: "--mixed", a_hard: "--hard"}[chosen]
            warn = "\n\nATTENZIONE: le modifiche locali andranno perse." if chosen is a_hard else ""
            if self.confirm(f"Reset {mode} di {self.head_name or 'HEAD'} su {c.short}?{warn}"):
                self.git(["reset", mode, c.sha])
        elif chosen is a_diffwt:
            self.show_text_dialog(f"{c.short} ↔ copia di lavoro",
                                  gitlib.run(self.repo, ["diff", c.sha], check=False), diff=True)
        elif a_diff2 is not None and chosen is a_diff2:
            self.show_text_dialog(
                f"{sel[0].short} ↔ {sel[1].short}",
                gitlib.run(self.repo, ["diff", sel[1].sha, sel[0].sha], check=False), diff=True)
        elif chosen is a_sha:
            QApplication.clipboard().setText(c.sha)
        elif chosen is a_msg:
            QApplication.clipboard().setText((c.subject + "\n\n" + (c.body or "")).strip())

    # ------------------------------------------------------------------ azioni git
    def git(self, args: List[str], reload: bool = True) -> bool:
        """Comando breve, eseguito in modo sincrono."""
        if not self.repo:
            return False
        try:
            out = gitlib.run(self.repo, args)
        except GitError as exc:
            QMessageBox.critical(self, "git " + args[0],
                                 f"{exc.command()}\n\n{exc}")
            return False
        if out.strip():
            self.lbl_status.setText(out.strip().splitlines()[0])
        if reload:
            self.reload()
        return True

    def op(self, args: List[str], title: str, cwd: Optional[str] = None):
        """Comando lungo/di rete, con finestra di avanzamento."""
        dlg = OpDialog(cwd or self.repo, args, title, self, self.colors)
        dlg.exec()
        if dlg.code == 0:
            first = (dlg.text.splitlines() or [""])[0]
            self.flash(f"\u2713 {title}" + (f" — {first}" if first else ""))
        if self.repo:
            self.reload()
        return dlg.code

    def confirm(self, text: str, title: str = "Conferma") -> bool:
        return QMessageBox.question(self, title, text,
                                    QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) == QMessageBox.Yes

    def action_fetch(self):
        self.op(["fetch", "--all", "--prune"], "Fetch")

    def action_pull(self):
        self.op(["pull", "--ff-only"], "Pull (fast-forward)")

    def action_push(self):
        self.push()

    def push(self, branch: Optional[str] = None):
        branch = branch or self.head_name
        if not branch:
            QMessageBox.information(self, "Push", "HEAD è scollegato: non c'è un branch da inviare.")
            return
        if not self.data.get("remotes"):
            if self.confirm("Questo repository non ha nessun remote.\n\n"
                            "Vuoi aggiungerne uno adesso?", "Push"):
                self.action_remotes(add_now=True)
            return
        remote = (self.data["remotes"] or ["origin"])[0]
        b = next((x for x in self.branch_info if x.name == branch), None)
        args = ["push", remote, branch]
        if b is not None and not b.upstream:
            args = ["push", "-u", remote, branch]
        self.op(args, f"Push di {branch} su {remote}")

    def checkout(self, name: str):
        self.git(["checkout", name])

    def checkout_remote(self, b: gitlib.Branch):
        local = b.name.split("/", 1)[1] if "/" in b.name else b.name
        exists = any(x.name == local for x in self.branch_info)
        if exists:
            if self.confirm(f"Esiste già il branch locale '{local}'. Farne il checkout?"):
                self.checkout(local)
            return
        self.git(["checkout", "-b", local, "--track", b.name])

    def action_settings(self):
        prima_tema = self.settings.get("theme", "dark")
        dlg = dialogs.SettingsDialog(self.settings, self)
        if dlg.exec() != QDialog.Accepted:
            return
        valori = dlg.valori()
        self.settings.update(valori)
        save_settings(self.settings)
        if valori["theme"] != prima_tema:
            self._set_theme(valori["theme"])
            from .widgets import DiffHighlighter
            for view in (self.detail.diff, self.changes.diff):
                view.hl = DiffHighlighter(view.document(), self.colors)
                view.hl.rehighlight()
            self.detail.colors = self.changes.colors = self.colors
        stato = "attivo" if valori["merge"]["auto"] else "non attivo"
        self.lbl_status.setText(f"Impostazioni salvate — merge automatico {stato}")
        if self.repo:
            self.reload()

    def merge_config(self) -> dict:
        conf = dict(dialogs.MERGE_DEFAULT)
        conf.update(self.settings.get("merge") or {})
        return conf

    def merge(self, name: str):
        conf = self.merge_config()
        if not conf.get("auto"):
            self.op(["merge", "--no-edit", name], f"Merge di {name}")
            return
        self._merge_assistito(name, conf)

    def _merge_assistito(self, name: str, conf: dict):
        """Merge con risoluzione automatica dei conflitti."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            code, out = gitlib.run_full(self.repo, ["merge", "--no-commit", name])
            conflitti = gitlib.unmerged_files(self.repo)
            risolti, irrisolti = [], []
            for path, stages in sorted(conflitti.items()):
                try:
                    ok, nota = gitlib.auto_merge_file(self.repo, path, stages,
                                                      conf.get("strategia", "union"))
                except GitError as exc:
                    ok, nota = False, str(exc).splitlines()[0]
                (risolti if ok else irrisolti).append((path, nota))
        finally:
            QApplication.restoreOverrideCursor()

        if code != 0 and not conflitti:
            QMessageBox.critical(self, f"Merge di {name}",
                                 out.strip() or "git non è riuscito a fare il merge.")
            self.reload()
            return

        if "Already up to date" in out or "Già aggiornato" in out:
            self.flash(f"Niente da unire: {name} è già incluso")
            self.reload()
            return

        ff = not gitlib.merge_in_progress(self.repo) and not conflitti
        committato = ff            # fast-forward: git ha già aggiornato il branch
        if not ff and not irrisolti and not conf.get("verifica", True):
            code2, out2 = gitlib.run_full(self.repo, ["commit", "--no-edit"])
            committato = code2 == 0
            if not committato and out2.strip():
                QMessageBox.warning(self, "Commit del merge", out2.strip())

        if conflitti:
            if committato:
                titolo = (f"Merge di {name}: {len(risolti)} file in conflitto risolti "
                          "automaticamente e merge committato.")
            elif irrisolti:
                titolo = (f"Merge di {name}: {len(risolti)} file risolti, "
                          f"{len(irrisolti)} ancora da sistemare a mano.")
            else:
                titolo = (f"Merge di {name}: {len(risolti)} file in conflitto risolti "
                          "automaticamente. Controlla e poi committa.")
            self.flash(("\u2713 " if not irrisolti else "\u26A0 ") + titolo)
            dialogs.MergeReportDialog(risolti, irrisolti, titolo, self).exec()
        elif ff:
            self.flash(f"\u2713 {name} applicato in avanti (fast-forward)")
        elif committato:
            self.flash(f"\u2713 Merge di {name} completato senza conflitti")
        else:
            self.flash(
                f"\u2713 Merge di {name} senza conflitti: pronto da committare")

        self.reload()
        if not committato:
            self.show_changes()

    def rebase(self, onto: str):
        if self.confirm(f"Rebase di {self.head_name} su {onto}?\n\n"
                        "La storia del branch corrente verrà riscritta."):
            self.op(["rebase", onto], f"Rebase su {onto}")

    def delete_branch(self, b: gitlib.Branch):
        if not self.confirm(f"Eliminare il branch '{b.name}'?"):
            return
        try:
            gitlib.run(self.repo, ["branch", "-d", b.name])
        except GitError as exc:
            if "not fully merged" in (exc.err or "") or "non è stato" in (exc.err or ""):
                if self.confirm(f"'{b.name}' non è stato unito da nessuna parte.\n"
                                "Eliminarlo comunque (-D)? I commit potrebbero diventare "
                                "irraggiungibili."):
                    self.git(["branch", "-D", b.name])
                return
            QMessageBox.critical(self, "Eliminazione non riuscita", str(exc))
            return
        self.reload()

    def delete_remote_branch(self, b: gitlib.Branch):
        remote, _, name = b.name.partition("/")
        if self.confirm(f"Eliminare '{name}' dal remote '{remote}'?\n\n"
                        "L'operazione agisce sul server."):
            self.op(["push", remote, "--delete", name], f"Elimino {b.name}")

    def action_new_branch(self):
        base = self.head_name or self.head_sha[:8]
        name, ok = QInputDialog.getText(self, "Nuovo branch",
                                        f"Nome del nuovo branch (da {base}):")
        if ok and name.strip():
            self.git(["checkout", "-b", name.strip()])

    def action_new_tag(self):
        name, ok = QInputDialog.getText(self, "Nuovo tag", "Nome del tag su HEAD:")
        if ok and name.strip():
            self.git(["tag", name.strip()])

    def _pick_branch(self, title: str, label: str) -> Optional[str]:
        names = [b.name for b in self.branch_info if not b.is_head] + \
                [b.name for b in self.remote_info]
        if not names:
            QMessageBox.information(self, title, "Non ci sono altri branch.")
            return None
        name, ok = QInputDialog.getItem(self, title, label, names, 0, False)
        return name if ok else None

    def action_merge_dialog(self):
        name = self._pick_branch("Merge", f"Branch da unire in {self.head_name}:")
        if name:
            self.merge(name)

    def action_rebase_dialog(self):
        name = self._pick_branch("Rebase", f"Base su cui riscrivere {self.head_name}:")
        if name:
            self.rebase(name)

    def action_stash(self):
        msg, ok = QInputDialog.getText(self, "Stash", "Descrizione (facoltativa):")
        if not ok:
            return
        args = ["stash", "push", "--include-untracked"]
        if msg.strip():
            args += ["-m", msg.strip()]
        self.git(args)

    def action_stash_pop(self):
        self.git(["stash", "pop"])

    def action_abort(self):
        if not self.repo:
            return
        state = _repo_state(self.repo)
        if not state:
            QMessageBox.information(self, "Niente da annullare",
                                    "Non ci sono operazioni in corso.")
            return
        cmd = {"merge in corso": ["merge", "--abort"],
               "rebase in corso": ["rebase", "--abort"],
               "cherry-pick in corso": ["cherry-pick", "--abort"],
               "revert in corso": ["revert", "--abort"]}.get(state)
        if cmd and self.confirm(f"Annullare: {state}?"):
            self.git(cmd)

    def action_init(self):
        start = os.path.dirname(self.repo) if self.repo else os.path.expanduser("~")
        dlg = dialogs.InitDialog(start, self)
        if dlg.exec() != QDialog.Accepted:
            return
        opts = dlg.result_options()
        if opts["commit"] and opts.get("readme", False) | opts.get("gitignore", False):
            os.makedirs(opts["path"], exist_ok=True)
            if not dialogs.ensure_identity(opts["path"], self):
                opts["commit"] = False
        try:
            path, done = dialogs.create_repository(opts)
        except (OSError, GitError) as exc:
            QMessageBox.critical(self, "Creazione non riuscita", str(exc))
            return
        self.open_repo(path)
        if done:
            self.lbl_status.setText("Nuovo repository: " + ", ".join(done))

    def action_remotes(self, add_now: bool = False):
        if not self.repo:
            return
        dlg = dialogs.RemotesDialog(self.repo, self)
        if add_now:
            QTimer.singleShot(0, dlg.add)
        dlg.exec()
        for name in dlg.to_fetch:
            self.op(["fetch", "--prune", name], f"Fetch da {name}")
        if dlg.changed:
            self.reload()

    def _edit_remote(self, name: str):
        url = gitlib.run(self.repo, ["remote", "get-url", name], check=False).strip()
        dlg = dialogs.RemoteEditDialog(self, name=name, url=url, editing=True)
        if dlg.exec() != QDialog.Accepted:
            return
        if self.git(["remote", "set-url", name, dlg.url]) and dlg.chk_fetch.isChecked():
            self.op(["fetch", "--prune", name], f"Fetch da {name}")

    def _remove_remote(self, name: str):
        if self.confirm(f"Rimuovere il remote '{name}'?\n\nIl repository remoto non "
                        "viene toccato: spariscono solo il collegamento e i branch "
                        "remoti locali."):
            self.git(["remote", "remove", name])

    def action_identity(self):
        if not self.repo:
            return
        name, email = dialogs.current_identity(self.repo)
        dlg = dialogs.IdentityDialog(self.repo, self, name, email)
        if dlg.exec() == QDialog.Accepted and dlg.apply():
            self.lbl_status.setText(
                f"Identità per i commit: {dlg.ed_name.text().strip()} "
                f"<{dlg.ed_email.text().strip()}>")

    def open_in_file_manager(self, path: str = ""):
        """Apre la cartella nel file manager del sistema."""
        target = path or self.repo
        if not target:
            return
        if not os.path.isdir(target):
            QMessageBox.information(self, "Cartella non trovata", target)
            return
        for cmd in (["xdg-open", target], ["nemo", target], ["nautilus", target],
                    ["dolphin", target], ["thunar", target], ["pcmanfm", target]):
            try:
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            except (FileNotFoundError, OSError):
                continue
            self.flash(f"Cartella aperta: {target}")
            return
        QMessageBox.information(
            self, "File manager non trovato",
            f"Non sono riuscito ad aprire la cartella:\n\n{target}")

    def action_terminal(self):
        for term in ("x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal",
                     "xterm"):
            try:
                subprocess.Popen([term], cwd=self.repo)
                return
            except FileNotFoundError:
                continue
        QMessageBox.information(self, "Terminale", "Nessun emulatore di terminale trovato.")

    # ------------------------------------------------------------------ finestre
    def show_text_dialog(self, title: str, text: str, diff: bool = False):
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.resize(900, 620)
        lay = QVBoxLayout(dlg)
        if diff:
            from .widgets import DiffView
            view = DiffView(self.colors)
            view.show_diff(text or "(nessuna differenza)")
        else:
            view = QPlainTextEdit()
            view.setReadOnly(True)
            view.setFont(mono_font(11))
            view.setPlainText(text)
        lay.addWidget(view)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Chiudi")
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.exec()

    def show_stash(self, payload):
        ref, sha, subject = payload
        text = gitlib.run(self.repo, ["stash", "show", "-p", "--include-untracked", ref],
                          check=False)
        self.show_text_dialog(f"{ref} — {subject}", text, diff=True)

    def show_file_history(self, path: str):
        try:
            commits = gitlib.log(self.repo, limit=300, all_refs=False,
                                 extra=["--follow", "--", path])
        except GitError as exc:
            QMessageBox.critical(self, "Cronologia", str(exc))
            return
        if not commits:
            QMessageBox.information(self, "Cronologia", f"Nessun commit per {path}.")
            return
        lines = [f"Cronologia di {path} — {len(commits)} commit\n"]
        for c in commits:
            from .widgets import human_date
            lines.append(f"{c.short}  {human_date(c.timestamp):<16}  {c.author:<22}  {c.subject}")
        self.show_text_dialog(f"Cronologia — {os.path.basename(path)}", "\n".join(lines))

    def show_help(self):
        self.show_text_dialog("Scorciatoie", HELP_TEXT)

    def closeEvent(self, event):
        self.settings["size"] = [self.width(), self.height()]
        save_settings(self.settings)
        super().closeEvent(event)


def _apply_palette(colors: dict):
    """Colori di base dell'applicazione: servono ai menu a tendina e ai tooltip,
    che non seguono sempre il foglio di stile."""
    from PySide6.QtGui import QColor, QPalette
    pal = QPalette()
    coppie = (
        (QPalette.Window, "bg"), (QPalette.WindowText, "text"),
        (QPalette.Base, "panel"), (QPalette.AlternateBase, "bg"),
        (QPalette.Text, "text"), (QPalette.Button, "panel"),
        (QPalette.ButtonText, "text"), (QPalette.Highlight, "sel"),
        (QPalette.HighlightedText, "selText"), (QPalette.ToolTipBase, "panel"),
        (QPalette.ToolTipText, "text"), (QPalette.PlaceholderText, "dim"),
        (QPalette.Link, "accent"),
    )
    for ruolo, chiave in coppie:
        pal.setColor(ruolo, QColor(colors[chiave]))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(colors["dim"]))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(colors["dim"]))
    QApplication.setPalette(pal)


def _repo_state(repo: str) -> str:
    g = os.path.join(repo, ".git")
    if os.path.isfile(g):          # worktree
        try:
            with open(g, encoding="utf-8") as fh:
                g = fh.read().split("gitdir:", 1)[1].strip()
        except Exception:
            return ""
    checks = [("MERGE_HEAD", "merge in corso"),
              ("rebase-merge", "rebase in corso"),
              ("rebase-apply", "rebase in corso"),
              ("CHERRY_PICK_HEAD", "cherry-pick in corso"),
              ("REVERT_HEAD", "revert in corso")]
    for name, label in checks:
        if os.path.exists(os.path.join(g, name)):
            return label
    return ""


HELP_TEXT = """Scorciatoie da tastiera

  Ctrl+N          Nuovo repository (git init)
  Ctrl+Shift+N    Clona un repository da URL
  Ctrl+O          Apri un repository
  Ctrl+R          Aggiorna
  Ctrl+1          Vai alle modifiche locali
  Ctrl+Invio      Commit (nel pannello modifiche)
  Ctrl+B          Nuovo branch
  Ctrl+Shift+F    Fetch
  Ctrl+Shift+L    Pull (solo fast-forward)
  Ctrl+Shift+P    Push
  Ctrl+Shift+S    Stash
  Ctrl+E          Apri la cartella del repository nel file manager
  Ctrl+,          Impostazioni (tema, merge automatico, storia letta)
  Ctrl+T          Cambia tema
  Ctrl+Q          Esci

Con il mouse

  Doppio clic su un branch nella sidebar  ->  checkout
  Doppio clic su un file non in stage     ->  stage
  Doppio clic su un file in stage         ->  unstage
  Tasto destro su un commit               ->  checkout, branch, tag, cherry-pick,
                                              revert, reset, confronti, copia SHA
  Selezione di due commit + tasto destro  ->  confronto fra i due

Note

  Il pulsante col nome del repository, accanto al filtro, apre l'elenco di quelli
  memorizzati: i locali si aprono subito, i remoti si clonano al volo. Si gestisce
  con Gestisci l'elenco, e ogni repository aperto ci finisce da solo.
  Clona da URL sa anche leggere l'elenco dei tuoi repository GitHub, se sul
  computer c'è la CLI gh autenticata.

  Repository > Nuovo repository crea la cartella, esegue git init e, se vuoi,
  prepara README.md e .gitignore con il primo commit.
  Git > Remote del repository aggiunge, modifica e rimuove i remote; lo stesso
  menu compare col tasto destro sulla sezione di un remote nella sidebar.

  La riga in cima al grafo, con il quadratino, rappresenta le modifiche
  non ancora committate: cliccandola si apre il pannello di commit.
  Pull è volutamente --ff-only: se serve un merge, usa Git > Merge.

  Merge automatico (Vista > Impostazioni, spento di default): quando tu e un
  collega avete cambiato le stesse righe, ForkPy unisce le due versioni invece
  di lasciare i marcatori <<<<<<< nel file. I binari restano da risolvere a
  mano e, salvo tua scelta diversa, il merge resta da controllare e committare.
"""
