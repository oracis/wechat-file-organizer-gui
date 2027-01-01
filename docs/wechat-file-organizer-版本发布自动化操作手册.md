# wechat-file-organizer：版本发布自动化操作手册

- **版本基线**：桌面 GUI `v1.24.0`、随包 Web 管理器 `v2.12.15 + 事项模板三刀、月度封账、P1/P2/P3 安全加固与 PDF 三档增强`
- **配套文档**：
  - `D:/wedoc/wechat-file-organizer-版本变更自动打包全链路验证.md`（机制与验证证据）
  - `D:/wedoc/wechat-file-organizer-打包与签名实机操作手册.md`（旧手册；其 §A 打包验收已被本手册 §4 自动核验取代，签名部分已决定不实施，仅留档）
- **仓库根目录**：`D:/WorkBuddy/2026-12-09-15-17-24/wechat-file-organizer-gui`，下文命令默认在此目录执行
- **生效日期**：2026-12-31（自 `845df28` 打包自动化 + post-commit 钩子起）

---

## 1. 环境前提（一次性）

| 项 | 要求 | 说明 |
|---|---|---|
| Python | 系统 Python，**必须含 Tcl/Tk** | WorkBuddy 精简 Python 没有 tkinter，不能用于打包 |
| 首次打包 | 自动建 `build/venv` 并安装 pyinstaller / pillow / pyzipper | build.bat 自动完成，无需手动 |
| git 钩子 | `.git/hooks/post-commit`（该仓未设 `core.hooksPath`） | 含「提交即推」+「版本变更自动打包」两段 |
| 远端 | SSH（HTTPS 在本机报 HTTP2 framing 错误） | `git remote -v` 应为 `git@github.com:...` |

新 clone 初始化（钩子不随仓库走，需重建）：

```bash
cd D:/WorkBuddy/2026-12-09-15-17-24/wechat-file-organizer-gui
# 把钩子内容重建到 .git/hooks/post-commit（提交即推 + 版本变更自动打包两段），并 chmod +x
```

## 2. 日常发版流程（标准路径）

### 2.1 只改版本号的小版本（如 1.23.1 → 1.23.2）

```
① 改 main.py 的 APP_VERSION = "1.23.2"
② CHANGELOG.md 归档条目（新开 ## [1.23.2] - <日期>）
③ git commit（一次提交即可）
④ 看提交输出 [OK] 打包核验全部通过
⑤ 分发 dist/WeChatFileOrganizer-1.23.2.exe
```

提交时钩子自动完成：**推送远端 → 检测版本变更 → 打包 → 内置核验 → 生成带版本副本**。提交终端会回显：

```
[post-commit] 检测到版本变更 1.23.1 -> 1.23.2，自动打包（约 40s）...
[post-commit] 自动打包完成: dist/WeChatFileOrganizer-1.23.2.exe
sha256: <SHA-256>
[OK] 打包核验全部通过
副本: dist\WeChatFileOrganizer-1.23.2.exe
```

### 2.2 带功能变化的大版本（如 1.23.x → 1.24.0）

```mermaid
flowchart TB
    S1["① 改 main.py 版本号<br/>APP_VERSION = x.y.z + 顶部条目"]
    S2["② 同步文档口径<br/>CHANGELOG · README · PRD · SYSTEM_DESIGN"]
    S3["③ 全量回归<br/>run_all.py 0 失败/0 错误/0 跳过 才提交"]
    S4["④ git commit 提交<br/>钩子自动：推送 · 打包 · 核验 · 带版本副本"]
    S5{"⑤ 核验输出 [OK]？"}
    OK["分发<br/>dist/WeChatFileOrganizer-&lt;版本&gt;.exe"]
    NG["排查重跑<br/>查 /tmp/wfo_build.log<br/>修后 build.bat --nopause"]
    S1 --> S2 --> S3 --> S4 --> S5
    S5 -->|OK| OK
    S5 -->|FAIL| NG
    NG -.->|"重跑"| S4
    classDef manual fill:#eef2f8,stroke:#7f9cc0,color:#1c2a3a
    classDef auto fill:#e8f4f2,stroke:#5a9e94,color:#17332f
    classDef good fill:#e6f2e7,stroke:#5e9e60,color:#1e3a20
    classDef bad fill:#fbeaea,stroke:#c26a6a,color:#4a1f1f
    class S1,S2,S3 manual
    class S4 auto
    class OK good
    class NG bad
```

