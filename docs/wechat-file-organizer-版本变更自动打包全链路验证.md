# wechat-file-organizer 版本变更自动打包全链路验证

> 日期：2026-12-31 ｜ 仓库：`D:/WorkBuddy/2026-12-09-15-17-24/wechat-file-organizer-gui`（origin: github.com:oracis/wechat-file-organizer-gui）

## 一、背景

v1.22.0 exe（`d613cf9`）之后积压了 5 笔提交（事项模板三刀 `8d9a0be`、月度封账 `47ae713`、P1/P2/P3 三级安全加固 `e5e7d2a`/`1167e5c`/`7f8a918`）。本轮依次完成：

1. **升版 1.23.0 并重打包**（`fbbea99`）：版本口径 5 处统一（main.py / CHANGELOG / README / PRD / SYSTEM_DESIGN），全量 665/665 通过（164.0s）。
2. **打包脚本自动化**（`845df28`）：build.bat 自动识别版本、核验内置、带版本副本、`--nopause` 参数；新增 `scripts/package_tool.py`（仅标准库）。
3. **post-commit 钩子追加自动打包**：版本变更即自动跑 build.bat，与既有「提交即推」同钩子串联。
4. **1.23.1 全链路实测**（`c7de319`）：一次提交触发推送 + 打包 + 核验 + 副本，全程 37.7s。

## 二、机制

### 2.1 打包脚本（build.bat + scripts/package_tool.py）

- **版本自动识别**：`scripts/package_tool.py version` 从 `main.py` 读 `APP_VERSION`，升版本号只改 main.py 一处，打包脚本不再需要维护。
- **核验内置**：`scripts/package_tool.py verify` 按固化的验收口径自动核验 onefile exe——
  - CArchive 内嵌 `web-manager/` 全部 `.py` 与仓库逐字节一致（当前 62 个）；
  - 主脚本字节码含当前版本号；
  - `PYZ-00.toc` 含动态导入与双端共享模块 7 项（`http.server`/`webbrowser`/`wechat_manager`/`pyzipper`/`source_dir`/`monthly_close`/`reimburse_templates`）；
  - 输出体积与 SHA-256；任一项不过退出码 1，**核验不过不交付**。
- **产物**：`dist/WeChatFileOrganizer.exe` + 逐字节一致的副本 `dist/WeChatFileOrganizer-<版本>.exe`。
- **调用**：交互 `build.bat`；脚本化 `build.bat --nopause`；支持指定 Python 路径；`cd /d "%~dp0"` 可从任意目录调用。

### 2.2 post-commit 钩子（.git/hooks/post-commit）

原有「提交即推」保留在前，末尾追加自动打包段，触发条件同时满足：

- 本次提交动了 `main.py`；
- `APP_VERSION` 与上一提交不同（只改 main.py 其他内容或普通提交不触发）。

触发后执行 `cmd //c "build.bat --nopause"`，日志落 `/tmp/wfo_build.log`，提交终端回显版本变更、SHA-256、`[OK]` 与副本路径。打包或核验失败只 `WARN` + 日志尾部，不回滚 commit。

**逃生开关**：`WFO_SKIP_AUTOBUILD=1 git commit ...` 临时只提交不打包（推送不受影响）。

## 三、验证记录

### 3.1 钩子检测逻辑（触发前两向验证）

| 场景 | 结果 |
|---|---|
| HEAD 与 HEAD~1 版本相同（`845df28` vs `fbbea99`，均 1.23.0） | 不触发打包，推送 no-op，exit 0 |
| 升版提交对（`7f8a918` 1.22.0 → `fbbea99` 1.23.0） | 判定会触发 |

### 3.2 端到端实测（1.23.1，提交 `c7de319`，2026-12-31 17:30）

提交内容：`main.py` APP_VERSION 1.23.0 → 1.23.1（无功能变化）+ CHANGELOG 归档 `[1.23.1]`。提交耗时 **37.7s（含构建）**，钩子实况：

```
[post-commit] 检测到版本变更 1.23.0 -> 1.23.1，自动打包（约 40s）...
[post-commit] 自动打包完成: dist/WeChatFileOrganizer-1.23.1.exe
sha256: aee57ce6719c19f46413c0d33a5cf1077635a354a04821ec5a1ce82e028df272
[OK] 打包核验全部通过
副本: dist\WeChatFileOrganizer-1.23.1.exe
```

| 核验项 | 结果 |
|---|---|
| 自动推送 | `845df28..c7de319  main -> main` |
| 内嵌源逐字节 | 62 个 `.py` 不一致 0 个 |
| 字节码版本 | 含 1.23.1 |
| PYZ 模块 | 7/7 在列 |
| 副本一致性 | `cmp` 与主产物逐字节一致 |
| 三处 SHA | 本地 = origin tracking = 远端实况 `c7de319`，分叉 0/0，工作区干净 |

### 3.3 打包链路单项验证（1.23.0 首次自动化，提交 `845df28` 后）

`build.bat --nopause` 端到端：识别 1.23.0 → 打包 → 62 文件逐字节一致 / 字节码含 1.23.0 / PYZ 7/7 → 副本生成 → `--web-server` 冒烟（回环 8765 启动，未授权请求统一 401 拒绝）。

## 四、已知特性与注意事项

- **重建 SHA 会变**：PyInstaller onefile 内嵌构建时间戳，同一源码两次构建 SHA-256 不同（实测 `03411963...` → `e97664d8...` → `aee57ce6...`）。文档引用 exe 证据时**以核验输出为准**，PRD 证据块已注明。
- **核验失败不交付**：build.bat 在核验非零退出时以 `[FAIL]` 终止，产物虽已生成但脚本退出码为 1，不应发布。
- **钩子位置**：该仓未设 `core.hooksPath`，钩子在 `.git/hooks/post-commit`（非 `.githooks/`）；新 clone 需重建该文件。
- **打包环境**：需系统 Python（含 Tcl/Tk）；WorkBuddy 精简 Python 无 tkinter 不能用。首次运行自动建 `build/venv` 并装 pyinstaller/pillow/pyzipper。

## 五、当前发版流程（全自动闭环）

```
改 main.py 的 APP_VERSION → git commit
```

一次提交自动完成：推送远端 → 检测版本变更 → 打包 → 内置核验 → 生成 `dist/WeChatFileOrganizer-<版本>.exe` 副本。提交完看到 `[OK] 打包核验全部通过` 即可拿 `dist` 里的带版本 exe 直接分发。

## 六、本轮全部提交

| 提交 | 内容 |
|---|---|
| `7f8a918` | P3 加固：危险确认令牌总量上限 64、搜索摘要正则模块级复用 |
| `fbbea99` | 升版 1.23.0 并重打包 exe（纳入三刀 + 月度封账 + P1/P2/P3 加固） |
| `845df28` | 打包脚本自动化（版本自动识别、核验内置、带版本副本、--nopause） |
| `c7de319` | 升版 1.23.1 全链路验证发布（无功能变化） |
| `73c2463` | 升版 1.24.0（PDF 三档增强收口发版），钩子自动打包+核验通过（68 个内嵌 .py 逐字节一致、字节码含 1.24.0） |
