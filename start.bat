@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================
echo  Jiagongdan Calc System - Start
echo ============================================

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found in PATH.
    pause
    exit /b 1
)

where node >nul 2>&1
if errorlevel 1 (
    echo [INFO] Node.js not in PATH, looking for WorkBuddy bundled Node.js...
    for /d %%D in ("%USERPROFILE%\.workbuddy\binaries\node\versions\*") do (
        if exist "%%D\node.exe" set "NODE_BIN=%%D"
    )
    if defined NODE_BIN (
        echo [INFO] Using Node.js: !NODE_BIN!
        set "PATH=!NODE_BIN!;!PATH!"
    )
)
where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js not found.
    pause
    exit /b 1
)

python -c "import fastapi, uvicorn, openpyxl" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Installing backend dependencies...
    python -m pip install -r "backend\requirements.txt"
    if errorlevel 1 (
        echo [ERROR] Backend dependency install failed.
        pause
        exit /b 1
    )
)

if not exist "frontend\node_modules\.bin\vite.cmd" (
    echo [INFO] Installing frontend dependencies...
    pushd frontend
    call npm install
    popd
    if errorlevel 1 (
        echo [ERROR] Frontend dependency install failed.
        pause
        exit /b 1
    )
)

echo [INFO] Starting backend on http://127.0.0.1:8000 ...
start "jiagongdan-backend" "%~dp0backend\start_backend.bat"

echo [INFO] Starting frontend on http://127.0.0.1:5173 ...
start "jiagongdan-frontend" "%~dp0frontend\start_frontend.bat"

timeout /t 3 >nul
start "" "http://127.0.0.1:5173"

echo.
echo [DONE] Backend and frontend windows opened.
echo         Close those two windows to stop the services.
echo.
pause
