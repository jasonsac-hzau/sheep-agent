@echo off
setlocal
cd /d "%~dp0"

rem ============================================================
rem  后端挂载服务（同源托管，独立启动脚本）
rem
rem  一个进程同时提供接口与前端产物：
rem    /v1/*      业务接口
rem    /assets/*  web/dist/assets 静态资源
rem    /{path}    SPA fallback（越界路径拒绝，见 app/main.py resolve_static）
rem
rem  与其它脚本的分工：
rem    ..\start.bat  一键启动（建环境 / 构建前端 / 开浏览器）
rem    run.bat       只起接口，不校验前端产物
rem    run_test.bat  测试库 + 测试环境覆盖项
rem    serve.bat     本脚本：只做挂载托管，缺产物直接报错，不偷偷构建
rem
rem  用法：
rem    serve.bat                     默认 http://127.0.0.1:8000
rem    set PORT=8080 后再运行        换端口（HOST 同理）
rem    serve.bat --reload            额外参数原样透传给 uvicorn
rem
rem  本文件按 GBK(ANSI) 保存，勿用 UTF-8 覆盖。
rem ============================================================

set "PY=%~dp0.venv\Scripts\python.exe"
set "DIST=%~dp0..\web\dist"

:parse
if "%~1"=="" goto :begin
if /i "%~1"=="--port" (
    if "%~2"=="" goto :fail
    set "PORT=%~2"
    shift
    shift
    goto :parse
)
if /i "%~1"=="--host" (
    if "%~2"=="" goto :fail
    set "HOST=%~2"
    shift
    shift
    goto :parse
)
shift
goto :parse

:begin
if not defined HOST set "HOST=0.0.0.0"
if not defined PORT set "PORT=8000"

if not exist "%PY%" (
    echo [错误] 未找到虚拟环境解释器：%PY%
    echo        先执行：python -m venv .venv
    echo                .venv\Scripts\pip.exe install -r requirements.txt
    goto :fail
)

if not exist "%DIST%\index.html" (
    echo [错误] 未找到前端产物：%DIST%\index.html
    echo        没有 dist 时后端无法托管页面，只会剩下裸接口。
    echo        请先构建：npm --prefix ..\web run build
    goto :fail
)

echo ============================================
echo   后端挂载服务 · 前后端同源单端口
echo   页面    : http://127.0.0.1:%PORT%
echo   健康检查: http://127.0.0.1:%PORT%/v1/readyz
echo   接口文档: http://127.0.0.1:%PORT%/docs
echo   静态源  : %DIST%
echo   监听    : %HOST%:%PORT%
echo ============================================

"%PY%" -m uvicorn app.main:app --host %HOST% --port %PORT% %*
set "CODE=%ERRORLEVEL%"

if not "%CODE%"=="0" (
    echo.
    echo [退出] uvicorn 返回码 %CODE%，请查看上面的日志。
    pause
)
exit /b %CODE%

:fail
echo.
echo 启动已中止，未改动任何文件。
pause
exit /b 1
