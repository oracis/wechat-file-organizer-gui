# 1.24.0 无 Tk 启动修复 + 重打 exe / wheel 一页说明

- 仓库：`D:/WorkBuddy/2026-12-09-15-17-24/wechat-file-organizer-gui`（`main`，版本号仍 `1.24.0`）
- 日期：2027-01-01
- 相关提交：`069edf9`（修复 + wheel 重打）、`5ba22a3`（PRD 口径同步）

## 一、这次改了什么

| 提交 | 文件 | 改动 |
|------|------|------|
| `069edf9` | `main.py`（2,751→2,753 行） | `import manager_ui`、`from i18n import t` 移到 tkinter 的 `try/except` 守卫之后。无 Tk 时不再因 `manager_ui` 顶层 `class ManagerFrame(tk.Frame)` 报 `AttributeError: 'NoneType' object has no attribute 'Frame'`，改为打印 `tk_missing` 中文提示并 `rc=1` 退出；有 Tk 行为不变，`--web-server` 早退分支未动 |
| `069edf9` | `CHANGELOG.md`、`docs/SYSTEM_DESIGN.md` | 补「GUI 无 Tkinter 环境启动修复（2027-01-01）」段（在 `## [1.24.0]` 前，发版归拢）；模块表 `main.py` 2,753 行、§3.3 补条目 |
| `5ba22a3` | `docs/PRD.md` §5 | exe 口径同步为本次构建实测值：22,753,800 B、SHA `3e2a121c…`、内嵌 69 个 `.py`（旧值 22,733,809 B / `a92133d8…` / 68 个为 `73c2463` 构建时记录） |

## 二、重打 exe

1. 首次 `build.bat --nopause` 失败：`PermissionError: [WinError 5] 拒绝访问`，PyInstaller 删不掉 `dist/WeChatFileOrganizer.exe`。
   根因：00:36 做 `--web-server` 冒烟遗留的两个 `WeChatFileOrganizer.exe` 测试进程（父 PID 5192 / 子 PID 8364，占 8765 端口）仍锁着 exe。`taskkill /PID 5192 /T /F` 清理后重跑，**33.3s 成功**。
2. 产物：`dist/WeChatFileOrganizer.exe` 与副本 `WeChatFileOrganizer-1.24.0.exe` 均为 **22,753,800 B**，SHA-256 `3e2a121c248fc4e35000a476185e4a5f8177bc6dc2c49ba59860a6ffb954d0d0`。
3. 内核验（`package_tool.py verify`）全过：内嵌 `web-manager` **69 个 `.py`，逐字节不一致 0 个**（较 `73c2463` 时 68 个，新增 `test_50_pdfpack.py`）、主脚本字节码含 `1.24.0`、PYZ 7/7 模块在列。

## 三、重打 wheel

`python scripts/build_wheel.py` → `dist/wechat_file_organizer-1.24.0-py3-none-any.whl`：27 条目 / 314,706 B / SHA-256 `8fcf41d7f4eb491b927fd2c5217d9a5fc829d42d3f555af0c3c73aff0cf85c9b`，内置 verify 全过。

## 四、复验结果

| 场景 | 结果 |
|------|------|
| 新 exe 启动 GUI（隔离 `USERPROFILE`） | 开窗「微信文件整理助手」1296×859；PrintWindow 抓图 743 色 / 主色占比 0.699；截图 `_shots/exe_gui_rebuild_verify.png` |
| 新 exe `--web-server`（隔离 HOME） | 未授权 `GET /` → 401；`?token=` 引导页 200；`/api/health` 200 `{"ok": true}`；退出后无残留进程 |
| wheel + WorkBuddy 精简 Python 3.13（无 Tk） | `python -m wechat_file_organizer` 与 `bin/wechat-file-organizer.exe` 均打印 `tk_missing` 提示、`rc=1`、无 traceback |
| wheel + 系统 Python 3.15（有 Tk） | GUI 正常开窗 1296×859、743 色 / 0.699，自动扫描微信目录 |
| 精简 Python 跑 wheel Web 入口 | `/api/health` 200 `{"ok": true}` |

## 五、教训

1. **验证进程必须收尾**：`--web-server` 冒烟后不杀进程，会锁住 `dist` 里的 exe，下次打包必报 `PermissionError`。冒烟用 `try/finally` + `taskkill /PID <pid> /T /F`，打包前先 `tasklist | grep -i WeChatFileOrganizer` 自查。
2. **守卫导入顺序**：受 `try: import tkinter ... except ImportError: sys.exit(...)` 保护的模块，必须在守卫之后再 import；否则无 Tk 时顶层类定义先求值崩溃，友好提示永远执行不到。
3. **文档口径跟构建走**：`main.py` 修复、`test_50` 入库后，exe 大小 / SHA / 内嵌 `.py` 数都会变；先跑 `verify` 拿实测数字再写文档，旧值只保留在历史提交记录里。
4. **验证要隔离环境**：用临时 `USERPROFILE`/`HOME` 跑 exe 的 GUI 与 Web，不污染真实配置、token 与索引。
5. **窗口截图**：本会话 `ImageGrab` 只拿到纯蓝空白，改用 `PrintWindow(PW_RENDERFULLCONTENT=2)` + `GetDIBits` 直接取窗口位图才可靠。

## 六、命令备忘

```bash
cd D:/WorkBuddy/2026-12-09-15-17-24/wechat-file-organizer-gui
python scripts/check_eol.py --install-hook      # pre-commit 行尾闸门（重 clone 后跑）
python scripts/build_wheel.py                   # 重打 wheel
build.bat --nopause                             # 重打 exe（先确认无 WeChatFileOrganizer.exe 进程）
build/venv/Scripts/python.exe scripts/package_tool.py verify dist/WeChatFileOrganizer.exe
```
