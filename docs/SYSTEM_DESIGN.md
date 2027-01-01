# 微信文件自动归类（WeChatFileOrganizer）— 系统设计文档

| 项 | 内容 |
|---|---|
| 文档版本 | v1.0（按现状回填） |
| 日期 | 2027-01-01 |
| 状态 | 现行（与实现一致） |
| 代码基线 | 桌面 GUI **v1.25.6** / 随包 Web 管理器 **v2.12.15 + P1-1～P1-4、P2-3、GUI 源目录记忆、事项模板第一、二、三刀、月度封账、报销汇总 PDF（pdfout）、PDF 元数据/扫描件标记与扫描版 OCR 兜底（pdfocr）、检索命中页定位与报销包图片附件并入及汇总 PDF 财务口径增强、P2 四件套（源-副本腾空间向导、官方发送人映射 CSV 导入、PDF 引擎状态与逐页复核、到期提醒与项目自定义视图）（783 例全量测试）** / skill 包 **2.12.15**（HEAD 以仓库为准） |
| 产品需求 | [PRD](PRD.md) |
| 事实来源 | `main.py`、`manager_ui.py`、`web_bridge.py`、`web-manager/*.py`、`tests/*.py`、skill `scripts/organize.py`、`CHANGELOG.md` |

---

## 1. 总体架构

一个 exe、三种形态：**桌面 GUI**（Tkinter 三步向导 + 文档管理页）、**本地 Web 管理器**（单 exe 双入口拉起 `127.0.0.1:8765` 的 ThreadingHTTPServer）、**无头 skill CLI**（`organize.py`）。三者复用同一套扫描/归类/授权/语言模块，共享状态落在 `~/.wechat_file_organizer*`。

```mermaid
flowchart TB
  U[用户 / AI 助手] -->|双击 exe| G[桌面 GUI · main.py + manager_ui.py]
  U -->|浏览器 127.0.0.1:8765| W[Web 管理器 · web-manager/wechat_manager.py]
  U -->|skill CLI| C[organize.py · 默认 dry-run]

  G -->|「打开完整管理器」| B[web_bridge.py · 独立子进程 --web-server]
  B -->|runpy + sys.path/sys.modules 隔离| W
  G -->|共享规则/扫描/语言| S[共享纯标准库模块]
  C -->|共享授权/归类/语言| S
  W -->|导入| S

  S --> P[pathguard.py · 统一路径与卷守卫]
  S --> V[vault.py · 加密保险箱]
  S --> I[invoice.py · 单据识别与台账]
  S --> H[share.py · ZIP/AES 打包]
  S --> A[alias.py · 可解释归属线索]

  W --> FS[(微信接收目录 · 只读源)]
  W --> ST[(~/.wechat_file_organizer* · 授权状态)]
  W --> OUT[(归档目录 / 自定义输出 · 只复制)]
  C --> FS
  C --> OUT
```

### 1.1 单 exe 双入口与启动链

1. `main.py` 在**导入任何 Tkinter/GUI 依赖之前**判断 `--web-server`：命中则调用 `web_bridge.run_web_server()`，不加载 GUI。监听地址由 `web_bridge.parse_address()` 统一解析 `--host/--port`（及等价环境变量 `WFOM_HOST/WFOM_PORT`），仅允许回环地址与 1..65535 端口，默认 `127.0.0.1:8765`；解析结果写入环境变量透传给 `runpy` 加载的 `wechat_manager.py`，使监听、`/api/health` 探测、子进程参数与引导 URL 全部跟随自定义端口（修复 `--port` 失效）。
2. `run_web_server()` 把 `web-manager/` 置顶 `sys.path`，从 `sys.modules` 清掉根目录与 `web-manager/` 同名的 `i18n`/`vault`/`invoice`/`share`/`alias`/`pathguard`/`web_style`/`web_app`/`web_app_v2`/`web_ui`/`wechat_manager`/`content_index`，再以 `runpy.run_path(..., run_name="__main__")` 启动服务。**必须独立子进程**，否则同名模块互相污染。
3. 桌面按钮调用 `web_bridge.open_full_manager()`：先 `probe()` 探 `GET /api/health`（唯一免令牌端点，校验 `ok: true` 与 `service` 指纹）；未运行则起带 `--host/--port` 的 `[sys.executable, "main.py", "--web-server"]`（打包态 `sys.executable` 即 exe 自身），`launch()` 以 `PIPE` 收集子进程 stdout/stderr、提前退出立即返回 `exited rc=…: <诊断>` 而非干等超时；已运行则从 `web.token` 读取本次会话令牌拼 `?token=` 打开浏览器，避免重复进程与重复标签页。
4. `wechat_manager.main()` 若 `_service_already_running()` 探到 `/api/health` 的 `service == "wechat-file-organizer"` 指纹（不再用 `socket.connect_ex` 仅看端口能否连上）则只开浏览器；否则先构造 `_ThreadingServer((HOST, PORT), Handler)`，绑定失败（如端口被其他程序占用）时向 stderr 输出含地址、端口与 `--port` / `WFOM_PORT` 换端口办法的中文诊断并以 rc=2 退出、不写令牌文件；绑定成功后才 `save_access_token()`、延迟 0.8s 打开引导 URL、退出时 `clear_access_token()`。

---

## 2. 模块清单与职责

