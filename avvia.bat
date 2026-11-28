@echo off
rem OpenAmbient - avvio dal codice sorgente (serve Python 3.11+ da python.org)
cd /d "%~dp0"
if not exist .venv (
    echo Prima installazione: preparo l'ambiente...
    py -3 -m venv .venv || (echo Python non trovato. Installalo da python.org e riprova. & pause & exit /b 1)
    .venv\Scripts\python -m pip install -q --upgrade pip
)
.venv\Scripts\python -m pip install -q -r requirements.txt
start "" .venv\Scripts\pythonw.exe app.py
