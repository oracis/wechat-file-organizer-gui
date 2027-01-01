@echo off
chcp 65001 >nul 2>nul
title 微信文档管理器 - 运行测试
cd /d "%~dp0"
echo ====================================
echo    微信文档管理器 测试套件
echo ====================================
echo.
py -3 tests\run_all.py
if errorlevel 1 goto fail
echo.
echo 全部测试通过
pause
exit /b 0
:fail
echo.
echo 测试未通过，请查看上方输出
pause
exit /b 1