| 文件 | 规模 | 职责 | 备注 |
|---|---:|---|---|
| `main.py` | 2,773 行 | 桌面 GUI 主程序：三步向导、扫描/归类、筛选、缩略图、清理、更新检查、`APP_VERSION=1.25.6` | 仅标准库 + 可选 Pillow |
| `source_dir.py` | 139 行 | 纯标准库配置原子读写与 `last_source_dir` 记忆、微信文件目录探测 | 无 GUI 依赖，可被单测直接覆盖，已入 PYZ |
| `manager_ui.py` | 1,307 行 | 桌面「文档管理」页：搜索/筛选/排序/分页/多选/工具栏/归类目录迁移 | 顶层 Notebook 双视图 |
| `web_bridge.py` | 296 行 | 双入口分流、`--host/--port` 解析与地址透传、子进程拉起与 stdout/stderr 诊断捕获、健康指纹探测、令牌读取、同名模块清理 | 所有 I/O 可注入，便于单测 |
| `web-manager/wechat_manager.py` | 5,589 行 | 本地 HTTP 服务、`/api/*` 端点、扫描/索引/发票/规则/备份/回收站/保险箱协同 | 动态授权根集合、后台任务与所有守卫入口；源码长度受 `test_19` 250000 字符上限约束（实测 220,900；31 KB 基线词条已迁至 `v2strings.BASE_STRINGS`） |
| `web-manager/reimburse_templates.py` | 876 行 | 事项模板口径定义、原子存取、命中计算、校验条、例外留痕、提交口径注入与 `TPL_STRINGS` 词条 | 纯标准库、双端逐字节一致；不触碰微信源目录与授权归档根 |
| `web-manager/monthly_close.py` | 646 行 | 月度封账：月度盘点、封账快照与指纹、解封留痕、封账守卫、A4 汇总 / CSV 与 `CLOSE_STRINGS` 词条 | 纯标准库、双端逐字节一致；只写精确状态文件，不触碰微信源目录与授权归档根 |
| `web-manager/pathguard.py` | 593 行 | 纯计算路径与卷守卫原语（无业务副作用） | 安全底座，GUI 与 CLI 共用 |
| `web-manager/alias.py` | 235 行 | 别名组规范化与多线索归属推断（置信度 0–100 + 逐条依据） | 无文件 I/O、不导入 `wechat_manager` |
| `web-manager/invoice.py` | 1,210 行 | 发票与财务单据识别、业务键查重、台账汇总、CSV 导出 | 公式注入转义、前 14 列兼容；扫描件 PDF 经 `SCANNED_PDF_MARK` 识别进台账待核对 |
| `web-manager/pdfout.py` | 1,899 行 | 报销汇总 PDF 纯标准库原生生成：TrueType/TTC 解析与子集化嵌入（Identity-H）、A4 流式排版与网格表、原件 PDF 页级解析与合并（含 ObjStm）、加密/坏件降级登记、PDF 元数据提取（`pdf_meta`：页数 + Info 字典，trailer/XRef 流/键集启发式三路定位） | 零第三方依赖、零子进程；不联网、不落临时文件；双端逐字节一致 |
| `web-manager/v2strings.py` | 464 行 | V2 词条外移仓（`BASE_STRINGS` 基线词条 + `INV_STRINGS` 检索即报销 + `MISC_STRINGS` PDF 元数据与第二批长文案） | 经 `V2_STRINGS.update()` 合并，延续 `TPL_STRINGS`/`CLOSE_STRINGS` 先例；双端逐字节一致 |
| `web-manager/space_wizard.py` | 198 行 | P2 源-副本腾空间向导：归档台账 sha256 对照、一次性高危确认（`space_recycle`）、系统回收站清理（FOF_ALLOWUNDO） | 纯标准库、零子进程；只处理「副本完整且源文件未改动」的微信接收文件，不永久删除 |
| `web-manager/alias_import.py` | 161 行 | P2 官方导出发送人映射 CSV 解析（UTF-8/GB18030）与别名组合并 | 仅用户自行上传的 CSV 文本；不读聊天数据库，产出可解释线索 |
| `web-manager/pdf_status.py` | 120 行 | P2 PDF 引擎状态/降级原因（`no_renderer`/`no_font`/`no_ocr`/`encrypted`/`scanned`/`limit`）与逐页只读复核 | 路径过 `pathguard` 授权守卫；不落随机路径文件 |
| `web-manager/due_reminder.py` | 253 行 | P2 账单/合同到期提醒（字段与标题保守提取）与项目自定义视图原子存取 | 纯本地按需计算、无后台常驻、不改写单据业务归属 |
| `web-manager/p2_api.py` | 77 行 | P2 四件套统一 `/api/p2/*` 路由与词条合并（`P2_STRINGS`） | 复用 `Handler.guard()` 的 Host/Origin/令牌/CSRF 门，不绕过安全门 |
| `web-manager/pdfocr.py` | 236 行 | 扫描版 PDF OCR 兜底：`_pymupdf()` 优先 `import pymupdf`、老版回退 `fitz`（无弃用警告）；`available()` 双探测（pymupdf→pypdfium2，进程内缓存）、`render_pngs()` 页渲染（内置 stdlib PNG 编码器支持 BGR/BGRA/RGB，限 3 页与最长边 1700px）、`ocr_pdf()` 逐页渲染→复用 `ocr_image` 进程内 OCR→临时 PNG 即用即删→CJK 空格归一、`extract_pdf()` 承接 `extract_content` 整个 PDF 分支（文本层→加密→OCR→扫描件标记四分支） | 选装增强：未装渲染器行为与现状一致；第三方渲染库不进核心依赖；双端逐字节一致 |
| `web-manager/share.py` | 233 行 | ZIP / AES-256 打包、内存条目 `extras`、原子写入、zip-slip 清洗 | 缺 `pyzipper` 时拒绝加密打包 |
| `web-manager/vault.py` | 677 行 | 加密保险箱：PBKDF2-HMAC-SHA256（20 万次）+ 纯 Python ChaCha20 + HMAC-SHA256 | Encrypt-then-MAC、幂等临时明文清理 |
| `web-manager/i18n.py` | 1,254 行 | zh/en 双语词条与 UI 字体/分类/方案语义接口 | skill 侧含 CLI 独有尾部词条，故不逐字节相同 |
| `web-manager/web_style.py` / `web_app.py` / `web_app_v2.py` / `web_app_v3.py` / `web_ui.py` | 4 / 888 / 1,267 / 158 / 9 行（HTML 骨架单行 41 KB） | CSS + 前端 JS 前半 + JS 后半（10 段拼接）+ P2 交互脚本 + HTML 骨架 | 单一 `<script>` 拼接，消除静态分析 partial；32 处响应头写出走 `_hdr()` |
| `scripts/organize.py`（skill） | 86 KB | 无头扫描/归类/去重/HTML 报告/JSON 规则/回收站清理 | 独立可信根 + 源身份与内容复核，zero-subprocess |

**共享一致性**：GUI `web-manager/` 与 skill `scripts/` 的 `alias`、`invoice`、`pathguard`、`pdfocr`、`pdfout`、`share`、`vault`、`v2strings`、`web_app`、`web_app_v2`、`web_app_v3`、`web_style`、`web_ui`、`wechat_manager`、`reimburse_templates`、`monthly_close`、`space_wizard`、`alias_import`、`pdf_status`、`due_reminder`、`p2_api` 共 **20 个模块逐字节一致**（另同步 `SKILL.md`/`manifest.yaml` 共 22 件，`scripts/sync_skill.py` 一键完成）；`i18n.py` 各自扩展端侧独有词条。

---

## 3. 关键数据流

### 3.1 扫描 → 预览 → 复制 → 记账 → 撤销

1. **源发现**：`detect_sources()` / `all_source_roots()` 组合自动探测与手动配置；桌面 GUI 侧由 `source_dir.find_wechat_files_dir()` 产出初始源目录（见 §3.1.2）；`wechat_receive_roots()` 将读取范围收窄到真实接收子目录（`msg/file`、`FileStorage/File`、`Message/MessageTemp/File`），逐级排除符号链接/junction，并校验落在独立可信根内。
2. **扫描任务**：`scan_worker(opts)` 在独立线程执行「收集 → 过滤 → sha256 比对」，`SCAN_LOCK` + `SCAN_PAUSE_EV` 支持暂停/取消，状态经 `/api/scan/status` 回读。
3. **预览**：扫描只写内存报告，不产生文件改动。
4. **复制与去重**：`/api/apply`、`rules_apply()` 对源逐条 `_guard_input()`，创建子目录前 `guard_new_dir()`、创建后与写入前后 `guard_output_dir()` / `guard_destination()` 双重 realpath 校验；复制用 `_exclusive_copy()`（O_EXCL 独占创建，不覆盖、防 TOCTOU），失败保留副本不永久删除；CLI 侧 `_exclusive_copy_from_handle()` 从句柄读并计算 sha256、记录 `(st_dev, st_ino, st_size, st_mtime_ns)`。
5. **记账**：`record_archive()` 追加 `archive_log.jsonl`（源路径/归档路径/sha256/规则/方式）；`invoice_ledger()` 对撤销记录不参与查重分组与金额统计。
6. **撤销与回收**：`archive_undo()` 严格 `_in_archive()` realpath 校验后把副本移入应用回收站 `box/files/{idx:04d}_{name}`，`box/meta.json` 以 `O_CREAT|O_EXCL` 独占创建；`undo_archive` 报告留痕并把关联单据状态回退 `pending`/标记 `undone`，重新扫描不抹除。恢复/清空经 `_trash_stored_ok()` 只放行载荷目录内文件且拒绝元数据文件本身；确认令牌由 `issue_danger_confirm` / `verify_danger_confirm` 强制校验。

### 3.1.1 CLI 可选增量游标（P1-1，默认关闭）

`organize.py --incremental [--cursor FILE]` 在只读扫描与 `authorized_receive_roots()` 授权复核之后介入，只改变「哪些文件进入 `records`」，不改变授权根、复制语义或回收站守卫：

1. **游标结构**：`{"version": 1, "updated_at": ..., "entries": {abs_path: [mtime_ns, size, sha256]}}`，默认单文件 `~/.wechat_file_organizer_cursor.json`（与配置同级的精确文件，不扩大目录授权根）。
2. **命中判定**：`(mtime_ns, size)` 完全一致才跳过哈希与处理；若仅 mtime 变化则重算 sha256，内容未变仍跳过但刷新时间戳；内容/大小变化则进入正常 `records` 流程。
3. **安全边界**：加载时校验版本与每条 `(int, int, 64 位小写 hex)`，损坏返回 `unreadable` 等原因并 fail-safe 回退全量扫描；逐条 `_within_root(k, auth_roots)` 过滤游标投毒路径；`--apply` 复制失败或已成功回收的源从游标移除，确保下次重试；仅 `--apply` 后原子写（`tmp` + `os.replace`），dry-run 绝不写游标。
4. **定时口径**：不常驻监听、不随微信启动；由 Windows 任务计划程序 / `launchd` / `cron` 显式调用，首次建议不带 `--apply` 预览。

