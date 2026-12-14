@echo off
setlocal
cd /d "%~dp0"

rem ============================================================
rem  羊病诊断智能体 · 一键启动前后端
rem
rem  start.bat              构建前端产物 → 后端 0.0.0.0:8000 同源托管（默认，frp 入口）
rem  start.bat --test       改用测试库 test_sheep.db（读 backend\.env.test 覆盖项）
rem  start.bat --no-build   跳过构建，直接用现有 web\dist（启动更快）
rem  start.bat --dev        本机调试用：后端 8000 + 前端 5173，各开一个窗口
rem  start.bat --check      只做环境自检并打印计划，不构建、不启动
rem
rem  端口固定 8000：本机 frp 只转发 8000，前端页面与 /v1 接口同源，
rem  外网只需一个端口。改 --port 会让 frp 转发失效（除非同步改 frp 配置）。
rem
rem  重要：本文件必须以 GBK(ANSI) 保存。若存成 UTF-8，cmd 在 936 代码页下
rem        会把中文行拆错，报一堆"不是内部或外部命令"。
rem ============================================================

set "PY=%~dp0backend\.venv\Scripts\python.exe"
set "PORT=8000"
set "MODE=prod"
set "BUILD=1"
set "CHECK=0"
set "TEST=0"

:parse
if "%~1"=="" goto :begin
if /i "%~1"=="--dev" (
    set "MODE=dev"
    shift
    goto :parse
)
if /i "%~1"=="--no-build" (
    set "BUILD=0"
    shift
    goto :parse
)
if /i "%~1"=="--check" (
    set "CHECK=1"
    shift
    goto :parse
)
if /i "%~1"=="--test" (
    set "TEST=1"
    shift
    goto :parse
)
if /i "%~1"=="--port" (
    if "%~2"=="" goto :usage
    set "PORT=%~2"
    shift
    shift
    goto :parse
)
if /i "%~1"=="/?" goto :usage
if /i "%~1"=="-h" goto :usage
if /i "%~1"=="--help" goto :usage
echo [提示] 忽略未知参数：%~1
shift
goto :parse

:begin
rem 测试库：逐行读 .env.test 注入环境变量，覆盖 backend\.env 里的同名项
rem （pydantic-settings 中环境变量优先级高于 dotenv 文件）
if "%TEST%"=="1" (
    for /f "usebackq eol=# tokens=1,* delims==" %%a in ("%~dp0backend\.env.test") do set "%%a=%%b"
)
echo ============================================
echo   羊病诊断智能体 · 一键启动
if "%MODE%"=="dev" echo   模式：开发（后端 %PORT% + 前端 5173 热更新）
if not "%MODE%"=="dev" echo   模式：单端口（后端 %PORT% 同源托管 dist）
if "%TEST%"=="1" echo   数据源：测试库 test_sheep.db（backend\.env.test 覆盖）
if not "%TEST%"=="1" echo   数据源：生产库 sheep.db（backend\.env）
if not "%PORT%"=="8000" echo   [提醒] 端口不是 8000，frp 转发会失效（需同步改 frp 配置）
echo   目录：%~dp0
echo ============================================

echo [1/5] 检查 Python 虚拟环境
if not exist "%PY%" (
    if "%CHECK%"=="1" (
        echo        [缺失] %PY%
        echo        需先执行：python -m venv backend\.venv
        echo                   backend\.venv\Scripts\pip install -r backend\requirements.txt
        goto :err
    )
    echo        未找到，正在创建 backend\.venv ...
    python -m venv "%~dp0backend\.venv"
    if errorlevel 1 goto :err
    "%PY%" -m pip install -q -r "%~dp0backend\requirements.txt"
    if errorlevel 1 goto :err
)
echo        就绪

echo [2/5] 检查前端依赖
if not exist "%~dp0web\node_modules" (
    if "%CHECK%"=="1" (
        echo        [缺失] web\node_modules
        echo        需先执行：npm --prefix web install
        goto :err
    )
    echo        未安装，执行 npm install（首次较慢）...
    pushd "%~dp0web"
    call npm install
    if errorlevel 1 (
        popd
        goto :err
    )
    popd
)
echo        就绪

