@echo off
title 微信文档管理器
color 0A
echo ====================================
echo    微信文档管理器
echo ====================================
echo.

netstat -ano | findstr ":8765" | findstr "LISTENING" >nul 2>nul
if not errorlevel 1 (
    echo 服务已在运行，正在打开浏览器...
    start "" "http://127.0.0.1:8765/"
    exit /b 0
)

echo 正在启动本地服务，浏览器会自动打开...
echo 若未自动打开，请访问 http://127.0.0.1:8765/
echo 关闭此窗口即停止服务
echo.
python "%~dp0wechat_manager.py"
if errorlevel 1 (
    echo.
    echo 启动失败：请确认已安装 Python 3.x
    pause
)