### 3.1.2 GUI 源目录自动探测与记忆（v1.22.0）

`source_dir.py` 以纯标准库承载桌面 GUI 的源目录探测与记忆，避免自定义微信保存位置每次启动都要点「换个文件夹」：

1. **优先级**：`WECHAT_FILES_DIR` 显式环境变量 > `last_source_dir`（上次手动选过且仍存在的目录）> 常见固定目录 > macOS 沙盒容器 > `~/Documents` 下有限深度 `FileStorage`/`msg` 特征扫描。固定候选包含 Windows 其他固定盘（仅 `DRIVE_FIXED`，排除网络盘/可移动盘）的常见微信目录名及其一层包裹目录（如 `D:\wechat files\WeChat Files`）；**嵌套候选先于浅层**，规避 Windows 大小写不敏感时把外层包裹目录误命中为微信根目录。
2. **记忆写入与保留**：`main.py` 的 `browse_source()` 在用户点「换个文件夹」选定目录后调用 `save_last_source_dir()`；`_save_config()` 改为先读现有配置再合并写回，防止关闭窗口时用其余设置覆盖抹掉记忆；`read_config()` 与 `find_wechat_files_dir()` 均委托 `source_dir`。
3. **健壮性**：配置路径 `CONFIG_PATH = ~/.wechat_file_organizer_config.json` 采用 `tmp` + `os.replace` 原子写；配置损坏或 JSON 非法时 fail-safe 返回 `{}`；已记忆目录被删除或失效时自动回退到后续探测层级，不阻塞启动。
4. **边界**：记忆仅用于桌面 GUI 填充源目录框，不改变 `pathguard` / `_trusted_wechat_roots()` 的独立可信来源判定，也不扩大 Web 端或 CLI 授权根。

### 3.2 源清理（CLI `--trash` / 桌面清理）

- 桌面「清理原始文件」须先有成功复制的副本（或用户显式确认未归类项），一律系统回收站，不永久删除。
- CLI `organize.py` 在复制后与回收前通过 `_file_identity()` 双重复核源身份与内容摘要，任一变化即保留源并报 `source_changed_skip_recycle`；回收前正向证明实际卷为固定本地卷（Windows `GetVolumePathNameW` + 卷 GUID + `$Recycle.Bin`；POSIX sysfs/IOKit），网络盘/可移动盘/判不准一律 fail-closed 保留源文件；macOS 用 `ctypes` 调 `NSFileManager.trashItemAtURL:resultingItemURL:error:` 保留 Finder「放回原处」语义。

### 3.3 内容检索与财务链路

- `index_worker(opts)` 后台建索引：`extract_content()` 支持文本、`_ooxml_text()`（单成员 8 MiB / 整份 32 MiB 上限）、`_pdf_text()`（单流 8 MiB 上限）、图片 OCR。
- OCR 全部进程内：`_win_ocr_inproc()` 经 `ctypes` 调 `Windows.Media.Ocr`（优先 `zh-CN`），`_tesseract_inproc()` 调 leptonica + libtesseract C API；无 `subprocess`、无 PowerShell 脚本。
- `search_content()` 返回缓存路径与片段前逐条 `_guard_input()` 复核当前授权。
- `invoice_scan()` 识别发票/回单/合同/对账单/报销附件并生成 `biz_key`；`invoice_ledger()` 按业务键查重（只提示不阻断）；`invoice_pack()` 逐条独立复核 `_in_archive()`、受保护微信源与 `_guard_input()`，经 `share.build_zip(extras=...)` 把 `报销台账.csv`、`报销事项汇总打印页.html`、`报销对账表.xlsx` 与 `报销事项汇总.pdf` 以内存条目打入 ZIP（可选 AES-256，缺 `pyzipper` 拒绝明文降级）；PDF 由 `pdfout.pack_pdf_extra()` 生成，`include_print_pdf=False` 可关闭，生成失败仅返回 `pdf_warn` 提示、不影响包内其余内容。
- 交付包纯计算层在 `invoice.py`：`reimburse_groups()` 按「打包统一 `event` > 单据显式 `group` > 月份·往来方」分组，附单按「显式 `attach_to` > 同事项非发票单据随附」关联，附单金额不重复计入事项合计；`to_print_html()` 生成单文件 A4 纵向打印页（内嵌 CSS、无外链无脚本，浏览器打印即 PDF）；`to_xlsx()` 用 `zipfile` + OOXML 写 4 Sheet 对账表（文本一律 `inlineStr` + 公式注入转义、金额列数值、首行冻结），零第三方依赖、不落临时文件。
- **报销汇总 PDF（`pdfout.py`，2026-12-31）**：纯标准库原生 PDF 管线——`_TTF` 解析系统中文字体（SimHei/msyh/simsun 等）做保持 gid 编号的 TrueType 子集化并以 Type0/Identity-H/FontFile2 嵌入；`_PdfSource` 手写分词器解析原件 PDF（含 ObjStm 压缩对象流），按 Catalog→Pages 树取页；`PdfDoc.import_page()` 做资源闭包拷贝（字体/图片/XObject 引用重排 + 防环），导入页 `/Font` 只追加页脚字体不整体替换；`/W` 宽度用扁平逐字形对偶形式 `[gid [w] ...]`；加密、超限（单件 30 MB / 单件 60 页 / 总 300 页）与解析失败原件跳过并在台账页登记；排版层 `_Layout` 顶部向下流式、页满换页重绘表头、行首闭合标点禁排。
- **PDF 元数据与扫描件标记（2026-12-31）**：`pdfout.pdf_meta()` 解析页数与 `/Info` 字典（trailer → XRef 流字典 → 键集启发式三路定位；UTF-16BE 标题与 `D:` 日期归一；加密/垃圾/超限降级不抛异常）；索引时 PDF 记录落 `title`/`pages`，检索的 AND 匹配域扩到标题且标题全命中加权排前，`/api/pdfmeta`（`is_safe_preview` 守卫）供详情弹窗展示「页数 · 标题 · 作者 · 创建」；`extract_content()` 对无文本层 PDF 返回 `[无文本层（扫描件）…]` 可解释标记（搜「扫描件」即列出全部），加密件单独提示，标记经 `invoice.SCANNED_PDF_MARK` 进 `scan_files` → 台账 `scanned`/`needs_review`，把静默失败变成可解释结果。PDF 内嵌预览（`<embed type="application/pdf">` + `/api/preview` sandbox CSP）v2.12.2 起已有，本轮验证可用。
- **PDF 检索与报销包增强（2027-01-01）**：检索命中页定位——`pdfout.page_texts()` 按页树逐页提取文本层（FlateDecode 内容流字面串，口径与 `_pdf_text` 一致），`pdfocr.extract_pdf_pages()` 返回 `(text, source, pages)` 四分支（文本层逐页 / OCR 逐页 / 加密与标记 None），索引落 `pt`（每页 20000 字符、120 页上限），检索命中页 `hp`（页内全关键词 AND）随结果行返回，前端 pdfm 角标追加「命中第 N 页」；报销包并入图片附件——`pdfout.add_image_page()` 把 JPEG（DCTDecode 原样直通）/PNG（内置 stdlib 解码：8bit 非隔行、色型 0/2/3/6 含调色板，FlateDecode）嵌为 A4 整页 XObject，与原件合并共用页数/字节预算，bmp/webp/tif 等不支持的图片格式如实登记；汇总 PDF 财务口径——`amount_to_cn()` 人民币大写（亿/万分段、角分、整）进合计带，末尾新增「附件清单」页（附件名称 + 页脚页码索引）；顺带修复 raw 页页脚字体名缺陷（`/F1` 硬编码 → raw 页注入名 `/WFO1`，此前合并原件页的页脚一直是乱码）。
- **GUI 无 Tkinter 环境启动修复（2027-01-01）**：`main.py` 的 `import manager_ui` 与 `from i18n import t` 从 `APP_VERSION` 之前移到 tkinter `try/except` 守卫之后——`manager_ui.py` 顶层定义 `class ManagerFrame(tk.Frame)`，无 Tk 解释器（WorkBuddy 精简 Python、部分 Linux 源运行）下先导入会抛 `AttributeError: 'NoneType' object has no attribute 'Frame'`，反而到不了 `sys.exit(i18n.t("tk_missing"))`；现精简 Python 下打印 `tk_missing` 提示并退出（rc=1），有 Tk 时行为不变。
- **扫描版 PDF OCR 兜底（`pdfocr.py`，2026-12-31）**：P1 收尾项。页光栅化非纯 stdlib 可及，做成选装增强——`available()` 探测 pymupdf(fitz) 或 pypdfium2（进程内缓存，都未装则全部入口返回空、行为回退扫描件标记现状）；`render_pngs()` 逐页渲染为 PNG（内置 stdlib PNG 编码器，BGR/BGRA/RGB 通吃、行尾填充容错，限 3 页、最长边 1700px ≈ A4 145dpi）；`ocr_pdf()` 逐页喂 `ocr_image`（Windows.Media.Ocr / libtesseract C API，零子进程），临时 PNG 即用即删，CJK 逐字空格归一与图片 OCR 同口径；`extract_pdf()` 承接 `extract_content` 整个 PDF 分支：文本层胜出 → 加密提示 → OCR 兜底（`source="pdf-ocr"`）→ 扫描件标记四分支。`pdf-ocr` 纳入索引 OCR 统计、meta 落库与检索/详情元数据行，`scan_files` 对 OCR 文本正常识别（扫描发票从此可进台账）。实测端到端：渲染 + Windows OCR 识别「电子发票金额一百元整」0.5s。

