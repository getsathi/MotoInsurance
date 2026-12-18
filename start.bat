@echo off
setlocal
title MOTO Renewal Workbench
set "ROOT=%~dp0"
set "BE=%ROOT%backend"
set "FE=%ROOT%frontend"

echo ============================================================
echo   MOTO // AI-assisted Motor Insurance Renewal Workbench
echo ============================================================

if not exist "%BE%\venv\Scripts\python.exe" (
  echo [setup] Creating Python venv and installing backend packages...
  python -m venv "%BE%\venv" || goto :fail
  "%BE%\venv\Scripts\python.exe" -m pip install -q -r "%BE%\requirements.txt" || goto :fail
)
if not exist "%BE%\.env" copy /Y "%BE%\.env.example" "%BE%\.env" >nul

if not exist "%FE%\node_modules" (
  echo [setup] Installing frontend packages...
  pushd "%FE%" & call npm install --no-audit --no-fund & popd
)
if /I "%1"=="dev" goto :dev

echo [build] Building UI...
pushd "%FE%" & call npx vite build --logLevel warn & popd

echo [run] http://localhost:8010   (API docs: http://localhost:8010/docs)
start "" "http://localhost:8010"
cd /d "%BE%"
"%BE%\venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8010
goto :eof

:dev
echo [dev] Backend :8010 (reload) + Vite :5174 (hot reload)
start "MOTO backend" cmd /k "cd /d "%BE%" && venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010"
start "MOTO frontend" cmd /k "cd /d "%FE%" && npm run dev"
timeout /t 4 /nobreak >nul
start "" "http://localhost:5174"
goto :eof

:fail
echo [error] Setup failed. & pause & exit /b 1