echo [3/5] 前端产物 web\dist
if "%MODE%"=="dev" (
    echo        开发模式，交给 vite 即时编译，跳过构建
) else if "%BUILD%"=="1" (
    if "%CHECK%"=="1" (
        echo        将执行：npm run build
    ) else (
        pushd "%~dp0web"
        call npm run build
        if errorlevel 1 (
            popd
            goto :err
        )
        popd
    )
) else (
    echo        已跳过构建（--no-build）
)
if "%MODE%"=="dev" goto :step4
if not exist "%~dp0web\dist\index.html" (
    echo        [错误] 缺少 web\dist\index.html，请先构建：npm --prefix web run build
    goto :err
)
echo        就绪

:step4
echo [4/5] 端口 %PORT% 占用检查
netstat -ano | findstr /c:":%PORT% " | findstr /i "LISTENING" >nul 2>&1
if errorlevel 1 goto :port_free
echo        [占用] 端口 %PORT% 已在监听，多半是上一份服务没关。
echo        占用进程（最后一列是 PID）：
netstat -ano | findstr /c:":%PORT% " | findstr /i "LISTENING"
echo        要换成新版本，先结束它：taskkill /PID ^<上面那个PID^> /F
if "%CHECK%"=="0" if not "%MODE%"=="dev" start "" http://127.0.0.1:%PORT%
goto :done

:port_free
echo        空闲

echo [5/5] 启动服务
if "%CHECK%"=="1" (
    echo        将启动：uvicorn app.main:app --host 0.0.0.0 --port %PORT%
    echo        自检完成，未启动任何进程。
    goto :done
)

if "%MODE%"=="dev" (
    echo        后端窗口：http://127.0.0.1:%PORT%
    start "羊病诊断 · 后端 %PORT%" /D "%~dp0backend" cmd /k .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port %PORT% --reload
    echo        前端窗口：http://127.0.0.1:5173
    echo        注意：5173 仅本机可访问，frp 不转发；外网仍走 8000 那个后端。
    start "羊病诊断 · 前端 5173" /D "%~dp0web" cmd /k npm run dev
    start "wait-ready" /min "%PY%" "%~dp0backend\scripts\wait_ready.py" --open http://127.0.0.1:5173 http://127.0.0.1:%PORT%/v1/readyz http://127.0.0.1:5173/
    echo        两个窗口已打开，关闭窗口即停止对应服务。
    goto :done
)

echo        同源地址：http://127.0.0.1:%PORT%
echo        frp 入口：转发 %PORT% 即可，页面与 /v1 同源，无需再转发别的端口
echo        就绪后自动打开浏览器，Ctrl+C 停止服务
if defined NO_OPEN (
    start "wait-ready" /min "%PY%" "%~dp0backend\scripts\wait_ready.py" http://127.0.0.1:%PORT%/v1/readyz
) else (
    start "wait-ready" /min "%PY%" "%~dp0backend\scripts\wait_ready.py" --open http://127.0.0.1:%PORT% http://127.0.0.1:%PORT%/v1/readyz
)
"%PY%" -m uvicorn app.main:app --app-dir "%~dp0backend" --host 0.0.0.0 --port %PORT%
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" (
    echo.
    echo [退出] 后端返回码 %CODE%，请查看上面的日志。
    goto :err
)
goto :done

:done
echo ============================================
echo   完成
echo ============================================
exit /b 0

:err
echo.
echo 启动失败：请按上面的提示处理。
echo 常见原因：未安装 Python 3.11+ / Node.js 20+；端口被占用；依赖安装失败。
pause
exit /b 1

:usage
echo 用法：start.bat [--test] [--dev] [--no-build] [--check] [--port N]
echo   --test       改用测试库 test_sheep.db（读 backend\.env.test）
echo   --dev        开发模式：后端 + 前端 5173 热更新，各开一个窗口
echo   --no-build   跳过前端构建，直接使用现有 web\dist
echo   --check      只做环境自检并打印计划，不构建、不启动
echo   --port N     临时换端口，仅本机调试；frp 固定 8000，改了外网会断
exit /b 0