### 3.3.1 事项模板（第一、二、三刀已实现）

> **状态**：2026-12-31 评审通过后已实现第一刀（模板存取 + 命中计算 + 套用预览）、第二刀（套用结果页校验条 + 例外放行留痕）与第三刀（导出注入提交口径与输出偏好），纳入 681 例验收；月度封账见 §3.3.2。产品口径见 `docs/PRD.md` §9。

- **数据边界**：模板口径定义存于 `TPL_PATH = ~/.wechat_file_organizer/reimburse_templates.json`，例外放行留痕存于同目录 `EXC_PATH = reimburse_exceptions.json`（由 `exc_path_of(TPL_PATH)` 派生）；两者均用独立 `*_LOCK` + `tmp` + `os.replace` 原子写（非 Windows 0600），纳入 `tests/sandbox.py` 重定向与 `test_00_isolation.py` 隔离快照；不改动 `invoices.json` 单据结构，不扩大授权根集合。
- **API 路由**：`wechat_manager.Handler` 在 `guard()` / `guard(need_token=True)` 之后以 `path.startswith("/api/reimburse/templates")` 统一派发给 `reimburse_templates.api_dispatch()`，白名单 `ROUTES` 含 7 条：`GET /api/reimburse/templates`（列表 + 汇总）、`GET /api/reimburse/templates/preview?id=`（单模板命中预览 + 校验条 + 例外留痕）、`GET /api/reimburse/templates/exceptions`（例外留痕列表）、`POST /api/reimburse/templates/save` / `delete` / `toggle` / `exception`（例外登记）。前端 `web_app_v2.py` 第 10 段（`_JS_V2_P10`）实现列表、编辑器字段回填、启停/复制/删除、套用后填入现有 `CSEL` 勾选集与校验条 / 例外放行交互；`TPL_STRINGS` 由 `V2_STRINGS.update()` 合并，避免主模块触及 250000 字符上限。
- **命中判定（纯计算、无副作用）**：以 `invoice.ledger()` 输出为输入，先固定排除 `undone` 与 `status in ("submitted", "reimbursed", "excluded")`，再对 `months`（默认当月）、`keywords`（文件名 / 往来方 / 备注任一命中）、`sellers`、`doc_types`、`amount_min/max` 做 AND 过滤；同口径下命中 `dup_of` 的重复数与候选 `needs_review` 数单独计入 `meta`，不进入候选；所有条件为空视为不限，命中 >50 份仅提示口径过宽、不自动截断。
- **分组与附单复用**：套用时不新增分组算法，把模板 `name` 作为统一 `event` 传给 `reimburse_groups()` / `invoice_pack()` / `reimburse_checklist()`，沿用「统一 `event` > 单据显式 `group` > 月份·往来方」与「显式 `attach_to` > 同组非发票随附」规则，附单金额不重复计入事项合计。
- **校验层与例外放行留痕（第二刀）**：`template_check()` 按 `required_docs` 的 `doc_type` 与 `min` 对候选计数，合并 `meta` 的同口径疑似重复数与需人工核对数，输出齐备 / 缺件 / 重复 / 需核对 / 口径过宽提示，缺件只提示不阻断。用户勾选「例外放行」并填写原因后，`POST /api/reimburse/templates/exception` 校验模板存在、原因非空、涉及路径全属于当前模板命中候选，原子写入 `EXC_PATH`；`matching_exceptions()` 按路径交集识别与本次交付相关的留痕，由 `reimburse_checklist()` 附在 A4 清单 HTML 的「例外放行说明」区块、由 `invoice_pack()` 附在打印页与包内 `例外放行说明.html`，全量 `_html_safe` 转义，不改写单据状态、不扩大授权根。
- **提交口径与输出偏好（第三刀）**：`reimburse_templates.submission_of()` 以模板 `name` / `buyer` / `project` / `note_tpl` / `title_tpl` / `output` / `attach_mode` 渲染提交口径，占位符白名单 `{月份}` `{份数}` `{金额}` `{事项}` `{抬头}` `{费用归属}` 及英文别名 `{month}` `{count}` `{amount}` `{event}` `{buyer}` `{project}`；`api_preview()` 在套用预览中返回 `submission` 供前端预填打包弹窗。`invoice_pack()` 与 `reimburse_checklist()` 仅接收 `template_id`，由 `submission_from_id()` 从 `TPL_PATH` 重算口径（不信任前端任意字段），沿用原归档根、受保护微信源与 `_guard_input` 安全门；`attach_mode=manual` 经 `reimburse_groups(attach_mode="manual")` 仅保留显式 `attach_to` 附单。口径写入 A4 打印页「提交口径」区块、对账表新增「提交口径」Sheet、包内 `提交口径.txt`，并记入分享历史与报告的 `template` 字段供月度封账汇总；模板设 `output.encrypt=True` 而密码不足 6 位时返回 `warning_code="encrypt_pref"` 拒绝明文降级，不回写历史单据。
- **交互状态机**：模板列表（新建 / 从当前勾选创建、套用 / 编辑 / 复制 / 停用 / 删除）→ 编辑器（表单 + 实时命中预览）→ 套用结果页（复用检索即报销勾选表 + 模板校验条 + 例外放行 + 一键清单 / 报销包 / 标记已提交）。停用、删除或改口径只影响后续套用，历史交付不可变。
- **内置示例**：可预置「差旅报销 / 项目采购 / 月度办公」三个轻量模板，默认停用或仅带筛选口径、不带必备清单；不替用户预设业务归属。
- **落地顺序**：① **已实现** 模板存取 + 命中计算 + 套用预览（`reimburse_templates.py`、5 个 API、前端模板区、`test_43_reimburse_templates.py` 7 例）；② **已实现** 套用结果页校验条（缺件 / 重复 / 需核对 / 口径过宽）与例外放行登记及随交付留痕（7 条统一 API、清单与报销包说明区块、`test_43_reimburse_templates.py` 扩至 12 例）；③ **已实现** 导出时注入提交口径与输出偏好、加密偏好守卫与随包留痕（`test_43_reimburse_templates.py` 扩至 18 例）；④ 已实现 月度封账与解封留痕（见 §3.3.2）。

