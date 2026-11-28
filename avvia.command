#!/bin/bash
# OpenAmbient - avvio dal codice sorgente su macOS (serve Python 3.11+ da python.org)
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Prima installazione: preparo l'ambiente..."
  python3 -m venv .venv || { echo "Python non trovato: installalo da python.org e riprova."; read -r; exit 1; }
  .venv/bin/python -m pip install -q --upgrade pip
fi
.venv/bin/python -m pip install -q -r requirements.txt
nohup .venv/bin/python app.py >/dev/null 2>&1 &
