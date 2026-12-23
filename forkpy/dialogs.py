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


# --------------------------------------------------------------------- clonazione

def _repo_name_from_url(url: str) -> str:
    url = url.strip().rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    name = url.split("/")[-1]
    if ":" in name and "/" not in url.split(":")[-1]:
        name = name.split(":")[-1]
    return re.sub(r"[^A-Za-z0-9._-]", "-", name) or "repository"


def gh_path() -> str:
    import shutil
    return shutil.which("gh") or ""


class GithubPicker(QDialog):
    """Elenco dei repository GitHub dell'utente, letto con la CLI gh."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("I miei repository GitHub")
        self.resize(860, 460)
        self.url = ""
        lay = QVBoxLayout(self)
        self.lbl = QLabel("Lettura dell'elenco da GitHub...")
        self.lbl.setObjectName("dim")
        lay.addWidget(self.lbl)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Repository", "Visibilità", "Aggiornato", "Descrizione"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tree.itemDoubleClicked.connect(lambda *_: self._accept())
        lay.addWidget(self.tree, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Scegli")
        bb.button(QDialogButtonBox.Cancel).setText("Annulla")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        from .widgets import submit
        submit(self._load, self._loaded, self._failed)

    @staticmethod
    def _load():
        import json
        import subprocess
        exe = gh_path()
        if not exe:
            raise RuntimeError(
                "La CLI 'gh' non è installata.\n\n"
                "Installala da https://cli.github.com oppure incolla l'URL a mano.")
        proc = subprocess.run(
            [exe, "repo", "list", "--limit", "200", "--json",
             "nameWithOwner,url,description,isPrivate,updatedAt"],
            capture_output=True, timeout=60)
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", "replace").strip()
            if "not logged" in err or "auth login" in err:
                raise RuntimeError("Non risulti autenticato su GitHub.\n\n"
                                   "Esegui 'gh auth login' in un terminale.")
            raise RuntimeError(err or "gh non ha restituito l'elenco.")
        return json.loads(proc.stdout.decode("utf-8", "replace") or "[]")

    def _loaded(self, repos):
        self.lbl.setText(f"{len(repos)} repository. Doppio clic per sceglierne uno.")
        for r in repos:
            updated = (r.get("updatedAt") or "")[:10]
            it = QTreeWidgetItem(self.tree, [
                r.get("nameWithOwner", ""),
                "privato" if r.get("isPrivate") else "pubblico",
                updated,
                (r.get("description") or "").strip(),
            ])
            it.setData(0, Qt.UserRole, (r.get("url") or "") + ".git")
        if repos:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))

    def _failed(self, msg):
        self.lbl.setText("Elenco non disponibile.")
        QMessageBox.information(self, "GitHub", msg)
        self.reject()

    def _accept(self):
        it = self.tree.currentItem()
        if it is None:
            return
        self.url = it.data(0, Qt.UserRole) or ""
        self.accept()


class CloneDialog(QDialog):
    """Clona un repository remoto in una cartella locale."""

    def __init__(self, start_dir: str, parent=None, url: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Clona repository")
        self.setMinimumWidth(640)
        lay = QVBoxLayout(self)
        intro = QLabel("Scarica una copia locale di un repository remoto "
                       "(GitHub, GitLab, server aziendale, cartella condivisa).")
        intro.setObjectName("dim")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        form = QFormLayout()
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        self.ed_url = QLineEdit(url)
        self.ed_url.setPlaceholderText("https://github.com/utente/progetto.git")
        b_gh = QPushButton("I miei repository GitHub...")
        b_gh.clicked.connect(self._pick_github)
        row.addWidget(self.ed_url, 1)
        row.addWidget(b_gh)
        w = QWidget()
        w.setLayout(row)
        form.addRow("URL:", w)

        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        self.ed_parent = QLineEdit(start_dir)
        b_dir = QPushButton("Sfoglia...")
        b_dir.clicked.connect(self._browse)
        row2.addWidget(self.ed_parent, 1)
        row2.addWidget(b_dir)
        w2 = QWidget()
        w2.setLayout(row2)
        form.addRow("Scarica in:", w2)

        self.ed_name = QLineEdit()
        self.ed_name.setPlaceholderText("nome della cartella")
        form.addRow("Cartella:", self.ed_name)
        lay.addLayout(form)

        self.chk_sub = QCheckBox("Scarica anche i sottomoduli")
        lay.addWidget(self.chk_sub)
        self.lbl_dest = QLabel("")
        self.lbl_dest.setObjectName("dim")
        self.lbl_dest.setWordWrap(True)
        lay.addWidget(self.lbl_dest)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Clona")
        bb.button(QDialogButtonBox.Cancel).setText("Annulla")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

        self.ed_url.textChanged.connect(self._url_changed)
        self.ed_name.textChanged.connect(self._update_dest)
        self.ed_parent.textChanged.connect(self._update_dest)
        self._url_changed(url)
        self.ed_url.setFocus()

    def _pick_github(self):
        dlg = GithubPicker(self)
        if dlg.exec() == QDialog.Accepted and dlg.url:
            self.ed_url.setText(dlg.url)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Dove scaricare il repository",
                                             self.ed_parent.text().strip() or
                                             os.path.expanduser("~"))
        if d:
            self.ed_parent.setText(d)

    def _url_changed(self, text: str):
        if text.strip():
            self.ed_name.setText(_repo_name_from_url(text))
        self._update_dest()

    def _update_dest(self):
        dest = self.destination()
        if not dest:
            self.lbl_dest.setText("")
        elif os.path.exists(dest) and os.listdir(dest):
            self.lbl_dest.setText(f"\u26A0 {dest} esiste e non è vuota.")
        else:
            self.lbl_dest.setText(f"Destinazione: {dest}")

    def destination(self) -> str:
        parent = os.path.expanduser(self.ed_parent.text().strip())
        name = self.ed_name.text().strip()
        return os.path.join(parent, name) if parent and name else ""

    def _accept(self):
        if not self.ed_url.text().strip():
            QMessageBox.information(self, "URL mancante",
                                    "Indica l'URL del repository da clonare.")
            return
        dest = self.destination()
        if not dest:
            QMessageBox.information(self, "Destinazione mancante",
                                    "Indica cartella di destinazione e nome.")
            return
        if os.path.exists(dest) and os.listdir(dest):
            QMessageBox.information(self, "Cartella non vuota",
                                    f"{dest}\n\nesiste già e contiene dei file.")
            return
        self.url = self.ed_url.text().strip()
        self.parent_dir = os.path.expanduser(self.ed_parent.text().strip())
        self.dest = dest
        self.submodules = self.chk_sub.isChecked()
        self.accept()


# --------------------------------------------------------------------- segnalibri

class BookmarksDialog(QDialog):
    """Gestisce l'elenco dei repository memorizzati (locali e remoti)."""

    def __init__(self, items: List[dict], parent=None):
        super().__init__(parent)
        self.items = [dict(i) for i in items]
        self.setWindowTitle("Repository memorizzati")
        self.resize(820, 420)
        lay = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Tipo", "Nome", "Percorso o URL"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(2, QHeaderView.Stretch)
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        for text, slot in (("Aggiungi cartella...", self.add_local),
                           ("Aggiungi URL remoto...", self.add_remote),
                           ("Apri la cartella", self.open_folder),
                           ("Rinomina...", self.rename),
                           ("Rimuovi", self.remove)):
            b = QPushButton(text)
            b.clicked.connect(slot)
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
        for i, it in enumerate(self.items):
            kind = "Locale" if it.get("kind") == "local" else "Remoto"
            target = it.get("path") if it.get("kind") == "local" else it.get("url")
            node = QTreeWidgetItem(self.tree, [kind, it.get("name", ""), target or ""])
            node.setData(0, Qt.UserRole, i)
            if it.get("kind") == "local" and not os.path.isdir(target or ""):
                node.setText(0, "Locale \u26A0")
                node.setToolTip(0, "La cartella non esiste più")

    def _index(self) -> Optional[int]:
        it = self.tree.currentItem()
        return None if it is None else it.data(0, Qt.UserRole)

    def add_local(self):
        d = QFileDialog.getExistingDirectory(self, "Cartella del repository",
                                             os.path.expanduser("~"))
        if not d:
            return
        root = gitlib.find_repo_root(d) or d
        if any(x.get("path") == root for x in self.items):
            return
        self.items.append({"kind": "local", "path": root,
                           "name": os.path.basename(root.rstrip("/"))})
        self.refresh()

    def add_remote(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Aggiungi un repository remoto all'elenco")
        dlg.setMinimumWidth(560)
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        ed_url = QLineEdit()
        ed_url.setPlaceholderText("https://github.com/utente/progetto.git")
        ed_name = QLineEdit()
        ed_name.setPlaceholderText("facoltativo: nome con cui ricordarlo")
        form.addRow("URL:", ed_url)
        form.addRow("Nome:", ed_name)
        lay.addLayout(form)
        hint = QLabel("Il repository viene solo memorizzato nell'elenco: "
                      "lo clonerai quando lo scegli dal menu.")
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Annulla")
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        ed_url.setFocus()
        if dlg.exec() != QDialog.Accepted:
            return
        url = ed_url.text().strip()
        if not url:
            return
        name = ed_name.text().strip() or _repo_name_from_url(url)
        if any(x.get("url") == url for x in self.items):
            return
        self.items.append({"kind": "remote", "url": url, "name": name})
        self.refresh()

    def open_folder(self):
        i = self._index()
        if i is None:
            return
        item = self.items[i]
        if item.get("kind") != "local":
            QMessageBox.information(self, "Repository remoto",
                                    "Questo repository non è ancora stato clonato: "
                                    "non c'è una cartella da aprire.")
            return
        win = self.parent().window() if self.parent() else None
        if win is not None and hasattr(win, "open_in_file_manager"):
            win.open_in_file_manager(item.get("path", ""))

    def rename(self):
        i = self._index()
        if i is None:
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "Rinomina", "Nome da mostrare:",
                                        QLineEdit.Normal, self.items[i].get("name", ""))
        if ok and name.strip():
            self.items[i]["name"] = name.strip()
            self.refresh()

    def remove(self):
        i = self._index()
        if i is None:
            return
        del self.items[i]
        self.refresh()