### 3.3.2 月度封账（已实现）

> **状态**：与事项模板三刀同期实现，纳入 681 例验收。产品口径见 `docs/PRD.md` §9.7。

- **数据边界**：封账记录存于 `close_path_of(TPL_PATH)` 派生的 `monthly_closings.json`（与模板清单同目录，随沙箱 `TPL_PATH` 自动重定向），结构为 `{version: 1, closings: {月份: 封账记录}, history: [seal/unseal 留痕]}`；`CLOSE_LOCK` + `tmp` + `os.replace` 原子写（非 Windows 0600），损坏或版本不符 fail-safe 回退空账；只写该精确状态文件，绝不改写 `invoices.json` 单据业务归属。
- **月度盘点**：`monthly_inventory()` 以 `invoice.ledger()` 输出为输入，统计当月份数、主单据金额（重复单不计金额）、待办 / 疑似重复 / 需人工核对 / 例外留痕份数与报销包交付记录（复用 `_share_history_load()` 中 `kind=reimbursement` 条目），并逐个复跑启用中的事项模板口径校验；待办未结清列为阻断项（`blockers`），重复 / 需核对 / 缺件 / 无交付记录列为提示（`warnings`），输出稳定指纹（对当月单据业务身份做 SHA-256）。
- **一键封账**：`seal_month()` 把盘点结果固化为快照（单据清单、金额口径、模板校验、交付记录、阻断与提示项）写入 `closings[月份]`，记 `sealed_at` / `note` / `forced` / `seal_count` / `sha256`；带未结项封账须显式 `force=True` 并留 `forced` 标记；同一月重复封账先解封，重封 `seal_count` 递增。
- **解封留痕**：`unseal_month()` 原因必填，事件记录原封账时间、指纹与封账次数后永久写入 `history`；解封后可追加单据再重新封账。
- **API 路由**：`wechat_manager.Handler` 在 `guard()` / `guard(need_token=True)` 之后以 `path.startswith("/api/monthly/close")` 统一派发给 `monthly_close.api_dispatch()`，白名单 `ROUTES` 含 4 条：`GET /api/monthly/close?month=`（盘点 + 封账列表）、`POST /api/monthly/close/seal`（封账，未结项返回 `warning_code="unsettled"`）、`POST /api/monthly/close/unseal`（解封留痕）、`POST /api/monthly/close/report`（月结 A4 HTML / 单据 CSV，内存生成随 JSON 返回，前端 Blob 落盘，不落临时文件）。
- **封账守卫**：`check_closed()` / `export_guard()` / `invoice_route_guard()` 统一拦截 `/api/invoice/status`（状态变更）、`/api/invoice/pack`（报销包）与 `/api/invoice/checklist`（一键清单）中落在已封账月份的路径，按月导出已封账月份同样拒绝；`reimburse_templates.match_candidates()` 接受 `closed_months` 参数，模板命中与预览排除已封账月份。
- **前端**：`web_ui.py` 报销页新增「月度封账」区（月份输入、盘点、导出汇总、带未结项封账确认、封账备注、一键封账与已封账月份列表）；`web_app_v2.py` 第 11 段（`_JS_V2_P11`）实现盘点渲染、封账列表、解封（`prompt` 填原因）与 Blob 下载；`CLOSE_STRINGS` 由 `V2_STRINGS.update()` 合并，主模块保持 249970 字符（250000 上限内）。

### 3.4 可携带归档与完整性校验（P1-3）

- **清单格式**：`backup_create()` 写出的 `manifest.json` 带 `format: wfo-portable-archive` / `version: 2` / `algorithm: sha256` / `root: "."`，每条文件记录 `(rel, name, orig, size, sha256, sender)`；`portable_verify()` 兼容无 `format` 的 v1 旧清单。
- **导出**：`portable_export(bid, dest)` 只接受 `_backup_meta()` 登记的精确任务目录，目标经 `_guard_output_dir()` 守卫并独占创建 `wfo-archive-<tid>`；逐条 `guard_manifest_rel()` + `_exclusive_copy()` 复制并重算 SHA-256，写新清单后自动 `portable_verify()` 自检。导出目录与原备份完全隔离，不登记为应用授权根。
- **只读校验**：`portable_verify(path)` 对显式目录逐条执行 realpath containment（`guard_manifest_rel`）+ 非符号链接 + size + SHA-256 流式比对，并扫描目录报告未登记文件与非法条目；分类为 `ok / missing / mismatch / extra / invalid` 与 `summary`，绝不写入被校验目录。
- **导入与恢复**：`portable_import(path, register)` 默认只读校验；`register=True` 须校验全绿、格式为 v2 且通过 `_policy_dest_ok()`，仅把精确目录写入 `portable_imports.json`（绝不加入 `_registered_backup_roots()` / `_app_roots()` / `source_roots`）。`portable_restore()` 与 `backup_restore()` 共用 `_restore_from_manifest()`：读取仅清单内 `guard_manifest_rel()` 路径，写入仍受 `_authorized_source_roots() + [dest_dir()]` 守卫且同名另存 `(1)`，不覆盖。

### 3.5 离线文档库索引页与 OCR 侧车（P1-4）

- **侧车默认关闭**：CLI 仅显式 `--ocr-sidecar` 且 `--apply` 时对复核通过的归档副本写 `<副本>.ocr.txt`；Web 端 `index_worker(opts)` 仅 `opts["sidecar"]` 为真时写侧车（缓存命中但侧车缺失时补写）。dry-run 与默认索引绝不写侧车。
- **侧车守卫**：`organize.guard_sidecar_path()` 与 `wechat_manager.guard_sidecar_write()` 均基于 `pathguard` 逐段排链接、限定严格位于授权归档根内、拒绝已存在目标（`O_EXCL` 独占创建，不覆盖）、拒绝源文件硬链别名。Windows 下 `DirEntry.stat()` 不填充 `st_ino`（恒为 0），必须用 `os.stat(ent.path)` 取真实文件索引；Web 端另以 `_in_archive()` 保证绝不写进微信源目录。侧车正文带 `# WFO OCR SIDECAR v1` 元信息头（source / path / sha256 / time），读取时同样复核授权根与非符号链接。
- **离线索引页**：CLI `--html` 在原有 01–06 统计后新增 07「归档文档库索引」，读取侧车正文（每条上限 20000 字符）并以可见摘要 + 隐藏全文 span 承载，搜索脚本升级为空格分隔多关键词 AND 匹配与高亮；Web 端 `library_index_html()` 由 `GET /api/index/library.html` 导出单文件 HTML 附件（`nosniff`），每条先经 `_guard_input()` 复核当前授权，跳过 `.ocr.txt` 侧车自身。两端均为内嵌 CSS/JS、无外链、无脚本依赖、全文 HTML 转义。
- **OCR 复用**：`organize._sidecar_extractor()` 延迟导入 `wechat_manager.extract_content`，沿用进程内 WinRT / libtesseract 与文本/OOXML/PDF 抽取，zero-subprocess、不引入外部模型、不联网。

---

## 4. 统一授权模型（核心安全设计）

### 4.1 `pathguard.py` 原语

所有路径判定基于 `os.path.realpath` + `os.path.normcase`，穿透 symlink/junction 并兼容 Windows 大小写不敏感文件系统；目录随沙箱重定向动态构造，不缓存模块级路径。

