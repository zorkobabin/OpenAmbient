@echo off
rem Permette solo a OpenAmbient.exe di ricevere le risposte delle luci, e solo su reti PRIVATE.
rem Va eseguito come amministratore, dalla stessa cartella di OpenAmbient.exe.
net session >nul 2>&1 || (echo Clic destro sul file ^> "Esegui come amministratore". & pause & exit /b 1)
cd /d "%~dp0"
for %%R in ("OpenAmbient - exe UDP" "OpenAmbient - exe TCP") do netsh advfirewall firewall delete rule name=%%R >nul 2>&1
netsh advfirewall firewall add rule name="OpenAmbient - exe UDP" dir=in action=allow program="%~dp0OpenAmbient.exe" protocol=UDP profile=private
netsh advfirewall firewall add rule name="OpenAmbient - exe TCP" dir=in action=allow program="%~dp0OpenAmbient.exe" protocol=TCP localport=55440 profile=private
echo.
echo Fatto. Se sposti la cartella, riesegui questo file.
pause