# --------------------------------------------------------------------- impostazioni

MERGE_DEFAULT = {"auto": False, "strategia": "union", "verifica": True}
STRATEGIE = [
    ("union", "Unisci entrambe le versioni (tiene le righe di tutti e due)"),
    ("ours", "Tieni le mie modifiche dove c'è conflitto"),
    ("theirs", "Tieni le modifiche dell'altro ramo dove c'è conflitto"),
]


class SettingsDialog(QDialog):
    """Impostazioni generali del programma."""

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QComboBox, QGroupBox, QSpinBox
        self.setWindowTitle("Impostazioni")
        self.setMinimumWidth(640)
        s = settings
        merge = dict(MERGE_DEFAULT)
        merge.update(s.get("merge") or {})
        lay = QVBoxLayout(self)

        # --- aspetto
        g1 = QGroupBox("Aspetto")
        f1 = QFormLayout(g1)
        self.cmb_tema = QComboBox()
        self.cmb_tema.addItem("Scuro", "dark")
        self.cmb_tema.addItem("Chiaro", "light")
        self.cmb_tema.setCurrentIndex(1 if s.get("theme") == "light" else 0)
        f1.addRow("Tema:", self.cmb_tema)
        self.spin_commit = QSpinBox()
        self.spin_commit.setRange(500, 200000)
        self.spin_commit.setSingleStep(1000)
        self.spin_commit.setValue(int(s.get("max_commits", 20000)))
        self.spin_commit.setSuffix(" commit")
        f1.addRow("Storia letta al massimo:", self.spin_commit)
        lay.addWidget(g1)

        # --- merge automatico
        g2 = QGroupBox("Merge automatico")
        v2 = QVBoxLayout(g2)
        self.chk_auto = QCheckBox(
            "Risolvi da solo i conflitti di merge, prendendo le modifiche di entrambi i rami")
        self.chk_auto.setChecked(bool(merge.get("auto")))
        v2.addWidget(self.chk_auto)
        spiega = QLabel(
            "Quando due persone toccano file diversi, git unisce già tutto da solo. "
            "Questa opzione interviene nel caso difficile: quando entrambi avete "
            "cambiato le stesse righe. ForkPy allora unisce le due versioni invece di "
            "fermarsi e lasciarti i marcatori <<<<<<< nel file.")
        spiega.setWordWrap(True)
        spiega.setObjectName("dim")
        v2.addWidget(spiega)
        f2 = QFormLayout()
        self.cmb_strategia = QComboBox()
        for key, testo in STRATEGIE:
            self.cmb_strategia.addItem(testo, key)
        idx = max(0, [k for k, _ in STRATEGIE].index(merge.get("strategia", "union"))
                  if merge.get("strategia", "union") in [k for k, _ in STRATEGIE] else 0)
        self.cmb_strategia.setCurrentIndex(idx)
        f2.addRow("Nelle righe in conflitto:", self.cmb_strategia)
        v2.addLayout(f2)
        self.chk_verifica = QCheckBox(
            "Non committare il merge: lascialo da controllare nel pannello delle modifiche")
        self.chk_verifica.setChecked(bool(merge.get("verifica", True)))
        v2.addWidget(self.chk_verifica)
        avviso = QLabel(
            "\u26A0 Unire automaticamente righe che si sovrappongono può produrre codice "
            "che non compila o che fa due volte la stessa cosa: rileggi sempre il "
            "risultato prima di pubblicarlo. I file binari restano da risolvere a mano.")
        avviso.setWordWrap(True)
        avviso.setStyleSheet("color: #e0a33a;")
        v2.addWidget(avviso)
        lay.addWidget(g2)

        # Le opzioni restano sempre modificabili: una nota avvisa quando la
        # casella principale è spenta, invece di bloccare i controlli.
        self.lbl_spento = QLabel(
            "La casella qui sopra è spenta: queste due scelte entreranno in uso "
            "quando la attiverai.")
        self.lbl_spento.setWordWrap(True)
        self.lbl_spento.setObjectName("dim")
        v2.addWidget(self.lbl_spento)
        self.lbl_spento.setVisible(not self.chk_auto.isChecked())
        self.chk_auto.toggled.connect(
            lambda on: self.lbl_spento.setVisible(not on))

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Annulla")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def valori(self) -> dict:
        return {
            "theme": self.cmb_tema.currentData(),
            "max_commits": self.spin_commit.value(),
            "merge": {
                "auto": self.chk_auto.isChecked(),
                "strategia": self.cmb_strategia.currentData(),
                "verifica": self.chk_verifica.isChecked(),
            },
        }