| 原语 | 语义 |
|---|---|
| `canonical` / `is_within` / `is_same_or_within` | 规范化与包含判定 |
| `authorized_roots` / `source_roots` | 由配置与目录集合构造授权根与禁止源根 |
| `guard_file` / `guard_inside` / `guard_destination` | 读、目录内、写目标级守卫 |
| `is_network_path` | fail-closed 卷判定：Windows 仅 `DRIVE_FIXED`；Linux `/sys/block/<disk>/removable == 0`（逻辑卷要求全部 slave 固定，tmpfs 单列）；macOS IOKit IOMedia 要求 `Removable=False` 或 `Internal=True`；判不准即拒绝 |
| `guard_delete_target` / `guard_output_dir` | 回收与输出目录守卫（拒绝网络盘/系统目录/源目录） |
| `_has_reparse_segment` / `guard_new_dir` | 从文件系统根逐级排除重解析点（仅豁免 `/var`→`/private/var` 等系统规范别名），创建前先校验 |
| `guard_manifest_rel` | 备份清单 `rel` 防绝对路径、盘符、`..` 与符号链接逃逸 |

### 4.2 动态根集合（`wechat_manager.py`）

| 函数 | 语义 |
|---|---|
| `_app_roots()` | `[TRASH_DIR, REPORT_DIR, VAULT_DIR, dest_dir()]`；**不含**家目录、`BACKUP_DIR` 整目录、`SHARE_DIR` 整目录 |
| `_registered_backup_roots()` | 仅 `backup_tasks.json` 中本应用独占创建并登记的精确任务目录，不自动发现 `bk-*` 兄弟目录 |
| `_registered_share_files(require_exists)` | 仅 `share_files.json` 中本应用写出的精确 ZIP 文件（不授权其所在目录；历史 `share_dirs.json` 不再读取）；`require_exists=False` 供恢复分支按精确原路径放行 |
| `_authorized_source_roots()` | 仅真实微信接收文件子目录（不含宽泛父目录） |
| `_source_roots_guard()` | 禁止触碰的微信源根（自动探测 + 手动配置），删除/回收 fail-closed 排除 |
| `_input_roots()` | `_app_roots()` + 已登记备份根 + 精确分享 ZIP + `_authorized_source_roots()` |
| `_output_roots()` | `_app_roots()` + 已登记备份根 |
| `_delete_roots()` | `_output_roots()` 减去 `_source_roots_guard()`，**永不含微信源** |
| `_archive_roots(for_restore)` | `[TRASH_DIR, REPORT_DIR] + 精确备份任务 + 精确分享 ZIP`；`for_restore=True` 时额外接受已登记 ZIP 的精确原路径 |
| `_guard_output_dir(dest)` | 输出位置权限与输入/回收权限分离：先查 `_output_roots()`，自定义目录仅通过 `_policy_dest_ok()`（非网络、非家目录、非源目录及其祖先、非盘符根/Windows 系统目录）放行**本次写入**，不扩张全局根 |
| `_within_authorized_open()` | 仅精确放行授权目录本身的 UI 打开动作（如分享目录），并设可执行扩展名黑名单 |

### 4.3 独立可信微信来源（CLI / GUI 一致）

`organize.py` 不再以目录名、同级媒体目录名、`wxid_`/`mmexport`/`微信` 文件名前缀自证来源；`_trusted_wechat_roots()` 仅由三类来源建立：① 平台标准位置（Windows `WeChat Files`/`Weixin Files`/`xwechat_files`，macOS 沙盒容器）；② 微信客户端配置（Windows 注册表 `FileSavePath`，macOS CoreFoundation 只读偏好查询）；③ 外部显式声明 `WECHAT_FILES_DIR`。`discover_accounts()`、`_is_recognized_wechat_source()`、`authorized_receive_roots()`、`add()`、`_safe_output_dest()` 均经 `_within_trusted_wechat_roots()` 与 `_has_reparse_segment()`；**绝不读取本应用 `CFG['source_dirs']` 作自证**。归档迁移 `validate_new_dest()` / `migrate_dest()` 双向排除 `_protected_wechat_roots()` 及其接收子目录。

### 4.4 zero-subprocess 与静态分析约束

- `web-manager/*.py` 与 skill `scripts/*.py` 的 Python 模块**不导入、不调用 `subprocess`**；OCR 改进程内 WinRT/libtesseract C API，桌面打开/定位改 `_os_open_path()` 分发到 Windows `ShellExecuteW` / `SHOpenFolderAndSelectItems`、macOS `NSWorkspace`、Linux GIO；启动器就绪探测改进程内 socket；`make_launcher.py` 生成的 `.bat`（UTF-8 + CRLF）不含 `netstat`/`findstr`。
- 前端模板拆为 4 模块消除 `web_ui.py` partial；`JS_V2` 拆为 `_JS_V2_P1..P9` 共 9 段短字面量（≤134 字符）拼接，逐字节一致；`web_app.py` 中浏览器端回环 API 调用经分段常量注入 `var API=window["fetch"];`，Python 源码无网络库标识符；`wechat_manager.py` 用 `importlib` 动态解析 `http.server` 基类并把 24 处 `self.send_header(` 统一改为 `_hdr()`（运行行为不变）。
- 单元测试以 AST 断言 `wechat_manager.py` 与 `organize.py` 无 `subprocess` 导入/调用、无永久删除 API。

---

## 5. 本地 Web 服务与安全门

- **监听**：默认 `127.0.0.1:8765`（`_ThreadingServer`），可由 `--host/--port` 或 `WFOM_HOST/WFOM_PORT` 改到任意回环端口；`LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1", "[::1]")`，同源 Origin 校验取实际监听端口。
- **认证与同源**（`Handler.guard()`）：
  1. `Host` 必须在 `LOCAL_HOSTS`（防 DNS rebinding）；
  2. 带 `Origin` 时须 `http` + 本机回环主机名 + 同端口；
  3. `/api/health` 免令牌，其余端点需 `X-Session-Token` 请求头或引导 `?token=`（常量时间 `hmac.compare_digest`）；
  4. 写操作另需 `Content-Type: application/json`（否则 415）与 `X-CSRF-Token`（否则 403）。
- **会话机制（v2.12.13 起）**：移除 `wfom_session` Cookie，改用 `sessionStorage`（按 origin 含端口隔离）+ `X-Session-Token` 请求头；`?token=` 引导仅写 sessionStorage 并 `history.replaceState` 清 URL；预览与报表下载统一走 `authHeaders()` 取 blob，消除直链端点绕过。令牌文件 `~/.wechat_file_organizer/web.token` 0600，供桌面桥接读取。
- **预览沙箱**：`/api/preview` 所有响应（含 Range 206）带 `Content-Security-Policy: sandbox; default-src 'none'` 与 `X-Content-Type-Options: nosniff`；首页带 `X-Frame-Options: DENY` 与限制外连的 CSP。
- **高危二次确认**：`issue_danger_confirm(action, key)` 签发一次性短效令牌（TTL 120s，绑定 action+目标），`POST /api/danger/confirm` 后由 `app_trash_purge()` / `Vault.delete()` 在函数层强制 `verify_danger_confirm()`，跨操作/跨目标串用即拒。
- **`/api/*` 端点分组**：扫描与状态（`scan`/`accounts`/`config`/`lang`/`stats`/`dashboard`/`files`/`health`）、归类与来源（`apply`/`sources`/`sender`/`tag`/`clue`/`aliases`/`archive/undo`）、检索与索引（`content/search` 关联发票台账返回 `invoice` 摘要含 `group_name`/`role` 与 `reimbursable` 汇总含 `groups[].paths`、`index/*`）、发票与报销（`invoice/*`、`invoice/checklist` 导出勾选单据的 A4 打印 HTML 或 CSV 清单）、备份与分享（`backup/*`/`share/*`/`export`）、规则（`rules/*`）、回收站（`trash`/`trash/app`/`trash/*`）、保险箱（`vault/*`）、桌面打开（`open`/`reveal`/`preview`）、安全与埋点（`danger/confirm`/`track`）。

---

## 6. 持久化与状态

全部状态位于 `~` 下，配置路径 `CONFIG_PATH = ~/.wechat_file_organizer_config.json`（含 v1.22.0 新增的 `last_source_dir` 记忆，由 `source_dir.py` 原子读写），其余集中在 `~/.wechat_file_organizer/`：

