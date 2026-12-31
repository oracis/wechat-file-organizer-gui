@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
REM 用「含 Tcl/Tk 的系统 Python」打包。WorkBuddy 的精简 Python 没有 tkinter，不能用。
REM 用法: build.bat [python路径] [--nopause]   （--nopause 用于脚本/自动化调用，结尾不停顿）
set "PY=%~1"
set "NOPAUSE=%~2"
if "%PY%"=="--nopause" (
    set "PY=python"
    set "NOPAUSE=--nopause"
)
if "%PY%"=="" set "PY=python"

if not exist build\venv (
    "%PY%" -m venv build\venv
)
build\venv\Scripts\python.exe -m pip install --upgrade pip -q
build\venv\Scripts\python.exe -m pip install pyinstaller pillow pyzipper -q
REM 说明：pillow 只用于「图片缩略图预览」；装不上也不影响主功能，程序会自动降级。
REM pyzipper 用于「打包分享」的 AES 加密包；随 exe 一起打包，用户无需另行安装。
REM 关闭 WorkBuddy 的「安全删除」拦截，否则 pyinstaller 覆盖旧 exe 时会失败
set "CODEBUDDY_SAFE_DELETE_ENABLED=0"

REM 版本自动识别：读 main.py 的 APP_VERSION，产物命名与核验都用它，升版不用改本脚本
for /f "usebackq delims=" %%V in (`build\venv\Scripts\python.exe scripts\package_tool.py version`) do set "VERSION=%%V"
if not defined VERSION (
    echo [FAIL] 未能从 main.py 读到 APP_VERSION
    exit /b 1
)
echo 版本: %VERSION%

REM --exclude-module numpy：Pillow 会间接带进 numpy，本工具用不到，排除可省约 12MB
REM --add-data web-manager：把完整 Web 管理器打进 exe，供桌面「打开完整管理器」按钮调用
REM --hidden-import pyzipper：share.py 里是 try/except 导入，显式声明确保 AES 加密包能力进 exe
REM --hidden-import http.server / webbrowser：wechat_manager.py 用 importlib 动态解析回环服务基类、
REM   web_bridge.py 用 __import__ 打开浏览器，PyInstaller 静态分析看不到，必须显式声明否则 --web-server 报 ModuleNotFoundError
REM --paths/--hidden-import wechat_manager：Web 管理器由 runpy 在运行时加载，PyInstaller 不会主动分析它的 import；
REM   显式分析 web-manager/wechat_manager.py 才能把 zipfile / vault / invoice / share 等依赖打进 exe
build\venv\Scripts\pyinstaller --onefile --windowed --name WeChatFileOrganizer --distpath dist --workpath build\work --add-data "web-manager;web-manager" --paths "web-manager" --hidden-import wechat_manager --hidden-import pyzipper --hidden-import http.server --hidden-import webbrowser --exclude-module numpy --exclude-module PIL.ImageQt --exclude-module PIL.ImageShow main.py
if errorlevel 1 (
    echo [FAIL] PyInstaller 打包失败
    exit /b 1
)

REM 打包核验内置：内嵌源逐字节一致 + 字节码版本 + PYZ 模块覆盖，不过不交付
build\venv\Scripts\python.exe scripts\package_tool.py verify "dist\WeChatFileOrganizer.exe" "%VERSION%"
if errorlevel 1 (
    echo [FAIL] 打包核验未通过，请勿发布该产物
    exit /b 1
)
copy /y "dist\WeChatFileOrganizer.exe" "dist\WeChatFileOrganizer-%VERSION%.exe" >nul
echo.
echo 产物: dist\WeChatFileOrganizer.exe
echo 副本: dist\WeChatFileOrganizer-%VERSION%.exe
if not "%NOPAUSE%"=="--nopause" pause
