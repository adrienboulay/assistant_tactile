#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
    echo "Création de l'environnement virtuel (.venv)..."
    if command -v uv >/dev/null 2>&1; then
        uv venv --python 3.13 .venv || uv venv .venv
        uv pip install --python .venv/bin/python -r requirements.txt
    else
        python3 -m venv .venv
        .venv/bin/python -m pip install --upgrade pip
        .venv/bin/python -m pip install -r requirements.txt
    fi
fi

exec .venv/bin/python -m server.main "$@"
