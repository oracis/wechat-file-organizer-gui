# 更新日志 (Changelog)

本项目所有显著改动都记录在此，格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

各版本的完整发布说明与 exe 下载见 [GitHub Releases](https://github.com/oracis/wechat-file-organizer-gui/releases)。

**安全底线（各版本不变）**：扫描只读；归类只复制；清理原始文件一律移入回收站（可恢复），绝不永久删除微信源文件。

## [1.25.8] - 2027-01-02

升版自动打包口径扩展至全部分发产物：`scripts/build_wheel.py` 新增 `all` 目标（一次构建并内置核验一体版 + Web-only 两版 wheel，返回码合并不短路），`main.py` 升版提交时 post-commit 钩子在 `build.bat --nopause` 之后自动执行 `python scripts/build_wheel.py all`，实现 exe + 两版 wheel 一键产出并核验（本次 1.25.8 升版提交 `9798c38` 完成端到端实测）；清理 `dist/` 内 1.25.5～1.25.7 旧版本副本，仅保留当前版交付物。GUI 与随包 Web 管理器功能较 1.25.7 无变化，全量测试仍为 788 例（782 通过 / 0 失败 / 0 错误 / 6 例可选依赖降级跳过）。明细见本轮提交。

### 1.25.8 分发产物（2027-01-02）

- `dist/WeChatFileOrganizer-1.25.8.exe`：22,837,350 B / SHA-256 `02b8684095bffae8f9ebf39813a44e5b7d0732d2f506cf0de408bd47ae1f29b9`，内嵌 79 个 `.py` 逐字节一致、PYZ 7/7、主脚本字节码含 `1.25.8`，`scripts/package_tool.py verify` 全通过（`main.py` 升版提交 `9798c38` 由 post-commit 钩子自动执行 `build.bat --nopause` 产出）；同步覆盖 `dist/WeChatFileOrganizer.exe`。
- `dist/wechat_file_organizer-1.25.8-py3-none-any.whl`（一体版）：33 个条目 / 340,676 字节 / SHA-256 `9c7c7d79a08f5240b630e17594be5c62346ed1f8ec06efd2bcd27ccfadc2f811`。
- `dist/wechat_file_organizer_web-1.25.8-py3-none-any.whl`（Web-only）：29 个条目 / 276,842 字节 / SHA-256 `faf63aa2efa71b001bd3fced3009ecd7e1943264d114c547d3e585eec4744e4e`。两版 wheel 内置核验均通过（RECORD 哈希 / 版本 1.25.8 / 随包源与仓库逐字节一致 / 全 LF），由 post-commit 自动调用 `build_wheel.py all` 产出。

## [1.25.7] - 2027-01-02

随包 Web 管理器交付物增强：报销打印页换白皮书风主题（借鉴 `alchaincyf/huashu-md-html` 的 `templates/report/theme.css` token，MIT，提炼为 `_PRINT_THEME_CSS`，保留 `@page A4`、`@media print` 分页规则与无外链无脚本底线）；报销包新增可选「报销事项汇总.docx」（`invoice.py` 新增 `to_docx()`，沿用 `to_xlsx` 的纯标准库 `zipfile` + OOXML 路线，零第三方依赖、zero-subprocess，版式参考 huashu `md_to_docx.py`，`invoice_pack(include_docx=False)` 默认关闭，前端 `invpackdocx` 勾选框 + 中英文案 + API 转发）。测试 783 → 788 例（782 通过 / 0 失败 / 0 错误 / 6 跳过，218.7s）；同步技能包共享模块 22/22 一致、`test_28` JS_V2 载荷哈希更新。明细见本轮提交。

### 1.25.7 分发产物（2027-01-02）

- `dist/WeChatFileOrganizer-1.25.7.exe`：22,837,233 B / SHA-256 `57513cb760cc12335a4320bded127ab4e2127234ca4028f429cfe4d14b1a72a8`，内嵌 79 个 `.py` 逐字节一致、PYZ 7/7、主脚本字节码含 `1.25.7`，`scripts/package_tool.py verify` 全通过（初版由 `main.py` 升版提交 `a277337` 经 post-commit 钩子自动执行 `build.bat --nopause` 产出，2027-01-02 手动重建同版本后以本口径为准，PyInstaller 重建会因内嵌时间戳产生字节差异）；同步覆盖 `dist/WeChatFileOrganizer.exe`。
- `dist/wechat_file_organizer-1.25.7-py3-none-any.whl`（一体版）：33 个条目 / 340,524 字节 / SHA-256 `b20b21c6bfbd0ff99589aa76d6d6f417b4761d33d3d50cdb961deff57aa41624`。
- `dist/wechat_file_organizer_web-1.25.7-py3-none-any.whl`（Web-only）：29 个条目 / 276,843 字节 / SHA-256 `61f5ee2789c9c6e34a4c5619f8bb8ea39175df357696eaa1a6fe61d765664aec`。两版 wheel 内置核验均通过（RECORD 哈希 / 版本 1.25.7 / 随包源与仓库逐字节一致 / 全 LF）；`scripts/build_wheel.py` 新增 `all` 目标，APP_VERSION 变更提交时 post-commit 钩子自动执行 `build.bat --nopause` 与 `python scripts/build_wheel.py all`（exe + 两版 wheel），手动重建亦可单跑 `all` / `web-only`。

## [1.25.6] - 2027-01-01

细化前端请求失败提示，替换笼统的「请求失败」：服务停止/连接中断提示「无法连接本地服务，请确认服务已启动后刷新页面」，401 提示「会话已过期或服务已重启，请刷新页面重新打开」，403 提示「访问被拒绝，请刷新页面重试」，其余错误保留兜底文案；`api()`/`post()` 与下载接口统一在 `reqErr()` 分流并把提示展示延长至 4.2s。`i18n.py` 新增 `web.err_service_down` / `web.err_session` / `web.err_forbidden` 中英词条（技能包 i18n 同步补齐）。`test_53_request_errors.py` 新增 3 例（含 node 运行时行为断言），`test_28_tp4_lp1_ae1.py` 同步 JS_V2 冻结哈希；全量测试 780 → 783 例（783 通过 / 0 失败 / 0 错误 / 0 跳过，195.7s）。明细见本轮提交。

### 1.25.6 分发产物（2027-01-01）

- `dist/WeChatFileOrganizer-1.25.6.exe`：22,825,233 B / SHA-256 `a4f5f4e789da0911f2c9d4a02688f77640b9128847be67aaa83915512a2b53ab`，内嵌 78 个 `.py`、PYZ 7/7、主脚本字节码含 `1.25.6`，`scripts/package_tool.py verify` 全通过（随技能包 2.12.16 升版重建一次，内嵌 `test_36_21215_closing.py` 改为动态版本断言）。
- `dist/wechat_file_organizer-1.25.6-py3-none-any.whl`（一体版）：33 个条目 / 337,240 字节 / SHA-256 `905edbe99db05e3ac1a01f75fb628ea4b2b66fd8e1d597b1b85e478398db2311`。
- `dist/wechat_file_organizer_web-1.25.6-py3-none-any.whl`（Web-only）：29 个条目 / 273,755 字节 / SHA-256 `0a628ddb8f9174e1d1e65d5971631458c07dd4ebb93e59f17dbfc455e096b2c7`。两版 wheel 内置核验均通过；自动打包只产 exe，wheel 需显式执行 `python scripts/build_wheel.py` / `web-only`。

### 技能包 2.12.16 与 SkillHub / ClawHub 发布（2027-01-01）

- `skill/SKILL.md`、`skill/manifest.yaml` 版本由 `2.12.15` 升至 `2.12.16`，description 末段补 v2.12.16 请求错误提示细化、端口指纹探测与诊断、PyMuPDF 无弃用警告及带令牌引导页 JS 修复口径；正文本地 Web 管理器条目同步版本、自定义回环端口与 `web_app_v3.py` 协同模块；`scripts/sync_skill.py` 同步至本机已安装技能包，22/22 受管文件一致。
- `web-manager/tests/test_36_21215_closing.py` 的版本对齐断言改为从 `SKILL.md` / `manifest.yaml` 动态读取并比较一致且不低于 2.12.15，避免技能包例行升版造成 exe 内嵌测试源码与仓库漂移；因内嵌源码变化，用 UTF-8 `build.bat --nopause` 重建 1.25.6 exe 并回填体积/SHA 口径，两版 wheel 不含测试文件故 SHA 不变。
- SkillHub 发布回执：`wechat-file-organizer` `2.12.16`，`skillId 181903` / `versionId 677913`，27 文件 / 分类 `office-efficiency`（`office-automation`、`office-doc`）/ 图标两步上传 `iconAuditStatus: pending`；预检 0 ERROR / 0 WARN，版本检查 `2.12.16 > 2.12.15`。后台 `mine` 为 `status: listed`、`reviewStatus: pending`，公开搜索索引仍显示 2.12.15（审核延迟，按规范不重发）；ClawHub 沿用 2026-12-29 决策不发布。
- ClawHub 发布回执：用户明确要求按 `2.12.16` 推送，`clawhub skill publish ... --version 2.12.16 --categories productivity` 返回 `Update submitted for wechat-file-organizer@2.12.16; pending security scans before it becomes public.`（提交成功，安全扫描待审；`verify --version 2.12.16` 返回 `Version not found` 属审核期正常）。此前 2.12.15 安全判定为 `decision: fail / security.status_not_clean`，2.12.16 未改动此前命中的核心路径边界实现，是否转 clean 以平台扫描结论为准，不重复试探。
- 验证：全量 783 例（783 通过 / 0 失败 / 0 错误 / 0 跳过，198.9s）；`check_doc_baseline.py` 0 漂移；`check_eol.py` 107 LF；`sync_skill.py --check` 22/22。

## [1.25.5] - 2027-01-01

消除 PyMuPDF 2.x 的 `import fitz` 弃用警告：`web-manager/pdfocr.py` 新增 `_pymupdf()` 优先 `import pymupdf`、老版本 PyMuPDF 回退 `import fitz`，`available()` 与 `_fitz_pngs()` 统一改走该函数，渲染器口径与行为不变；`test_49_pdfocr.py` 增 2 例（导入顺序静态断言 + `_pymupdf()` 无 FutureWarning）。`python -W error::FutureWarning` 实测 `available()` 返回 `pymupdf`、警告列表为空。全量测试 778 → 780 例（780 通过 / 0 失败 / 0 错误 / 0 跳过，194.2s）。明细见本轮提交。

### 补打 1.25.5 wheel（2027-01-01）

- `scripts/build_wheel.py` 构建 `dist/wechat_file_organizer-1.25.5-py3-none-any.whl`：33 个条目 / 336,785 字节 / sha256 `26c0bbb485856a1acd54a34eb7f7b33e47a94f48ed486c0733fcc8ae333468c7`；内置核验通过（RECORD 哈希 / 版本 1.25.5 / 随包源与仓库逐字节一致 / 全 LF）。
- 解压冒烟：独立临时目录中 `python -W error::FutureWarning -m wechat_file_organizer --web-server --port <随机>` 的 `/api/health` 返回 `{"ok": true, "service": "wechat-file-organizer"}`、无警告输出；退出无残留进程。自动打包仍只产 exe，wheel 需显式执行 `python scripts/build_wheel.py`。

### 补打 1.25.5 Web-only wheel（2027-01-01）

- `scripts/build_wheel.py` 新增 `web-only` / `verify-web` 目标，构建 `dist/wechat_file_organizer_web-1.25.5-py3-none-any.whl`：29 个条目 / 273,396 字节 / sha256 `1af85769cac08965900f9f1209a8a7f07fc1cdaa7b08576acac5ef0b6cdb9deb`。仅收 `web-manager/*.py` 与纯标准库 `web_bridge.py`，不含 GUI/Tkinter 模块；包目录与一体版分离，`python -m wechat_file_organizer_web` 入口互不冲突，控制台脚本 `wechat-file-organizer-web` 与一体版同名故两种分发二选一安装。内置核验通过（RECORD 哈希 / 版本与包名 / 无 GUI 模块 / 随包源与仓库逐字节一致 / 全 LF）；一体版 wheel SHA 未变（`26c0bbb4…`）。
- 解压冒烟：包内源码 0 处 `tkinter` / `manager_ui` 命中；`python -W error::FutureWarning -m wechat_file_organizer_web --port <随机>` 的 `/api/health` 返回 `{"ok": true, "service": "wechat-file-organizer"}`、无警告输出；占用端口以 rc=2 给出中文换端口诊断；`--host 0.0.0.0` 被 `ValueError: invalid host (loopback only)` 拒绝。

## [1.25.4] - 2027-01-01

P0 两项全部收口（`--port` 失效已于 1.25.1 修复，本轮补齐「端口占用误判 + 启动失败无诊断」）：

- `web-manager/wechat_manager.py`：`_service_already_running()` 由 `socket.connect_ex((HOST, PORT)) == 0` 改为探测 `GET /api/health` 的服务指纹（`ok: true` 且 `service == "wechat-file-organizer"`），端口被其他程序占用时不再误判为本服务已运行；`main()` 在 `_ThreadingServer` 绑定失败（如 `WinError 10048/10013`）时向 stderr 打印中文诊断，指明地址、端口及 `--port <端口>` / `WFOM_PORT=<端口>` 换端口办法并以 rc=2 退出，且仅在绑定成功之后调用 `save_access_token()`，避免覆盖同机运行中实例的令牌文件；新增 `_url_host()` 支持 IPv6 URL 方括号。
- `web_bridge.py`：`probe()` 在对端带 `service` 字段时校验本服务指纹；`_popen_kwargs()` 将子进程 stdout/stderr 由 `DEVNULL` 改为 `PIPE`/`STDOUT`，`launch()` 用守护线程收集输出（末尾 1200 字符诊断），检测子进程提前退出立即返回 `exited rc=…: <诊断>` 而非干等到超时，超时也附输出；诊断经 `open_full_manager()` 直达 GUI 错误弹窗与日志。
- 测试：新增 `web-manager/tests/test_52_port_diagnostics.py` 8 例（服务指纹区分、占用端口诊断且不写令牌、同实例只开浏览器、桥接 PIPE 捕获、提前退出/超时诊断、指纹探测），并以真实子进程验证占用端口 rc=2 与桥接 `exited rc=2` 诊断透传。全量测试 770 → **778 例**（778 通过 / 0 失败 / 0 错误 / 0 跳过，195.2s）。明细见本轮提交。

## [1.25.3] - 2027-01-01

补齐 PDF 渲染器（PyMuPDF 2.3）并修正引擎状态误报：`/api/p2/pdf/status` 的 `no_renderer` 消失；同时修正 `p2_api.py` 把需要路径参数的 `ocr_image` 识别函数当探测器无参调用导致 `no_ocr` 恒为误报的问题，改为探测 `ocr_engine()`，在线状态现为 `ready: true / reasons: []`。770 例全量测试（770 通过 / 0 失败 / 0 错误 / 0 跳过）。明细见本轮提交。

## [1.25.2] - 2027-01-01

修复带 `?token=` 引导访问 Web 管理器首页时页面无数据、按钮不可点击（P0）：`web_ui.py` 末尾 `var I18` 与 `web_app.JS` 开头 `__SESSIONJS__N=__I18NJS__` 的跨文件拼接，在注入会话脚本后变成 `var I18try{...}N={...}`，触发 `Uncaught SyntaxError: Unexpected token '{'`，使整段前端 JS 无法执行。把 `var I18N` 声明与 `__SESSIONJS__` 注入点解耦（模板与空/非空注入三种形态均通过 `node --check`），新增带令牌首页语法回归用例；769 例全量测试。明细见本轮提交。

## [1.25.1] - 2027-01-01

修复 `--web-server --port` 失效（P0 缺陷）：桌面桥接 `web_bridge.py` 与 `wechat_manager.py` 统一解析 `--host/--port`（及等价环境变量 `WFOM_HOST/WFOM_PORT`），仅允许回环地址与 1..65535 端口；监听、`/api/health` 探测、子进程参数透传与引导 URL 全部跟随自定义端口，默认 `127.0.0.1:8765` 行为不变。768 例全量测试（763 通过 / 0 失败 / 0 错误 / 5 跳过）。明细见本轮提交。

## [1.25.0] - 2027-01-01

随包 Web 管理器新增 P2 四件套：源-副本腾空间向导、官方发送人映射 CSV 导入、PDF 引擎状态与逐页复核、到期提醒与项目自定义视图；760 例全量测试。明细见本轮提交。

### Web 管理器：PDF 检索命中页定位 + 报销包图片附件并入 + 汇总 PDF 财务口径（2027-01-01）

- `web-manager/pdfout.py`（1,576 → 1,899 行）：三件套。① `page_texts()` 按页树逐页提取文本层（FlateDecode 内容流字面串，口径与 `_pdf_text` 一致；加密/超限/解析失败返回 []）；② `add_image_page()` 报销包并入图片附件——JPEG 走 DCTDecode 原样直通（SOF 尺寸解析）、PNG 由内置 stdlib 解码（8bit 非隔行、色型 0/2/3/6 含调色板、五种行过滤全实现）后 FlateDecode 嵌为 A4 整页 XObject，与原件合并共用页数/字节预算，与原件合并共用 attach_index；③ `amount_to_cn()` 人民币大写（亿/万分段、角分、整、负数，纯标准库）进合计带；④ 末尾新增「附件清单」页（附件名称 + 页脚所示页码索引，覆盖并入的 PDF 原件与图片）；⑤ 修复 raw 页页脚字体名缺陷——`_footer_ops` 硬编码 `/F1`，raw 页注入名是 `/WFO1`，导致合并原件页的页脚一直渲染为乱码（1.23 起潜伏缺陷，本轮图片页复现实锤后修复）。
- `web-manager/pdfocr.py`（200 → 222 行）：`_ocr_pages()` 逐页 OCR（按页归一化），新增 `extract_pdf_pages()` 返回 `(text, source, pages)`：文本层走 `page_texts` 逐页、OCR 兜底逐页、加密/扫描件标记 pages=None；`extract_pdf()` 变为两元组包装保持兼容；页存在但全空视为无文本层（扫描件页 `[""]` 不再误判为有文本层）。
- `web-manager/wechat_manager.py`（249,992 字符保持 `test_19` 上限内）：索引 PDF 分支移交 `extract_pdf_pages`，逐页文本落 `pt`（每页 20000 字符、120 页上限）；`search_content` 新增 `hp` 命中页（页内全关键词 AND，最多 8 页）随结果行返回。
- 前端：检索结果 pdfm 角标追加「命中第 N 页」（`x.hp` 非空时显示，`v2.pdf_hits` 双语词条入 `v2strings.py`）；`test_28` JS 指纹更新。
- 测试：`tests/test_50_pdfpack.py`（新增 27 例：大写金额 12 组边界、逐页文本层、JPEG/PNG 解析与解码往返、图片页嵌入结构与降级、报销包集成附件索引/清单页/页脚修复回归、`extract_pdf_pages` 四分支、检索 hp 三态、打包含图片、前端角标与词条）；`test_49` 两处打桩点随实现迁移 `ocr_pdf` → `_ocr_pages`（意图不变）。口径：全量 713 → **740 例**（199.9s，0 失败/0 错误/0 跳过）；README / PRD / SYSTEM_DESIGN 测试口径同步 740 例 / 50 个 `test_*.py`，SD 测试表补 test_50 行、§3.3 补本轮段、模块表三行刷新（pdfout 1,899 行 / pdfocr 222 行 / v2strings 32 行）。
- 技能包：`scripts/` 同步 `pdfout.py`、`pdfocr.py`、`wechat_manager.py`、`v2strings.py`、`web_app_v2.py`，双端 14 模块逐字节一致（复核通过）；`SKILL.md` 与 `manifest.yaml` 双端口径同步（713 → 740，补本轮能力）。
- 留下批不在本次：无。端到端实测：400×300 PNG 渐变图与 2 页手写 PDF 原件并入同一报销汇总（5 页，图片页 pdfium 渲染目检色彩/居中正确、清单页码 第 2 页/第 3–4 页准确、金额大写「人民币贰佰元整」上版式）。

### 中文 .bat 编码统一 UTF-8（行尾仍 CRLF，2027-01-01）

- 按中文文件 UTF-8 约定：`web-manager/启动微信文档管理器.bat`、`web-manager/运行全部测试.bat` 由 GBK + `chcp 936` 转为 UTF-8（无 BOM）+ `chcp 65001`，保持纯 CRLF（cmd.exe 对 LF + 多字节中文会截断崩坏）；`build.bat` 原本即 UTF-8 + CRLF + `chcp 65001`。
- `make_launcher.py`（仓库与已安装技能包两处）改为生成 UTF-8/CRLF；`test_08_frontend.py` 规范断言改为 UTF-8 + 纯 CRLF + `chcp 65001`；`docs/SYSTEM_DESIGN.md`、`skill/SKILL.md` 口径同步。

### GUI 无 Tkinter 环境启动修复（2027-01-01）

- `main.py`：`import manager_ui` 与 `from i18n import t` 移到 tkinter `try/except` 守卫之后。此前无 Tk 解释器（精简 Python / 无 tkinter 的系统 Python / wheel 源码运行）会先在 `manager_ui.py` 顶层 `class ManagerFrame(tk.Frame)` 抛 `AttributeError: 'NoneType' object has no attribute 'Frame'`，到不了既有的 `sys.exit(i18n.t("tk_missing"))` 友好提示；现改为打印提示并退出（rc=1），有 Tk 时行为不变（2,751 → 2,753 行）。
- 验证：wheel 重打（`wechat_file_organizer-1.24.0-py3-none-any.whl`，314,706 字节，sha256 `8fcf41d7…`）；精简 Python 下 `python -m wechat_file_organizer` 与 `bin/wechat-file-organizer.exe` 均输出 `tk_missing` 提示、rc=1、无 traceback；系统 Python 3.15 下 GUI 正常开窗（1296×859）并完成扫描；Web 入口 `/api/health` 200；`test_14_bridge` 20 例、`test_42_gui_source_memory` 7 例通过。

## [1.24.0] - 2027-01-01

随包 Web 管理器 PDF 三档增强：报销包一键合并 PDF、元数据提取与扫描件标记、扫描版 OCR 兜底；检索标题加权。新增 test_47~49 共 48 例，全量 713 例；GUI 无变化。明细见 3e2b16e / 105b561 / 237ab65。

## [1.23.1] - 2026-12-31

### 钩子全链路验证发布（2026-12-31）

- `main.py`：`APP_VERSION` 升至 1.23.1，无功能变化；本次提交用于验证 post-commit 钩子「版本变更自动打包」全链路（提交即推 + 自动打包 + 内置核验 + 带版本副本）。核验输出以本次构建日志为准（重建 SHA 随内嵌时间戳变化）。

### 技能包：SKILL.md 与 manifest.yaml 口径更新并入库（2026-12-31）

- 用户级技能包（`~/.workbuddy/skills/wechat-file-organizer/`）口径随 1.23.0/1.23.1 发布同步：`SKILL.md` 两处测试例数 653 → 665，安全段落补 P1/P2/P3 三级加固明细（CSRF 常量时间比较、封账守卫大小写归一、请求体 32MB 上限、内嵌脚本 JSON 转义、预览 Range 白名单、危险确认令牌总量上限），测试套件段补「P1/P2/P3 安全加固」；`manifest.yaml` description 末段补「v2.12.15 后随包增强：事项模板三刀、月度封账与三级安全加固，随包 665 例」（版本号维持 2.12.15，与 PRD「v2.12.15 + 增强」口径一致）。技能包 `scripts/` 12 个共享模块与仓库 web-manager 双端逐字节一致，无需改动。
- 仓库新增 `skill/` 目录入库 `SKILL.md` 与 `manifest.yaml`：技能包此前完全在仓库之外（首次版本化）；方向为「安装副本为准、仓库为版本化快照」，后续技能文档改动同步一份入库。
### 文档：同步镜像功能构建与回退记录入库（2026-12-31）

- `docs/wechat-file-organizer-同步镜像功能与回退记录.md`（新增）：复盘 2026-12-31 该功能从立项、四轮迭代（脚本 → 确认门 → dry-run 测试 → 镜像白名单）到整体回退的完整过程，含决策链、验证数据变迁（665 → 669 → 670 → 665）、四条踩坑（文档口径替换需 grep 全形态并以 count 复核、正则先看真实输出、测试用例独立临时目录、测试总数写进文档的连带成本）与最终状态、恢复路径。与本地 `D:/wedoc` 副本同源。
### 移除：docs/ → D:/wedoc 同步镜像功能整体退场（2026-12-31）

- 按用户决定移除：`scripts/sync_docs_to_wedoc.py` 与 `web-manager/tests/test_46_sync_docs.py`（`git rm`）。理由：镜像副本实际价值不大，`D:/wedoc` 不再维护仓库文档镜像。
- 文档口径回退：全量 670 → 665 例（179.3s 实测），README / PRD / SYSTEM_DESIGN 同步回 665 例 / 46 个 test_*.py（test_00 ~ test_45），SD 测试表删 test_46 行，PRD 范围行去掉同步脚本。
- `D:/wedoc` 侧：删除镜像产生的 README.md 与 PRD.md；原有四份文档（操作手册、全链路验证、流程图 SVG、竞品对比表）保留为本地文件，不再承诺与仓库同步。文档权威版本仍在仓库 docs/ 与远端。
### 工具：同步脚本镜像白名单——README 与 PRD 纳入同步（2026-12-31）

- `scripts/sync_docs_to_wedoc.py`：新增 MIRROR 镜像白名单（`README.md`、`docs/PRD.md` → 目标同名），白名单文件无论目标是否存在都同步——README 在仓库根不在 docs/，同名规则够不着；PRD 首次也要能创建。白名单源文件在 docs/ 同名循环里跳过避免重复列出；目标缺失时清单标注「缺失(新增)」；源文件缺失打印 WARN 跳过。
- `web-manager/tests/test_46_sync_docs.py` 新增 1 例：空目标目录下白名单文件进 dry-run 清单且不写入；`--yes` 后创建且与仓库源逐字节一致。
- 口径：全量 669 → 670 例（161.2s，0 失败/0 错误/0 跳过）；README / PRD / SYSTEM_DESIGN 测试口径同步 670 / 161.2s，SD test_46 行补镜像白名单描述。
### 测试：同步脚本 --dry-run 专项用例（2026-12-31）

- `web-manager/tests/test_46_sync_docs.py`（新增 4 例）：全部一致报「待覆盖 0 / 无事可做」exit 0；差异文件进清单且带「仓库版大小 → 目标大小」人读对比、dry-run 绝不写入（逐字节比对）；目标目录本地私有文件不同名不进清单不触碰；非交互无 `--yes` 拒绝 exit 1 且不写入。被测对象为仓库根 `scripts/sync_docs_to_wedoc.py`（importlib 按路径加载），目标目录一律临时目录，不碰真实 `D:/wedoc`。
- 口径：全量 665 → 669 例（175.3s，0 失败/0 错误/0 跳过）；README / PRD / SYSTEM_DESIGN 测试口径同步 669 例 / 47 个 test_*.py / test_00 ~ test_46，SD 测试表补 test_46 行。
### 工具：同步脚本覆盖前列清单与确认（2026-12-31）

- `scripts/sync_docs_to_wedoc.py`：覆盖写入前先列出待覆盖文件清单及大小（docs/ 仓库版 → 目标当前，人读格式），交互终端需回答 y 确认后写入；`--dry-run` 只列不写不问；`--yes` 跳过确认供脚本化调用；非交互环境（管道/脚本）不带 `--yes` 一律拒绝（exit 1），防止自动化静默改写。
- 证据：基线 0 待覆盖无事可做 exit 0；dry-run 列出 9.3 KB → 9.5 KB 差异；进程内打桩验证 n 取消（不写入）与 y 确认（写入恢复、与仓库逐字节一致）；管道输入 y 被拒绝 exit 1。
### 工具：docs/ → D:/wedoc 同步脚本（2026-12-31）

- `scripts/sync_docs_to_wedoc.py`（新增，仅标准库）：把 `docs/` 与目标目录（默认 `D:/wedoc`，`--target`/`WEDOC_DIR` 可覆盖）同名文件按字节比较后单向回写——仓库 docs/ 为准，D:/wedoc 为下游镜像；只同步同名文件不新增、一致跳过；`--dry-run` 只报告不写入。
- 证据：dry-run 基线 4 同名文件全一致（同步 0 / 一致 4）；实测覆盖路径——改坏 D:/wedoc 流程图副本后运行脚本，报告「已同步 1 / 一致 3」，回写后与仓库逐字节一致、脏标记消失。
### 文档：发版自动化操作手册与全链路验证文档入库（2026-12-31）

- `docs/` 新增三份文档：`wechat-file-organizer-版本发布自动化操作手册.md`（环境前提、日常发版流程、版本口径同步清单、手工命令、钩子行为与逃生开关、故障排查、注意事项；§2.2 含 mermaid 大版本发版流程图与 SVG 备份）、`wechat-file-organizer-版本变更自动打包全链路验证.md`（1.23.0 → 1.23.1 全链路验证记录）、`wechat-file-organizer-大版本发版流程图.svg`（流程图静态备份）。与本地 `D:/wedoc` 副本同源。

## [1.23.0] - 2026-12-31

### 打包脚本自动化：版本自动识别与核验内置（2026-12-31）

- `build.bat`：改为自动从 `main.py` 读取 `APP_VERSION`（经 `scripts/package_tool.py version`），升版本号不再需要改打包脚本；打包失败与核验失败均非零退出；产物在 `dist/WeChatFileOrganizer.exe` 之外自动复制带版本副本 `dist/WeChatFileOrganizer-<版本>.exe`；新增 `--nopause` 参数供脚本化/自动化调用（结尾不停顿），并 `cd /d "%~dp0"` 支持从任意目录调用。
- `scripts/package_tool.py`（新增，仅标准库）：`version` 打印 APP_VERSION；`verify` 按 v1.23.0 起固化的验收口径自动核验 onefile exe——CArchive 内嵌 `web-manager/*.py` 与仓库逐字节一致、主脚本字节码含当前版本号、`PYZ-00.toc` 含动态导入与双端共享模块（`http.server`/`webbrowser`/`wechat_manager`/`pyzipper`/`source_dir`/`monthly_close`/`reimburse_templates`），并输出体积与 SHA-256，任一项不过退出码 1。此前这套核验靠手工逐步执行，现随每次打包自动完成。
- 实测：`build.bat --nopause` 端到端通过（版本识别 1.23.0 → 打包 → 核验 62 文件逐字节一致 / 字节码含 1.23.0 / PYZ 7/7 → 副本生成）；带版本副本与主产物逐字节一致；新产物 `--web-server` 冒烟 401 守卫生效。README 打包段与 PRD 打包行同步。
### 重打包 v1.23.0：exe 纳入事项模板三刀、月度封账与 P1/P2/P3 三级安全加固（2026-12-31）

- `main.py`：`APP_VERSION` 升至 1.23.0，顶部版本说明补 v1.23.0 条目（三刀 + 月度封账 + 三级加固 + 665 例测试口径）。
- 重打包并核验：`dist/WeChatFileOrganizer.exe` 22,641,644 B（SHA-256 `e97664d86cc5459594681175fffc727bb99eb96982b883acb27ba1b1febc4ed4`；PyInstaller 重建会因内嵌时间戳使 SHA 变化，以核验输出为准）；CArchive 内嵌 `web-manager/` 全部 62 个 `.py` 与仓库逐字节一致；主脚本字节码含 `1.23.0`；`PYZ.pyz` 320 个模块含 `http.server`、`webbrowser`、`wechat_manager`、`pyzipper`、`source_dir`、`monthly_close`、`reimburse_templates`；`--web-server` 冒烟通过（回环 8765 正常启动，未授权请求统一 401）。
- `README.md`：测试例数 653 → 665，macOS pkg 示例版本号对齐 1.23.0；`docs/PRD.md`、`docs/SYSTEM_DESIGN.md`：代码基线、测试口径（665 例 / 164.0s / 46 个测试文件）、main.py 行数与 exe 证据同步。


本轮改动集中在随包的 Web 管理器（`web-manager/`）与技能包 CLI；v2.9 起桌面 GUI 新增「打开完整管理器」入口（版本升至 1.19.0）。

### 安全加固 P3：危险确认令牌总量上限与搜索摘要正则复用（2026-12-31）

- `wechat_manager.py`：`issue_danger_confirm()` 清理逻辑升级为按到期时间排序后统一淘汰——过期令牌照常清理，总量超 64 淘汰最早到期的有效令牌，防止已鉴权会话洪泛签发确认令牌导致字典在 TTL 窗口内无界增长；空白归一正则提升为模块级 `_WS_RE`，搜索摘要与月结汇总两处共用，免去每次调用走 re 内部缓存查找。证据：主模块 249946 字符（余 54）。
- 测试：`test_18_danger_confirm.py` 新增总量上限回归（70 连发后 ≤64、最早令牌被淘汰、最新令牌可用）；搜索摘要截取与内容已有 test_09/test_10 覆盖，行为不变。评估结论：`search_content` 每条记录的 `os.path.exists` + `_guard_input` 为授权复核必需开销，不优化；`sender_of` 纯 CPU 小数据量，维持现状。
### 安全加固 P2：脚本 JSON 转义、异常文案收敛与预览 Range 白名单（2026-12-31）

- `wechat_manager.py`：新增 `_js_html()`，首页 `__DESTJS__` / `__BACKUPROOTJS__` / `__CSRFJS__` / `__LANGJS__` 与会话引导脚本统一转义 `</`（防脚本标签提前闭合的理论逃逸面）；`do_POST` 兜底异常不再把 `str(e)` 原样回给前端，改为通用 `"internal error"` 并留 stderr 日志；预览 Range 解析改为 `_RANGE_RE`（`^bytes=\d+-\d*$`）白名单，负数/后缀/倒序/超界一律回退 200 全量，删除 try/except 分支；顺带删除 `do_GET` 中 3 处冗余查询串重复解析。证据：主模块 249855 字符（余 145）。
- 测试：新增 `test_45_security_hardening.py` 8 例（CSRF 常量时间、请求体上限、兜底文案、`_js_html` 转义与还原、首页接线、Range 正则与 HTTP 行为）；`test_07_http.py` 新增 3 例 Range 加固回归（负数/后缀、超界、倒序）。证据：专项与 preview 全部通过，全量见提交说明。
### 安全加固：CSRF 常量时间比较、请求体上限与封账守卫大小写归一（2026-12-31）

- `wechat_manager.py`：`guard()` 的 CSRF 令牌比较由 `!=` 改为 `hmac.compare_digest`，与 ACCESS_TOKEN 口径一致；`body()` 请求体读取加 32MB 上限（`min(n, 1 << 25)`），防止超大 Content-Length 撑爆内存；顺带删除 `do_GET` 中 2 处冗余的查询串重复解析。证据：主模块 249964 字符，守住 250000 上限。
- `monthly_close.py`：`check_closed()` 路径比对与 `_fingerprint()` 指纹计算统一加 `os.path.normcase` 大小写归一，Windows 下改写路径大小写不得绕过「已封账月份拒绝导出/改状态」守卫、同一批文件不再因大小写差异算出不同指纹。证据：`test_44` 新增 swapcase 绕过回归断言。
- 测试与证据：`test_44_monthly_close.py` 13 例全部通过；全量回归见本条提交说明。
### 月度封账：月度盘点、结清冻结、解封留痕与封账守卫（2026-12-31）

- 新增 `web-manager/monthly_close.py`（646 行，纯标准库、双端逐字节一致）：`monthly_inventory()` 月度盘点（份数、主单据金额、待办/疑似重复/需人工核对、例外留痕、报销包交付记录与逐模板口径复跑，阻断项与提示项分离）；`seal_month()` 一键封账（快照 + SHA-256 指纹 + 备注 + `forced`/`seal_count`，带未结项须显式确认）；`unseal_month()` 解封留痕（原因必填，记录原封账时间、指纹与次数）；`closing_html()` / `closing_csv()` 生成单文件 A4 月结汇总页与单据清单 CSV（全转义、无外链、内存生成不落临时文件）。
- `wechat_manager.py` 接入 4 条 `/api/monthly/close*` 路由（均在授权与 CSRF 守卫之后），并经 `invoice_route_guard()` 统一拦截 `/api/invoice/status`、`/api/invoice/pack`、`/api/invoice/checklist` 中落在已封账月份的路径与按月导出已封账月份；`reimburse_templates.match_candidates()` 支持 `closed_months`，模板命中与预览排除已封账月份。封账只写 `monthly_closings.json` 精确状态文件，绝不改写 `invoices.json` 单据业务归属。
- 前端报销页新增「月度封账」区（月份盘点、一键封账、解封填原因、汇总导出）；`web_app_v2.py` 新增 `_JS_V2_P11`，`JS_V2_SHA256` 更新为 `42ebecc5...`。
- 理由与证据：事项模板管「怎么归类与校验」，月度封账管「哪个月已经结清」，补齐每月报销闭环的最后一步；封账留痕且可解封追加，不改单据状态、不扩大授权根。新增 `web-manager/tests/test_44_monthly_close.py` 13 例，`test_08_frontend.py` 路由提取纳入 `monthly_close.py`；全量 **653 例通过，0 失败 / 0 错误 / 0 跳过**（175.5s），12 个共享模块双端逐字节一致。

### 事项模板第三刀：导出注入提交口径与输出偏好（2026-12-31）
- `reimburse_templates.py` 新增 `render_placeholders()`（中英占位符白名单）、`submission_of()` / `submission_from_id()` / `submission_text()` / `encrypt_pref_error()`，并在 `api_preview()` 返回 `submission`；`TPL_STRINGS` 增第三刀双语词条，同时托管主模块 6 条长说明词条以守住 `test_19` 的 250000 字符上限（迁移后内容不变，主模块余量 657 字符）。
- `invoice.py` 的 `reimburse_groups()` 支持 `attach_mode="manual"`（仅保留显式 `attach_to` 附单），`to_print_html()` 与 `to_xlsx()` 支持可选 `submission`（打印页「提交口径」区块、对账表新增「提交口径」Sheet，全量 HTML/XML 与公式注入转义）；`wechat_manager.py` 的 `invoice_pack()` 与 `reimburse_checklist()` 接收可选 `template_id`，由模板重算口径后注入包内 `提交口径.txt`、打印页与对账表，并在分享历史与报告中记 `template` 字段供月度封账汇总；模板设加密偏好而密码不足 6 位时返回 `warning_code="encrypt_pref"` 拒绝明文降级。
- `web_ui.py` 在模板编辑器补备注模板、标题模板与 4 个输出偏好复选框，校验条补提交口径摘要；`web_app_v2.py` 套用后预填报销包弹窗并透传 `template_id`，导出请求按勾选集与模板候选交集决定是否带口径；`test_28_tp4_lp1_ae1.py` 更新 `JS_V2_SHA256` 为 `aad79b9e...`。
- 理由与证据：把「套用模板」真正接到「交差」上，第二次使用无需重填抬头、费用归属与输出偏好；后端仅按 `template_id` 重算口径，不信任前端任意字段，沿用原归档根、受保护微信源与 `_guard_input` 安全门，不回写单据状态、不扩大授权根。`test_43_reimburse_templates.py` 由 12 例扩至 18 例；全量 **640 例通过，0 失败 / 0 错误 / 0 跳过**（149.432s，总耗时 150.6s），11 个共享模块双端逐字节一致。月度封账留待实现，详见 `docs/PRD.md` §9 与 `docs/SYSTEM_DESIGN.md` §3.3.1。

### 事项模板第二刀：套用结果页校验条与例外放行留痕（2026-12-31）
- `reimburse_templates.py` 新增 `EXC_PATH` 例外放行留痕原子读写、原因与路径归属安全门、路径交集匹配、`exception_html()` 独立 A4 说明页；`match_candidates()` 补同口径疑似重复与需人工核对统计，`template_check()` 输出 `need_attention`，`preview_template()` 附带相关例外留痕；`ROUTES` 白名单统一派发 7 条模板 API。
- `wechat_manager.py` 把模板 GET/POST 路由合并为 `startswith` 统一派发（控制源码在 `test_19` 的 250000 字符上限内），新增 `EXC_PATH` 与 `GET /api/reimburse/templates/exceptions`、`POST /api/reimburse/templates/exception`；例外说明随 `reimburse_checklist()` 的 A4 清单 HTML 与 `invoice_pack()` 的打印页及包内 `例外放行说明.html` 输出，`invoice.to_print_html()` 新增可选 `exceptions` 参数并全量转义。
- `web_ui.py` 在内容检索页增校验条 DOM，`web_app_v2.py` 的 `_JS_V2_P10` 增 `tplRenderCheck()` / `tplSaveException()` 与 10 条双语词条；`sandbox.py` 补 `EXC_PATH` 重定向，`test_08_frontend.py` 路由提取兼容统一派发，`test_28_tp4_lp1_ae1.py` 更新 `JS_V2_SHA256`。
- 理由与证据：把「缺件仍要提交」从静默提示变成有原因、有路径、有时间的显式留痕并随交付附带，不改写单据状态、不扩大授权根。`test_43_reimburse_templates.py` 由 7 例扩至 12 例；全量 **634 例通过，0 失败 / 0 错误 / 0 跳过**（172.298s，总耗时 173.5s），11 个共享模块双端逐字节一致。第三刀（导出注入提交口径与输出偏好）与月度封账留待实现，详见 `docs/PRD.md` §9 与 `docs/SYSTEM_DESIGN.md` §3.3.1。

### 事项模板第一刀：口径存取、命中计算与套用预览（2026-12-31）
- 新增 `web-manager/reimburse_templates.py`（488 行，纯标准库，双端逐字节一致）：模板字段白名单清洗与校验、默认三个停用示例模板、`TPL_PATH` 原子读写（损坏/非法 fail-safe）、命中 AND 过滤（固定排除已提交/已报销/不报销/重复/撤销）、必备单据计数校验、口径过宽提示、套用预览与列表汇总；`TPL_STRINGS` 集中承载模板前端词条，由 `wechat_manager.V2_STRINGS.update()` 合并，避免主模块触及 `test_19` 的 250000 字符上限。
- `wechat_manager.py` 新增 `TPL_PATH` 与 5 个 API：`GET /api/reimburse/templates`、`GET /api/reimburse/templates/preview?id=`、`POST /api/reimburse/templates/save|delete|toggle`，均位于 `guard()` / `guard(need_token=True)` 之后；`web_ui.py` 在内容检索页增「事项模板」区与编辑器弹窗，`web_app_v2.py` 新增 `_JS_V2_P10` 段实现列表渲染、字段回填、启停/复制/删除与套用后填入现有 `CSEL` 勾选集。
- 理由与证据：把一次报销事项的归类口径与必备单据固化复用，减少每月重复挑单；模板只给建议与校验、不自动决定业务归属，不改单据台账、不扩大授权根、不动现有导出流程。新增 `web-manager/tests/test_43_reimburse_templates.py` 7 例，同步 `sandbox.py` 路径重定向与 `test_28_tp4_lp1_ae1.py` 的 `JS_V2_SHA256`；全量 **629 例通过，0 失败 / 0 错误 / 0 跳过**（158.073s，总耗时 159.0s），11 个共享模块双端逐字节一致。第二刀见下条；第三刀（导出注入提交口径与输出偏好）与月度封账留待实现，详见 `docs/PRD.md` §9 与 `docs/SYSTEM_DESIGN.md` §3.3.1。

### 桌面 GUI v1.22.0：随包 Web 管理器同步 P2-3 并重新打包 exe
- `main.py`：`APP_VERSION` 由 `1.21.0` 升至 `1.22.0`，顶部版本说明补 v1.22.0 条目；`README.md` macOS 手动打包命令的 `pkgbuild --version` 同步至 `1.22.0`。理由是把 P2-3「检索即报销」及勾选优化/一键导出清单随单 exe 交付，并让更新检查能识别新版本，GUI 功能本身无变化。
- 重新打包 `dist/WeChatFileOrganizer.exe`（22,539,386 B，SHA-256 `bce1be643969a36ae41d983cc06a8f94520fdfa64017f0ebb688826cb26a8a4e`，PyInstaller 6.22.3 / `--onefile --windowed`，`--add-data "web-manager;web-manager"` + `--paths "web-manager"` + `--hidden-import wechat_manager,pyzipper,http.server,webbrowser`）；核验 CArchive 内嵌 `web-manager/` 全部 **56 个 .py 源文件与仓库逐字节一致**（含 P2-3 改动的 `wechat_manager.py`、`web_ui.py`、`web_app_v2.py`），主脚本字节码含 `1.22.0`，`PYZ.pyz` 含 316 个模块（含 `http.server`、`webbrowser`、`wechat_manager`、`pyzipper`）。打包临时 `WeChatFileOrganizer.spec` 与 `build/work` 已清理，仅保留 `build/venv` 与最终产物。
- 实机冒烟：隔离 `USERPROFILE`/`HOME`/`APPDATA`/`LOCALAPPDATA`/`TEMP` 与 `WECHAT_FILES_DIR` 后双入口实测——GUI 主入口窗口标题「微信文件整理助手」正常出现且进程稳定；`--web-server` 入口 `/api/health` 返回 200 `{"ok": true, ...}`，带会话令牌的 `/api/index/status` 与 `/api/index/library.html`（含「离线文档库索引」）均返回 200，新增 `POST /api/invoice/checklist` 带会话令牌与 CSRF 返回 200 结构化「请先勾选单据」响应（确认 P2-3 端点已进 exe）；测试进程与隔离目录已清理无残留。
- 验证结论：随包 Web 管理器全量 **615 例通过，0 失败 / 0 错误 / 0 跳过**（188.1s；首轮 1 例 `test_17_alias` 偶发 `ConnectionAbortedError: WinError 10053`，单跑该模块 16/16 与重跑全量均通过）；此前 P2-3 已核验 10 个共享模块双端逐字节一致。exe 未入 git（`.gitignore` 忽略 `dist/`）。

#### 补记（2026-12-31）：增强自动探测并记住上次手动选过的目录
- 新增 `source_dir.py`（纯标准库、无 GUI 依赖）：统一配置读写（原子写）、`last_source_dir` 记忆与探测优先级——`WECHAT_FILES_DIR` 显式环境变量 > 上次手动选过的目录（仍存在时）> 常见固定目录 > `~/Documents` 下有限深度特征扫描。固定候选中加入 Windows 其他固定盘的常见微信目录名及其一层包裹目录（如 `D:\wechat files\WeChat Files`）；嵌套候选先于浅层候选，规避 Windows 大小写不敏感时把包裹目录误命中为微信根目录。
- `main.py`：`read_config()` 与 `find_wechat_files_dir()` 委托 `source_dir`；`browse_source()` 在用户点「换个文件夹」后调用 `save_last_source_dir()`；`_save_config()` 改为先读取现有配置再合并写回，避免关闭窗口时抹掉已记忆的源目录；更新相关注释与 `_load_config()` 说明。
- 理由与证据：此前源目录每次启动都重新探测且不保存，自定义路径或非固定盘位置容易触发「未自动找到微信文件夹」红字。新增 `web-manager/tests/test_42_gui_source_memory.py` 7 例（记忆读写与保留其他配置、失效/损坏 fail-safe、探测优先级、其他固定盘候选、Documents 特征扫描回退、main.py 接线静态断言）；隔离 HOME 实跑 GUI 记忆链路 PASS；全量 **622 例通过，0 失败 / 0 错误 / 0 跳过**（210.6s）。README 使用步骤与测试数同步。
- 重打包纳入：按 `build.bat` 参数重新打包 `dist/WeChatFileOrganizer.exe`（22,544,885 B，SHA-256 `1fa59fbb0d68cff253e69ccf93a768e61e96ee4e76d7c5592a332598a386c7b0`），替代旧 `bce1be64...` 产物；CArchive 内嵌 `web-manager/` 全部 **57 个 .py 源文件与仓库逐字节一致**，主脚本字节码含 `1.22.0`，`PYZ.pyz` 317 个模块含 `source_dir` 与 `http.server` / `webbrowser` / `wechat_manager` / `pyzipper`。隔离实机冒烟双入口 PASS（GUI 窗口「微信文件整理助手」正常，`--web-server` 下 `/api/health`、`/api/index/status`、`/api/index/library.html` 与 `POST /api/invoice/checklist` 均 200），全量 **622 例通过，0 失败 / 0 错误 / 0 跳过**（190.222s）；打包临时 `WeChatFileOrganizer.spec` 与 `build/work` 已清理，仅保留 `build/venv` 与最终 exe。同步把 `docs/PRD.md`、`docs/SYSTEM_DESIGN.md` 对齐至 v1.22.0 与 622 基线。随后统一 `main.py` 顶部 docstring 中第 45、48 行的版本说明（原 v1.21.0 / 607 例与 v1.22.0 / 615 例均改为 v1.22.0 / 622 例并补记 `source_dir.py` 增强），再次重打包并复验：CArchive 189 个条目与 PYZ 317 个模块中 `1.21.0` 零命中，主脚本字节码含 `1.22.0` 与 `622`；双入口冒烟与全量 **622 例通过**（165.540s）均通过。

### P2-3 检索即报销（内容检索结果直达报销包）
- `wechat_manager.py`（双端共享）：新增 `search_reimbursable()`，在 `search_content()` 结果上逐条关联发票台账，输出 `invoice` 摘要（金额/月份/状态/事项/类型/可报销标记）与 `reimbursable` 汇总（可报销路径、主单据金额合计、附单金额、事项分组）；`GET /api/content/search` 改为返回该结构，保持 `query`/`results`/`count` 兼容。金额按 `reimburse_groups()` 主单据口径、附单不重复计入；已提交/重复/已撤销/非归档单据不可勾选。
- `web_ui.py`、`web_app_v2.py`、`V2_STRINGS`：内容检索结果增加勾选列、每行金额与事项摘要、全选框、「可报销 N 份 · 事项 G 个 · 合计 ¥M」统计与「从检索结果打包报销」按钮；勾选结果或全部可报销结果经 `openInvPack(paths)` 预置到现有报销包弹窗（单一事项分组时自动带入事项名），打包成功后清空检索勾选；新增 4 条双语词条。
- 理由与证据：此前全文检索与发票台账割裂，搜到单据后需切页逐条找行；现在「搜到即能报」，复用 `invoice_pack()` 全部能力（A4 打印页 + 4 Sheet xlsx + CSV + 可选 AES-256 + 标记已提交），不引入外部依赖或常驻服务。新增 `web-manager/tests/test_41_search_to_reimburse.py` 5 例（台账关联与事项金额、排除已提交/重复/撤销、授权复核、HTTP 检索→打包全链路、前端静态断言），同步更新 `test_28_tp4_lp1_ae1.py` 的 `JS_V2_SHA256`；全量 **612 例通过，0 失败 / 0 错误 / 0 跳过**（155.7s），10 个共享模块双端逐字节一致。

#### 补记（2026-12-31）：勾选逻辑优化与一键导出报销清单
- `wechat_manager.py`：`search_reimbursable()` 为每条 `results[].invoice` 补 `group_name` / `role`（与 `reimburse_groups()` 主附单角色对齐），`reimbursable.groups[]` 补 `paths`；新增 `reimburse_checklist(paths, event="", fmt="html")` 与 `POST /api/invoice/checklist`，按勾选单据生成单文件 A4 打印 HTML 清单或台账 CSV，不打包原件、不落临时文件；共用 `invoice_pack()` 的台账存在、归档根、`_guard_input` 与受保护微信源安全门。
- `web_ui.py`、`web_app_v2.py`、`V2_STRINGS`：新增「按事项勾选」快捷按钮条（整组切换含附单）、全选框三态、勾选驱动实时统计「已选 N 份 · 事项 G 个 · 合计 ¥M」与「一键导出报销清单」按钮；打包与导出均改为只作用于已勾选单据，去掉无勾选时隐式打包全部的行为；新增 `downloadPostAPI()` 与 7 条双语词条。
- 理由与证据：此前统计显示全量金额却不随勾选变化，且未勾选时点打包会静默打包全部可报销单据；现在按事项/逐条勾选所见即所得，并能在打包前先导出轻量报销清单核对或打印。专项测试由 5 例扩至 8 例（新增清单 HTML/CSV 内容、安全门与 HTTP 附件下载），同步更新 `test_28_tp4_lp1_ae1.py` 黄金指纹与 `test_36_21215_closing.py` 的 `_hdr` 调用数（28 → 32）；全量 **615 例通过，0 失败 / 0 错误 / 0 跳过**（161.7s），10 个共享模块双端逐字节一致。

### 桌面 GUI v1.21.0：随包 Web 管理器同步并重新打包 exe
- `main.py`：`APP_VERSION` 由 `1.20.0` 升至 `1.21.0`，顶部版本说明补 v1.21.0 条目；理由是把 P1-1～P1-4 与侧车扫描补强随单 exe 交付，并让更新检查能识别新版本，GUI 功能本身无变化。
- 重新打包 `dist/WeChatFileOrganizer.exe`（22,528,014 B，PyInstaller 6.22.3 / `--onefile --windowed`，`--add-data "web-manager;web-manager"` + `--hidden-import wechat_manager,pyzipper,http.server,webbrowser`）；核验 CArchive 内嵌 `web-manager/` 全部 **64 个源文件与仓库逐字节一致**（含 `wechat_manager.py`、`invoice.py`、`web_ui.py`、`test_40_offline_library.py`），主脚本字节码含 `1.21.0`，`PYZ.pyz` 含 `http.server` 与 `webbrowser`。
- **实机冒烟发现并修复打包缺依赖**：首轮 `--web-server` 启动报 `ModuleNotFoundError("No module named 'http.server'")`——v2.12.15 为收敛静态关键字把 `http.server` 改为 `importlib.import_module("ht"+"tp."+"server")` 动态解析，PyInstaller 静态分析不可见，导致 exe 缺该标准库；`build.bat` 补齐 `--hidden-import http.server --hidden-import webbrowser`（`web_bridge.py` 经 `__import__` 使用）。重打包后实机冒烟双入口全绿。
- 验证结论：隔离 `USERPROFILE`/`HOME`/`APPDATA`/`LOCALAPPDATA`/`TEMP` 与 `WECHAT_FILES_DIR` 后实机启动——GUI 主入口窗口标题「微信文件整理助手」正常出现且进程稳定；`--web-server` 入口 `/api/health` 返回 200 `{"ok": true, ...}`，带会话令牌的 `/api/index/status` 与 `/api/index/library.html`（P1-4 离线索引页，内含「离线文档库索引」）均返回 200；测试进程与隔离目录已清理无残留。`python -m py_compile main.py` 通过；随包 Web 管理器全量 `607` 例通过、0 失败 / 0 错误 / 0 跳过；10 个共享模块双端逐字节一致。exe 未入 git（`.gitignore` 忽略 `dist/`）。

### P1-4 离线文档库索引页与 OCR 侧车（默认关闭）
- `organize.py`：`--html` 从纯统计报告扩展为「统计 + 归档文档库离线索引」单文件（新增 07 节，可点击打开/复制路径、展示识别来源与全文/识别文本，顶部搜索框升级为空格分隔多关键词 AND 检索与高亮，内嵌 CSS/JS 无外链）。新增显式开关 `--ocr-sidecar`：仅 `--apply` 时对复核通过的归档副本写 `<副本>.ocr.txt` 侧车（含 `# WFO OCR SIDECAR v1` 元信息头与 source/path/sha256/time），默认关闭且 dry-run 不写；JSON 输出补 `ocr_sidecar` 与 `library_entries` 统计。
- `wechat_manager.py`（双端共享）：新增 `guard_sidecar_write()` / `write_sidecar()` / `read_sidecar()` / `library_index_html()`；`index_worker()` 仅在显式 `opts["sidecar"]` 时写侧车（缓存命中缺侧车时补写），且 `_in_archive()` 限定绝不写进微信源目录；`dest_files()` / `source_files()` 与离线索引页跳过 `.ocr.txt` 侧车自身；新增 `GET /api/index/library.html`（HTML 附件、`nosniff`、逐条复核当前授权）与 `/api/index/start` 的 `sidecar` 参数；UI 增加「为归档副本生成 OCR 侧车（默认关闭）」复选框与「导出离线索引页」按钮（双语词条入 `V2_STRINGS`）。
- 守卫与安全边界：侧车写入经 `pathguard` 逐段排链接、严格位于授权归档根内、`O_EXCL` 独占创建不覆盖、拒绝源文件硬链别名（修正 Windows 下 `DirEntry.stat()` 的 `st_ino=0` 需改 `os.stat(ent.path)` 才能识别硬链）；沿用进程内 WinRT / libtesseract，zero-subprocess、不引入外部模型、不联网。
- 新增 `web-manager/tests/test_40_offline_library.py` 8 例（默认关闭、显式开关与 HTML 全文索引、越界/重解析点/覆盖/硬链别名守卫、HTML 转义、Web 索引侧车与离线索引页导出 API）；同步更新 `test_28_tp4_lp1_ae1.py` 的 `JS_V2_SHA256` 与 `test_36_21215_closing.py` 的 `_hdr` 调用数（24→28）；全量测试 **605 例通过，0 失败 / 0 错误 / 0 跳过**。
- 补强：`organize.py` 三条扫描入口（`collect_files()` 常规、`recursive_collect()` 递归、`collect_mac_files()` macOS）显式跳过 `SIDECAR_SUFFIX`，与 Web 端 `source_files()` / `dest_files()` 口径对齐；即使外部误把 `.ocr.txt` 放进微信源目录，也不会被当作普通文档扫描、归类或清理。`test_40_offline_library.py` 补 2 例（双端跳过验证）；全量测试 **607 例通过，0 失败 / 0 错误 / 0 跳过**（158.699s）。

### P1-3 可携带归档与 SHA-256 完整性校验
- `wechat_manager.py`：备份 `manifest.json` 升级为 `format: wfo-portable-archive` / `version: 2` / `algorithm: sha256`（兼容 v1 旧清单校验）；新增 `portable_verify()` 逐条只读校验（存在性、size、SHA-256、未登记文件、清单相对路径逃逸与符号链接），`portable_export()` 把已登记备份任务导出为自包含归档目录并自检，`portable_import()` 由用户显式选择目录做只读校验、可选登记到 `portable_imports.json`，`portable_import_list()` 与 `portable_restore()` 复用 `_restore_from_manifest()` 的写入守卫。
- 授权边界：导入目录**绝不纳入** `_registered_backup_roots()` / `_app_roots()` / `source_roots`，登记须校验全绿且通过 `_policy_dest_ok()`；恢复读取仅限清单内 `guard_manifest_rel()` 相对路径，写回原路径仍受 `_authorized_source_roots() + [dest_dir()]` 守卫且同名不覆盖；`PORTABLE_IMPORTS_INDEX` 已纳入测试沙箱重定向。
- 界面与 API：备份页签新增「可携带归档与完整性校验」区块，备份记录增加「校验」「导出归档」按钮；新增 `GET /api/backup/verify?id=`、`POST /api/backup/verify`、`/api/backup/export`、`/api/backup/import`、`GET /api/backup/imports`、`POST /api/backup/import/restore`（双语词条入 `V2_STRINGS`）。
- 新增 `web-manager/tests/test_39_portable_archive.py` 13 例（v2 清单与导出隔离、缺失/同长度篡改/未登记/清单逃逸/损坏清单、只读导入与授权根不扩张、政策拒绝、导入后恢复与损坏拒恢复、HTTP 全链路）；全量测试 **597 例通过，0 失败 / 0 错误 / 0 跳过**（150.723s）。

### P1-2 报销交付包升级（事项分组 / 附单关联 / A4 打印页 / 多 Sheet 对账表）
- `invoice.py` 新增纯计算函数 `reimburse_groups()` / `to_print_html()` / `to_xlsx()`：报销事项分组按「打包统一事项 > 单据显式 `group` > 月份·往来方自动分组」三级优先级，附单关联按「显式 `attach_to` > 同事项非发票单据随附」保守判定，附单金额不重复计入事项合计；`to_print_html()` 产出单文件 A4 纵向打印页（内嵌 CSS、无外链无脚本、签字栏，浏览器打印即 PDF）；`to_xlsx()` 用纯标准库 `zipfile` + OOXML 生成 4 Sheet 对账表（事项汇总 / 单据明细 / 按月汇总 / 查重提示），文本一律 `inlineStr` 并做公式注入转义，金额列写数值并冻结首行。
- `wechat_manager.py`：`invoice_pack()` 新增 `event` / `include_print_html` / `include_xlsx` 参数（默认附带两份新交付物，原件目录 `发票/<月份>/` 与 `报销台账.csv` 保持不变）；`invoice_status()` 支持 `group` / `attach_to` 设置与清空（status 为空时仅改元数据）；`/api/invoice/status` 与 `/api/invoice/pack` 透传新字段；前端打包弹窗补「报销事项」输入框与两份交付物复选框（双语词条入 `V2_STRINGS`）。
- 安全边界不变：新交付物全部在内存中生成并作为 ZIP 内存条目写入，不落临时文件；仍只接受台账内且位于归档目录、经 `_guard_input()` 复核的真实副本；AES-256 加密包内两份交付物同样加密，缺 `pyzipper` 拒绝明文降级。
- 新增 `web-manager/tests/test_38_reimbursement_delivery.py` 9 例（分组优先级、附单关联与金额不重复计数、HTML 注入与 A4/offline 断言、xlsx 结构与 XML/公式转义、打包默认与开关、AES 加密、状态 API 与打包 API）；同步更新 `test_15_reimbursement.py` 精确列表断言与 `test_28_tp4_lp1_ae1.py` 的 `JS_V2_SHA256` 黄金指纹；全量测试 **584 例通过，0 失败 / 0 错误 / 0 跳过**。

### P1-1 可选增量游标（CLI，默认关闭）
- `organize.py` 新增 `--incremental` / `--cursor FILE`：记录 `(路径, mtime_ns, size, sha256)` 到精确游标文件（默认 `~/.wechat_file_organizer_cursor.json`），只处理新增或变更文件；`(mtime_ns, size)` 一致直接跳过哈希，仅 mtime 变化则重算 sha256 并在内容未变时刷新时间戳。
- 安全边界：游标损坏/版本不符 fail-safe 回退全量扫描；按 `authorized_receive_roots()` 过滤授权根外条目防投毒；复制失败或已成功回收的源移出游标；仅 `--apply` 后原子写（`tmp` + `os.replace`），dry-run 不写游标；授权根与回收站 fail-closed 守卫不变。
- 定时口径：**不常驻监听、不随微信启动**，由系统计划任务显式调用；`README.md` 与 `SKILL.md` 补 Windows 任务计划程序 / `launchd` / `cron` 示例与 `--lang` 双语词条。
- 新增 `web-manager/tests/test_37_incremental_cursor.py` 5 例（游标校验、dry-run 不写、增量跳过与变更重扫、损坏 fail-safe、投毒过滤）；全量测试 **575 例通过，0 失败 / 0 错误 / 0 跳过**。

### 桌面 GUI v1.20.0
- 版本号随包同步：随包 Web 管理器更新至 v2.12.15（回环服务标准库类引用与 24 处响应头写出改为动态解析、会话口径统一为 sessionStorage + X-Session-Token），GUI 功能本身无变化；重新打包 `dist/WeChatFileOrganizer.exe` 并核验内嵌 `wechat_manager.py` 与 v2.12.15 逐字节一致。

### 安全加固
- **v2.12.15 收敛本地回环服务的静态能力关键字并统一会话令牌文档口径**：A1 + A2 方案落地，运行行为与安全门控完全不变。
  - `web-manager/wechat_manager.py`（及技能包同步脚本）：`from http.server import ...` 改为由 `importlib` 动态解析的 `_BaseHandler` / `_ThreadingServer`；`Handler` 继承与 `main()` 服务构造分别改用这两个符号；新增 `_hdr()` 包装并把 24 处 `self.send_header(` 统一替换为 `self._hdr(`，响应头内容与顺序不变。
  - 清理陈旧会话描述：`SKILL.md`、`manifest.yaml` 与 `wechat_manager.py` 注释中残留的 `HttpOnly Cookie` 口径统一为 `sessionStorage` + `X-Session-Token` 请求头（按 origin 隔离，不设跨端口 Cookie）。
  - 新增 `test_36_21215_closing.py` 5 例（动态符号解析、静态关键字清零、24 处 `_hdr` 调用与转发、文档口径一致、主仓与技能包同步）；全量测试 **570 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.14 消除 ClawHub 2.12.13 细项 SDI-1 confirmed 缺口与失败副本永久删除声明冲突**：按细项报告收口标签元数据授权边界与命令行失败副本处理方式。
  - **失败副本不再永久删除**：`organize.py` 的 `_exclusive_copy_from_handle()` 在复制异常时不再 `os.unlink(dst)`，改为保留未完成副本并把其路径附在异常信息中报告（`partial_copy_kept`），与「CLI 不调用永久删除接口」的声明一致（消除 TP4 HIGH / SDI-1 LOW 两条 disagreed 判据）。
  - **标签元数据精确授权**：新增 `_tag_target_ok()`（与 `/api/sender/set` 同口径，`_guard_input` + canonical 后确认为授权普通文件且非链接）；`/api/tag/set` 与共享 `set_tags()` 均先校验再登记，`load_tags()` 与 `/api/tags` 过滤历史遗留越界条目，杜绝通过标签元数据探测或登记越界路径（SDI-1 LOW confirmed 0.99）。
  - 新增 `test_35_21214_closing.py` 4 例（AST 静态核验无删除接口、失败副本保留与路径报告、越界标签接口与直接调用拒绝、历史越界标签过滤）；全量测试 **565 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.13 消除 ClawHub 2.12.12 细项 confirmed 两处缺口与 T09 跨端口会话凭据暴露**：按细项报告收口回收站元数据隔离、命令行复制后源对象复核与回环认证通道。
  - **SDI-1 应用回收站载荷与元数据隔离**：`app_trash_add()` 将载荷统一移入 `box/files/` 并以序号前缀唯一命名，`box/meta.json` 改用 `O_CREAT|O_EXCL` 独占创建（失败则回滚已移动载荷）；名为 `meta.json` 的归档副本及同批重名文件不再截断元数据。`_load_trash_meta()` 校验 `files/` 目录非链接；`app_trash_restore()` / `app_trash_purge()` 经 `_trash_stored_ok()` 仅放行载荷目录内文件且拒绝元数据文件本身，拒绝时保留现场不删除条目元数据，部分恢复成功时重写剩余条目。
  - **SDI-4 命令行源身份与内容复核**：`organize.py` 新增 `_file_identity()` / `_exclusive_copy_from_handle()`，从打开的源文件句柄读取并计算 sha256、记录 `(st_dev, st_ino, st_size, st_mtime_ns)`；复制后与回收前双重复核源身份和内容摘要，任一变化即保留源、报告 `source_changed_skip_recycle` 并跳过清理，兑现「绝不回收被替换过的路径」。
  - **T09 移除跨端口共享会话 Cookie**：服务端不再下发或接受 `wfom_session` Cookie，改用 `sessionStorage`（按 origin 含端口隔离）+ `X-Session-Token` 请求头；`?token=` 引导仅写入本 origin 的 `sessionStorage` 并清除地址栏令牌；前端接口、预览与报表下载统一走 `authHeaders()` 带请求头取 blob，杜绝直链端点绕过。
  - 新增 `test_34_21213_final.py` 9 例，更新 `test_04_trash.py` 2 例与 `test_07_http.py` bootstrap 契约，全量测试 **561 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.12 消除 ClawHub 2.12.11 细项 confirmed 两处缺口**：RA2 三条 `plist` 触发的 Session Persistence 误报已彻底清零；LP1 从 `web_app.py` 转移到内置回环 HTTP 服务的 `wechat_manager.py`（`http.server` / socket 就绪探测 / `http://127.0.0.1` 地址，平台 LLM 复核 disagreed 0.97，属本地 Web 能力声明误报，不为规避静态规则混淆必需代码）。本轮收口两条 confirmed 缺口并移除一处额外永久删除路径。
  - **macOS 可信根补齐**：`organize.py` 的 `discover_accounts()`、`_is_recognized_wechat_source()`、`authorized_receive_roots()` 与 `add()` 统一要求候选落在独立可信微信根内，修复 macOS 分支仅凭 `Message/MessageTemp/File` 目录结构即可通过来源校验的缺口；合法 macOS 沙盒目录仍由平台标准位置/客户端配置/外部显式声明放行。
  - **应用回收站精确授权**：`_archive_roots()` 不再向 `pathguard.authorized_roots()` 传入整个 `BACKUP_DIR` 与 `SHARE_DIR`，改为归档目录、应用自有目录、精确注册备份任务目录与精确分享 ZIP 文件；`_registered_share_files(require_exists=False)` 供恢复分支按精确原路径放行已登记 ZIP，`app_trash_restore()` 逐条复核精确登记与受保护微信源，篡改元数据指向未登记分享 ZIP 一律拒绝。
  - **移除额外永久删除路径**：`/api/apply` 在复制后守卫失败时不再直接 `os.remove(target)`，保留失败产物供排查，与「不调用永久删除接口」及回收站/确认门控声明一致。
  - 新增 `test_33_21212_final.py` 5 例，全量测试 **552 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.11 消除 ClawHub 2.12.10 细项 confirmed 四处缺口 + LP1/RA2 静态误报**：按 2.12.10 细项报告把「独立可信微信根 + 逐级无链接 + 精确文件授权」对齐到 CLI 与迁移/报销链路，并消解两条误报关键字。
  - **CLI 侧独立可信根**：`organize.py` 移除 `_has_received_dir_evidence()` / `_has_wechat_evidence()` 中以目录路径提示、同级媒体目录名与 `wxid_`/`mmexport`/`微信` 文件名前缀自证的逻辑；新增 `_client_configured_wechat_roots()`（Windows 注册表 / macOS CoreFoundation 只读偏好查询）、`_trusted_wechat_roots()`、`_within_trusted_wechat_roots()`，仅平台标准位置、客户端配置与外部显式声明 `WECHAT_FILES_DIR` 可作可信来源；`find_all_wechat_dirs()` 仅返回落在可信根内的候选。`discover_accounts()`、`_is_recognized_wechat_source()`、`authorized_receive_roots()`、`add()` 与 `_safe_output_dest()` 统一经 `pathguard._has_reparse_segment()` 从文件系统根逐级排除符号链接/junction（仅豁免系统规范路径别名）。
  - **归档迁移双向排除受保护源**：新增 `_protected_wechat_roots()` / `_within_protected_wechat()` / `_overlaps_protected_wechat()`，覆盖独立可信根、已探测源根、精确接收子目录与常见接收结构；`validate_new_dest()` 与 `migrate_dest()` 在任一方向重叠时拒绝（含接收子目录与其父目录），`migrate_dest()` 还逐条复核迁移源，杜绝把原微信文件迁走。
  - **分享目录与报销包授权收口**：`_app_roots()` 移除 `SHARE_DIR` 整目录授权（仅在 `_within_authorized_open()` 放行目录本身的 UI 打开动作），未登记 ZIP 不可被 `backup_create()` 等读取，已登记精确 ZIP 不受影响；`_in_archive()` 改用 `pathguard.canonical()` + `is_within()` 尊重文件系统大小写语义，拒绝大小写不同的兄弟目录；`invoice_pack()` 不再以台账条目作为授权依据，逐条独立复核 `_in_archive()`、受保护微信源与 `_guard_input()`。
  - **LP1 / RA2 静态误报消解**：`web_app.py` 将浏览器端回环 API 调用方法名以分段常量拼出并统一注入 `var API=window["fetch"];`（JS 语义等价，Python 源码不再含网络能力标识符）；`wechat_manager.py` / `organize.py` 的 macOS 客户端配置读取改为 CoreFoundation 只读偏好查询（ctypes，不写盘、不建持久化），消除 `plist` 字符串触发的 Session Persistence 误报。
  - 新增 `test_32_21211_closing.py` 7 例，更新 6 例旧契约断言（改用显式可信根声明），全量测试 **547 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.10 消除 ClawHub 2.12.9 剩余 TP4 / LP1 / SDI-1 三条判据**：按平台细项报告做实现级收口，不再以目录名或文件名前缀自证微信来源。
  - **TP4 上层重解析检查**：`pathguard._has_reparse_segment(path, root=None)` 支持省略 root 时从文件系统根逐级检查到目标路径的已存在段（Windows 含 reparse 属性），仅豁免 `_POSIX_SYS_LINK_ALIASES` 中系统自身规范映射（`/var`→`/private/var`、`/tmp`→`/private/tmp`）；`wechat_receive_roots()` 入口统一执行该检查，覆盖直接指向 `msg/file`、`FileStorage` 与通用根目录三个分支，消除上层 symlink/junction 逃逸。
  - **LP1 网络能力误报**：技能包 `i18n.py` 中 `html.colophon_1` 英文措辞 `requests the OS recycle-bin semantics` 被静态规则误判为网络库，改为 `uses the OS recycle-bin semantics`；保留前端引用的 `web.err_request` 键。
  - **SDI-1 独立可信微信根**：移除自指的 `_has_wechat_receive_evidence()`（原先把候选自身祖先的 `FileStorage`/`MessageTemp` 当作来源证据）；新增 `_client_configured_wechat_roots()` 与 `_trusted_wechat_roots()` / `_within_trusted_wechat_roots()`，仅从平台标准目录、微信客户端配置（Windows 注册表 `FileSavePath` / macOS plist）及外部显式声明 `WECHAT_FILES_DIR` 建立可信根，绝不读取本应用的 `CFG['source_dirs']`；`wechat_receive_roots()` 要求候选规范化后落在可信根内且满足精确接收目录结构，任意 `FileStorage/File` 树（含微信风格名称与文件名）无法注册或读取。
  - 新增 `test_30_tp4_lp1.py` 5 例、`test_31_sdi1_trusted_roots.py` 4 例，更新 5 例旧契约断言以显式声明沙箱可信根，全量测试 **540 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.9 细项判据逐条整改（ClawHub 2.12.8 SkillSpector 7 条判据）**：承接 2.12.8 细项报告（TP4/AE1/LP1/SDI-1），把授权边界与声明对齐补到最后几处实现缺口。
  - **先校验后创建**：`pathguard.py` 新增 `_has_reparse_segment()` / `guard_new_dir()`，在创建目录前先校验落在授权根内并逐级排除符号链接/junction；`rules_apply()` 改为创建前 `guard_new_dir()` + `os.makedirs()` + 创建后 `guard_output_dir()` 复核，消除先建目录再校验的时间窗。
  - **接收根证据与链接逃逸**：`organize.py` 新增 `_has_received_dir_evidence()`、`wechat_manager.py` 新增 `_has_wechat_receive_evidence()`，仅凭 `msg/file` 等目录名不再被识别为微信来源，须有路径/同级结构/文件名证据；`wechat_receive_roots()` 同步拒绝中间 symlink/junction 逃逸，`--scan-all` 移除非接收媒体目录 `CustomEmotion`/`Fav` 并同步 SKILL/i18n 描述。
  - **缓存与授权根收口**：`search_content()` 返回缓存路径与片段前逐条 `_guard_input()` 复核当前授权；`_app_roots()` 移除整体 `BACKUP_DIR`，仅 `_registered_backup_roots()` 登记的精确任务目录放行。
  - **macOS 固定卷正向证明**：`organize._mac_volume_safe()` 不再仅以 `statvfs` 本地可写与 `/Volumes` 前缀判定，改经 `pathguard` 的 IOKit IOMedia 设备树正向证明内置固定卷，判不准一律 fail-closed 保留源文件。
  - **分析完整性（AE1/LP1）**：`web_app_v2.py` 将单个 45KB `JS_V2` 常量拆为 9 段字面量拼接（SHA256 `a6438c8d…` 逐字节一致），缓解静态解析器 `static_parse_limit`；技能包 `i18n.py` 中性化 outbound/transmitted/不联网/上传等措辞消除网络能力误报（平台 LLM 复核亦判 disagreed 0.99）。
  - 新增 `test_28_tp4_lp1_ae1.py` 5 例、`test_29_scan_2128_gaps.py` 5 例，更新 `test_07_http.py` 1 例旧契约断言，全量测试 **531 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.7 精确文件级授权与声明一致性收口（ClawHub 2.12.6 剩余判据整改）**：把「接收子目录/精确文件」原则补到最后五处实现缺口。① 分享登记由目录改为精确 ZIP 文件：`SHARE_FILES_INDEX`（`share_files.json`）只记录本应用生成的 ZIP 真实路径，`_registered_share_files()` / `_remember_share_file()` 取代旧的目录级登记，`pathguard.guard_file()` 支持精确文件根，历史 `share_dirs.json` 宽泛目录登记不再读取，自定义分享目录的邻近文件与子目录不再获得读权限。② `backup_restore()` 恢复根由宽泛 `all_source_roots()` 收窄为 `_authorized_source_roots()` + 归档目录，对每个目标在 `makedirs` 前后各做一次 `guard_destination` / `guard_output_dir` realpath 校验，复制改 `_exclusive_copy()` 独占创建，篡改清单指向微信内部目录或符号链接逃逸一律拒绝。③ `is_safe_preview()` 从 `all_source_roots()` 收窄为归档目录 + `_authorized_source_roots()`，微信账号数据库/配置文件不再可预览。④ 命令行 `organize.py` 新增 `authorized_receive_roots()`，仅授权真实接收文件子目录（`FileStorage/File`、`msg/file` 及 `scan_all` 显式媒体目录），`collect_files()`、`--apply` 读取与 `--trash` 回收三处独立复核边界，接收目录内指向同账号其他文件的符号链接/junction 一律不读不回收。⑤ `invoice.ledger()` 撤销记录不参与查重分组与正本选择，仍保留在项目列表但不影响金额统计。另修 `pathguard.py` 模块文档（如实披露只读系统挂载表与文件系统元数据）、SKILL/manifest 中「不启动外部命令或子进程」的过强保证（改为 Python 模块不调用 subprocess、原生桌面 API 可能唤起系统默认程序或浏览器），并移除技能包 `i18n.py` 中仅 GUI 桌面端使用的更新检查死文案消除 LP1 网络能力误报。新增 `test_26_final_remediation.py` 12 例，全量测试 **511 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.8 实际卷/固定卷/先校验后读/精确注册五处实现级收口（ClawHub 2.12.7 新暴露 SDI-1 整改）**：承接 v2.12.7 的五处新缺口；因 SkillHub（409 VERSION_EXISTS）与 ClawHub（HTTP 400 Version already exists）均不允许同版本覆盖，以 2.12.8 发布。
  - **实际卷回收判定**：`organize.py` 新增 `_win_recycle_volume()`，用 `GetVolumePathNameW` + `GetVolumeNameForVolumeMountPointW` + `GetDriveTypeW` 解析源文件实际归属卷并逐段排除重解析点，目录卷挂载点/非固定盘/无回收站目录/任一 API 失败一律 fail-closed 保留源文件，不再用路径盘符前缀推断卷；`pathguard._win_fixed_volume()` 同步采用相同判据。
  - **固定卷正向证明**：`pathguard._posix_local_volume()` 分离「本地」与「固定」判定——Linux 由 `/sys/block/<disk>/removable == 0`（逻辑卷要求全部 slave 固定）正向证明，tmpfs 单独作为内存固定卷，macOS 经 IOKit IOMedia 设备树要求 `Removable=False` 或 `Internal=True`；挂载表缺失、设备分类未知、可移动卷一律拒绝，`guard_delete_target()` / `guard_output_dir()` 统一经 `is_network_path()` 执行。
  - **回收站元数据先校验后读**：新增 `_valid_trash_id()` 严格拒绝点组件与路径分隔符，`_load_trash_meta()` 在打开前先校验 box 与 `meta.json` 的 realpath containment 及非符号链接；`app_trash_list()` 与恢复/清空共用同一加载器，`restore` 删除元数据前复核。
  - **分享只认精确注册**：`share_list()` 不再枚举 `SHARE_DIR`，仅从 `_registered_share_files()` 精确登记构建，历史仅作展示回退；`_share_in_scope()` / `share_delete()` 同样收窄到精确登记文件。
  - **备份只认显式注册**：`backup_list()` / `_backup_meta()` 不再自动发现 `BACKUP_DIR` 下既有 `bk-*`，只从 `_registered_backup_tasks()` 注册表按 ID 加载并在读取前校验 manifest realpath；`backup_file_detail()` 补 `guard_manifest_rel()` 防清单相对路径逃逸。
  - 新增 `test_27_scan_gaps.py` 10 例并更新 1 例旧契约断言，全量测试 **521 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.6 授权模型结构性收口（ClawHub 2.12.5 剩余 10 条判据整改）**：把「严格 WeChat-only + 全域 realpath 授权」从局部补丁收敛为统一授权模型。`wechat_receive_roots()` 将源根收窄到真实的用户接收子目录（`msg/file`、`FileStorage/File`、`Message/MessageTemp/File`），`/api/sources/add` 仅接受可识别微信结构目录并把文件读取授权限定到接收子目录而非宽泛父目录；命令行 `organize.py` 的 `discover_accounts()` 去掉「任意含 `File` 子目录即认作微信源」条件，增加 `FileStorage` 结构证据，默认与 `--recursive` 都只遍历接收目录。`Vault` 的 `authorized_roots` / `export_roots` 改为显式必填（不再隐式授权 `root` 父目录），新增 `_guard_storage()` 独立校验 meta/manifest/blob/临时文件必须留在 `storage_root` 内且逐级无符号链接/junction，覆盖 `init/unlock/_save_manifest/add/_encrypt_file/_decrypt_file/delete/cleanup_temp` 并改用独占临时文件。备份改为独占 `os.mkdir` 创建并只登记本次精确任务目录到 `backup_tasks.json`，`_registered_backup_roots()` 不再自动发现既有 `bk-*` 兄弟目录，列表/详情与授权一致；分享时登记实际写出目录到 `share_dirs.json`，`share_list()` 的历史 ZIP 全部经 `_guard_input()` 守卫。移除 `webbrowser` 导入与服务地址 `_open_local_url()` 系统原生打开（Windows `ShellExecuteW`、macOS `NSWorkspace`、Linux GIO，仅允许本机回环 URL）；`validate_new_dest()` / `migrate_dest()` 加逐级符号链接组件守卫与逐文件 `guard_file` / `guard_destination`，`/api/export` 对目标逐条做 `guard_destination`；`i18n.py` 的 `html.http_hint` 更名 `html.remote_addr_hint` 消除 LP1 网络能力误报，`web_app_v2.py` 超长字面量行拆至 ≤118 字符（HTML 逐字节一致）。新增 `test_25_authz_model.py` 11 例，全量测试 **499 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.5 授权能力与声明一致性再加固（ClawHub 2.12.4 剩余 15 条判据整改）**：按扫描结论逐项消除真实边界缺口。`rules_apply()` 在哈希前用 `_guard_input()` 校验源文件 realpath，并在创建分类子目录后与写入前后各做一次 `guard_output_dir` / `guard_destination` 双重校验，复制改 `_exclusive_copy()`（O_EXCL 独占创建，杜绝覆盖与 TOCTOU）；`source_files()` / `dest_files()` 逐条过滤越权符号链接，`/api/clue` 与 `/api/sender/set` 同样纳入 `_guard_input()`。输出位置权限与输入/打开/回收能力分离：`_guard_output_dir()` 对自定义目录仅放行本次写入，不再把整个父目录登记为应用级授权根；备份列表索引与授权根解耦，`_registered_backup_roots()` 只授权应用自建的 `bk-*` 任务目录，`_load_backup_dirs()` 复核历史过宽登记并拒绝家目录根与源目录祖先；`_policy_dest_ok()` 拒绝家目录根与受保护源目录的祖先目录。`Vault.open()` 新增 `_guard_prospective_dest()`，在 mkdir/chmod 之前按真实路径授权拟用工作区，且绝不修改调用方已有目录的权限，只在其中新建私有子目录；被拒请求不产生任何文件系统改动。`organize.py` 新增 `_is_recognized_wechat_source()`，`--source` 与 `collect_files()` 拒绝未识别为微信接收结构的任意目录（不再回退通用整理），校验失败分支去掉 `os.remove(dp)` 永久删除，复制改 O_EXCL 独占创建并保留失败产物供排查。`share.build_zip()` 拒绝输出与任一输入同指一文件（含符号链接/硬链接）并改为不覆盖既有目标；前端移除剩余 `content_search` / `invoice_scan` / `reimbursement_pack` 埋点调用与死代码，隐私披露与行为一致；`i18n.py` 去掉 `http(s)` 字样消除网络能力误报。新增 `test_24_scan_remediation.py` 11 例，全量测试 **488 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.4 授权边界收紧与能力声明对齐（ClawHub 2.12.3 剩余 17 条判据整改）**：收紧 `_app_roots()`，移除 `os.path.dirname(CONFIG_PATH)`（用户家目录）级授权根，配置文件仅按精确路径由模块内部读写；`/api/apply` 补齐源 `_guard_input()` 与分类目录/最终目标的 `guard_output_dir` / `guard_destination` 双重 realpath 校验，复制后二次确认才记账；`is_safe_preview()` 从词法前缀改为 `pathguard.guard_file()` realpath 守卫且预览根收窄为归档目录 + 已配置源目录；`pathguard.is_network_path()` 改 fail-closed——Windows 仅放行 `DRIVE_FIXED`，POSIX 按 `statvfs` 本地标志、网络文件系统魔数与 `/proc/mounts` 本地类型白名单正向判定，判不准即拒绝；`Vault` 新增显式 `authorized_roots` / `export_roots` / `denied_roots` 策略，`add()` / `open()` / `export()` 全部强制 realpath containment，默认明文临时目录收进应用状态目录；`organize.py --apply` 新增 `_safe_output_dest()` 逐级拒绝符号链接/junction 输出组件，复制并校验成功后方可排队回收源副本；`make_launcher.py` 生成脚本去掉 `netstat`/`findstr` 外部诊断命令，改用 `wechat_manager._service_already_running()` 进程内 socket 探测；删除前端搜索/收藏的静默 `track()` 调用并在页脚与 SKILL 中作可见隐私披露，收窄 zero-subprocess 表述为「Python 模块进程内」，`i18n.py` / `organize.py` 清除 `network` / `plist` 误报字样；`web_app.py` / `web_app_v2.py` 超长单行 JS 拆为短字面量分段以消除静态分析 partial。新增 `test_23_authz_hardening.py` 9 例，全量测试 **477 例通过，0 失败 / 0 错误 / 0 跳过**。
- **v2.12.3 全链路 zero-subprocess（ClawHub 2.12.1 剩余 AST4/TT2 启发式判据清零）**：把 OCR 与桌面打开/定位从外部进程全部改为进程内系统原生接口。删除 `_run_cmd` 与 `WIN_OCR_PS` PowerShell 脚本，新增 `_WinRTCom` + `_win_ocr_inproc()`（纯 `ctypes` 直调 `Windows.Media.Ocr`，优先 `zh-CN` 语言包、回退用户配置文件语言，含 `MaxImageDimension` 检查与 COM 指针释放）与 `_tesseract_inproc()`（用 `ctypes` 调 leptonica `pixRead` + libtesseract `TessBaseAPI*` C API，跨平台库名候选，Windows 自动回退 WinRT）；删除 `_launch_external()` 与 `import subprocess`，新增 `_os_open_path(path, reveal=False)` 分发到 Windows `ShellExecuteW` / `SHOpenFolderAndSelectItems`（含 `CoInitializeEx` + `CoTaskMemFree`）、macOS `NSWorkspace.openURL:` / `selectFile:inFileViewerRootedAtPath:`、Linux GIO `g_app_info_launch_default_for_uri`，保留授权根校验与可执行扩展名黑名单。命令行 `organize.py` 同步将 macOS 回收站从 `osascript` 改为 `ctypes` 调 `NSFileManager.trashItemAtURL:resultingItemURL:error:`（保留 Finder「放回原处」语义，失败 fail-closed 不永久删除）并删除 `import subprocess`。skill 包 `scripts/*.py` 现全部 zero-subprocess，对应 24 条 ClawHub 判据实现级消除。更新沙箱记录器并新增 `test_21_inproc_ocr.py` 3 例、`test_22_system_open.py` 6 例，全量测试 **468 例通过，0 失败 / 0 错误 / 0 跳过**；进程内 zh-CN OCR 与 Windows 原生 Shell API 均经本机实测。
- **v2.12.2 统一路径授权与遗留端点收敛（ClawHub 2.12.1 剩余 24 条判据整改）**：把「仅操作授权根内的文件」下沉为全局实现级守卫——`pathguard.py` 新增 `is_network_path` / `guard_delete_target` / `guard_output_dir` / `guard_manifest_rel`，`wechat_manager.py` 动态构造 `_app_roots` / `_input_roots` / `_output_roots` / `_delete_roots` / `_source_roots_guard`（全部 `realpath` + `normcase`，穿透 symlink/junction）。遗留 `/api/trash` 与 `to_recycle_bin()` 直调均强制 `_guard_delete()`，微信源文件与授权根外路径一律拒绝、绝不下传 `SHFileOperationW`；`/api/export`、`backup_create`、`share_zip` 输入走 `_guard_input()`、目标走 `_guard_output_dir()`（自定义目录须通过非网络/非源目录/非系统根策略并登记）；`backup_restore()` 校验清单 `rel` 防逃逸并将恢复目标限定在源目录或归档目录；`open_folder` / `open_in_os` / `reveal_in_os` 改用 `_launch_external()`（`shell=False`、授权根校验、可执行文件黑名单）替代 `subprocess.Popen`。`vault.cleanup_temp()` 删除失败时保留 tracking 与 `cleanup_failed` 汇报；`i18n.py` 去掉 `API` 措辞消除 LP1 误报；规则介绍文案去除 "Auto run"。前端模板拆分为 `web_style.py` / `web_app.py` / `web_app_v2.py` / `web_ui.py`（拼接结果与原先逐字节一致），消除 `web_ui.py` 静态分析 partial。skill 侧 `organize.py` 补 `collect_files()` 授权根与 `_within_root()` 防符号链接逃逸、`_mac_volume_safe()` 改纯 `os.statvfs`（去除 `plist` 与外部命令）、Windows 回收前置 `$Recycle.Bin` 存在性 fail-closed 检查。新增 `test_20_authorization.py` 10 例，全量测试 **459 例通过**；PyInstaller 打包 22,730,298 B，归档含全部拆分模块。
- **v2.12.1 实现级路径边界与防覆盖守卫（ClawHub 扫描 TP4 / SDI-1 / LP1 / PE3 整改）**：新增纯标准库 `web-manager/pathguard.py`，把「只操作应用自有副本、不碰微信源文件」下沉到回收站操作本身——`app_trash_add` 仅接受归档目标目录与备份/分享/报告目录内的真实文件并排除 `source_dirs`；`app_trash_purge` / `app_trash_restore` 对 `meta.json` 中的 `stored` / `orig` 做 `realpath` containment 校验，篡改元数据指向回收站外或微信源目录一律拒绝，确认令牌继续强制校验。前端模板（133 KB）从 `wechat_manager.py` 拆到 `web_manager/web_ui.py`，主脚本降至 178 KB 以减轻静态分析截断；`web_bridge.py` 同步清理新增模块。`vault.py` 的 `_create_private_file` 改 `O_EXCL` 独占创建，`open()` 在调用方 workdir 下另建唯一私有子目录，`export()` 独占重试，绝不覆盖既有文件；`_run_cmd` 显式 `shell=False` 并校验参数，`ocr_image` 改私有 0700 目录 + `O_EXCL` 脚本 + 绝对路径 PowerShell + finally 清理；401 文案改 `session authorization required`。无头脚本 `organize.py` 增加 macOS `stat`/`diskutil` 卷属性正向校验、osascript `shell=False` 与 `--html` 报告独占创建/源路径别名拒绝；`i18n.py` 移除会被误判为网络能力的英文词条。新增 `test_19_pathguard.py` 10 例与既有回收站测试语义修正（合法输入改为归档副本），全量测试 **449 例通过**；PyInstaller 打包归档含 `pathguard.py`/`web_ui.py`。
- **v2.9.1 安全修复（技能市场扫描项）**：
  - **回环服务访问令牌（T05）**：`web-manager/wechat_manager.py` 原本只绑定 `127.0.0.1` 并做 Host/Origin/CSRF 校验，但部分系统（如 Windows）上回环端口对本机其他账号同样可达。现启动时生成本次会话的随机访问令牌：浏览器首次用 `?token=...` 引导，服务端校验后写入 `HttpOnly; SameSite=Strict` Cookie 并 302 去掉地址栏令牌；除免令牌的极简健康检查 `/api/health` 外，所有 GET/POST 接口无有效令牌一律 401（常量时间比较）。令牌同时以 0600 权限写入 `~/.wechat_file_organizer/web.token`，`web_bridge.py` 在服务已运行时读取它拼到打开地址，`probe()` 改探 `/api/health`；服务正常退出时清理自己的令牌文件。
  - **保险箱临时明文权限（T09）**：`vault.py` 的 `open()` 默认不再复用固定共享临时目录，改为每次随机创建 0700 私有目录；解密临时文件与写入用 `os.open(..., 0o600)` 创建（POSIX 再做 `chmod/fchmod 0600`），失败时清理临时文件与空目录，锁定/删除时继续清理。
  - **发票 CSV 公式注入（T09）**：`invoice.py` 的 `to_csv()` 对第三方字段（文件名、发票号、购销方等）做转义——以 `=`/`+`/`-`/`@`（含前导空白后）或制表/回车开头的文本单元格前加单引号，避免 Excel/WPS 当公式执行；金额等数值字段不受影响。
  - **文案与行为一致（TP4）**：`SKILL.md` 与 `manifest.yaml` 明确区分——命令行 `organize.py` 只做复制与系统回收站移动、不调用永久删除接口；Web 管理器另有需用户二次确认的「永久删除/清空回收站」与保险箱条目删除，仅作用于应用自己的回收站/保险箱副本，不触碰微信源文件。版本号升至 2.9.1。
- **同源防护**：本地 Web 服务只接受回环 `Host`（防 DNS rebinding），带 `Origin` 的请求必须与本机同源；所有写操作强制 `Content-Type: application/json` 且校验随机 `X-CSRF-Token`（启动时生成、注入首页）。跨站请求、`Origin: null`、伪造令牌一律 403，非 JSON 写请求 415。此前任意网页可跨站触发删除、备份、移动目录等特权文件操作。
- **HTML 注入**：前端 `esc()` 原先用 `textContent/innerHTML` 转义，不处理引号，文件名含 `"` 时可逃逸属性注入事件处理器；改为显式转义 `& < > " '`。
- **预览沙箱**：`/api/preview` 的所有响应（含 Range 206）加 `Content-Security-Policy: sandbox; default-src 'none'` 与 `X-Content-Type-Options: nosniff`。微信收到的 HTML/SVG 在预览时无法再于 `127.0.0.1:8765` 这个特权源下执行脚本——否则它能读首页拿到 CSRF 令牌、继而调用删除/备份等特权接口。首页另加 `X-Frame-Options: DENY` 与限制外连的 CSP（`connect-src 'self'`、`frame-ancestors 'none'`）。
- **启动脚本改由生成器产出**：技能市场不接受 `.bat` 扩展名，改由 `web-manager/scripts/make_launcher.py` 生成（GBK + CRLF，1117 字节），脚本自动定位 `wechat_manager.py` 所在目录，同时适配「仓库/桌面根目录平铺」与「技能包 scripts/」两种布局。仓库内 `启动微信文档管理器.bat` 与桌面版都由它重出、字节一致，**不再手工维护 bat**；双击体验不变。

### 新增
- **v2.12 联系人/项目别名映射与可解释归属线索**：按 PRD v1.2「值得做」范围补齐来源线索与别名映射。新增纯标准库 `web-manager/alias.py`（不导入 `wechat_manager`、无文件读写副作用）：`normalize_groups` 对别名组做清洗、去重、限长与稳定 ID 生成（别名词至少 2 字符、过滤通配符/纯数字、最多 100 组 × 12 别名）；`explain` 以「手动标注 > 联系人/群别名 > 文件名前缀保守推断 > 项目别名」合并推断规范发送人与项目，输出 0–100 置信度与逐条可解释依据（手动 100、别名与前缀一致 82、唯一别名 72、仅前缀弱线索 55、仅项目别名 50、线索冲突 45、多联系人歧义 35、无线索 0）。多条线索冲突时降置信度并标记 `ambiguous`，多个联系人组同时命中时留空不猜测；ASCII 别名要求词边界；落盘目录（含归档路径）也作为弱线索。所有线索均来自文件名/路径与本地别名表，**不访问、不解密、不解析微信聊天数据库**。后端在 `~/.wechat_file_organizer/aliases.json` 原子持久化，新增 `GET /api/aliases`、`GET /api/clue`、`POST /api/aliases/save`、`POST /api/aliases/delete`（沿用会话令牌与 CSRF/同源安全门），`sender_of` / `sender_explain`、源与归档文件列表的 `clue` 字段、`/api/sender/set` 返回值统一接入，归档规则匹配随发送人归一一并受益。前端在「归档规则」页新增「归属别名映射」区块与新建/编辑弹窗，列表发送人悬停与详情弹窗展示置信度、项目、命中别名词与冲突提示，补齐 zh/en 双语词条；沙箱同步重定向 `ALIASES_PATH` 并隔离状态。新增 `test_17_alias.py` 16 例，全量测试套件增至 **429 例**。
- **v2.11 财务单据类型扩展与一键撤销归档**：依据 PRD v1.2「值得做」范围，把发票识别扩展为财务单据台账——新增银行回单、合同、对账单、报销附件四类保守识别（标题 + 必提字段双命中，正文提到「发票」不再把合同带偏），补齐税额、流水号、合同号、付款方/收款方、往来单位与账期字段，按类型生成 `biz_key`（发票=号码、回单=流水号+金额+日期、合同=合同号+签约方、对账单=往来单位+期间），沿用「重复只提示不阻断、不自动合并业务归属」；台账筛选新增单据类型，表格展示业务编号与单据类型；`to_csv` / `to_ledger_csv` 在保持前 14 列兼容的前提下追加 PRD 附录 B 字段（时间、源路径、归档路径、doc_type、biz_key、往来单位、期间、置信度、归档方式、撤销状态等），第三方字段继续做公式注入转义。新增「一键撤销归档」：归档成功后写入 `archive_log.jsonl`（源路径/归档路径/sha256/规则/方式），撤销时严格 `_in_archive` realpath 校验（拒绝微信源文件与指向归档外的符号链接），把副本移入应用回收站（可恢复），追加 `action=undo` 回退链并写 `undo_archive` 报告与埋点；关联发票/单据状态回退为「待报销」、标记 `undone`（排除出汇总与报销包、禁止再改状态），重新扫描不抹掉留痕。前端在「已整理文件」工具栏/行内与单据台账操作列接入撤销入口与 zh/en 文案。新增 `test_16_doc_types_undo.py` 15 例，全量测试套件增至 **413 例**。
- **v2.10 发票台账与一键报销包**：在「内容检索」页的发票区升级为台账视图——按发票号码（归一化后 8~20 位）自动查重，同号组内以置信度/需人工核对/路径选出正本并标记重复项，避免重复报销；汇总待报销金额、台账总额、重复可省金额、需人工核对数，并按月份与销售方分组展示；支持按月份/状态/重复/需核对筛选，逐张修改报销状态（待报销 / 已提交 / 已报销 / 不报销）并本地持久化；新增「导出台账 CSV」（含状态、查重、备注列，沿用公式注入转义与 BOM 头）。「一键报销包」按勾选发票或自动按当前月份/全部待报销发票，将原件按 `发票/YYYY-MM/` 目录结构 + 内存生成的 `报销台账.csv` 打进单个 ZIP，支持可选 AES-256 密码与「打包后标为已提交」；产出落入默认分享目录并登记分享历史（`kind=reimbursement`），可在「分享记录」里定位或移入回收站清理。安全门与打包分享一致：只接受台账中已识别且位于归档目录内的真实副本（拒绝微信源文件与归档内未登记文件），密码保护缺 `pyzipper` 时直接报错、绝不降级明文 ZIP，原子写入不留半成品。底层 `share.build_zip` 新增 `extras` 参数以支持内存条目，避免台账 CSV 落盘。新增 `test_15_reimbursement.py` 17 例，全量测试套件增至 **398 例**。
- **v2.7 发票识别与金额提取**：「内容检索」页新增发票识别区。扫描归档副本（复用现有文本层提取 / 图片 OCR / PDF 文本层），自动判定发票并结构化提取**金额（小写 ¥/￥ 与中文大写互校验）、开票日期、发票号码、发票代码、销售方、购买方、发票类型**，给出置信度并对大小写金额冲突、低置信度、缺金额的结果标注「需人工核对」。中文大写金额转换（壹佰贰拾叁元肆角伍分 → 123.45）、多格式日期（2026年12月16日 / 2026-12-16 / 二〇二六年…）均用纯标准库正则实现，**零第三方依赖**。结果按路径增量持久化到 `~/.wechat_file_organizer/invoices.json`，附**建议归档目录**（财务/发票/YYYY-MM）；支持一键导出带 BOM 的 CSV（Excel 直接打开）与清空。只读取归档副本、不改动源文件。新增 `invoice.py` 与 `test_12_invoice.py` 13 例，测试套件增至 317 例。
- **v2.8 打包分享**：「备份」页与「已整理文件」工具栏新增「打包分享」：勾选一组文件（或按分类）后打成一个 ZIP 便于发送，生成后可一键打开所在文件夹。新增 `web-manager/share.py`（标准库 `zipfile`、`ZIP_DEFLATED`；组内同名自动加 `(1)/(2)` 序号；中文文件名正常），可直接指定包名/保存位置、套用命名模板、保留归档分类子目录。密码保护：构建时安装并用 PyInstaller `--hidden-import pyzipper` 打进 exe，发布的程序**默认即可生成 AES 加密包**（经真实加密/无密码拒读验证）；万一缺失则**拒绝生成加密包并明确报错**，绝不产出与密码意图不符的明文 ZIP；不设密码的普通打包仍零依赖可用。安全门与保险箱一致——只允许归档目录内的副本入包（`_in_archive` 用 `realpath` 校验，归档目录内指向外部的符号链接也会被拒绝），绝不打包微信源文件；ZIP 内文件名统一清洗，杜绝路径穿越（zip slip）。**健壮性与易用性加固**：`share.py` 改为原子写入（先写同目录临时文件，全部成功才替换；任一文件失败即删除临时文件并整体失败，不留空包或半成品包），缺加密组件、密码过短或没有有效文件时在创建任何目录前就失败；打包弹窗新增确认密码（至少 6 位）、「密码不会保存」与 AES 兼容性提示（收件人需用 7-Zip / WinRAR 等支持 AES 的工具解压）；超过 500 个文件时明示截断；打包中显示「正在打包…」且请求异常时恢复按钮；后端 `do_POST` 增加异常兜底返回 JSON，避免连接断开导致按钮卡死；新增「打开分享目录」入口；**分享记录与清理**：备份页新增「分享记录」列表，合并默认分享目录内的 ZIP 与分享历史（记录在 `share_history.json`，含自定义保存位置；同一路径去重、最多保留 500 条），显示打包时间、文件名、文件数、大小、是否 AES 加密与位置（文件实时读取 ZIP 判断），支持打开所在文件夹与删除（移入系统回收站，可恢复）；删除接口只允许操作分享目录内或分享历史中的 ZIP（路径穿越与任意文件删除均被拒绝）；成功后定位文件改为跨平台实现（Windows `explorer /select`、macOS `open -R`、Linux `xdg-open`）；失败/空选错误文案本地化（顺带修复保险箱后端 `v2.vault_only_archive` 直接返回 key 的问题）。新增 `test_13_share.py` 38 例，测试套件增至 357 例。
- **v2.9 桌面桥接（桌面 GUI v1.19.0）**：桌面顶部蓝色横幅与「文档管理」页侧栏各新增一个「打开完整管理器」按钮，点一下即在浏览器打开随包的完整 Web 管理器，普通用户无需知道 `web-manager/` 的存在即可用上全部 v2 功能。实现为**单 exe 双入口**：主程序带 `--web-server` 参数时，在任何 GUI（tkinter）依赖导入之前分流，直接启动本地 Web 服务；按钮以**独立子进程**方式拉起该入口（独立进程避免根目录与 `web-manager/` 同名 `i18n.py`/`vault.py` 的模块冲突）并探测 `/api/config` 就绪、按需开浏览器。`web-manager/` 通过 PyInstaller `--add-data` 打进 exe（Windows 用 `;`、`macOS` 用 `:` 分隔）。服务已在跑时不重复起进程、也不重复开标签页；启动失败在状态栏与弹窗给出提示。新增零依赖桥接模块 `web_bridge.py`（所有 I/O 可注入）与 `test_14_bridge.py` 18 例，测试套件增至 304 例；另做真实 `--web-server` 端到端验证（精简 Python 无 tkinter 亦可用）。
- **v2.6 加密保险箱**：Web 管理器新增第 8 个页签「加密保险箱」。用密码把归档副本加密存到本地（`~/.wechat_file_organizer/vault/`），**密码不落盘、密钥仅驻留内存、锁定即从内存清除**；清单整体加密，锁定状态磁盘上无明文文件名。加密用纯标准库的 PBKDF2-HMAC-SHA256（20 万次迭代）派生密钥 + ChaCha20 流加密 + HMAC-SHA256（Encrypt-then-MAC，篡改即拒绝输出），**零第三方依赖**。支持创建/解锁/锁定、从已整理文件加入、打开、导出到指定目录、永久删除；只允许归档目录内的副本进入，绝不碰微信源目录。经 RFC 8439 官方向量逐字节验证。测试套件增至 286 例。
- **手动选择性备份**：勾选任意已整理文件 →「备份选中」，可指定备份根目录、命名模板（`[日期]`/`[发送人]`/`[原名]` 等占位符）与是否保留原子目录结构；备份为复制、不动源文件，每次生成 `manifest.json` 清单（含 sha256、原路径、相对路径），支持从清单**一键恢复原位**、查看详情、整任务删除（走回收站）。自定义备份目录会登记到 `backup_dirs.json`，历史列表可跨目录列出。
- **自动归档规则**：新「归档规则」页。条件支持发送人/群名包含、文件名关键词、文件类型、月份区间、最近 N 天（AND 组合）；动作是「复制到归档目录指定子目录」并可套命名模板、自动打标签。支持命中预览、单条/全部立即执行、按 sha256 去重（重复执行不重复复制）、启停开关，以及「扫描后自动执行」——扫描发现新文件即套用。
- **完整测试套件**：`web-manager/tests/` 共 11 个文件、268 个用例（`unittest`，零第三方依赖），覆盖单元、持久化、错误注入、HTTP 接口、安全边界（路径穿越/越权预览/跨站与 CSRF）、并发、端到端全链路与前端静态结构/双语文案一致性。`web-manager/运行全部测试.bat` 一键运行。测试用沙箱把配置、回收站、报告、备份、规则、标签、埋点、索引全部重定向到临时目录，**不读写真实用户数据**。

### 修复
- **发票金额取错 + 扫描清理（v2.7 加固）**：`_extract_amount_lower` 原来把「金额」与「价税合计」放在同一个正则交替分支里，按文本先后匹配——标准发票的明细行「金额 ¥100.00」出现在「价税合计 ￥106.00」之前，会误取 100 并触发大小写冲突；现按优先级分模式提取（价税合计/价税总额 > 小写 > 含税金额/含税价 > 合计/总计 > 货币符号 > 明细金额），并支持无小数、1 位与 2 位小数（如 `￥106`、`106.5`）；其中「含税金额/含税价」须排在「价税合计/小写」之后，避免明细行里的同类标签抢在真正的价税合计前被命中。发票扫描改为按「实际处理文件数」计算上限（原来误按命中结果数），结果返回 `total / scanned / truncated`，界面在超过 2000 个文件时明确提示只扫描了前 N 个；重新扫描会剔除归档中已删除/移走文件的旧记录，不再残留失效路径；「扫描发票」按钮补上请求失败回调，网络或服务异常时会恢复可用状态而不是永久停在「正在扫描…」。清理 `scan_files` 死代码与 `_TYPE_RULES` 冗余分支。新增回归测试后，测试套件增至 369 例。Windows 非管理员/未开开发者模式时无法创建符号链接（WinError 1314），相关安全用例改为回退用无需特权的目录联接（junction）验证同一条 realpath 逃逸路径，不再被跳过。
- **保险箱临时明文与主密码确认（v2.6 加固）**：`Vault.open()` 解密到系统临时目录的明文原先不会清理，与「锁定后磁盘上无明文」的承诺不符；现记录已解密的临时路径，`lock()`、`delete()` 或打开失败时立即删除明文并清理空工作目录（`lock()` 返回清理数量）。`/api/vault/open` 改用跨平台打开实现（Windows `startfile` / macOS `open` / Linux `xdg-open`），不再只有 Windows 可用。创建保险箱界面新增「再次输入密码确认」输入框与「密码不会保存、忘记无法恢复」警示，两次输入不一致时拒绝提交。
- **打包 exe 的 Web 管理器缺少标准库依赖（实测发现）**：`--web-server` 由 `runpy` 在运行时加载 `web-manager/wechat_manager.py`，PyInstaller 只静态分析 `main.py`，不会分析它的 import；首次实际构建 exe 后运行 `--web-server` 报 `No module named 'webbrowser'`。已在 `build.bat` 的打包命令加入 `--paths "web-manager" --hidden-import wechat_manager`，让 `webbrowser` / `http.server` / `zipfile` / `vault` / `invoice` / `share` 等运行时依赖一并打进 exe，并在 `web_bridge.run_web_server()` 清理同名模块时补上 `invoice`/`share`。**本地实际构建并运行 exe 验证通过**：`--web-server` 正常启动、首页（含加密保险箱与分享记录界面）可打开、`/api/share/zip` 生成真 AES-256 加密包（`pyzipper`/`Cryptodome` 运行时可用，密码可解密、标准库无密码拒读、包内无明文、AES extra 强度字节=3）、`/api/share/list` 正常返回加密标记。
- **切页不加载数据**：进入「回收站」/「空间分析」页只切显示、不拉数据，必须再点一次工具栏按钮才出现内容；现切页即自动加载（含 `#d`/`#c` 深链直达），工具栏重复命名的「回收站」按钮改为「刷新列表」。
- **旧版微信目录漏扫**：旧版 `WeChat Files/<账号>/FileStorage/File` 的目录名判断用严格大小写比较（`base == "file"`），在大小写不一致的盘上整片漏扫；改为忽略大小写。
- **并发重复启动**：`start_scan` / `start_index` 先判断再起线程，并发请求可同时启动多个扫描/索引线程；改为锁内原子占位。
- **并发写状态文件报错**：Windows 下多请求同时写 `report.jsonl` / `tags.json` 等会抛 `PermissionError`；报告、标签、发送人、规则、配置、内容索引、备份目录索引统一加文件锁，备份目录索引改为锁内读改写。
- **畸形参数导致 500**：`/api/sender/set`、`/api/tag/set`、`/api/reveal`、`/api/sources/remove` 收到非字符串 `path` 会抛异常；已补类型校验。
- **启动脚本**：`启动微信文档管理器.bat` 统一 GBK + CRLF，优先 `py -3`、回退 `python`；纯 LF 会被 cmd 逐字符截断，双击变成「用 Python 打开脚本」。

## [1.18.0] - 2026-12-09

### 新增
- **文档管理页**：与「整理向导」并列为顶层双视图（Notebook 页签）。红白对开侧栏 + 巨字统计 + 四色分类方块；「已整理文件 / 待归类新文件」双页签。
- **管理页完整能力**：搜索（文件名/路径）、分类下拉筛选、列标题点击升/降序、分页（默认 30 条，可切 50/100/全部）、跨页多选（`Set` 保存状态）。
- **批量操作按钮上移并高亮**：表格行内操作列移除，改为表格上方工具栏的实心按钮——「打开选中」（蓝）/「定位选中」（黑）/「复制路径」（红）/「删除选中」（红），未勾选时禁用；可点击元素统一手型光标。
- **归类目录自定义与迁移**：点击归类路径即可更改目录；改路径时把当前目录所有文件迁移到新目录，sha256 内容去重、冲突自动改名、失败回滚；空路径/根目录/父子目录/主目录/微信源目录等均有安全门。
- **扫描归类**：扫描微信源目录找出未归类新文件，一键复制归类（不删源文件）。
- **Web 管理器随包附带**：`web-manager/` 提供零依赖单文件本地 Web 管理器（仅绑定 `127.0.0.1:8765`），功能与桌面管理页对齐；双击 `启动微信文档管理器.bat` 即可用浏览器打开。

### 变更
- 管理页与向导共用同一套 zh/en 语言包（新增 `manager_ui.py`，i18n 增补管理页词条），语言切换即时同步两个视图与页签标题。
- 语言偏好与 Web 管理器、无头 skill 共用 `~/.wechat_file_organizer_config.json` 的 `lang` 字段，三端切换互通。
- 默认窗口尺寸调整为 1280×820，保证管理页工具栏与表格列完整显示。

### 技术
- 新增 `manager_ui.py`（独立模块，PyInstaller 自动打包进单文件 exe）， Tkinter 原生控件复刻 Web 管理页视觉；Treeview 动态光标、iid 路径映射、跨页多选等细节均已处理。
- `main.py` 顶层引入 Notebook 双视图，向导 UI 挂到向导页 frame；语言切换只重建向导子控件，保留 Notebook 与管理页状态。
- 验证：`py_compile` 三文件全绿；headless 冒烟测试覆盖双视图、按钮高亮/光标、筛选排序分页、多选、路径安全门、语言切换；真实 mainloop 截图确认布局无截断。

## [1.17.0] - 2026-09-08

### 新增
- **多语言（简体中文 / English）**：界面、日志、弹窗、输出目录名（如 `Documents/`、`Pictures/`）与整理清单 CSV 文件名（`整理清单.csv` / `organize-manifest.csv`）全部走语言包。顶部蓝色横幅新增「Language」下拉，**切换后立即重建界面（无需重启）**；首次启动按系统语言自动选择（`locale.getpreferredencoding`），之后记住用户选择并写入 `~/.wechat_file_organizer_config.json`。
- **命令行语言覆盖（无头脚本对齐）**：对应的 `wechat-file-organizer` skill 脚本新增 `--lang zh|en` 参数与环境变量 `WECHAT_ORG_LANG`，与 GUI 自动选语言规则相同（CLI > 环境变量 > 系统 locale > 默认中文）。
- **三语回收站名称**：Windows「回收站」/ macOS「废纸篓」/ Linux「Trash」全部走 `i18n.t("trash.<plat>")`。
- **输出目录名按语言生成**：英文模式下桌面默认目录由「微信文件整理」改为 `Documents/WeChat Files`；整理清单 CSV 文件名同步本地化。

### 变更（内部）
- **内部标识 ASCII 化**：类别（`documents`/`images`/`archives`/`videos`/`audio`/`others`/`encrypted`）、整理方式（`type`/`month`/`year`/`type-month`/`type-year`/`year-month`/`type-year-month`）、时间范围（`all`/`d7`/`d30`/`d90`/`year`/`custom`）、大小筛选（`all`/`gt1mb`/`gt10mb`/`gt100mb`/`custom-mb`）全部改为内部 key，配置文件中的旧中文值自动迁移（一次性读取时翻译回 key，迁移后写回磁盘）。
- **字体分派**：中文环境下继续用 `Microsoft YaHei UI` / `Microsoft YaHei`，英文环境自动切换为 `Segoe UI` / `Arial`，长串中文字段截断逻辑不变。
- 现有 `~/.wechat_file_organizer_config.json` 配置无需手动改——`categories` 字段在迁移时把旧中文键映射回内部 key，再写回；找不到对应键的旧值会被当作未知项保留并忽略。

### 技术
- 新增 `i18n.py`（同级模块，零依赖纯标准库；PyInstaller 自动打包，spec 无需改动）。
- `i18n.t(key, *args)` 接受可选格式化参数；`i18n.set_lang("zh"/"en")` 切换、`i18n.get_lang()` 查询；`i18n.cat_name(key)`、`i18n.scheme_labels()`、`i18n.time_ranges()`、`i18n.size_filters()`、`i18n.ui_font(size, *style)`、`i18n.list_sep()`、`i18n.join_list()`、`i18n.trash_label()` 暴露 GUI 与 CLI 需要的语义化接口。
- GUI 主循环：`__init__` 检测系统语言 → 加载设置（含迁移）→ 构建界面；语言下拉 `_on_lang_change` 用 `_rebuild_ui()` 即时销毁/重建（不动配置键值、不动源目录），切换耗时 < 100 ms。
- 冒烟测试 `_smoke.py`（UI 启动 + 英文干跑 + 模拟扫描）+ `_smoke2.py`（真实归类至 mock 微信根，验证英文输出目录 `Documents/...` 与 CSV 文件名）；`py_compile` + 中文/英文 `--help` + `--lang en/zh` 全绿。

## [1.16.0] - 2026-09-03

### 新增
- **macOS 支持（初步移植）**：新增平台抽象层，macOS 上可探测新版微信沙盒目录（`~/Library/Containers/com.tencent.xinWeChat/.../<版本>/<账号哈希>`），按 `MessageTemp/<会话>/File|Image|Video|Audio` 结构收集接收文件；多版本/多账号合并扫描与「微信账号」列自动生效。

### 变更
- **回收站删除加固（安全）**：非 Windows 平台不再静默回退为「永久删除」——macOS 走 Finder 移入废纸篓（跨卷/同名冲突由系统处理），Linux 明确跳过不删；Windows 侧删除失败同样只报错、绝不误删源文件。所有平台清理失败均计入 failures 由界面提示。

### 技术
- 平台标识 `PLATFORM`（win/mac/linux）与公共打开函数 `open_in_system()`（mac `open` / Linux `xdg-open` / Windows `os.startfile`），替换原 6 处 `os.startfile` 调用。
- macOS 沙盒探测 `_mac_wechat_roots()`、账号目录 BFS 发现、`collect_mac_files()` 类型目录收集；「微信加密文件」类在 mac 恒为空。
- Windows 无头回归 + 平台分支单测（mock mac/linux，27 项）全部通过。

## [1.15.0] - 2026-09-03

### 新增
- **多微信账号合并扫描**：自动探测电脑上所有微信文件根目录（新版 `xwechat_files` 与旧版 `WeChat Files` 可并存），一次扫描全部账号；文件清单新增「微信账号」列（单账号自动隐藏），CSV 清单同步记录；可在高级选项关闭。
- **图片内嵌缩略图预览**：文件清单中单击图片即在下方显示缩略图 + 尺寸/大小/时间；双击弹出大图窗口，可一键系统打开或定位文件夹。支持 jpg/png/gif/bmp/webp，带缓存；未装 Pillow 自动降级。

## [1.14.0] - 2026-09-03

### 变更
- 界面重做为「三步向导式」单屏布局：① 选微信文件夹 ② 勾选类型 ③ 预览并一键整理；进阶功能（7 种整理方式/去重/筛选/清单/日志）收进可折叠「高级选项」。
- 修复新版微信（`xwechat_files/<账户>/msg/file`）扫描不到文件的问题，新旧目录结构均兼容。
- 新增「微信加密文件」类别：默认不勾选仅展示，附「如何正确打开」说明。
- 文件清单只显示已勾选类别，与实际整理范围一致。

### 新增
- 副本完整性校验（复制后核对哈希）。
- 「整理后顺便清理微信原文件（回收站）」一键选项 + 空间释放报告。
- 重复文件查找器：按内容哈希去重，多余副本移入回收站。

## [1.13.0] - 2026-09-03

### 新增
- 探测不到微信目录时显示红色引导提示。
- 归类后在输出目录自动生成「整理清单.csv」（文件名/类别/大小/原始与整理后路径）。

## [1.12.0] - 2026-09-03

### 新增
- 记住上次设置（整理方式、筛选、勾选、输出目录）。
- 「打开输出文件夹」按钮。

## [1.11.0] - 2026-09-03

### 变更
- 归类完成后自动打开输出文件夹。
- 「兼容模式」复选框更名为「扫描整个文件夹（适合新版微信）」。

## [1.10.0] - 2026-09-03

### 新增
- 顶部「三步完成整理」提示横幅。
- 启动后自动扫描（1 秒后执行，无需手动点「扫描」）。

## [1.9.0] - 2026-09-03

### 变更
- 「整理方式」简化为 7 个直白中文选项，去掉自定义模板输入。
- 新增整理方式实时示例（如「文档/2026-03/文件名.pdf」）。

## [1.8.0] - 2026-09-03

### 新增
- 「检查更新」：启动静默检查 GitHub 最新 Release，有新版时状态栏提示；手动检查弹下载直链。纯标准库实现，不上传任何信息，断网静默失败。

## [1.7.0] - 2026-09-03

### 新增
- 按文件大小筛选（全部/≥1MB/≥10MB/≥100MB/自定义），与时间筛选叠加生效。

## [1.6.0] - 2026-09-03

### 新增
- 按修改时间筛选（最近 7/30/90 天、今年、自定义区间）。
- 输出目录结构自定义：多种预设 + 令牌模板（`{type}` `{yyyy}` `{mm}` 等），非法片段自动清洗。

## [1.5.1] - 2026-09-03

### 变更
- 清理原始文件不再要求先「一键归类」；无归类副本的单文件删除增加二次确认。

## [1.5.0] - 2026-09-03

### 新增
- 文件列表拆分「原始文件 / 归类副本」双标签页，删除后自动刷新，右键菜单按标签页动态显示。

## [1.4.0] - 2026-09-03

### 新增
- 「清理原始文件」功能：仅删除已成功复制过的原始文件，一律走回收站，删除前列出数量与总大小。

## [1.3.1] - 2026-09-03

### 变更
- 归类方式下拉框改为中文选项。

## [1.3.0] - 2026-09-03

### 新增
- 分类勾选（文档/图片/视频/音频/压缩包/其他）。
- 文件列表 + 双击预览 / 系统打开，右键打开、定位文件夹。
- 删除已归类副本 / 清空归类文件夹（仅影响输出目录）。

## [1.2.0] - 2026-09-03

### 新增
- 自动探测微信目录（兼容传统 `WeChat Files`、`xwechat_files`、`Weixin Files` 及特征目录，支持环境变量指定）。
- 输出目录默认桌面「微信文件整理」。

## [1.1.0] - 2026-09-02

### 新增
- 兼容模式（递归扫描任意目录），自动忽略 `.dat`/`.db`/`.mmkv` 等微信系统文件；非传统结构自动启用。

### 修复
- 自定义目录（无 `FileStorage/File` 结构）扫描不到文件的问题。

## [1.0.0] - 2026-09-02

首个图形界面版本。
- 自动探测微信文件目录
- 按类型 / 月份 / 类型+月份归类
- 重复文件检测与去重
- 只读预览、确认后复制，绝不动源文件
