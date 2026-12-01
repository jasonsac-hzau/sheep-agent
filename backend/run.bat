@echo off
chcp 65001 >nul
cd /d %~dp0
echo [羊病诊断] 启动后端 http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 %*
