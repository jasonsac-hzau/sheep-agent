@echo off
chcp 65001 >nul
cd /d %~dp0

echo ============================================
echo   羊病诊断智能体 · 一键启动
echo ============================================

if not exist "backend\.venv\Scripts\python.exe" (
  echo [1/3] 首次运行：创建虚拟环境并安装依赖...
  python -m venv backend\.venv || goto :err
  backend\.venv\Scripts\pip.exe install -r backend\requirements.txt -q || goto :err
) else (
  echo [1/3] 虚拟环境已就绪
)

if not exist "web\dist\index.html" (
  echo [2/3] 首次运行：构建前端...
  pushd web
  call npm install || goto :err
  call npm run build || goto :err
  popd
) else (
  echo [2/3] 前端产物已就绪
)

echo [3/3] 启动服务： http://127.0.0.1:8000
start "" http://127.0.0.1:8000
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
goto :eof

:err
echo.
echo 启动失败，请检查上面的错误信息。
pause
