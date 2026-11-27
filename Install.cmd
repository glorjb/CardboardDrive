@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\python.exe" (
    py -3.11 -m venv .venv
    if errorlevel 1 py -3 -m venv .venv
    if errorlevel 1 python -m venv .venv
)
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Install 64-bit Python 3.11 or newer from python.org, then retry.
    pause
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed
"%~dp0.venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo CardboardDrive is ready. Open Launch CardboardDrive.cmd.
exit /b 0
:failed
echo Dependency installation failed. Review the error above.
pause
exit /b 1