- **①–③（蓝）提交前手工动作**：改版本号（含顶部版本条目）→ 按 §3 清单同步四份文档口径 → 全量回归全绿。
- **④（青）分界点**：`git commit` 后钩子自动完成推送、打包、核验、带版本副本，人不再参与。
- **⑤ 分叉**：`[OK]` 直接分发 `dist/WeChatFileOrganizer-<版本>.exe`；`[FAIL]` 查 `/tmp/wfo_build.log`（内嵌源不一致 / 字节码版本 / PYZ 缺模块三类），修好后重跑 `build.bat --nopause` 补产物，不用回滚提交。

静态备份图（不支持 mermaid 渲染的环境看这张）：

![大版本发版五步流程图](./wechat-file-organizer-大版本发版流程图.svg)

在 2.1 基础上，**提交前**额外完成「版本口径同步清单」（见 §3），与版本号同一笔提交；确保提交前全量测试已跑通（`python web-manager/tests/run_all.py`，约 165s）。

> 经验：版本口径只改 main.py 版本号会导致文档口径漂移，1.23.0 升版时曾因此补改 5 处、文档「653 例」漏了 1 处靠 count 断言兜住——照 §3 清单逐项核对可避免。

## 3. 版本口径同步清单（大版本必查）

| 文件 | 位置 | 改什么 |
|---|---|---|
| `main.py` | `APP_VERSION = "..."` | 版本号；顶部版本说明 docstring 补新版本条目 |
| `CHANGELOG.md` | 顶部 | `[未发布]` 归档为 `## [x.y.z] - <日期>`，本轮改动挂其下为 `###` 小节 |
| `README.md` | 测试例数行、macOS pkg 示例命令 | 例数、`--version` 示例 |
| `docs/PRD.md` | :8 代码基线行、:59 章节标题、:113 GUI 条目与 exe 证据块、:124/:143/:165 测试口径 | 基线版本、测试例数与实测秒数、`45/46 个 test_*.py` 计数、exe 体积与 SHA |
| `docs/SYSTEM_DESIGN.md` | :8 基线行、:56 main.py 行数与版本、:260 测试文件计数、:277 实测基线、测试表 | 同上；新测试文件补一行 |
| 已安装 skill 包 | `~/.workbuddy/skills/wechat-file-organizer/` | `skill/SKILL.md`、`skill/manifest.yaml` 与 `web-manager/` 14 个共享模块：`python scripts/sync_skill.py` 一键同步（`--check` 只核验、`--dry-run` 预览；技能包独有文件不触碰） |

注意：

- 「653 例」这类口径在 PRD 出现 **6 处**、SD 出现 **3 处**（含不带「例」字的「通过 653 /」），逐处确认别漏。
- 历史性版本引用（如「v1.22.0 已完成」的特性标注）**保留不改**，只改当前基线。
- exe SHA 重建会变（内嵌时间戳），PRD 证据块写当前值并注明「重建以核验输出为准」。

## 4. 常用手工命令

```bash
# 查当前版本（build.bat 自动识别的来源）
build/venv/Scripts/python.exe scripts/package_tool.py version

# 手动打包（自动读版本 + 自动核验 + 副本，失败非零退出）
cmd //c "build.bat --nopause"

# 手动核验已有产物（不打包）
build/venv/Scripts/python.exe scripts/package_tool.py verify dist/WeChatFileOrganizer.exe

# 全量回归
python web-manager/tests/run_all.py

# 同步本机已安装 skill 包（14 共享模块 + SKILL.md/manifest.yaml；幂等）
python scripts/sync_skill.py
python scripts/sync_skill.py --check    # 只核验，有漂移退出码 1

# --web-server 冒烟（回环 8765，未授权应 401）
./dist/WeChatFileOrganizer.exe --web-server
# 另开终端: curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8765/   # 预期 401
# 结束: taskkill //IM WeChatFileOrganizer.exe //F
```

