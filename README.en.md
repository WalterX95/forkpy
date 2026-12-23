<p align="center">
  <img src="docs/banner-en.png" alt="ForkPy" width="880">
</p>

<p align="center">
  <a href="README.md">🇮🇹 Italiano</a> · <b>🇬🇧 English</b>
</p>

# ForkPy

**A graphical git client for Linux, in the style of [Fork](https://git-fork.com/).**
Written in Python with Qt 6 (PySide6): a colour-coded commit graph, side-by-side
diffs, staging and committing one click away — no commands to memorise.

> The user interface is in Italian. Everything else — code, API, packaging — is
> language neutral, and an English interface is on the wish list.

![ForkPy, main view](docs/screenshot.png)

## Installation

### Debian/Ubuntu package (recommended)

Download `forkpy_1.3.1_amd64.deb` from the latest
[release](https://github.com/WalterX95/forkpy/releases/latest) and install it:

```bash
sudo apt install ./forkpy_1.3.1_amd64.deb
```

The executable is self-contained: Qt 6 and the Python interpreter are bundled, so
**neither pip nor a virtual environment is required**. After installation you will
find *ForkPy* in the applications menu, or run `forkpy` (optionally with a
repository folder: `forkpy ~/projects/my-repo`).

Tested on Ubuntu 24.04 LTS (amd64).

### From source

```bash
git clone https://github.com/WalterX95/forkpy.git
cd forkpy
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./forkpy.sh                     # or: .venv/bin/python -m forkpy
```

On Ubuntu 24.04 Qt 6 needs a library that is not always installed:

```bash
sudo apt install libxcb-cursor0
```

### Rebuilding the .deb package

```bash
.venv/bin/pip install pyinstaller
packaging/build-deb.sh 1.3.1    # output in dist/
```

## What it does

**Repository history**

- colour-coded lane graph with curves between branches, a filled dot for ordinary
  commits, a hollow circle for merges, a ring around `HEAD`
- badges for local branches, remote branches and tags, right on the row
- a row at the top for uncommitted changes
- quick filter over message, author and SHA
- commit details: author, date, parents, file list and coloured diff

**Repositories**

- **clone from a URL** (GitHub, GitLab, company server, shared folder), choosing
  the destination and whether to fetch submodules; if the
  [gh](https://cli.github.com) CLI is installed and authenticated, a button lists
  your GitHub repositories and fills in the URL
- **repository switcher** next to the filter: a menu with everything you have
  saved — local ones open straight away, remote ones are cloned on the spot; every
  repository you open is remembered along with its remote, and the list is managed
  from *Gestisci l'elenco* (manage the list)
- **open the folder in the file manager** from the switcher menu, from
  *Repository → Apri la cartella in locale* (Ctrl+E) or from the list manager, for
  quick edits outside git

**Everyday work**

- create a new repository (`git init`) choosing the initial branch and, if you
  like, a README.md and a .gitignore with the first commit already made
- remote management: add, change URL, remove, fetch from a single remote
- commit identity (`user.name` and `user.email`) asked for and saved on the spot
  when git does not know it yet, for this repository or for all of them
- stage / unstage per file or in bulk, double-click included
- discard changes (with confirmation), untracked files included
- commit and `--amend`, with `Ctrl+Enter`
- stash: create, apply, pop, drop, preview the contents
- branches: create, checkout, rename, delete, merge, rebase
- commits: checkout, cherry-pick, revert, soft/mixed/hard reset, copy the SHA
- compare two selected commits, or a commit against the working tree
- tags: create, delete, push
- fetch, pull (`--ff-only`), push with an automatic `-u` on the first push
- history of a single file (`--follow`)
- ↑↓ indicators for commits to push and to pull, a warning when a merge or rebase
  is in progress, with the option to abort it
- dark and light themes

**Automatic merge (optional, off by default)**

In *Vista → Impostazioni* (`Ctrl+,`) a checkbox turns on automatic conflict
resolution. When two people touch different files git already merges everything on
its own; this option steps in for the hard case, when **both of you changed the same
lines**: instead of stopping and leaving `<<<<<<<` markers in the file, ForkPy merges
the two versions together.

- three modes: *keep both versions*, *keep mine*, *keep theirs*
- if a file was deleted on one branch and modified on the other, the modified version
  is kept
- binary files cannot be merged: they stay in conflict and are reported as such
- a summary lists, file by file, what was done
- by default the merge is **not committed**, so you can read it over in the changes
  panel before confirming it

> Merging overlapping lines can produce code that does not compile, or that does the
> same thing twice: always read the result. That is why the option is off by default.

Network operations run in a separate thread with a progress window: the interface
never freezes, and git never asks for credentials on an invisible terminal
(`GIT_TERMINAL_PROMPT=0`).

## Keyboard shortcuts

| Keys | Action |
|---|---|
| `Ctrl+N` | new repository |
| `Ctrl+Shift+N` | clone from a URL |
| `Ctrl+E` | open the folder in the file manager |
| `Ctrl+O` | open a repository |
| `Ctrl+R` | refresh |
| `Ctrl+1` | local changes |
| `Ctrl+Enter` | commit |
| `Ctrl+B` | new branch |
| `Ctrl+Shift+F` / `L` / `P` | fetch / pull / push |
| `Ctrl+Shift+S` | stash |
| `Ctrl+,` | settings |
| `Ctrl+T` | switch theme |
| `Ctrl+Q` | quit |

Double-click a branch in the sidebar to check it out. Double-click a file to stage
or unstage it. Right-click anywhere for the rest.

## How it is built

```
forkpy/gitlib.py      wrapper around the git commands (subprocess, no dependency)
forkpy/graph.py       commit graph lane layout
forkpy/widgets.py     commit model, graph painting, diff view
forkpy/panels.py      commit details and the changes area
forkpy/mainwindow.py  window, sidebar, menus, git actions
packaging/            icons, banner image and .deb build script
```

No libgit2 bindings: ForkPy calls the `git` executable, so it behaves exactly like
the command line and honours the repository configuration. Preferences (last
repository, saved list, theme, window size) live in
`~/.config/forkpy/settings.json`.

## Known limitations

- tested on Linux (X11 and Wayland through Qt); Windows support is not planned
- merge conflicts have to be resolved with an external editor: ForkPy flags the
  conflicting files but does not embed a merge tool
- `pull` is deliberately fast-forward only; for a real merge use *Git → Merge*
- very large repositories: history is read up to 20,000 commits

## Licence

[MIT](LICENSE) © 2026 Walter Antonelli
