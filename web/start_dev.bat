@echo off
setlocal

rem ============================================================
rem  Sheep Diagnosis Agent - frontend dev server (Vite)
rem  Open: http://127.0.0.1:5173
rem  Backend must run on port 8000 (/v1 is proxied by vite.config.js)
rem ============================================================

cd /d "%~dp0"

if not exist "node_modules" (
    echo [INFO] First run, installing dependencies...
    call npm install
)

echo ============================================================
echo  Starting frontend dev server
echo  URL     : http://127.0.0.1:5173
echo  Backend : http://127.0.0.1:8000 (proxied /v1)
echo ============================================================

call npm run dev
goto :eof