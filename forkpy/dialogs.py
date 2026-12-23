"""Dialoghi per creare un repository e gestire i remote."""
from __future__ import annotations

import os
import re
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from . import gitlib

BRANCH_OK = re.compile(r"^[A-Za-z0-9._][A-Za-z0-9._/-]*$")
REMOTE_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

README_TEMPLATE = """# {name}

Descrivi qui il progetto.

## Installazione

## Uso

## Licenza
"""


class InitDialog(QDialog):
    """Crea un repository git in una cartella nuova o esistente."""

    def __init__(self, start_dir: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nuovo repository")
        self.setMinimumWidth(560)
        self.path = ""
        lay = QVBoxLayout(self)

        intro = QLabel("Crea un repository git in una cartella. Se la cartella non "
                       "esiste viene creata.")
        intro.setObjectName("dim")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        row = QHBoxLayout()
        self.ed_path = QLineEdit(start_dir)
        self.ed_path.setPlaceholderText("/home/utente/progetti/mio-progetto")
        btn = QPushButton("Sfoglia...")
        btn.clicked.connect(self._browse)
        row.addWidget(self.ed_path, 1)
        row.addWidget(btn)
        wrap = QWidget()
        wrap.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        form.addRow("Cartella:", wrap)

        self.ed_branch = QLineEdit("main")
        form.addRow("Branch iniziale:", self.ed_branch)
        lay.addLayout(form)

        self.chk_readme = QCheckBox("Crea un README.md iniziale")
        self.chk_readme.setChecked(True)
        self.chk_gitignore = QCheckBox("Crea un .gitignore di base (Python, editor, sistema)")
        self.chk_commit = QCheckBox("Fai subito il primo commit dei file creati")
        self.chk_commit.setChecked(True)
        for c in (self.chk_readme, self.chk_gitignore, self.chk_commit):
            lay.addWidget(c)

        self.lbl_warn = QLabel("")
        self.lbl_warn.setWordWrap(True)
        lay.addWidget(self.lbl_warn)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Annulla")
        bb.button(QDialogButtonBox.Ok).setText("Crea")
        bb.button(QDialogButtonBox.Ok).setDefault(True)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.ed_path.textChanged.connect(self._check)
        self._check()

    def _browse(self):
        start = self.ed_path.text().strip() or os.path.expanduser("~")
        while start and not os.path.isdir(start):
            start = os.path.dirname(start)
        d = QFileDialog.getExistingDirectory(self, "Cartella del repository", start)
        if d:
            self.ed_path.setText(d)

    def _check(self):
        path = self.ed_path.text().strip()
        if path and os.path.isdir(os.path.join(path, ".git")):
            self.lbl_warn.setText("\u26A0 La cartella contiene già un repository: "
                                  "verrà semplicemente aperto.")
        elif path and os.path.isdir(path) and os.listdir(path):
            self.lbl_warn.setText("La cartella esiste e non è vuota: i file presenti "
                                  "non verranno toccati.")
        else:
            self.lbl_warn.setText("")

    def _accept(self):
        path = os.path.expanduser(self.ed_path.text().strip())
        branch = self.ed_branch.text().strip() or "main"
        if not path:
            QMessageBox.information(self, "Cartella mancante",
                                    "Indica la cartella del repository.")
            return
        if not BRANCH_OK.match(branch) or branch.endswith(".lock"):
            QMessageBox.information(self, "Nome non valido",
                                    f"'{branch}' non è un nome di branch valido.")
            return
        self.path, self.branch = path, branch
        self.accept()

    def result_options(self):
        return {
            "path": self.path,
            "branch": self.ed_branch.text().strip() or "main",
            "readme": self.chk_readme.isChecked(),
            "gitignore": self.chk_gitignore.isChecked(),
            "commit": self.chk_commit.isChecked(),
        }


GITIGNORE_TEMPLATE = """# Python
__pycache__/
*.py[cod]
.venv/
venv/
build/
dist/
*.egg-info/

# editor
.vscode/
.idea/
*.swp

# sistema
.DS_Store
Thumbs.db
"""


def create_repository(opts: dict) -> Tuple[str, List[str]]:
    """Crea la cartella, esegue git init e i file iniziali.
    Restituisce (percorso, elenco delle operazioni svolte)."""
    path = opts["path"]
    done: List[str] = []
    os.makedirs(path, exist_ok=True)
    if not os.path.isdir(os.path.join(path, ".git")):
        gitlib.run(path, ["init", "-b", opts["branch"]])
        done.append(f"git init -b {opts['branch']}")
    created = []
    if opts.get("readme"):
        target = os.path.join(path, "README.md")
        if not os.path.exists(target):
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(README_TEMPLATE.format(name=os.path.basename(path.rstrip("/"))))
            created.append("README.md")
    if opts.get("gitignore"):
        target = os.path.join(path, ".gitignore")
        if not os.path.exists(target):
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(GITIGNORE_TEMPLATE)
            created.append(".gitignore")
    if created:
        done.append("creati " + ", ".join(created))
    if created and opts.get("commit"):
        gitlib.run(path, ["add", "--"] + created)
        gitlib.run(path, ["commit", "-m", "Primo commit"])
        done.append("primo commit")
    return path, done


class RemoteEditDialog(QDialog):
    """Aggiunge o modifica un singolo remote."""

    def __init__(self, parent=None, name: str = "origin", url: str = "",
                 editing: bool = False):
        super().__init__(parent)
        self.setWindowTitle("Modifica remote" if editing else "Aggiungi remote")
        self.setMinimumWidth(560)
        self.editing = editing
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_name = QLineEdit(name)
        self.ed_name.setReadOnly(editing)
        self.ed_url = QLineEdit(url)
        self.ed_url.setPlaceholderText("https://github.com/utente/progetto.git")
        form.addRow("Nome:", self.ed_name)
        form.addRow("URL:", self.ed_url)
        lay.addLayout(form)
        hint = QLabel("Esempi: https://github.com/utente/progetto.git · "
                      "git@github.com:utente/progetto.git · /percorso/repo.git")
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.chk_fetch = QCheckBox("Scarica subito i riferimenti (fetch)")
        self.chk_fetch.setChecked(not editing)
        lay.addWidget(self.chk_fetch)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Annulla")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        (self.ed_url if editing else self.ed_name).setFocus()

    def _accept(self):
        name = self.ed_name.text().strip()
        url = self.ed_url.text().strip()
        if not REMOTE_OK.match(name):
            QMessageBox.information(self, "Nome non valido",
                                    "Il nome del remote può contenere lettere, cifre, "
                                    "punto, trattino e trattino basso.")
            return
        if not url:
            QMessageBox.information(self, "URL mancante", "Indica l'URL del remote.")
            return
        self.name, self.url = name, url
        self.accept()


class RemotesDialog(QDialog):
    """Elenco dei remote con aggiunta, modifica e rimozione."""

    def __init__(self, repo: str, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.changed = False
        self.to_fetch: List[str] = []
        self.setWindowTitle("Remote del repository")
        self.resize(720, 320)
        lay = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Nome", "URL"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tree.itemDoubleClicked.connect(lambda *_: self.edit())
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        b_add = QPushButton("Aggiungi...")
        b_edit = QPushButton("Modifica URL...")
        b_del = QPushButton("Rimuovi")
        b_add.clicked.connect(self.add)
        b_edit.clicked.connect(self.edit)
        b_del.clicked.connect(self.remove)
        for b in (b_add, b_edit, b_del):
            row.addWidget(b)
        row.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Chiudi")
        bb.rejected.connect(self.accept)
        row.addWidget(bb)
        lay.addLayout(row)
        self.refresh()

    def refresh(self):
        self.tree.clear()
        try:
            out = gitlib.run(self.repo, ["remote", "-v"])
        except gitlib.GitError as exc:
            QMessageBox.critical(self, "Errore", str(exc))
            return
        seen = {}
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] not in seen:
                seen[parts[0]] = parts[1]
        for name, url in seen.items():
            QTreeWidgetItem(self.tree, [name, url])
        if not seen:
            it = QTreeWidgetItem(self.tree, ["", "Nessun remote configurato"])
            it.setFlags(Qt.ItemIsEnabled)
        else:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))

    def _current(self) -> Optional[Tuple[str, str]]:
        it = self.tree.currentItem()
        if it is None or not it.text(0):
            return None
        return it.text(0), it.text(1)

    def _git(self, args) -> bool:
        try:
            gitlib.run(self.repo, args)
        except gitlib.GitError as exc:
            QMessageBox.critical(self, "Operazione non riuscita",
                                 f"{exc.command()}\n\n{exc}")
            return False
        self.changed = True
        self.refresh()
        return True

    def add(self):
        existing = {self.tree.topLevelItem(i).text(0)
                    for i in range(self.tree.topLevelItemCount())}
        dlg = RemoteEditDialog(self, name="origin" if "origin" not in existing else "",
                               url="")
        if dlg.exec() != QDialog.Accepted:
            return
        if dlg.name in existing:
            QMessageBox.information(self, "Nome già usato",
                                    f"Esiste già un remote chiamato '{dlg.name}'.")
            return
        if self._git(["remote", "add", dlg.name, dlg.url]) and dlg.chk_fetch.isChecked():
            self.to_fetch.append(dlg.name)

    def edit(self):
        cur = self._current()
        if not cur:
            return
        name, url = cur
        dlg = RemoteEditDialog(self, name=name, url=url, editing=True)
        if dlg.exec() != QDialog.Accepted:
            return
        if self._git(["remote", "set-url", name, dlg.url]) and dlg.chk_fetch.isChecked():
            self.to_fetch.append(name)

    def remove(self):
        cur = self._current()
        if not cur:
            return
        name, url = cur
        if QMessageBox.question(
                self, "Rimuovere il remote?",
                f"Rimuovere '{name}' ({url})?\n\nIl repository remoto non viene toccato: "
                "spariscono solo il collegamento e i branch remoti locali.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self._git(["remote", "remove", name])


class IdentityDialog(QDialog):
    """Chiede nome ed email per i commit quando git non li conosce."""

    def __init__(self, repo: str, parent=None, name: str = "", email: str = ""):
        super().__init__(parent)
        self.repo = repo
        self.setWindowTitle("Identità per i commit")
        self.setMinimumWidth(540)
        lay = QVBoxLayout(self)
        intro = QLabel("git registra in ogni commit chi lo ha fatto, ma su questo "
                       "computer non è ancora configurato nessun nome.")
        intro.setWordWrap(True)
        intro.setObjectName("dim")
        lay.addWidget(intro)
        form = QFormLayout()
        self.ed_name = QLineEdit(name)
        self.ed_name.setPlaceholderText("Nome Cognome")
        self.ed_email = QLineEdit(email)
        self.ed_email.setPlaceholderText("nome@esempio.it")
        form.addRow("Nome:", self.ed_name)
        form.addRow("Email:", self.ed_email)
        lay.addLayout(form)
        self.chk_global = QCheckBox("Usa questa identità in tutti i repository "
                                    "(git config --global)")
        self.chk_global.setChecked(True)
        lay.addWidget(self.chk_global)
        hint = QLabel("L'email finisce nella storia del repository: se lo pubblichi, "
                      "sarà visibile. Puoi usare un indirizzo di sola facciata, per "
                      "esempio quello noreply di GitHub.")
        hint.setWordWrap(True)
        hint.setObjectName("dim")
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Annulla")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.ed_name.setFocus()

    def _accept(self):
        if not self.ed_name.text().strip() or not self.ed_email.text().strip():
            QMessageBox.information(self, "Dati mancanti",
                                    "Servono sia il nome sia l'email.")
            return
        self.accept()

    def apply(self) -> bool:
        scope = ["--global"] if self.chk_global.isChecked() else []
        try:
            gitlib.run(self.repo, ["config"] + scope + ["user.name",
                                                        self.ed_name.text().strip()])
            gitlib.run(self.repo, ["config"] + scope + ["user.email",
                                                        self.ed_email.text().strip()])
        except gitlib.GitError as exc:
            QMessageBox.critical(self, "Impossibile salvare l'identità", str(exc))
            return False
        return True


def current_identity(repo: str) -> Tuple[str, str]:
    name = gitlib.run(repo, ["config", "user.name"], check=False).strip()
    email = gitlib.run(repo, ["config", "user.email"], check=False).strip()
    return name, email


def ensure_identity(repo: str, parent=None) -> bool:
    """Se mancano nome o email per i commit, li chiede. True se ora ci sono."""
    name, email = current_identity(repo)
    if name and email:
        return True
    dlg = IdentityDialog(repo, parent, name, email)
    if dlg.exec() != QDialog.Accepted:
        return False
    return dlg.apply()
