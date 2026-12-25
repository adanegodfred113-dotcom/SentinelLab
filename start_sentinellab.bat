@echo off
setlocal
title SentinelLab Launcher
cd /d "%~dp0"

echo ========================================================
echo   SentinelLab v1.0.0 - Local Launcher
echo ========================================================
echo.

if not exist "backend\.venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found at backend\.venv
    echo Run scripts\setup.bat first or install backend dependencies.
    pause
    exit /b 1
)

echo [1/2] Starting SentinelLab FastAPI backend on http://127.0.0.1:8000 ...
start "SentinelLab Backend" cmd /k "cd /d ""%~dp0backend"" && .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

timeout /t 2 /nobreak >nul

echo [2/2] Starting SentinelLab Frontend (LAN-ready on port 5173) ...
start "SentinelLab Frontend" cmd /k "cd /d ""%~dp0frontend"" && npm.cmd run dev -- --host 0.0.0.0 --port 5173"

echo.
echo Both services are starting in separate windows.
echo   Laptop UI : http://localhost:5173
echo   API Docs  : http://127.0.0.1:8000/docs
echo.
echo For Mobile Phone Access (same Wi-Fi):
echo   Open Settings inside SentinelLab on the laptop to see your
echo   exact LAN URL and auto-generated pairing passcode.
echo.
timeout /t 3 /nobreak >nul
start http://localhost:5173
endlocal
