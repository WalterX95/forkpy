<p align="center">
  <img src="docs/banner.png" alt="ForkPy" width="880">
</p>

<p align="center">
  <b>🇮🇹 Italiano</b> · <a href="README.en.md">🇬🇧 English</a>
</p>

# ForkPy

**Client git grafico per Linux, in stile [Fork](https://git-fork.com/).**
Scritto in Python con Qt 6 (PySide6): grafo dei commit a corsie colorate, diff
affiancato, stage e commit a portata di clic — senza dover ricordare i comandi.

![ForkPy, vista principale](docs/screenshot.png)

## Installazione

### Pacchetto Debian/Ubuntu (consigliato)

Scarica `forkpy_1.3.1_amd64.deb` dall'ultima [release](https://github.com/WalterX95/forkpy/releases/latest) e installa:

```bash
sudo apt install ./forkpy_1.3.1_amd64.deb
```

L'eseguibile è autonomo: include Qt 6 e l'interprete Python, quindi **non servono
pip né un ambiente virtuale**. Dopo l'installazione trovi *ForkPy* nel menu
applicazioni, oppure lanci `forkpy` (facoltativamente con la cartella del
repository: `forkpy ~/progetti/mio-repo`).

Testato su Ubuntu 24.04 LTS (amd64).

### Dai sorgenti

```bash
git clone https://github.com/WalterX95/forkpy.git
cd forkpy
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./forkpy.sh                     # oppure: .venv/bin/python -m forkpy
```

Su Ubuntu 24.04 Qt 6 richiede una libreria che non è sempre presente:

```bash
sudo apt install libxcb-cursor0
```

### Ricostruire il pacchetto .deb

```bash
.venv/bin/pip install pyinstaller
packaging/build-deb.sh 1.3.1    # risultato in dist/
```

## Cosa sa fare

**Storia del repository**

- grafo a corsie colorate con curve fra i rami, pallino pieno per i commit
  normali, cerchio vuoto per i merge, anello attorno a `HEAD`
- badge per branch locali, branch remoti e tag direttamente sulla riga
- riga in cima per le modifiche non ancora committate
- filtro rapido su messaggio, autore e SHA
- dettaglio del commit: autore, data, genitori, elenco dei file e diff colorato

**Repository**

- **clona da URL** (GitHub, GitLab, server aziendale, cartella condivisa), con
  scelta della destinazione e dei sottomoduli; se sul computer c'è la CLI
  [gh](https://cli.github.com) autenticata, un pulsante elenca i tuoi repository
  GitHub e ne compila l'URL
- **selettore dei repository** accanto al filtro: un menu con tutti quelli
  memorizzati, locali (si aprono subito) e remoti (si clonano al volo); ogni
  repository aperto viene ricordato, con il suo remote, e l'elenco si gestisce
  da *Gestisci l'elenco*
- **apri la cartella nel file manager** dal menu del selettore, da
  *Repository → Apri la cartella in locale* (Ctrl+E) o dalla gestione dell'elenco,
  per le modifiche al volo fuori da git

**Lavoro quotidiano**

- crea un nuovo repository (`git init`) scegliendo branch iniziale e, se vuoi,
  README.md e .gitignore con il primo commit già fatto
- gestione dei remote: aggiungi, modifica URL, rimuovi, fetch da un singolo remote
- identità per i commit (`user.name` e `user.email`) chiesta e salvata al volo quando
  git non la conosce ancora, per questo repository o per tutti
- stage / unstage per file o in blocco, anche con doppio clic
- scarta le modifiche (con conferma), anche sui file non tracciati
- commit e `--amend`, con `Ctrl+Invio`
- stash: crea, applica, pop, elimina, anteprima del contenuto
- branch: crea, checkout, rinomina, elimina, merge, rebase
- commit: checkout, cherry-pick, revert, reset soft/mixed/hard, copia SHA
- confronto fra due commit selezionati, o fra un commit e la copia di lavoro
- tag: crea, elimina, push
- fetch, pull (`--ff-only`), push con `-u` automatico al primo invio
- cronologia di un singolo file (`--follow`)
- indicatore ↑↓ per commit da inviare e da scaricare, avviso di merge o rebase
  in corso con possibilità di annullarli
- tema scuro e tema chiaro

**Merge automatico (facoltativo, spento di default)**

In *Vista → Impostazioni* (`Ctrl+,`) una casella attiva la risoluzione automatica
dei conflitti. Quando due persone toccano file diversi git unisce già tutto da
solo; questa opzione interviene nel caso difficile, cioè quando **entrambi avete
cambiato le stesse righe**: invece di fermarsi e lasciare i marcatori `<<<<<<<`
nel file, ForkPy unisce le due versioni.

- tre modi: *unisci entrambe le versioni*, *tieni le mie*, *tieni quelle dell'altro*
- se un file è stato cancellato da un ramo e modificato dall'altro, viene conservata
  la versione modificata
- i file binari non si possono unire: restano in conflitto e lo dice chiaramente
- un riepilogo elenca file per file che cosa è stato fatto
- di default il merge **non viene committato**, così puoi rileggerlo nel pannello
  delle modifiche prima di confermarlo

> Unire righe che si sovrappongono può produrre codice che non compila o che fa due
> volte la stessa cosa: va sempre riletto. Per questo l'opzione è spenta di default.

Le operazioni di rete girano in un thread separato con finestra di avanzamento:
l'interfaccia non si blocca, e git non chiede mai credenziali su un terminale
invisibile (`GIT_TERMINAL_PROMPT=0`).

## Scorciatoie

| Tasti | Azione |
|---|---|
| `Ctrl+N` | nuovo repository |
| `Ctrl+Shift+N` | clona da URL |
| `Ctrl+E` | apri la cartella nel file manager |
| `Ctrl+O` | apri repository |
| `Ctrl+R` | aggiorna |
| `Ctrl+1` | modifiche locali |
| `Ctrl+Invio` | commit |
| `Ctrl+B` | nuovo branch |
| `Ctrl+Shift+F` / `L` / `P` | fetch / pull / push |
| `Ctrl+Shift+S` | stash |
| `Ctrl+,` | impostazioni |
| `Ctrl+T` | cambia tema |
| `Ctrl+Q` | esci |

Doppio clic su un branch nella sidebar: checkout. Doppio clic su un file:
stage o unstage. Tasto destro ovunque: il menu contestuale con il resto.

## Com'è fatto

```
forkpy/gitlib.py      wrapper sui comandi git (subprocess, nessuna dipendenza)
forkpy/graph.py       calcolo delle corsie del grafo
forkpy/widgets.py     modello dei commit, disegno del grafo, vista diff
forkpy/panels.py      dettaglio del commit e area delle modifiche
forkpy/mainwindow.py  finestra, sidebar, menu, azioni git
packaging/            icone e script di creazione del .deb
```

Nessun binding libgit2: ForkPy chiama l'eseguibile `git`, quindi si comporta
esattamente come la riga di comando e rispetta la configurazione del repository.
Le preferenze (ultimo repository, recenti, tema, dimensione della finestra)
stanno in `~/.config/forkpy/settings.json`.

## Limiti noti

- testato su Linux (X11 e Wayland via Qt); non è previsto il supporto Windows
- il merge con conflitti va risolto con un editor esterno: ForkPy segnala i file
  in conflitto ma non integra un merge tool
- `pull` è volutamente solo fast-forward; per un merge vero si usa *Git → Merge*
- repository molto grandi: la storia viene letta fino a 20.000 commit

## Licenza

[MIT](LICENSE) © 2026 Walter Antonelli

---

🇬🇧 **English** — the full documentation is in [README.en.md](README.en.md).
ForkPy is a graphical git client for Linux inspired by Fork, written in Python and
PySide6 (Qt 6): coloured lane graph, staging, commit and amend, branches, merge,
rebase, cherry-pick, revert, reset, stash, tags, clone from GitHub, fetch/pull/push
and coloured diffs. A self-contained `.deb` is available in the releases; the user
interface is in Italian.
