"""Wrapper sottile attorno all'eseguibile git."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional

SEP = "\x01"
REC = "\x02"


class GitError(Exception):
    def __init__(self, args, code, out, err):
        self.args_list = args
        self.code = code
        self.out = out
        self.err = err
        msg = (err or out or "").strip() or f"git ha restituito il codice {code}"
        super().__init__(msg)

    def command(self) -> str:
        return "git " + " ".join(self.args_list)


def _env():
    env = dict(os.environ)
    # Mai chiedere credenziali su terminale: bloccherebbe la GUI.
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_PAGER"] = "cat"
    # Nessun comando deve mai aprire un editor: bloccherebbe l'interfaccia per sempre.
    env["GIT_EDITOR"] = "true"
    env["EDITOR"] = "true"
    env["VISUAL"] = "true"
    env["LC_ALL"] = "C"
    env.pop("GIT_ASKPASS", None)
    env.pop("SSH_ASKPASS", None)
    env["GIT_SSH_COMMAND"] = env.get("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    return env


def run(repo: str, args: List[str], check: bool = True, timeout: int = 180,
        stdin_data: Optional[str] = None) -> str:
    """Esegue git nel repo e restituisce stdout come testo."""
    cmd = ["git", "-c", "color.ui=false", "-c", "core.quotepath=false"] + args
    proc = subprocess.run(
        cmd, cwd=repo, env=_env(), timeout=timeout,
        input=stdin_data.encode() if stdin_data is not None else None,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    out = proc.stdout.decode("utf-8", "replace")
    err = proc.stderr.decode("utf-8", "replace")
    if check and proc.returncode != 0:
        raise GitError(args, proc.returncode, out, err)
    return out


def run_full(repo: str, args: List[str], timeout: int = 600):
    """Come run() ma restituisce (codice, stdout+stderr) senza sollevare eccezioni."""
    cmd = ["git", "-c", "color.ui=false", "-c", "core.quotepath=false"] + args
    proc = subprocess.run(cmd, cwd=repo, env=_env(), timeout=timeout,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def find_repo_root(path: str) -> Optional[str]:
    try:
        out = run(path, ["rev-parse", "--show-toplevel"]).strip()
        return out or None
    except Exception:
        return None


# --------------------------------------------------------------------------- modelli

@dataclass
class Commit:
    sha: str
    parents: List[str]
    author: str
    email: str
    timestamp: int
    refs: List[str]
    subject: str
    body: str
    committer: str = ""
    commit_ts: int = 0

    @property
    def short(self) -> str:
        return self.sha[:8]

    @property
    def is_merge(self) -> bool:
        return len(self.parents) > 1


@dataclass
class WipRow:
    """Riga virtuale 'Modifiche non committate' in cima al grafo."""
    sha = None
    parents: List[str] = field(default_factory=list)
    author = ""
    email = ""
    timestamp = 0
    refs: List[str] = field(default_factory=list)
    subject = "Modifiche non committate"
    body = ""
    staged = 0
    unstaged = 0
    short = ""
    is_merge = False


@dataclass
class Branch:
    name: str
    sha: str
    upstream: str = ""
    ahead: int = 0
    behind: int = 0
    is_head: bool = False
    remote: bool = False


@dataclass
class ChangedFile:
    path: str
    status: str          # M, A, D, R, C, U, ?
    old_path: str = ""
    staged: bool = False

    @property
    def display(self) -> str:
        if self.old_path:
            return f"{self.old_path} \u2192 {self.path}"
        return self.path


STATUS_LABEL = {
    "M": "Modificato", "A": "Aggiunto", "D": "Eliminato", "R": "Rinominato",
    "C": "Copiato", "U": "Conflitto", "?": "Non tracciato", "T": "Tipo cambiato",
}


# --------------------------------------------------------------------------- lettura

LOG_FMT = SEP.join(["%H", "%P", "%an", "%ae", "%at", "%D", "%cn", "%ct", "%s", "%b"]) + REC


def log(repo: str, limit: int = 0, all_refs: bool = True, extra: Optional[List[str]] = None) -> List[Commit]:
    args = ["log", "--date-order", f"--pretty=format:{LOG_FMT}"]
    if all_refs:
        args += ["--all", "HEAD"]
    if limit:
        args += [f"-n{limit}"]
    if extra:
        args += extra
    out = run(repo, args)
    commits: List[Commit] = []
    for rec in out.split(REC):
        rec = rec.strip("\n")
        if not rec:
            continue
        f = rec.split(SEP)
        if len(f) < 10:
            continue
        refs = [r.strip() for r in f[5].split(",") if r.strip()] if f[5] else []
        commits.append(Commit(
            sha=f[0], parents=f[1].split() if f[1] else [],
            author=f[2], email=f[3], timestamp=int(f[4] or 0), refs=refs,
            committer=f[6], commit_ts=int(f[7] or 0),
            subject=f[8], body=f[9],
        ))
    return commits


def head_info(repo: str):
    """(nome_branch_o_None, sha, detached)"""
    try:
        sha = run(repo, ["rev-parse", "HEAD"]).strip()
    except GitError:
        # repository senza commit: il branch esiste già come riferimento simbolico
        try:
            name = run(repo, ["symbolic-ref", "--short", "HEAD"]).strip()
        except GitError:
            name = ""
        return (name or None, "", False)
    name = run(repo, ["rev-parse", "--abbrev-ref", "HEAD"]).strip()
    if name == "HEAD":
        return (None, sha, True)
    return (name, sha, False)


def _parse_track(track: str):
    ahead = behind = 0
    t = track.strip("[]")
    for part in t.split(","):
        part = part.strip()
        if part.startswith("ahead "):
            ahead = int(part[6:])
        elif part.startswith("behind "):
            behind = int(part[7:])
    return ahead, behind


def branches(repo: str, remote: bool = False) -> List[Branch]:
    fmt = SEP.join(["%(refname:short)", "%(objectname)", "%(upstream:short)",
                    "%(upstream:track)", "%(HEAD)"])
    args = ["branch", "--format=" + fmt]
    if remote:
        args.insert(1, "-r")
    out = run(repo, args)
    res = []
    for line in out.splitlines():
        if not line.strip():
            continue
        f = line.split(SEP)
        if len(f) < 5:
            continue
        if "->" in f[0]:      # origin/HEAD -> origin/main
            continue
        a, b = _parse_track(f[3])
        res.append(Branch(name=f[0], sha=f[1], upstream=f[2], ahead=a, behind=b,
                          is_head=(f[4].strip() == "*"), remote=remote))
    return res


def tags(repo: str):
    fmt = SEP.join(["%(refname:short)", "%(objectname)", "%(*objectname)"])
    out = run(repo, ["tag", "--sort=-creatordate", "--format=" + fmt])
    res = []
    for line in out.splitlines():
        if not line.strip():
            continue
        f = line.split(SEP)
        res.append((f[0], (f[2] if len(f) > 2 and f[2] else f[1])))
    return res


def stashes(repo: str):
    out = run(repo, ["stash", "list", f"--pretty=format:%gd{SEP}%H{SEP}%s"])
    res = []
    for line in out.splitlines():
        if not line.strip():
            continue
        f = line.split(SEP)
        if len(f) >= 3:
            res.append((f[0], f[1], f[2]))
    return res


def remotes(repo: str):
    out = run(repo, ["remote"])
    return [r for r in out.split()]


def status(repo: str):
    """(staged, unstaged, conflicts) come liste di ChangedFile."""
    out = run(repo, ["status", "--porcelain=v1", "-z", "-uall"])
    items = out.split("\0")
    staged, unstaged, conflicts = [], [], []
    i = 0
    while i < len(items):
        entry = items[i]
        i += 1
        if len(entry) < 3:
            continue
        x, y, path = entry[0], entry[1], entry[3:]
        old = ""
        if x in "RC":
            if i < len(items):
                old = items[i]
                i += 1
        if x == "U" or y == "U" or (x == "A" and y == "A") or (x == "D" and y == "D"):
            conflicts.append(ChangedFile(path, "U", old, staged=False))
            continue
        if x not in " ?":
            staged.append(ChangedFile(path, x, old, staged=True))
        if y not in " ":
            unstaged.append(ChangedFile(path, y, "", staged=False))
        if x == "?" and y == "?":
            unstaged.append(ChangedFile(path, "?", "", staged=False))
    # dedup non tracciati (?? finisce sia in x che in y)
    seen = set()
    uniq = []
    for f in unstaged:
        key = (f.path, f.status)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(f)
    return staged, uniq, conflicts


def commit_files(repo: str, sha: str, parents: List[str]) -> List[ChangedFile]:
    if not parents:
        out = run(repo, ["show", "--name-status", "--format=", "-z", sha])
    else:
        out = run(repo, ["diff", "--name-status", "-z", parents[0], sha])
    items = [i for i in out.split("\0")]
    res = []
    i = 0
    while i < len(items):
        st = items[i]
        i += 1
        if not st:
            continue
        code = st[0]
        if code in "RC":
            old = items[i] if i < len(items) else ""
            new = items[i + 1] if i + 1 < len(items) else ""
            i += 2
            res.append(ChangedFile(new, code, old))
        else:
            path = items[i] if i < len(items) else ""
            i += 1
            if path:
                res.append(ChangedFile(path, code))
    return res


def commit_diff(repo: str, sha: str, parents: List[str], path: str, context: int = 3) -> str:
    if not parents:
        return run(repo, ["show", "--format=", f"-U{context}", sha, "--", path], check=False)
    return run(repo, ["diff", f"-U{context}", parents[0], sha, "--", path], check=False)


def worktree_diff(repo: str, path: str, staged: bool, untracked: bool = False,
                  context: int = 3) -> str:
    if untracked:
        full = os.path.join(repo, path)
        try:
            if os.path.getsize(full) > 2_000_000:
                return "(file non tracciato troppo grande per l'anteprima)"
            with open(full, "r", encoding="utf-8", errors="replace") as fh:
                body = fh.read()
        except OSError as exc:
            return f"(impossibile leggere il file: {exc})"
        lines = body.splitlines()
        head = [f"--- /dev/null", f"+++ b/{path}", f"@@ -0,0 +1,{len(lines)} @@"]
        return "\n".join(head + ["+" + ln for ln in lines])
    args = ["diff", f"-U{context}"]
    if staged:
        args.append("--cached")
    args += ["--", path]
    return run(repo, args, check=False)


def file_at(repo: str, sha: str, path: str) -> str:
    return run(repo, ["show", f"{sha}:{path}"], check=False)


def commit_stat(repo: str, sha: str) -> str:
    return run(repo, ["show", "--stat", "--format=", sha], check=False)


# --------------------------------------------------------------------------- merge assistito

def unmerged_files(repo: str):
    """File in conflitto con i tre stadi: {path: {1: sha, 2: sha, 3: sha}}."""
    out = run(repo, ["ls-files", "-u", "-z"])
    res = {}
    for entry in out.split("\0"):
        if not entry:
            continue
        meta, _, path = entry.partition("\t")
        parts = meta.split()
        if len(parts) != 3 or not path:
            continue
        _mode, sha, stage = parts
        res.setdefault(path, {})[int(stage)] = sha
    return res


def _blob_bytes(repo: str, sha: str) -> bytes:
    cmd = ["git", "cat-file", "blob", sha]
    proc = subprocess.run(cmd, cwd=repo, env=_env(), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
    return proc.stdout


def _looks_binary(data: bytes) -> bool:
    return b"\0" in data[:8000]


def auto_merge_file(repo: str, path: str, stages: dict, mode: str = "union"):
    """Risolve un singolo file in conflitto.

    mode: union (tiene entrambe le versioni), ours, theirs.
    Restituisce (risolto: bool, descrizione: str).
    """
    import tempfile

    full = os.path.join(repo, path)
    ours_sha, theirs_sha, base_sha = stages.get(2), stages.get(3), stages.get(1)

    # Cancellato da una parte e modificato dall'altra: teniamo la versione che esiste.
    if ours_sha and not theirs_sha:
        run(repo, ["checkout", "--ours", "--", path], check=False)
        run(repo, ["add", "--", path])
        return True, "cancellato dall'altro ramo: tenuta la tua versione"
    if theirs_sha and not ours_sha:
        run(repo, ["checkout", "--theirs", "--", path], check=False)
        run(repo, ["add", "--", path])
        return True, "cancellato da te: tenuta la versione dell'altro ramo"
    if not ours_sha and not theirs_sha:
        return False, "nessuna delle due versioni è disponibile"

    if mode in ("ours", "theirs"):
        run(repo, ["checkout", "--" + mode, "--", path], check=False)
        run(repo, ["add", "--", path])
        return True, "tenute le modifiche " + ("tue" if mode == "ours" else "dell'altro ramo")

    ours = _blob_bytes(repo, ours_sha)
    theirs = _blob_bytes(repo, theirs_sha)
    base = _blob_bytes(repo, base_sha) if base_sha else b""
    if _looks_binary(ours) or _looks_binary(theirs) or _looks_binary(base):
        return False, "file binario: va scelta una delle due versioni a mano"

    tmp = tempfile.mkdtemp(prefix="forkpy-merge-")
    try:
        names = {}
        for key, data in (("ours", ours), ("base", base), ("theirs", theirs)):
            names[key] = os.path.join(tmp, key)
            with open(names[key], "wb") as fh:
                fh.write(data)
        proc = subprocess.run(
            ["git", "merge-file", "--union", "-p", names["ours"], names["base"],
             names["theirs"]],
            cwd=repo, env=_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode < 0:
            return False, "git merge-file non è riuscito a unire il file"
        os.makedirs(os.path.dirname(full) or repo, exist_ok=True)
        with open(full, "wb") as fh:
            fh.write(proc.stdout)
        run(repo, ["add", "--", path])
        return True, "unite le modifiche di entrambi i rami"
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def merge_in_progress(repo: str) -> bool:
    return os.path.exists(os.path.join(repo, ".git", "MERGE_HEAD"))
