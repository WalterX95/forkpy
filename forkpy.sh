#!/bin/bash
# Avvia ForkPy. Uso: ./forkpy.sh [cartella-del-repository]
DIR="$(dirname "$(readlink -f "$0")")"
cd "$DIR"
# libxcb-cursor0 non è installata nel sistema: ne teniamo una copia qui.
export LD_LIBRARY_PATH="$DIR/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec .venv/bin/python -m forkpy "$@"