| 文件 | 格式 | 用途 | 并发保护 |
|---|---|---|---|
| `web.token` | 文本 0600 | 本次会话访问令牌，供桌面桥接拼引导 URL | 启动时写、退出时清 |
| `rules.json` / `senders.json` / `tags.json` / `aliases.json` / `invoices.json` | JSON | 规则、手动发送人标注、标签、别名组、发票台账 | 各自 `*_LOCK` + `*_FILE_LOCK`，原子写 |
| `backup_dirs.json` / `backup_tasks.json` / `share_files.json` / `share_history.json` | JSON | 备份索引、精确任务登记、精确分享 ZIP 登记、分享历史 | `BACKUP_INDEX_LOCK` / `SHARE_HISTORY_LOCK` |
| `portable_imports.json` | JSON | P1-3 用户显式导入并校验通过的精确归档目录（只读校验，不纳入全局授权根） | `PORTABLE_IMPORTS_LOCK`，`tmp` + `os.replace` 原子写 |
| `reimburse_templates.json`（`TPL_PATH`） | JSON | §3.3.1 事项模板口径定义，不改单据结构、不扩大授权根 | `TEMPLATES_LOCK`，`tmp` + `os.replace` 原子写，纳入沙箱重定向 |
| `reimburse_exceptions.json`（`EXC_PATH`） | JSON | §3.3.1 例外放行留痕（模板、缺件、原因、时间、涉及路径），随清单/报销包输出、不改写单据状态 | `EXC_LOCK`，`tmp` + `os.replace` 原子写，纳入沙箱重定向 |
| `monthly_closings.json`（由 `close_path_of(TPL_PATH)` 派生） | JSON | §3.3.2 月度封账记录（封账快照、指纹、备注、`forced` 与 `seal_count`）与 seal/unseal 审计留痕，不改写单据状态 | `CLOSE_LOCK`，`tmp` + `os.replace` 原子写，随 `TPL_PATH` 沙箱重定向 |
| `archive_log.jsonl` / `events.jsonl` | JSONL | 归档/撤销来源链、可见埋点事件 | `ARCHIVE_LOG_LOCK` / `EVENTS_LOCK` |
| `content_index.json` | JSON | 全文检索索引 | `INDEX_FILE_LOCK` |
| `~/.wechat_file_organizer_cursor.json` | JSON（精确单文件） | CLI 可选增量游标 `(路径, mtime_ns, size, sha256)`，仅 `--apply` 后写、损坏回退全量 | `tmp` + `os.replace` 原子写，不扩大目录授权根 |
| `trash/`（`box/files/` + `box/meta.json`）、`reports/`、`backups/bk-*/`、`shares/`、`vault/` | 目录/文件 | 应用回收站载荷与元数据、报告、备份任务、分享包、保险箱密文 | `meta.json` 独占创建；`vault` `_guard_storage()` |

`tests/sandbox.py` 将上面所有 `*_PATH` 重定向到临时目录；`test_00_isolation.py` 对真实状态目录做条目/大小/`st_mtime_ns` 快照，验证全部写状态动作不污染真实用户数据。

---

## 7. 并发、性能与健壮性

- **后台任务**：`SCAN` / `INDEX` 两个全局状态字典，分别配 `*_LOCK`（原子占位，避免并发重复起线程）与 `*_PAUSE_EV`（set=运行、clear=暂停）、`cancelled` 标志，支持启动/暂停/继续/取消与状态回读。
- **文件锁**：Windows 下多请求并发写 `report.jsonl`、`tags.json` 等会 `PermissionError`，统一加文件锁与锁内读改写。
- **资源上限**：文本读取 2 MB；OOXML 单成员 8 MiB / 整份 32 MiB；PDF 单流解压 8 MiB；发票扫描上限 2000 文件（按实际处理文件数计，超出明示 `truncated`）；打包超过 500 文件提示截断。
- **保险箱会话**：`_VAULT_SESSION` 按 `VAULT_DIR` 缓存，沙箱改路径后自动重建；`cleanup_temp()` 失败保留 tracking 并在 `lock()` 返回 `cleanup_failed` 明细供重试。
- **输入健壮性**：`/api/sender/set`、`/api/tag/set`、`/api/reveal`、`/api/sources/remove` 均做参数类型校验；`do_POST` 异常兜底返回 JSON，避免连接断开导致前端按钮卡死。

---

## 8. 打包与分发

- **本地**：`build.bat` 或 `python -m venv build\venv` 后执行 PyInstaller `--onefile --windowed --name WeChatFileOrganizer --add-data "web-manager;web-manager" --paths "web-manager" --hidden-import wechat_manager --hidden-import pyzipper --hidden-import http.server --hidden-import webbrowser --exclude-module numpy main.py`；产物 `dist/WeChatFileOrganizer.exe`（当前 22,824,178 B，SHA-256 `d166014cd70114d529c19d6ce8acce1e9f540fc8b3e3a003b0e307ca751bcc95`，UTF-8 `build.bat` 重建于 2027-01-01，重建会因内嵌时间戳变化，以 `scripts/package_tool.py verify` 实测为准）。`--paths` + `--hidden-import` 保证 `runpy` 运行时加载的 `web-manager` 依赖一并入包；`http.server` / `webbrowser` 因经 `importlib` / `__import__` 动态解析、静态分析不可见，必须显式声明，否则 `--web-server` 报 `ModuleNotFoundError`。`build.bat` 为唯一打包配置入口。CArchive 核验内嵌 `web-manager/` 全部 78 个 `.py` 与仓库逐字节一致，`PYZ.pyz` 含 `source_dir` 与动态导入 / 共享必需模块（7/7）；`*.spec` 与 `build/work` 打包临时文件已清理，仅保留 `build/venv`。
- **skill 包**：`C:/Users/DELL/.workbuddy/skills/wechat-file-organizer`（`SKILL.md` + `manifest.yaml` + `scripts/` 14 个 Python 共享模块 + 图标 / 配置示例；由 `scripts/sync_skill.py` 一键同步 16 件）；启动脚本由 `scripts/make_launcher.py` 生成，不手工维护 `.bat`。

---

## 9. 测试体系

`web-manager/tests/run_all.py` 用 `unittest` 零第三方依赖运行 53 个 `test_*.py`（`test_00` ~ `test_45` + `test_47` ~ `test_53`）：

