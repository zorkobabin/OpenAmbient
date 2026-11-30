@echo off
rem Crea la versione PORTABLE: cartella con OpenAmbient.exe, avvio istantaneo, niente Python da installare.
rem Risultato: dist\OpenAmbient-portable.zip (da passare agli amici: estrai e fai doppio clic su OpenAmbient.exe)
cd /d "%~dp0"
if not exist .venv call avvia.bat
.venv\Scripts\python -m pip install -q pyinstaller
.venv\Scripts\pyinstaller --noconfirm --clean --windowed --name OpenAmbient --icon openambient.ico ^
  --add-data "openambient.ico;." --add-data "openambient.png;." --add-data "icons;icons" --collect-all customtkinter --collect-all openrgb --collect-all cuesdk ^
  --collect-all pyaudiowpatch --collect-all bleak --collect-all winrt --hidden-import win32com.client --hidden-import pythoncom --hidden-import win32crypt --hidden-import pystray._win32 ^
  app.py || (echo Build non riuscita. & pause & exit /b 1)
echo portable> dist\OpenAmbient\portable.txt
copy /y LICENSE dist\OpenAmbient\LICENSE.txt >nul
copy /y README.md dist\OpenAmbient\README.md >nul
copy /y consenti_firewall_portable.bat dist\OpenAmbient\consenti_firewall.bat >nul
powershell -NoProfile -Command "Compress-Archive -Force -Path 'dist\OpenAmbient' -DestinationPath 'dist\OpenAmbient-portable.zip'"
echo.
echo Fatto: dist\OpenAmbient-portable.zip
pause