核验口径（package_tool.py verify，三项全过输出 `[OK]`）：

1. CArchive 内嵌 `web-manager/*.py` 与仓库逐字节一致（当前 69 个）；
2. 主脚本字节码含当前版本号；
3. `PYZ-00.toc` 含 7 项必需模块（`http.server` / `webbrowser` / `wechat_manager` / `pyzipper` / `source_dir` / `monthly_close` / `reimburse_templates`）。

## 5. 钩子行为与逃生开关

| 场景 | 行为 |
|---|---|
| 提交含 main.py 且 APP_VERSION 变化 | 自动推送 + 自动打包 + 核验 + 副本 |
| 普通提交 / 只改 main.py 不改版本号 | 只自动推送，不打包 |
| 只想提交不打包 | `WFO_SKIP_AUTOBUILD=1 git commit ...` |
| 只想提交不推送 | `AI_SKIP_AUTOPUSH=1 git commit ...` |
| 打包/核验失败 | `WARN` + `/tmp/wfo_build.log` 尾部，**不回滚 commit**，可修好重跑 `build.bat --nopause` |

钩子实况日志：`/tmp/wfo_build.log`（每次自动打包覆盖写入）。

## 6. 故障排查

| 现象 | 原因与处理 |
|---|---|
| `[FAIL] 未能从 main.py 读到 APP_VERSION` | main.py 版本行格式被改；须保持 `APP_VERSION = "x.y.z"` 独立赋值行 |
| pip 安装失败 / 超时 | 检查网络；重跑 build.bat 即可（venv 幂等） |
| PyInstaller 报 tkinter 缺失 | 用了无 Tcl/Tk 的 Python；`build.bat "C:\路径\python.exe"` 指定系统 Python |
| `[FAIL] 打包核验未通过` | 看具体项：内嵌源不一致 → web-manager 有未提交改动混入；字节码版本不对 → main.py 版本与提交不符；PYZ 缺模块 → 新增共享模块未进打包参数，需在 build.bat 的 `--paths`/`--hidden-import` 体系内确认其被静态可达 |
| 提交后没触发打包 | ① 钩子文件不存在（新 clone）；② 版本号没变；③ main.py 不在本提交中——三者逐一排除 |
| push 失败 WARN | 网络/SSH 问题；手动 `git push` 补推。确认 remote 是 SSH |
| 想从头重建 | 删 `build/venv`、`build/work`、`dist` 后重跑 `build.bat --nopause` |

## 7. 边界与注意事项

- **重建 SHA 必然不同**：PyInstaller onefile 内嵌构建时间戳，同一源码两次构建 SHA-256 不同。文档引用 exe 证据以核验输出为准，勿把旧 SHA 当作「应有值」比对。
- **dist/ 不入库**：产物只存在于本地 `dist/`，分发即拷贝该文件；仓库不存 exe。
- **核验不过不交付**：build.bat 在核验失败时非零退出；即使 exe 已生成，也不应发布该文件。
- **历史性版本引用不改**：文档中「v1.22.0 已完成」等特性标注是历史事实，升版时只动当前基线。
- **macOS**：无法在 Windows 交叉编译；mac 打包与实机验收已决定不实施（见旧手册 §B，仅留档）。

## 8. 本套流程的落地提交（2026-12-31）

| 提交 | 内容 |
|---|---|
| `fbbea99` | 升版 1.23.0 并重打包 exe（纳入事项模板三刀、月度封账与 P1/P2/P3 加固） |
| `845df28` | 打包脚本自动化：build.bat 版本自动识别、核验内置、带版本副本、--nopause；新增 scripts/package_tool.py |
| `c7de319` | 升版 1.23.1 全链路验证发布：一次提交 37.7s 完成推送+打包+核验+副本 |
| `73c2463` | 升版 1.24.0（PDF 三档增强收口发版）：钩子自动打包 49.3s 完成推送+打包+核验+副本 |
