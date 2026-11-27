@echo off
cd /d "%~dp0"
if exist "%~dp0dist\0.1.2\CardboardDrive\CardboardDrive.exe" (
    start "" "%~dp0dist\0.1.2\CardboardDrive\CardboardDrive.exe" %*
    exit /b
)
if exist "%~dp0dist\CardboardDrive\CardboardDrive.exe" (
    start "" "%~dp0dist\CardboardDrive\CardboardDrive.exe" %*
    exit /b
)
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
    call "%~dp0Install.cmd"
    if errorlevel 1 exit /b 1
)
start "" "%~dp0.venv\Scripts\pythonw.exe" -m cardboarddrive %*

