@echo off
title ChemPipe 1.0.0
setlocal
cd /d "%~dp0..\.."
if not exist ".chemworkflow-env\Scripts\python.exe" (
 echo Run Install.bat first.
 pause
 exit /b 1
)
".chemworkflow-env\Scripts\python.exe" -m chemworkflow gui %*
if errorlevel 1 pause
