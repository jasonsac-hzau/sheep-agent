@echo off
chcp 65001 >nul
cd /d %~dp0

for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env.test") do set "%%a=%%b"

echo [测试环境] DB=test_sheep.db  http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 %*
