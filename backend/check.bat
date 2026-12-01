@echo off
chcp 65001 >nul
cd /d %~dp0
echo [1/2] 代码守卫（分层/行数/异常/密钥）
".venv\Scripts\python.exe" scripts\check_rules.py || goto :fail
echo.
echo [2/2] 引擎回归（对齐 + 计分 + 且或性质）
".venv\Scripts\python.exe" tests\test_parity.py || goto :fail
echo.
echo 全部通过。
goto :eof

:fail
echo.
echo 检查未通过，请修复后重试。
exit /b 1
