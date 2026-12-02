@echo off
chcp 65001 >nul
cd /d %~dp0
echo [1/6] 代码守卫（分层/行数/异常/密钥）
".venv\Scripts\python.exe" scripts\check_rules.py || goto :fail
echo.
echo [2/6] 引擎回归（对齐 + 计分 + 且或性质）
".venv\Scripts\python.exe" tests\test_parity.py || goto :fail
echo.
echo [3/6] 流式 JSON 提取器（任意切分点）
".venv\Scripts\python.exe" tests\test_stream_json.py || goto :fail
echo.
echo [4/6] 分级回归（低分不判结论级）
".venv\Scripts\python.exe" tests\test_stage_rules.py || goto :fail
echo.
echo [5/6] 大模型输出守卫（病名词表）
".venv\Scripts\python.exe" tests\test_llm_guard.py || goto :fail
echo.
echo [6/6] 静态托管路径守卫（目录穿越）
".venv\Scripts\python.exe" tests\test_static.py || goto :fail
echo.
echo 全部通过。
goto :eof

:fail
echo.
echo 检查未通过，请修复后重试。
exit /b 1
