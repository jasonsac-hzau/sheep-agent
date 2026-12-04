@echo off
chcp 65001 >nul
cd /d %~dp0

for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env.test") do set "%%a=%%b"

echo [测试库迁移] %DB_URL%
".venv\Scripts\alembic.exe" upgrade head
