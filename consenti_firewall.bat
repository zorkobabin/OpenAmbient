@echo off
rem Permette solo al Python di OpenAmbient di ricevere le risposte delle luci, e solo su reti PRIVATE.
rem Va eseguito come amministratore.
net session >nul 2>&1 || (echo Clic destro sul file ^> "Esegui come amministratore". & pause & exit /b 1)
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Avvia prima avvia.bat una volta. & pause & exit /b 1)
for /f "delims=" %%P in ('.venv\Scripts\python.exe -c "import sys,os;print(os.path.dirname(sys._base_executable))"') do set PYDIR=%%P
for %%R in ("AmbiScape PC - WiZ" "AmbiScape PC - Govee" "AmbiScape PC - LIFX" "AmbiScape PC - Ricerca" "AmbiScape PC - Yeelight" "Open AmbiScape - python" "Open AmbiScape - pythonw" "Open AmbiScape - pythonw TCP" "OpenAmbient - python" "OpenAmbient - pythonw" "OpenAmbient - pythonw TCP") do netsh advfirewall firewall delete rule name=%%R >nul 2>&1
netsh advfirewall firewall add rule name="OpenAmbient - python" dir=in action=allow program="%PYDIR%\python.exe" protocol=UDP profile=private
netsh advfirewall firewall add rule name="OpenAmbient - pythonw" dir=in action=allow program="%PYDIR%\pythonw.exe" protocol=UDP profile=private
netsh advfirewall firewall add rule name="OpenAmbient - pythonw TCP" dir=in action=allow program="%PYDIR%\pythonw.exe" protocol=TCP localport=55440 profile=private
echo.
echo Fatto. Le regole valgono solo sulle reti impostate come PRIVATE (casa), non sui Wi-Fi pubblici.
pause
