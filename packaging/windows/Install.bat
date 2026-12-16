@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 (
 echo Installation failed. See the message above.
 if "%~1"=="" pause
 exit /b 1
)
echo Installation complete. Open Launch.bat to start ChemPipe.