class MergeReportDialog(QDialog):
    """Riepilogo di che cosa ha fatto il merge automatico."""

    def __init__(self, risolti, irrisolti, titolo: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Merge automatico")
        self.resize(760, 420)
        lay = QVBoxLayout(self)
        testa = QLabel(titolo)
        testa.setWordWrap(True)
        testa.setObjectName("title")
        lay.addWidget(testa)
        tree = QTreeWidget()
        tree.setHeaderLabels(["File", "Esito"])
        tree.setRootIsDecorated(False)
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        for path, nota in risolti:
            it = QTreeWidgetItem(tree, [path, "\u2713 " + nota])
            it.setForeground(1, QColor_("#6bbf59"))
        for path, nota in irrisolti:
            it = QTreeWidgetItem(tree, [path, "\u2717 " + nota])
            it.setForeground(1, QColor_("#d4607f"))
        lay.addWidget(tree, 1)
        nota = QLabel("Controlla il risultato prima di committare: le righe unite "
                      "automaticamente possono richiedere una sistemata.")
        nota.setWordWrap(True)
        nota.setObjectName("dim")
        lay.addWidget(nota)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Chiudi")
        bb.rejected.connect(self.accept)
        lay.addWidget(bb)


def QColor_(nome):
    from PySide6.QtGui import QBrush, QColor
    return QBrush(QColor(nome))