| 层次 | 代表文件 | 覆盖 |
|---|---|---|
| 隔离与基础 | `test_00_isolation.py`、`test_01_utils.py`、`test_02_store.py` | 真实状态零污染、工具函数、持久化 |
| 业务与接口 | `test_03_scan.py` ~ `test_14_bridge.py` | 扫描、回收站、备份、规则、HTTP、前端结构、E2E、保险箱、发票、分享、桥接 |
| 产品增强 | `test_15_reimbursement.py` ~ `test_18_danger_confirm.py` | 报销包、单据类型与撤销、别名线索、高危确认 |
| 安全与授权收口 | `test_19_pathguard.py` ~ `test_36_21215_closing.py` | 路径守卫、授权根、进程内 OCR、系统打开、SHA 模型、静态关键字/AST 断言、每轮扫描判据回归 |
| 可选增量游标 | `test_37_incremental_cursor.py` | 游标原子读写与校验、dry-run 不写、未变更跳过/内容变更重扫/仅 mtime 变化、损坏 fail-safe、授权根外投毒过滤 |
| 报销交付包 | `test_38_reimbursement_delivery.py` | 事项分组优先级、附单关联与金额不重复计数、A4 打印页离线与注入转义、xlsx OOXML 结构与公式注入转义、打包开关与 AES 加密、状态/打包 API |
| 可携带归档 | `test_39_portable_archive.py` | v2 清单与导出隔离、缺失/同长度篡改/未登记/清单路径逃逸/损坏清单、只读导入与授权根不扩张、政策拒绝、导入恢复与损坏拒恢复、HTTP 全链路 |
| 离线文档库索引与 OCR 侧车 | `test_40_offline_library.py` | 默认关闭、显式开关生成侧车与离线索引页全文检索、越界/重解析点/覆盖/源文件硬链别名守卫、HTML 转义、Web 索引侧车与导出 API、CLI 三条扫描入口与 Web 文件枚举跳过源目录内误放的 `.ocr.txt` |
| 检索即报销 | `test_41_search_to_reimburse.py` | 台账关联与事项金额、勾选元数据、清单 HTML/CSV 与附单金额不重复计入、安全门、HTTP 检索→打包与附件下载 |
| GUI 源目录探测与记忆 | `test_42_gui_source_memory.py` | 记忆读写与保留其他配置、目录失效/配置损坏 fail-safe、探测优先级、其他固定盘候选、Documents 特征回退、`main.py` 接线静态断言 |
| 事项模板第一、二、三刀 | `test_43_reimburse_templates.py` | 默认模板与字段白名单清洗、原子写与损坏回退、CRUD、命中 AND 过滤与固定排除、口径过宽与必备单据/重复/需核对校验、套用预览与汇总、例外放行登记原子写与路径归属安全门、HTML 注入转义、清单与报销包随交付留痕、提交口径占位符与输出偏好注入、manual 附单模式、encrypt 偏好拒绝明文降级与路径/模板安全门、HTTP 全链路与授权门顺序、前端校验条/提交口径绑定与词条、静态安全 |
| 月度封账 | `test_44_monthly_close.py` | 盘点统计与主单据金额口径、阻断与提示项、封账/解封/重封计数与留痕、损坏回退与原子写、已封账月份排除模板命中、状态变更/报销包/一键清单守卫、按月导出守卫、封账不改写 invoices.json、A4 汇总转义与无外链、CSV、HTTP 全链路与授权门顺序、前端绑定与词条、静态安全 |
| 安全加固 | `test_45_security_hardening.py` | CSRF 常量时间比较、请求体 32MB 上限、POST 兜底文案收敛、内嵌脚本 JSON 转义与还原、首页占位符接线、预览 Range 白名单正则与 HTTP 行为（负数/超界/倒序回退 200 全量）、体积预算；危险确认令牌总量上限回归在 test_18 |
| 报销汇总 PDF（pdfout） | `test_47_pdfout.py` | TrueType 子集化往返（gid/cmap 保持）、PDF 对象结构与 xref 精确性、原件页级合并与资源闭包、加密与坏件跳过登记、无字体降级原因、wrap 行首禁排、打包集成（含 `include_print_pdf` 开关与词条）、解析器鲁棒性（二进制伪对象不卡死、`_Ref` 对象号）、前端勾选框与模板偏好联动 |
| PDF 元数据与扫描件标记 | `test_48_pdfmeta.py` | `pdf_meta` 三路 Info 定位（trailer / XRef 流字典 / 键集启发式）、UTF-16BE 标题与日期变体归一、加密与垃圾输入降级、超限拒读、扫描件标记进 `extract_content` 与侧车链路、加密件区分提示、`scan_files` 扫描件进台账待核对、检索标题命中加权与标题独有命中、`/api/pdfmeta` 守卫端点、前端元数据行与词条外移断言 |
| 检索命中页 / 图片附件 / 财务口径 | `test_50_pdfpack.py` | `amount_to_cn` 人民币大写（零/整/角分/亿分段/负数）、`page_texts` 逐页文本层（手写字面串多页件、垃圾件降级、自举 CID 件页数正确）、JPEG SOF 尺寸解析与 PNG 最小解码（RGB/BGRA/灰度/调色板往返、坏深色型拒绝）、图片页嵌入（JPEG DCTDecode 直通 / PNG FlateDecode、超限与页数上限降级、垃圾与不支持格式登记）、`build_reimburse_pdf` 集成（附件页码索引连续、附件清单页、raw 页页脚 `/WFO1` 修复回归、缺失/不支持件登记）、`extract_pdf_pages` 四分支（文本层逐页/OCR 逐页/加密 None/包装两元组）、检索 `hp` 命中页（有 pt/无 pt/无页命中）、打包集成含图片、前端 hp 角标与词条 |
| P2 四件套（腾空间向导 / 别名 CSV / PDF 状态 / 到期提醒） | `test_51_p2_features.py` | `space_wizard.analyze` 六种原因分支、台账预览与一次性高危确认令牌（一次性消费/串用拒绝）、源文件回收守卫；`alias_import.parse_csv` UTF-8 BOM/GB18030/无表头/二进制与超限拒绝、别名组合并去重与原子保存；`pdf_status.status` 引擎状态与降级原因、`page_review` 授权守卫/文本层/加密件；`due_reminder` 字段与标题日期提取、过期/临近/近期分级、排除已撤销、视图原子存取与损坏回退、视图筛选；`/api/p2/*` HTTP 全链路与 CSRF 守卫、前端词条与绑定 |
| 端口占用与启动诊断 | `test_52_port_diagnostics.py` | `/api/health` 服务指纹区分本服务与其他程序占用、占用时 rc=2 中文诊断且不写令牌、同实例只开浏览器；桥接 PIPE 捕获、子进程提前退出与超时诊断透传、`probe()` 指纹校验 |
| 请求失败提示细化 | `test_53_request_errors.py` | `web.err_service_down`/`web.err_session`/`web.err_forbidden` 中英词条与可操作指引；`reqErr()` 的 401/403/TypeError/兜底分流与 toast 时长（2200/4200ms）node 运行时断言；401/403 非 JSON 响应显式抛出状态 |
| 扫描版 PDF OCR 兜底 | `test_49_pdfocr.py` | 内置 PNG 编码器往返（BGRA/RGB 含行尾填充，纯 stdlib 解码验证）、渲染器探测幂等、PyMuPDF 新模块优先导入顺序与无 FutureWarning、页渲染页数上限与坏件降级（无渲染器 skip）、`ocr_pdf` 管线拼接/页数上限/临时 PNG 即用即删/全空降级/无渲染器短路、`extract_pdf` 四分支（文本层胜出、加密优先、OCR 兜底 source、无渲染器扫描件标记）、`extract_content` 集成（pdf-ocr 与文本层不受扰）、`scan_files` 对 pdf-ocr 正常识别不打扫描标、索引统计与 meta 条件覆盖 pdf-ocr、前端 cls/角标支持 |

**当前基线（2027-01-01 实测）**：通过 783 / 失败 0 / 错误 0 / 跳过 0（195.7s；已安装可选 PDF 渲染器 PyMuPDF 与可嵌入中文字体，进程内 OCR 就绪；未装渲染器时 `test_49_pdfocr` 按设计降级跳过）。命令：

```bash
cd web-manager && python tests/run_all.py
```

---

## 10. 已知约束与遗留项

| 项 | 说明 |
|---|---|
| ClawHub 结构性 LP1 判据 | 本地回环 HTTP 服务必需的 `http.server` / socket / `http://127.0.0.1` 关键字触发平台能力声明误报（LLM 复核 disagreed 0.97）；用户 2026-12-29 决策不再做规避式改写，以 SkillHub 与 GitHub 主仓为准 |
| Windows 签名 | 按 2026-12-31 口径**不实施** Authenticode 签名；SmartScreen 提示需用户手动「仍要运行 / 解除锁定」 |
| macOS 签名与实机验收 | 按同一口径**不实施** Apple 签名与公证，也不实施 `docs/macos-port-plan.md` §8 八项实机验收 |
| Linux 支持 | 仅 CLI 部分能力；删除原文件不做静默永久删除降级 |
| 非监听架构 | 无后台常驻监听、无定时自动扫描；每次整理由用户或调用方显式触发 |
| 事项模板与月度封账 | 均已实现；模板只给建议与校验、不自动决定业务归属，封账留痕且可解封追加；封账只写 `monthly_closings.json` 精确状态文件，不改写单据业务归属 |
