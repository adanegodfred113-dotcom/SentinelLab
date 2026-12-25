@echo off
setlocal
title SentinelLab Setup
cd /d "%~dp0"

echo Creating backend virtual environment and installing dependencies...
if not exist "backend\.venv\Scripts\python.exe" (
    python -m venv backend\.venv
)
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt

echo Installing frontend dependencies...
cd frontend
call npm.cmd install --no-audit --no-fund
cd ..

echo.
echo Setup complete. Run start_sentinellab.bat to launch SentinelLab.
pause
endlocal
