@echo off
chcp 65001 >nul
cd /d %~dp0
echo [1/11] 代码守卫（分层/行数/异常/密钥）
".venv\Scripts\python.exe" scripts\check_rules.py || goto :fail
echo.
echo [2/11] 引擎回归（对齐 + 计分 + 且或性质）
".venv\Scripts\python.exe" tests\test_parity.py || goto :fail
echo.
echo [3/11] 流式 JSON 提取器（任意切分点）
".venv\Scripts\python.exe" tests\test_stream_json.py || goto :fail
echo.
echo [4/11] 分级回归（低分不判结论级）
".venv\Scripts\python.exe" tests\test_stage_rules.py || goto :fail
echo.
echo [5/11] 大模型输出守卫（病名词表）
".venv\Scripts\python.exe" tests\test_llm_guard.py || goto :fail
echo.
echo [6/11] 静态托管路径守卫（目录穿越）
".venv\Scripts\python.exe" tests\test_static.py || goto :fail
echo.
echo [7/11] Agent 工具契约（参数/副作用/返回）
".venv\Scripts\python.exe" tests\test_agent_tools.py || goto :fail
echo.
echo [8/11] Agent 循环（假模型：自愈/熔断/红旗）
".venv\Scripts\python.exe" tests\test_agent_loop.py || goto :fail
echo.
echo [9/11] 病历 HTTP 契约、筛选与失败回滚
".venv\Scripts\python.exe" tests\test_records.py || goto :fail
echo.
echo [10/11] 模型请求、回退及流式收尾（模拟供应商）
".venv\Scripts\python.exe" tests\test_llm_transport.py || goto :fail
echo.
echo [11/11] 病名排除（否定识别 + 并列继承）
".venv\Scripts\python.exe" tests\test_exclusion.py || goto :fail
echo.
echo 全部通过。
goto :eof

:fail
echo.
echo 检查未通过，请修复后重试。
exit /b 1
