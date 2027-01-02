#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
微信文件自动归类 - 图形界面版 (wechat-file-organizer-gui)
扫描微信文件目录（兼容传统 FileStorage/File 与新型自定义目录），
按类型/月份归类、去重、生成报告，一键复制到独立目录。

设计原则：
- 零运行时依赖：仅用 Python 标准库（tkinter 自带）。
- 安全优先：默认只扫描、生成预览报告，绝不改动任何源文件；点「开始整理」才复制。
- 「清理原始文件」为可选显式操作：选定后移入回收站（可恢复），默认不永久删除；批量清理时会提示哪些文件已有归类副本、哪些尚未归类，由用户确认后再执行。
- 中文路径/文件名友好。
- v1.5.0：文件列表拆分为「原始文件」与「归类副本」两个标签页，删除后自动刷新。
- v1.6.0：新增「按修改时间筛选」（最近7/30/90天、今年、自定义日期区间）与「输出目录结构自定义」。
- v1.7.0：新增「按文件大小筛选」与自定义模板「实时路径预览」。
- v1.8.0：新增「检查更新」——启动后静默查询 GitHub Releases 最新版本。
- v1.9.0：简化「输出目录结构」选择，去掉模板令牌/自定义模板，改为直白的固定选项，并实时显示整理示例。
- v1.10.0：启动后自动扫描（微信目录有效时），并顶部显示三步使用提示，让普通用户打开即见结果。
- v1.11.0：一键归类完成后自动打开输出文件夹；兼容模式标签改为更直白的「扫描整个文件夹（适合新版微信）」。
- v1.12.0：记住用户上次使用的整理方式、筛选、类别勾选和输出目录；新增「打开输出文件夹」按钮。
- v1.13.0：当自动探测不到微信目录时给出红色引导提示；一键归类后自动生成「整理清单.csv」，方便用户核对文件去向。
- v1.14.0：界面重做为「三步向导式」单屏布局——① 选微信文件夹 ② 勾选要整理的类型 ③ 预览并整理。
          进阶项（整理方式 7 种 / 去重 / 扫描范围 / 时间 / 大小筛选 / 文件清单 / 日志）收进可折叠区，默认不显示，
          让小白用户打开即用，老手展开仍有全部能力；新增大号主按钮「开始整理」与更友好的引导文案。
- v1.15.0：新增「多微信账号合并扫描」——自动探测电脑上所有微信文件根目录（新版 xwechat_files 与旧版
          WeChat Files 可同时存在），合并扫描并在文件清单中标注每个文件属于哪个账号；
          新增「图片内嵌缩略图预览」——用 Pillow 解码，选中图片即在清单下方显示缩略图，双击可看大图（支持 jpg）。
- v1.16.0：macOS 初步移植——平台抽象（回收站 mac 走废纸篓 / Linux 明确跳过 / 打开方式三平台分派，
           Windows 侧删除失败不再静默永久删除）；新增 macOS 微信沙盒目录探测与账号文件收集
          （Message/MessageTemp 类型目录），多版本/多账号合并扫描自动生效；Windows 行为不变。
- v1.17.0：多语言（简体中文 / English）。界面、日志、弹窗、输出目录名与整理清单一概走语言包；
           顶部横幅新增语言下拉，切换后立即重建界面（无需重启）；首次启动按系统语言自动选择，
           之后记住用户选择。内部标识（类别 / 整理方式 / 时间 / 大小）全部改为 ASCII key，
           旧版本配置里保存的中文值会自动迁移。
- v1.18.0：新增「文档管理」页（与整理向导并列）——红白对开侧栏、巨字统计、四色分类方块、
           已整理/待归类双页签、搜索筛选、列排序、分页（默认 30 条）、跨页多选批量打开/定位/复制/删除、
           扫描归类与归类目录迁移；操作按钮上移高亮、可点击元素手型光标；管理页支持中英双语，
           与向导共用语言包与配置。仓库同时附带 web-manager/（零依赖本地 Web 管理器）。
- v1.19.0：桌面桥接——顶部横幅与管理页侧栏新增「打开完整管理器」按钮，一键启动
           随包 Web 管理器（全文检索/加密保险箱/备份/空间分析/归档规则）并在浏览器打开。
           单 exe 双入口：--web-server 参数在 GUI 依赖导入前分流，以独立子进程起 Web 服务；
           web-manager/ 目录随 PyInstaller --add-data 打进 exe。
- v1.20.0：随包 Web 管理器同步至 v2.12.15（回环服务标准库类引用与响应头写出动态解析、
           sessionStorage + X-Session-Token 会话口径等安全加固），GUI 功能本身无变化。
- v1.22.0：随包 Web 管理器同步至当前主线（P1-1 可选增量游标、P1-2 报销交付包升级、
           P1-3 可携带归档与 SHA-256 完整性校验、P1-4 离线文档库索引页与默认关闭的 OCR 侧车）。
- v1.22.0：随包 Web 管理器同步 P2-3「检索即报销」（内容检索结果关联发票台账、
           按事项勾选、一键导出 A4 打印 HTML/CSV 报销清单与直接从检索结果打包报销），
           GUI 新增 source_dir.py 自动探测其他固定盘并记住上次手动选过的目录；
           622 例全量测试通过，APP_VERSION 升至 1.22.0。
- v1.23.0：随包 Web 管理器同步事项模板三刀（报销事项口径存取/命中计算/套用预览、
           套用结果页校验条与例外放行留痕、导出注入提交口径与输出偏好）与月度封账
           （月度盘点、一键封账、解封留痕、封账守卫与 A4 月结汇总导出），并纳入
           P1/P2/P3 三级安全加固（CSRF 常量时间比较、请求体 32MB 上限、封账守卫
           大小写归一、内嵌脚本 JSON 转义、POST 兜底文案收敛、预览 Range 白名单、
           危险确认令牌总量上限 64）；665 例全量测试通过，APP_VERSION 升至 1.23.0。
- v1.24.0：随包 Web 管理器同步 PDF 三档增强——P1 报销包一键合并 PDF（pdfout 纯标准库
           原生生成：中文字体子集化 Type0/Identity-H 嵌入、原件页级合并、加密/超限降级），
           P2 PDF 元数据提取（页数/标题/作者/创建时间）、扫描件可解释标记与检索标题加权，
           P3 扫描版 PDF OCR 兜底（选装渲染器 fitz/pypdfium2 光栅化 + ocr_image 识别，
           无渲染器回退 P2 标记现状）；713 例全量测试通过，APP_VERSION 升至 1.24.0。
- v1.25.0：随包 Web 管理器同步 P2 四件套——源-副本腾空间向导（归档台账 sha256 对照、
           一次性高危确认与系统回收站清理）、官方导出发送人映射 CSV 导入（仅作可解释线索）、
           PDF 引擎状态/降级原因与逐页只读复核、账单/合同到期提醒与项目自定义视图；
           基线词条外移 v2strings.py，760 例全量测试，APP_VERSION 升至 1.25.0。
- v1.25.1：修复 `--web-server --port` 失效（P0）——桥接与 Web 服务统一解析
           `--host/--port` 及 `WFOM_HOST/WFOM_PORT`，仅允许回环地址，监听、探测、
           启动子进程与引导 URL 全部跟随自定义端口；770 例全量测试（零跳过）。
- v1.25.2：修复带 `?token=` 引导访问首页时前端整段 JS 语法错误（P0）——
           `__SESSIONJS__` 注入与 `var I18N` 声明解耦，模板与两种注入结果
           均通过 JS 语法校验；769 例全量测试。
- v1.25.3：补齐 PDF 渲染器（PyMuPDF）并修正引擎状态 `no_ocr` 误报；
           770 例全量测试（零跳过）。
- v1.25.4：P0 收口——`_service_already_running()` 改以 `/api/health` 服务指纹
           判定，区分端口被其他程序占用与本服务已运行；占用时给出换端口诊断且
           不覆写会话令牌；`web_bridge.launch()` 捕获子进程输出并提前报失败；
           778 例全量测试（零跳过）。
- v1.25.5：`pdfocr.py` 优先导入 `pymupdf`、老版本回退 `fitz`，消除 PyMuPDF 2.x
           的 `import fitz` 弃用警告；780 例全量测试（零跳过）。
- v1.25.6：细化前端请求失败提示——区分服务未运行、会话过期/服务重启与访问
           被拒绝，附可操作刷新指引并延长提示展示；783 例全量测试（零跳过）。
- v1.25.7：随包 Web 管理器交付物增强——报销打印页换白皮书风主题（借鉴 huashu-md-html
           report 主题 token，零外链、保留 A4 打印规则），报销包新增可选「报销事项汇总.docx」
           （纯标准库 zipfile + OOXML 生成可编辑 Word，零第三方依赖，默认不勾选）；
           788 例全量测试（782 通过 / 6 例可选依赖降级跳过，零失败/零错误）。
- v1.25.8：升版自动打包口径扩展至 exe + 一体版/Web-only 两版 wheel（build_wheel.py
           新增 all 目标，post-commit 在 APP_VERSION 变更时一并构建并核验）；清理 dist
           内旧版本副本，仅保留当前版交付物；GUI 与随包 Web 管理器功能较 1.25.7 无变化。
"""
import os
import re
import sys
import time
import json
import shutil
import subprocess
import threading
import unicodedata
import urllib.request
from datetime import datetime

import i18n
import source_dir
import web_bridge

# v2.9 单 exe 双入口：--web-server 由桥接子进程调用。必须在导入任何 GUI
# 依赖（manager_ui / tkinter）之前分流——Web 服务是纯标准库，不该依赖 tkinter。
if __name__ == "__main__" and "--web-server" in sys.argv:
    try:
        web_bridge.run_web_server()
    except Exception as e:
        sys.stderr.write("web server error: %r\n" % (e,))
        sys.exit(1)
    sys.exit(0)

# 当前版本与更新检查仓库（公开 Release）
APP_VERSION = "1.25.8"
UPDATE_REPO = "oracis/wechat-file-organizer-gui"

# 平台标识：win / mac / linux（macOS 微信沙盒目录、废纸篓调用等据此分派）
PLATFORM = "mac" if sys.platform == "darwin" else (
    "win" if os.name == "nt" else "linux")

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, scrolledtext, Menu
except ImportError:
    sys.exit(i18n.t("tk_missing"))

# manager_ui 必须在 tkinter 守卫之后导入：它顶层定义 class ManagerFrame(tk.Frame)，
# 无 Tk 解释器时若先导入会抛 AttributeError（tk=None）而不是给出 tk_missing 提示。
import manager_ui
from i18n import t

MB = 1024 * 1024

# 用户设置持久化文件（含上次手动选过的微信文件夹）
CONFIG_PATH = source_dir.DEFAULT_CONFIG_PATH

# 分类规则：内部 key -> 扩展名（显示名由 i18n.cat_name 提供，不随语言变化）
CATEGORIES = {
    "documents": ["pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt",
                  "md", "csv", "rtf", "wps", "ofd", "pages", "key", "numbers",
                  "epub", "mobi"],
    "images":   ["png", "jpg", "jpeg", "gif", "bmp", "webp", "heic", "tiff",
                 "tif", "svg"],
    "archives": ["zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz", "zst"],
    "videos":   ["mp4", "mov", "avi", "mkv", "wmv", "flv", "webm", "m4v"],
    "audio":    ["mp3", "wav", "m4a", "aac", "flac", "ogg", "wma"],
    "others":   [],
    "encrypted": [],  # 由扫描逻辑单独收集（微信收藏/附件，被微信私有加密）
}
# 微信加密文件的类别 key（第 7 类），复制后可能无法直接打开
ENCRYPTED_CAT = "encrypted"
OTHER_CAT = "others"
EXT_TO_CAT = {}
for _cat, _exts in CATEGORIES.items():
    for _e in _exts:
        EXT_TO_CAT[_e] = _cat

# 整理方式 / 时间范围 / 大小筛选：一律用 ASCII key，显示名由 i18n 提供
SCHEME_KEYS = list(i18n.SCHEME_KEYS)
TIME_RANGE_KEYS = list(i18n.TIME_KEYS)
SIZE_FILTER_KEYS = list(i18n.SIZE_KEYS)


def read_config():
    """读取用户设置文件；不存在/损坏时返回 {}。"""
    return source_dir.read_config(CONFIG_PATH)

# 常见图片格式：优先用 Pillow 解码（支持 jpg/jpeg/webp），
# Pillow 不可用时回退到 Tk PhotoImage（仅支持 png/gif/bmp/ppm）。
IMAGE_PREVIEW_EXTS = {
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico",
}
# Tk PhotoImage 原生支持的格式（无 Pillow 时的降级范围）
TK_NATIVE_IMAGE_EXTS = {".png", ".gif", ".bmp", ".tif", ".tiff", ".ppm", ".pgm"}

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except Exception:      # 未安装 Pillow 时不影响主流程，仅缩略图/大图预览降级
    Image = ImageTk = None
    PIL_AVAILABLE = False

# 缩略图缓存上限（避免大目录选中浏览时内存持续增长）
THUMB_CACHE_MAX = 24
# 超过此大小的图片不再生成缩略图（防止大图解码卡顿）
THUMB_MAX_BYTES = 40 * 1024 * 1024

MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")

# 兼容模式（递归扫描）时跳过的微信系统/缓存目录
SYSTEM_DIRS = {
    "all_users", "db_storage", "apm_record", "business", "resource",
    "cache", "backup", "temp", "tmp", "logs", "log", "config", "mmkv",
    "thumb", "thumbs", ".thumbnails", "favorite", "emoticon", "sns",
    "xweb", "xeditor", "migrate", "InputTemp", "MsgAttach",
}

# 兼容模式时跳过的微信内部文件扩展名（非用户主动保存的文件）
SKIP_EXTS = {
    ".dat", ".db", ".db-wal", ".db-shm", ".mmkv", ".crc", ".kvdb",
    ".kvdb-wal", ".kvdb-shm", ".ini", ".lock", ".tmp", ".temp", ".bak",
    ".shm", ".wal", ".sqlite", ".sqlitedb",
}

# macOS 微信沙盒中，MessageTemp 下用户文件的类型子目录（其余视为系统/中间目录过滤）
MAC_FILE_SUBDIRS = {"File", "Image", "Video", "Audio"}


def trash_label():
    """删除操作在本平台上的叫法（回收站 / 废纸篓 / Recycle Bin / Trash）。"""
    return i18n.trash_label(PLATFORM)


def open_in_system(path):
    """用系统默认程序打开文件或文件夹，跨平台分派。"""
    path = os.path.normpath(path)
    if PLATFORM == "mac":
        subprocess.Popen(["open", path])
    elif PLATFORM == "linux":
        subprocess.Popen(["xdg-open", path])
    else:
        os.startfile(path)


def reveal_in_system(path):
    """在系统文件管理器中定位并选中文件，跨平台分派。"""
    path = os.path.normpath(path)
    if PLATFORM == "mac":
        subprocess.Popen(["open", "-R", path])
    elif PLATFORM == "linux":
        subprocess.Popen(["xdg-open", os.path.dirname(path)])
    else:
        subprocess.Popen(["explorer", "/select,", path])


# ---------- 中文宽度对齐 ----------
def wlen(s):
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in str(s))


def wpad(s, width, fill=" "):
    s = str(s)
    return s + fill * max(0, width - wlen(s))


def human(n):
    if n >= 1024 ** 3:
        return "%.1f GB" % (n / 1024 ** 3)
    if n >= MB:
        return "%.1f MB" % (n / MB)
    if n >= 1024:
        return "%.1f KB" % (n / 1024)
    return "%d B" % n


def cat_of(path):
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    return EXT_TO_CAT.get(ext, OTHER_CAT)


def month_of(path):
    parent = os.path.basename(os.path.dirname(path))
    m = MONTH_RE.match(parent)
    if m:
        return "%s-%s" % (m.group(1), m.group(2))
    try:
        t = os.path.getmtime(path)
        return datetime.fromtimestamp(t).strftime("%Y-%m")
    except OSError:
        return i18n.t("unknown")


def sha256_of(p, chunk=1 << 20):
    import hashlib
    h = hashlib.sha256()
    try:
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(chunk), b""):
                h.update(b)
    except OSError:
        return "ERR"
    return h.hexdigest()


def send_to_recycle_bin(paths):
    """把文件/目录移入系统回收站（可恢复），跨平台。

    返回 (ok, failures)，failures 为 (path, reason) 列表。
    - Windows: SHFileOperationW 移入回收站；
    - macOS:   osascript 调 Finder delete 移入废纸篓；
    - Linux:   不支持，直接返回失败（绝不永久删除）。
    原则：任何平台删除失败都只计入 failures，绝不静默回退为永久删除。
    注意：默认不弹系统确认框，由调用方负责二次确认。
    """
    paths = [p for p in paths if p and os.path.exists(p)]
    if not paths:
        return 0, []

    # ---- Linux：不支持移入废纸篓，跳过而非删除 ----
    if PLATFORM == "linux":
        return 0, [(p, i18n.t("trash.linux_skip") % trash_label())
                   for p in paths]

    # ---- macOS：osascript 调 Finder delete ----
    if PLATFORM == "mac":
        def esc(s):
            # AppleScript 字符串内转义反斜杠与双引号
            return s.replace("\\", "\\\\").replace('"', '\\"')

        def run_osa(script):
            try:
                r = subprocess.run(["osascript", "-e", script],
                                   capture_output=True, text=True)
                return r.returncode == 0, (r.stderr or r.stdout).strip()
            except Exception as e:      # osascript 不存在等
                return False, str(e)

        # 一次多选批量删除（跨卷/同名冲突由 Finder 处理），失败再逐条定位
        items = ", ".join('POSIX file "%s"' % esc(p) for p in paths)
        ok_all, err = run_osa(
            'tell application "Finder" to delete {%s}' % items)
        if ok_all:
            return len(paths), []
        ok = 0
        failures = []
        for p in paths:
            ok_one, err_one = run_osa(
                'tell application "Finder" to delete POSIX file "%s"' % esc(p))
            if ok_one:
                ok += 1
            else:
                failures.append((p, i18n.t("trash.mac_fail")
                                 % (trash_label(), err_one[:200])))
        return ok, failures

    # ---- Windows：SHFileOperationW ----
    import ctypes
    from ctypes import wintypes
    try:
        shell32 = ctypes.windll.shell32
    except Exception:
        # 无法调用 Shell API：绝不永久删除，一律报失败由用户处理
        return 0, [(p, i18n.t("trash.win_unavailable") % trash_label())
                   for p in paths]

    class SHFILEOPSTRUCT(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.UINT),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 3
    FOF_ALLOWUNDO = 0x40          # 移入回收站（可恢复）
    FOF_NOCONFIRMATION = 0x10     # 不弹系统确认框
    FOF_NOERRORUI = 0x0400
    FOF_SILENT = 0x0004

    from_str = "\0".join(paths) + "\0\0"
    op = SHFILEOPSTRUCT()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = from_str
    op.pTo = None
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT
    rc = shell32.SHFileOperationW(ctypes.byref(op))
    if rc == 0 and not op.fAnyOperationsAborted:
        return len(paths), []
    # 部分失败：统计仍未删除的
    failures = [(p, i18n.t("trash.still_exists") % rc)
                for p in paths if os.path.exists(p)]
    return len(paths) - len(failures), failures


# ---------- 路径发现 ----------
def find_wechat_files_dir():
    """自动探测微信文件目录，兼容传统与新版/自定义结构。

    优先级：环境变量 WECHAT_FILES_DIR > 上次手动选过的目录 > macOS 沙盒 >
    常见固定目录（家目录与其他固定盘）> ~/Documents 特征目录扫描。
    返回最浅的『微信根目录』，供 GUI 直接填入源目录框；扫描时会自动启用兼容模式。
    """
    # 1. 显式环境变量（最高优先级）
    env = os.environ.get("WECHAT_FILES_DIR")
    if env and os.path.isdir(env):
        return os.path.normpath(env)
    # 2. 上次点「换个文件夹」手动选过的目录（仍存在时优先）
    last = source_dir.load_last_source_dir(CONFIG_PATH)
    if last:
        return last
    # 3. macOS：微信沙盒容器（取最新版本下的账号目录）
    if PLATFORM == "mac":
        roots = _mac_wechat_roots()
        if roots:
            return roots[0]
    # 4. 固定候选与有限深度特征扫描
    return source_dir.find_wechat_files_dir(CONFIG_PATH, use_memory=False)


def _is_account_dir(d):
    """是否为单个微信账号目录（含该平台微信的账号特征子目录）。

    Windows 认 msg / FileStorage；macOS 认沙盒结构里的 Message。
    """
    if PLATFORM == "mac":
        return os.path.isdir(os.path.join(d, "Message"))
    return (os.path.isdir(os.path.join(d, "msg"))
            or os.path.isdir(os.path.join(d, "FileStorage")))


def _scan_for_wechat_all(root, max_depth=4, limit=8):
    """在 root 下有限深度搜索所有微信文件根目录。

    命中含 FileStorage/msg 的账号目录后，取其父目录作为『微信文件根目录』。
    """
    found = []
    if not os.path.isdir(root):
        return found
    root = os.path.normpath(root)
    try:
        for dirpath, dirnames, _ in os.walk(root):
            depth = dirpath[len(root):].count(os.sep)
            if depth > max_depth:
                dirnames[:] = []
                continue
            if "FileStorage" in dirnames or "msg" in dirnames:
                p = os.path.dirname(dirpath) or dirpath
                if p not in found:
                    found.append(p)
                if len(found) >= limit:
                    break
    except OSError:
        pass
    return found


def _mac_wechat_roots():
    """返回 macOS 微信沙盒『账号目录』列表（含 Message 特征，按版本号倒序）。

    路径：~/Library/Containers/com.tencent.xinWeChat/Data/Library/Application
          Support/com.tencent.xinWeChat/<版本号>/<账号哈希>
    版本目录可能多个（历史版本残留），只认含 Message 的账号目录；非 mac 或
    目录不存在时返回 []。
    """
    if PLATFORM != "mac":
        return []
    base = os.path.expanduser(
        "~/Library/Containers/com.tencent.xinWeChat/Data/Library/"
        "Application Support/com.tencent.xinWeChat")
    if not os.path.isdir(base):
        return []
    roots = []
    try:
        # 版本号目录：倒序保证新版本排前
        for ver in sorted(os.listdir(base), reverse=True):
            vdir = os.path.join(base, ver)
            if not os.path.isdir(vdir):
                continue
            for acct in os.listdir(vdir):
                d = os.path.join(vdir, acct)
                if os.path.isdir(d) and os.path.isdir(os.path.join(d, "Message")):
                    if d not in roots:
                        roots.append(d)
    except OSError:
        pass
    return roots


def find_all_wechat_dirs():
    """探测电脑上所有微信文件根目录。

    一台机器可能同时存在多个（新版 xwechat_files、旧版 WeChat Files、
    自定义路径等）。返回去重后的列表，保持优先级顺序。
    """
    out = []

    def add(p):
        if not p or not os.path.isdir(p):
            return
        p = os.path.normpath(p)
        low = p.lower()
        if all(low != x.lower() for x in out):
            out.append(p)

    env = os.environ.get("WECHAT_FILES_DIR")
    if env:
        add(env)
    if PLATFORM == "mac":
        # macOS：多个版本/多个账号哈希并存的沙盒账号目录
        for d in _mac_wechat_roots():
            add(d)
        return out
    home = os.path.expanduser("~")
    for name in ("WeChat Files", "Weixin Files", "xwechat_files"):
        add(os.path.join(home, "Documents", name))
        add(os.path.join(home, name))
    for p in _scan_for_wechat_all(os.path.join(home, "Documents"),
                                  max_depth=4):
        add(p)
    return out


def discover_account_dirs(root):
    """返回 root 下的微信账号目录列表（新旧结构均可）。

    macOS 语义：沙盒层级深（容器/Data/Library/Application Support/
    com.tencent.xinWeChat/<版本>/<账号哈希>），BFS 下探最多 6 层找齐所有
    含 Message 特征的账号目录；Windows 语义：根下账号目录一层，root 本身是
    账号时直接返回。
    """
    if not root or not os.path.isdir(root):
        return []
    root = os.path.normpath(root)
    if _is_account_dir(root):
        return [root]
    accounts = []
    if PLATFORM == "mac":
        from collections import deque
        q = deque([(root, 0)])
        seen = set()
        while q:
            d, depth = q.popleft()
            if d in seen:
                continue
            seen.add(d)
            if _is_account_dir(d):
                if d not in accounts:
                    accounts.append(d)
                continue                # 账号目录内不再下探
            if depth >= 6:
                continue
            try:
                for name in sorted(os.listdir(d)):
                    dd = os.path.join(d, name)
                    if os.path.isdir(dd):
                        q.append((dd, depth + 1))
            except OSError:
                pass
        return accounts
    try:
        for name in sorted(os.listdir(root)):
            d = os.path.join(root, name)
            if os.path.isdir(d) and _is_account_dir(d) and d not in accounts:
                accounts.append(d)
    except OSError:
        pass
    return accounts


def account_label_of(path, root):
    """判断文件属于哪个微信账号，返回账号目录名（用于清单展示）。"""
    r = os.path.normpath(root)
    p = os.path.normpath(path)
    if _is_account_dir(r):
        return os.path.basename(r)
    if p.lower().startswith(r.lower() + os.sep):
        parts = os.path.relpath(p, r).split(os.sep)
        if len(parts) > 1:
            return parts[0]
    return os.path.basename(r)


def default_output_dir():
    """默认输出目录：桌面下的『微信文件整理 / WeChat Files Organized』，普通用户最容易找到。"""
    name = i18n.t("output.folder")
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if os.path.isdir(desktop):
        return os.path.join(desktop, name)
    return os.path.join(os.path.expanduser("~"), "Documents", name)


def discover_accounts(root):
    """返回所有『用户接收文件目录』（每个账户存放收到文件的地方）。

    兼容两种微信结构：
      - 旧版微信: <root>/<wxid>/FileStorage     （文件在 FileStorage/File 下）
      - 新版微信: <root>/<账户>/msg/file         （如 xwechat_files/oracis_dfa0/msg/file）
      - 精简结构: <root>/File 直接存在
    """
    if os.path.basename(root).lower() == "filestorage":
        return [root]
    targets = []
    if not os.path.isdir(root):
        return targets
    # 直接就是 File 目录（如旧版 FileStorage/File 被整体选中）
    if os.path.isdir(os.path.join(root, "File")):
        targets.append(root)
        return targets
    # 直接就是账户目录本身（用户手动选中 <账户> 而非更上层）
    mf_self = os.path.join(root, "msg", "file")
    if os.path.isdir(mf_self):
        targets.append(mf_self)
    fs_self = os.path.join(root, "FileStorage")
    if os.path.isdir(fs_self):
        targets.append(fs_self)
    # 遍历账户子目录，识别旧版 FileStorage 与 新版 msg/file
    for name in os.listdir(root):
        d = os.path.join(root, name)
        if not os.path.isdir(d):
            continue
        fs = os.path.join(d, "FileStorage")
        if os.path.isdir(fs):
            targets.append(fs)
        mf = os.path.join(d, "msg", "file")
        if os.path.isdir(mf):
            targets.append(mf)
    return targets


def recursive_collect(root):
    """兼容模式：递归扫描整个目录，跳过微信系统目录与内部文件。"""
    files = []
    seen = set()
    for dirpath, dirnames, fnames in os.walk(root):
        # 过滤系统目录（不区分大小写）
        dirnames[:] = [d for d in dirnames
                       if d.lower() not in SYSTEM_DIRS and not d.startswith(".")]
        for fn in fnames:
            ext = os.path.splitext(fn)[1].lower()
            if ext in SKIP_EXTS:
                continue
            p = os.path.join(dirpath, fn)
            if p in seen:
                continue
            seen.add(p)
            files.append(p)
    return files


def collect_mac_files(acct_dir, include_media=False):
    """收集 macOS 微信账号目录下 MessageTemp 中的用户文件。

    mac 结构：<账号>/Message/MessageTemp/<会话>/File|Image|Video|Audio/...
    MessageTemp 下是各会话目录，会话目录内才是 File/Image/Video/Audio 类型目录。
    只收四类类型目录下的文件；散落在会话目录里的零散文件（多为系统数据）忽略。
    include_media=False（默认）只收 File（对应 Windows『收到的文件』）；
    include_media=True 时 Image/Video/Audio 一并计入。
    """
    files = []
    msg_temp = os.path.join(acct_dir, "Message", "MessageTemp")
    if not os.path.isdir(msg_temp):
        return files
    keep = set(MAC_FILE_SUBDIRS) if include_media else {"File"}
    walked = set()

    def collect_under(p):
        # p 为类型目录：递归收集其下全部文件
        try:
            for dp, _, fnames in os.walk(p):
                for fn in fnames:
                    ext = os.path.splitext(fn)[1].lower()
                    if ext in SKIP_EXTS:
                        continue
                    files.append(os.path.join(dp, fn))
        except OSError:
            pass

    def descend(d):
        # 递归下探：命中类型目录即整棵收集，否则继续向下找
        if d in walked:
            return
        walked.add(d)
        try:
            entries = sorted(os.listdir(d))
        except OSError:
            return
        for e in entries:
            p = os.path.join(d, e)
            if not os.path.isdir(p):
                continue
            if e in keep:
                collect_under(p)
            else:
                descend(p)

    descend(msg_temp)
    return files


def collect_wechat_internal(root):
    """收集微信『加密存储的内部文件』：收藏（business/favorite/data）与聊天附件
    （msg/attach/*.dat）。这些文件被微信私有加密，原文件名与内容均不可直接读取，
    复制出来通常无法直接打开；本工具仅将它们列出/备份，不做解密。

    返回文件路径列表。macOS 微信不采用该结构，直接返回空。
    """
    result = []
    if PLATFORM == "mac":
        return result
    if not os.path.isdir(root):
        return result

    def scan_account(acct):
        # 微信收藏：business/favorite/data/<hash>/<hash>（无扩展名，加密）
        fav = os.path.join(acct, "business", "favorite", "data")
        if os.path.isdir(fav):
            for dp, _, fns in os.walk(fav):
                for fn in fns:
                    ext = os.path.splitext(fn)[1].lower()
                    if ext in (".db", ".db-wal", ".db-shm", ".sqlite"):
                        continue
                    result.append(os.path.join(dp, fn))
        # 聊天附件：msg/attach/**/*.dat（加密图片/视频）
        att = os.path.join(acct, "msg", "attach")
        if os.path.isdir(att):
            for dp, _, fns in os.walk(att):
                for fn in fns:
                    if fn.lower().endswith(".dat"):
                        result.append(os.path.join(dp, fn))

    # root 可能是顶层（含多个账户），也可能是单个账户目录
    if (os.path.isdir(os.path.join(root, "business", "favorite", "data"))
            or os.path.isdir(os.path.join(root, "msg", "attach"))):
        scan_account(root)
    else:
        try:
            for name in os.listdir(root):
                d = os.path.join(root, name)
                if os.path.isdir(d):
                    scan_account(d)
        except OSError:
            pass
    return result


def collect_sources(root, include_media=False, scan_all=False, recursive=False):
    if recursive:
        files = recursive_collect(root)
        if not include_media:
            files = [f for f in files
                     if os.path.splitext(f)[1].lower() != ".dat"]
        return files
    if PLATFORM == "mac":
        # mac：MessageTemp/<会话>/File|Image|Video|Audio 专用收集路径；
        # scan_all 在 mac 上等效于 include_media（媒体一并计入）
        out = []
        for acct in (discover_account_dirs(root) or [root]):
            out += collect_mac_files(acct, include_media or scan_all)
        return out
    files = []
    seen = set()
    targets = discover_accounts(root)
    if not targets:
        # 兜底：所选目录无法匹配已知微信结构时，直接扫描该目录本身
        # （仍会套用 SKIP_EXTS，跳过微信系统与缓存文件）
        targets = [root]
    for target in targets:
        # target 可能是旧版 FileStorage 目录，或新版 msg/file 目录
        dirs_to_walk = []
        if os.path.basename(target).lower() == "filestorage":
            file_dir = os.path.join(target, "File")
            if os.path.isdir(file_dir):
                dirs_to_walk.append(file_dir)
            if scan_all:
                for sub in ("Image", "Video", "Voice", "Attachment",
                            "CustomEmotion", "Fav"):
                    sd = os.path.join(target, sub)
                    if os.path.isdir(sd):
                        dirs_to_walk.append(sd)
        else:
            # 新版结构：msg/file 直接就是文件根目录
            dirs_to_walk.append(target)
        for t in dirs_to_walk:
            for dirpath, _, fnames in os.walk(t):
                for fn in fnames:
                    ext = os.path.splitext(fn)[1].lower()
                    if ext in SKIP_EXTS:
                        continue
                    if not include_media and ext == ".dat":
                        continue
                    p = os.path.join(dirpath, fn)
                    if p in seen:
                        continue
                    seen.add(p)
                    files.append(p)
    return files


def preset_rel(key, cat, month, fname):
    """按整理方式算出相对路径；文件夹名用当前语言的类别名。"""
    year = month.split("-")[0] if "-" in month else i18n.t("unknown")
    cat_name = i18n.cat_name(cat)
    if key == "type":
        parts = [cat_name]
    elif key == "month":
        parts = [month]
    elif key == "year":
        parts = [year]
    elif key == "type-month":
        parts = [cat_name, month]
    elif key == "type-year":
        parts = [cat_name, year]
    elif key == "year-month":
        parts = [year, month]
    elif key == "type-year-month":
        parts = [cat_name, year, month]
    else:
        parts = [cat_name]
    return os.path.join(*parts, fname)


def dest_path(dest_root, rel, used):
    """根据相对路径 rel（含文件名）计算去重后的目标路径。"""
    if not rel:
        rel = os.path.basename(rel) or "file"
    base, ext = os.path.splitext(os.path.basename(rel))
    cand = rel
    i = 1
    while os.path.join(dest_root, cand) in used or os.path.exists(os.path.join(dest_root, cand)):
        d = os.path.dirname(rel)
        cand = os.path.join(d, "%s_%d%s" % (base, i, ext))
        i += 1
    used.add(os.path.join(dest_root, cand))
    return os.path.join(dest_root, cand)


# ---------- 图形界面 ----------
class OrganizerApp:
    def __init__(self, master):
        self.master = master
        master.geometry("1280x820")
        master.minsize(1100, 680)

        self.records = []
        self.file_list = []          # 原始文件记录（与 tree_files 行一一对应）
        self.output_list = []        # 归类副本记录（与 tree_outputs 行一一对应）
        self.copy_map = {}           # 归类后 src -> dst 映射
        self.has_organized = False

        # 语言：用户上次选择 > 按系统语言自动探测。
        # 必须在任何界面文案（含默认整理方式/筛选的显示名）生成之前确定。
        self._cfg = read_config()
        self.lang_code = self._cfg.get("lang") or i18n.detect_lang()
        i18n.set_lang(self.lang_code)
        self.lang_var = tk.StringVar(value=i18n.LANG_NAMES[i18n.get_lang()])
        master.title(i18n.t("app_title"))

        self.source_dir = tk.StringVar()
        self.dest_dir = tk.StringVar()
        self.scheme = tk.StringVar(value=i18n.scheme_label("type"))
        self.dedupe = tk.BooleanVar(value=False)
        # 新版微信多用 xwechat_files 自定义结构，默认直接扫描整个文件夹更省心
        self.deep_scan = tk.BooleanVar(value=True)
        # 多微信账号合并扫描：默认开启，把电脑上探测到的其他微信根目录一起扫描
        self.merge_accounts = tk.BooleanVar(value=True)
        # 本次扫描实际覆盖的微信根目录列表
        self.roots = []
        # 缩略图缓存 {(path, mtime, size): PhotoImage} 与当前展示图（防止被回收）
        self._thumb_cache = {}
        self._thumb_image = None
        self.time_range = tk.StringVar(value=i18n.time_label("all"))
        self.date_from = tk.StringVar()
        self.date_to = tk.StringVar()
        self.size_filter = tk.StringVar(value=i18n.size_label("all"))
        self.min_mb = tk.StringVar()
        self.scanning = False

        # 分类勾选（默认全勾）
        self.cat_enabled = {c: tk.BooleanVar(value=True) for c in CATEGORIES}
        # 一键归档+清理：整理后是否自动清理微信原始文件（回收站）
        self.clean_after = tk.BooleanVar(value=False)
        # 最近一次扫描命中的微信账号列表（用于多账号提示与重建界面后恢复）
        self._accounts = []
        # 切换语言时重建界面：为 True 表示本次 _build_ui 是重建，不重复自动扫描
        self._rebuilding = False

        # 加载上次使用的设置（源目录优先恢复上次手动选过的目录，见 source_dir.py）
        self._load_config()

        # 微信加密文件默认不勾选（复制后可能无法直接打开）
        if ENCRYPTED_CAT in self.cat_enabled:
            self.cat_enabled[ENCRYPTED_CAT].set(False)
        # 勾选「微信加密文件」时是否已弹过说明（本次运行只提示一次）
        self._enc_warned = False

        detected = find_wechat_files_dir() or ""
        self.source_dir.set(detected)
        if not self.dest_dir.get().strip():
            self.dest_dir.set(default_output_dir())

        # ===== 顶层双视图：整理向导 / 文档管理 =====
        self.views = ttk.Notebook(master)
        self.views.pack(fill="both", expand=True)
        self.wizard = tk.Frame(self.views)       # 原三步向导挂这里
        self.manager_host = tk.Frame(self.views)  # Web 管理页移植版挂这里
        self.views.add(self.wizard, text=i18n.t("view.wizard"))
        self.views.add(self.manager_host, text=i18n.t("view.manager"))

        self._build_ui()
        self._build_manager()
        # 切回向导页时刷新其目录显示；切回管理页时刷新文件列表
        self.views.bind("<<NotebookTabChanged>>", self._on_view_changed)

    # ---------- 双视图 ----------
    def _build_manager(self):
        """实例化文档管理页（Tkinter 原生重画 Web 管理页）。"""
        self.manager = manager_ui.ManagerFrame(
            self.manager_host, lang=i18n.get_lang(),
            get_dest=lambda: self.dest_dir.get().strip() or default_output_dir(),
            set_dest=self._manager_set_dest,
            recycle=lambda paths: send_to_recycle_bin(paths),
            open_path=open_in_system,
            reveal_path=reveal_in_system,
            save_config=self._save_config,
            open_web=self.open_full_manager)

    def _manager_set_dest(self, new_path):
        """管理页迁移归类目录后，同步主程序设置并持久化。"""
        self.dest_dir.set(new_path)
        self._cfg["dest_dir"] = new_path

    def _on_view_changed(self, event=None):
        """切换页签时刷新目标页数据，保持两页对同一归类目录的视图一致。"""
        try:
            cur = self.views.index(self.views.select())
        except Exception:
            return
        if cur == 0:
            # 回到向导页：目录可能被管理页改过，刷新输出目录与预览
            self._refresh_will()
        else:
            # 回到管理页：刷新已整理列表与路径显示
            if hasattr(self, "manager"):
                self.manager.load_a()

    # ---------- 折叠区工具 ----------
    def _make_collapsible(self, parent, title, default_open=False):
        """在 parent 内创建可折叠区，返回 (container, body, title_var)。

        标题以蓝字链接样式显示，带 ▼/▶ 箭头，整行可点，明显可交互。
        title_var 可被外部修改以动态更新标题（如显示数量）。
        """
        container = ttk.Frame(parent)
        title_var = tk.StringVar(value=title)
        header_var = tk.StringVar(
            value=("▼ " if default_open else "▶ ") + title)

        # 可点击的标题按钮（看起来像一个展开/收起链接）
        head = tk.Button(
            container,
            textvariable=header_var,
            command=None,
            relief="flat",
            borderwidth=0,
            bg="#f0f0f0",
            fg="#1a73e8",
            activebackground="#f0f0f0",
            activeforeground="#1558b0",
            font=i18n.ui_font(10, "bold", "underline"),
            cursor="hand2",
            anchor="w",
            padx=4,
            pady=2,
        )
        head.pack(fill="x")

        body = ttk.Frame(container)
        if default_open:
            body.pack(fill="x", padx=(20, 0), pady=(4, 0))

        def _refresh_header(*_):
            arrow = "▼" if body.winfo_ismapped() else "▶"
            header_var.set(f"{arrow} {title_var.get()}")

        def _toggle(event=None):
            if body.winfo_ismapped():
                body.pack_forget()
                header_var.set(f"▶ {title_var.get()}")
            else:
                body.pack(fill="x", padx=(20, 0), pady=(4, 0))
                header_var.set(f"▼ {title_var.get()}")

        head.configure(command=_toggle)
        title_var.trace_add("write", _refresh_header)

        container.pack(fill="x", padx=8, pady=(4, 2))
        return container, body, title_var

    def _step_frame(self, parent, title):
        f = ttk.LabelFrame(parent, text=title)
        f.pack(fill="x", padx=14, pady=6)
        return f

    # ---------- UI 构建 ----------
    def _build_ui(self):
        # 顶部品牌横幅（标题 + 语言切换）
        header = tk.Frame(self.wizard, bg="#1a73e8")
        header.pack(fill="x", side="top")
        head_row = tk.Frame(header, bg="#1a73e8")
        head_row.pack(fill="x")
        tk.Label(head_row, text=i18n.t("app_title"), bg="#1a73e8", fg="white",
                 font=i18n.ui_font(16, "bold"), anchor="w",
                 padx=16).pack(side="left", anchor="w", pady=(10, 2))
        # v2.9 完整管理器入口（蓝色横幅上的白色高亮按钮）
        self.full_btn = tk.Button(
            head_row, text=i18n.t("btn.open_full"), command=self.open_full_manager,
            bg="#ffffff", fg="#1a73e8", font=i18n.ui_font(10, "bold"),
            relief="flat", bd=0, cursor="hand2", padx=12, pady=2,
            activebackground="#e8f0fe", activeforeground="#1a73e8")
        self.full_btn.pack(side="right", pady=(10, 2))
        self.full_btn.bind("<Enter>",
                           lambda e: self.status.set(i18n.t("btn.open_full_tip")))
        self.full_btn.bind("<Leave>",
                           lambda e: self.status.set(i18n.t("status.ready")))
        lang_box = tk.Frame(head_row, bg="#1a73e8")
        lang_box.pack(side="right", padx=14)
        tk.Label(lang_box, text=i18n.t("language") + ":", bg="#1a73e8",
                 fg="white", font=i18n.ui_font(9)).pack(side="left")
        lang_cb = ttk.Combobox(lang_box, textvariable=self.lang_var, width=10,
                               state="readonly")
        lang_cb["values"] = tuple(i18n.LANG_NAMES[c] for c in i18n.LANGS)
        lang_cb.bind("<<ComboboxSelected>>", self._on_lang_change)
        lang_cb.pack(side="left", padx=(4, 0))
        tk.Label(header,
                 text=i18n.t("app_subtitle"),
                 bg="#1a73e8", fg="white", font=i18n.ui_font(10, "bold"),
                 anchor="w", padx=16,
                 wraplength=900, justify="left").pack(anchor="w", pady=(0, 10))

        # 状态栏（底部常驻）
        self.status = tk.StringVar(value=i18n.t("status.ready"))
        ttk.Label(self.wizard, textvariable=self.status, relief="sunken",
                  anchor="w").pack(fill="x", side="bottom")

        # 可滚动内容区
        canvas = tk.Canvas(self.wizard)
        scroll = ttk.Scrollbar(self.wizard, orient="vertical",
                               command=canvas.yview)
        content = ttk.Frame(canvas)
        content.bind("<Configure>",
                     lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win_id = canvas.create_window((0, 0), window=content, anchor="nw")

        def _sync_width(_event=None):
            # 让内容区宽度始终跟随窗口（canvas）宽度，缩放窗口时内容随之拉伸
            w = canvas.winfo_width()
            if w > 1:
                canvas.itemconfigure(win_id, width=w)

        canvas.bind("<Configure>", _sync_width)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.bind("<MouseWheel>",
                    lambda e: canvas.yview_scroll(-1 * (e.delta // 120), "units"))
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        # ===== ① 选择微信文件夹 =====
        step1 = self._step_frame(content, i18n.t("step1.title"))
        row = ttk.Frame(step1)
        row.pack(fill="x", padx=8, pady=(4, 0))
        ttk.Label(row, text=i18n.t("src.label")).pack(side="left")
        ttk.Entry(row, textvariable=self.source_dir, width=70,
                  state="readonly").pack(side="left", fill="x", expand=True,
                                          padx=4)
        ttk.Button(row, text=i18n.t("src.browse"),
                   command=self.browse_source).pack(side="left", padx=4)
        self.src_hint = ttk.Label(step1, text="", foreground="#b00020")
        self.src_hint.pack(anchor="w", padx=10, pady=(2, 0))
        if not self.source_dir.get().strip():
            self.src_hint.configure(text=i18n.t("src.not_found"))
        # 多账号合并扫描提示（扫描完成后填充）
        self.acct_hint = ttk.Label(step1, text="", foreground="#1a73e8",
                                   wraplength=880, justify="left")
        self.acct_hint.pack(anchor="w", padx=10, pady=(2, 0))
        self.scan_btn = ttk.Button(step1, text=i18n.t("step1.rescan"),
                                   command=self.scan)
        self.scan_btn.pack(anchor="w", padx=8, pady=(4, 8))
        ttk.Separator(step1, orient="horizontal").pack(fill="x", padx=8, pady=2)

        # ===== ② 选择要整理的文件类型 =====
        step2 = self._step_frame(content, i18n.t("step2.title"))
        chips = ttk.Frame(step2)
        chips.pack(fill="x", padx=8, pady=6)
        for c in CATEGORIES:
            if c == ENCRYPTED_CAT:
                continue  # 微信加密文件单独一行展示，并附说明
            ttk.Checkbutton(chips, text=i18n.cat_name(c),
                            variable=self.cat_enabled[c],
                            command=self._refresh_will).pack(
                side="left", padx=6, pady=2)
        # 微信加密文件：单独一行，明确说明复制后可能无法直接打开
        enc_row = ttk.Frame(step2)
        enc_row.pack(fill="x", padx=8, pady=(2, 6))
        ttk.Checkbutton(enc_row, text=i18n.cat_name(ENCRYPTED_CAT),
                        variable=self.cat_enabled[ENCRYPTED_CAT],
                        command=self._on_encrypted_toggle).pack(side="left", padx=6)
        ttk.Label(enc_row, text=i18n.t("step2.enc_hint"),
                  foreground="#888888", font=i18n.ui_font(9),
                  wraplength=760, justify="left").pack(side="left", padx=(0, 6))

        # 高级选项（默认折叠）
        _, adv_body, _ = self._make_collapsible(
            step2, i18n.t("adv.title"), default_open=False)
        # 整理方式
        la = ttk.Frame(adv_body)
        la.pack(fill="x", padx=8, pady=4)
        ttk.Label(la, text=i18n.t("adv.scheme")).pack(side="left", padx=(0, 4))
        cb = ttk.Combobox(la, textvariable=self.scheme, width=22,
                          state="readonly")
        cb["values"] = tuple(i18n.scheme_label(k) for k in SCHEME_KEYS)
        cb.bind("<<ComboboxSelected>>", self._on_scheme_change)
        cb.pack(side="left", padx=(0, 10))
        ttk.Checkbutton(la, text=i18n.t("adv.dedupe"),
                        variable=self.dedupe).pack(side="left", padx=(4, 8))
        self.scheme_preview = ttk.Label(
            adv_body, text="", foreground="#666666", wraplength=820,
            justify="left")
        self.scheme_preview.pack(anchor="w", padx=10, pady=(0, 6))
        # 扫描范围
        lm = ttk.Frame(adv_body)
        lm.pack(fill="x", padx=8, pady=2)
        ttk.Label(lm, text=i18n.t("adv.scan_scope")).pack(side="left",
                                                          padx=(0, 4))
        ttk.Radiobutton(lm, text=i18n.t("adv.scan_received"),
                        variable=self.deep_scan, value=False,
                        command=self._on_scan_mode_change).pack(
            side="left", padx=4)
        ttk.Radiobutton(lm, text=i18n.t("adv.scan_whole"),
                        variable=self.deep_scan, value=True,
                        command=self._on_scan_mode_change).pack(
            side="left", padx=4)
        ttk.Checkbutton(lm, text=i18n.t("adv.merge"),
                        variable=self.merge_accounts,
                        command=self.scan).pack(side="left", padx=(12, 4))
        # 时间筛选
        lf = ttk.Frame(adv_body)
        lf.pack(fill="x", padx=8, pady=2)
        ttk.Label(lf, text=i18n.t("adv.time_range")).pack(side="left",
                                                          padx=(0, 4))
        cb_t = ttk.Combobox(lf, textvariable=self.time_range, width=14,
                            state="readonly")
        cb_t["values"] = tuple(i18n.time_label(k) for k in TIME_RANGE_KEYS)
        cb_t.bind("<<ComboboxSelected>>", self._on_time_range_change)
        cb_t.pack(side="left", padx=(0, 6))
        ttk.Label(lf, text=i18n.t("adv.time_from")).pack(side="left")
        self.date_from_entry = ttk.Entry(lf, textvariable=self.date_from,
                                         width=12, state="disabled")
        self.date_from_entry.pack(side="left", padx=(0, 4))
        ttk.Label(lf, text=i18n.t("adv.time_to")).pack(side="left")
        self.date_to_entry = ttk.Entry(lf, textvariable=self.date_to,
                                        width=12, state="disabled")
        self.date_to_entry.pack(side="left", padx=(0, 4))
        ttk.Label(lf, text=i18n.t("adv.time_hint")).pack(side="left")
        self._on_time_range_change()
        # 大小筛选
        ls = ttk.Frame(adv_body)
        ls.pack(fill="x", padx=8, pady=(2, 6))
        ttk.Label(ls, text=i18n.t("adv.size")).pack(side="left", padx=(0, 4))
        cb_s = ttk.Combobox(ls, textvariable=self.size_filter, width=14,
                            state="readonly")
        cb_s["values"] = tuple(i18n.size_label(k) for k in SIZE_FILTER_KEYS)
        cb_s.bind("<<ComboboxSelected>>", self._on_size_filter_change)
        cb_s.pack(side="left", padx=(0, 6))
        ttk.Label(ls, text=i18n.t("adv.size_min")).pack(side="left")
        self.min_mb_entry = ttk.Entry(ls, textvariable=self.min_mb,
                                      width=12, state="disabled")
        self.min_mb_entry.pack(side="left", padx=(0, 4))
        ttk.Label(ls, text=i18n.t("adv.size_hint")).pack(side="left")
        self._on_size_filter_change()

        # ===== ③ 预览并整理 =====
        step3 = self._step_frame(content, i18n.t("step3.title"))
        self.preview_var = tk.StringVar(value=i18n.t("preview.empty"))
        tk.Label(step3, textvariable=self.preview_var,
                 font=i18n.ui_font(11, "bold"),
                 fg="#1a73e8").pack(anchor="w", padx=10, pady=(6, 2))

        # 文件清单（默认折叠）
        _, file_body, self.file_list_title = self._make_collapsible(
            step3, i18n.t("files.title"), default_open=False)
        self.file_notebook = ttk.Notebook(file_body)
        self.file_notebook.pack(fill="both", expand=True, padx=10, pady=6)

        # 原始文件页
        f_orig = ttk.Frame(self.file_notebook)
        self.file_notebook.add(f_orig, text=i18n.t("tab.original"))
        fcols = ("name", "cat", "acct", "size", "mtime", "status")
        # 「微信账号」列默认隐藏，仅当扫描到多个账号时才显示
        self.tree_files = ttk.Treeview(
            f_orig, columns=fcols, show="headings", height=8,
            displaycolumns=("name", "cat", "size", "mtime", "status"))
        self.tree_files.heading("name", text=i18n.t("col.name"))
        self.tree_files.heading("cat", text=i18n.t("col.cat"))
        self.tree_files.heading("acct", text=i18n.t("col.acct"))
        self.tree_files.heading("size", text=i18n.t("col.size"))
        self.tree_files.heading("mtime", text=i18n.t("col.mtime"))
        self.tree_files.heading("status", text=i18n.t("col.status"))
        self.tree_files.column("name", width=260)
        self.tree_files.column("cat", width=90)
        self.tree_files.column("acct", width=120)
        self.tree_files.column("size", width=90)
        self.tree_files.column("mtime", width=120)
        self.tree_files.column("status", width=90)
        vsb = ttk.Scrollbar(f_orig, orient="vertical",
                            command=self.tree_files.yview)
        self.tree_files.configure(yscrollcommand=vsb.set)
        self.tree_files.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # 归类副本页
        f_out = ttk.Frame(self.file_notebook)
        self.file_notebook.add(f_out, text=i18n.t("tab.copies"))
        ocols = ("name", "cat", "size", "mtime", "src")
        self.tree_outputs = ttk.Treeview(f_out, columns=ocols, show="headings",
                                         height=8)
        self.tree_outputs.heading("name", text=i18n.t("col.name"))
        self.tree_outputs.heading("cat", text=i18n.t("col.cat"))
        self.tree_outputs.heading("size", text=i18n.t("col.size"))
        self.tree_outputs.heading("mtime", text=i18n.t("col.mtime"))
        self.tree_outputs.heading("src", text=i18n.t("col.src"))
        self.tree_outputs.column("name", width=200)
        self.tree_outputs.column("cat", width=70)
        self.tree_outputs.column("size", width=90)
        self.tree_outputs.column("mtime", width=120)
        self.tree_outputs.column("src", width=260)
        vsb2 = ttk.Scrollbar(f_out, orient="vertical",
                             command=self.tree_outputs.yview)
        self.tree_outputs.configure(yscrollcommand=vsb2.set)
        self.tree_outputs.pack(side="left", fill="both", expand=True)
        vsb2.pack(side="right", fill="y")

        self.tree_files.bind("<Double-1>", self._on_file_double)
        self.tree_files.bind("<Button-3>", self._on_file_right)
        self.tree_outputs.bind("<Double-1>", self._on_file_double)
        self.tree_outputs.bind("<Button-3>", self._on_file_right)
        # 选中行即在内嵌面板显示图片缩略图
        self.tree_files.bind("<<TreeviewSelect>>", self._on_file_select)
        self.tree_outputs.bind("<<TreeviewSelect>>", self._on_file_select)
        self.file_menu = Menu(self.master, tearoff=0)

        # ===== 内嵌缩略图预览（选中图片文件即显示） =====
        thumb_box = ttk.LabelFrame(file_body, text=i18n.t("thumb.title"))
        thumb_box.pack(fill="x", padx=10, pady=(0, 8))
        inner = ttk.Frame(thumb_box)
        inner.pack(fill="x", padx=8, pady=6)
        self.thumb_label = tk.Label(inner, bg="#f7f7f7", width=30, height=8,
                                    relief="solid", borderwidth=1)
        self.thumb_label.pack(side="left", padx=(0, 10))
        self.thumb_info = tk.Label(
            inner,
            text=i18n.t("thumb.hint"),
            fg="#666666", font=i18n.ui_font(9),
            justify="left", anchor="nw", wraplength=520)
        self.thumb_info.pack(side="left", fill="both", expand=True)
        if not PIL_AVAILABLE:
            self.thumb_info.configure(text=i18n.t("thumb.no_pillow"))

        # 进度条
        self.progress = ttk.Progressbar(step3, mode="indeterminate")
        self.progress.pack(fill="x", padx=20, pady=(4, 0))

        # 大号主按钮：开始整理
        self.organize_btn = tk.Button(
            step3, text=i18n.t("organize.btn"),
            bg="#1a73e8", fg="white", activebackground="#1558b0",
            font=i18n.ui_font(12, "bold"), height=2,
            command=self.apply_organize, state="disabled")
        self.organize_btn.pack(fill="x", padx=20, pady=(6, 2))
        ttk.Checkbutton(
            step3, text=i18n.t("organize.clean_check"),
            variable=self.clean_after).pack(anchor="w", padx=24, pady=(2, 0))
        ttk.Label(step3, text=i18n.t("organize.footnote"),
                  foreground="#666666", font=i18n.ui_font(9),
                  wraplength=880, justify="left").pack(
            anchor="w", padx=22, pady=(0, 6))

        # 整理后的次要操作
        act = ttk.Frame(step3)
        act.pack(fill="x", padx=10, pady=(0, 8))
        self.open_dest_btn = ttk.Button(
            act, text=i18n.t("btn.open_dest"), command=self.open_dest_folder)
        self.open_dest_btn.pack(side="left", padx=4)
        self.clear_btn = ttk.Button(act, text=i18n.t("btn.clear"),
                                    command=self.clear_output)
        self.clear_btn.pack(side="left", padx=4)
        self.del_orig_btn = ttk.Button(
            act, text=i18n.t("btn.clean_orig"), command=self.delete_originals,
            state="disabled")
        self.del_orig_btn.pack(side="left", padx=4)
        self.update_btn = ttk.Button(
            act, text=i18n.t("btn.check_update"),
            command=lambda: self._check_update(verbose=True))
        self.update_btn.pack(side="left", padx=4)

        # 重复文件查找（腾空间）
        act2 = ttk.Frame(step3)
        act2.pack(fill="x", padx=10, pady=(0, 8))
        self.dup_btn = ttk.Button(
            act2, text=i18n.t("btn.find_dup"),
            command=self.find_duplicates)
        self.dup_btn.pack(side="left", padx=4)

        # 日志（默认折叠）
        _, log_body, _ = self._make_collapsible(
            content, i18n.t("log.title"), default_open=False)
        self.logbox = scrolledtext.ScrolledText(
            log_body, height=6, state="disabled", wrap="word")
        self.logbox.pack(fill="both", expand=True, padx=8, pady=4)

        # 初始化整理方式示例
        self._update_scheme_preview()
        self._update_preview_count()
        self._refresh_acct_hint()

        # 关闭窗口时保存当前设置
        self.master.protocol("WM_DELETE_WINDOW", self._on_close)

        # 切换语言导致的重建：不再重复自动扫描 / 更新检查
        if not self._rebuilding:
            # 启动后静默检查更新（仅状态栏提示，不打扰）
            self.master.after(2000, lambda: self._check_update(verbose=False))
            # 启动后自动扫描（源目录有效时才扫，让用户打开就看到结果）
            src = self.source_dir.get().strip()
            if src and os.path.isdir(src):
                self.master.after(1200, self.scan)
        else:
            self._restore_after_rebuild()

    # ---------- 语言切换 ----------
    def _on_lang_change(self, event=None):
        """切换界面语言：重建整个界面，保留已扫描结果与用户勾选。"""
        code = i18n.lang_code_of_name(self.lang_var.get())
        if not code or code == i18n.get_lang():
            return

        # 必须在切换语言之前把显示名换算成内部 key，否则旧语言的显示名
        # 在新语言下解析不出 key，会被误判成默认值。
        scheme_key = self._scheme_key()
        time_key = self._time_key()
        size_key = self._size_key()
        cats = {c: v.get() for c, v in self.cat_enabled.items()}
        src = self.source_dir.get()
        # 输出目录若仍是「当前语言的默认值」，切换语言时跟着一起换
        dest_is_default = (not self.dest_dir.get().strip()
                           or self.dest_dir.get() == default_output_dir())

        i18n.set_lang(code)
        self.lang_code = i18n.get_lang()
        self._save_config()

        # 缩略图缓存里的 PhotoImage 绑在旧控件上，必须清空
        self._thumb_cache = {}
        self._thumb_image = None
        # 只销毁「整理向导」页里的控件，保留顶层 Notebook 与管理页
        for w in list(self.wizard.winfo_children()):
            try:
                w.destroy()
            except tk.TclError:
                pass

        self._rebuilding = True
        self._build_ui()
        self._rebuilding = False

        # 同步页签文字与管理页语言（管理页自带 zh/en 文案，整页重建）
        self.views.tab(0, text=i18n.t("view.wizard"))
        self.views.tab(1, text=i18n.t("view.manager"))
        if hasattr(self, "manager"):
            self.manager.set_lang(i18n.get_lang())

        self.master.title(i18n.t("app_title"))
        self.scheme.set(i18n.scheme_label(scheme_key))
        self.time_range.set(i18n.time_label(time_key))
        self.size_filter.set(i18n.size_label(size_key))
        self.source_dir.set(src)
        if dest_is_default:
            self.dest_dir.set(default_output_dir())
        for c, v in cats.items():
            if c in self.cat_enabled:
                self.cat_enabled[c].set(v)

    def _restore_after_rebuild(self):
        """重建界面后恢复扫描结果、按钮状态与提示。"""
        self.status.set(i18n.t("status.ready"))
        if not self.source_dir.get().strip():
            self.src_hint.configure(text=i18n.t("src.not_found"))
        if getattr(self, "records", None):
            self.organize_btn.configure(state="normal")
            self.del_orig_btn.configure(
                state="normal" if self.file_list else "disabled")
            self._populate_file_list(self.records)
            if self.copy_map:
                self._populate_output_list_from_copy_map()
            else:
                self._populate_output_list(self.output_list)
            self._update_preview_count()
            self.status.set(i18n.t("status.scan_done"))

    def _refresh_acct_hint(self):
        """按当前语言刷新多账号合并扫描提示与「微信账号」列。"""
        accounts = getattr(self, "_accounts", []) or []
        if len(accounts) > 1:
            self.tree_files.configure(
                displaycolumns=("name", "cat", "acct", "size", "mtime",
                                "status"))
            self.acct_hint.configure(
                text=i18n.t("log.merged_accounts")
                % (len(accounts), i18n.join_list(accounts)))
        else:
            self.tree_files.configure(
                displaycolumns=("name", "cat", "size", "mtime", "status"))
            self.acct_hint.configure(text="")

    # ---------- 内部 key 读取（显示名随语言变化，内部一律用 key） ----------
    def _scheme_key(self):
        return i18n.scheme_key_of_label(self.scheme.get())

    def _time_key(self):
        return i18n.time_key_of_label(self.time_range.get())

    def _size_key(self):
        return i18n.size_key_of_label(self.size_filter.get())

    def log(self, msg):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", msg + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def _current_tree(self):
        """返回当前激活的标签页对应的 Treeview。"""
        try:
            idx = self.file_notebook.index(self.file_notebook.select())
        except tk.TclError:
            idx = 0
        return (self.tree_files, self.tree_outputs)[idx]

    # ---------- 浏览 ----------
    def browse_source(self):
        d = filedialog.askdirectory(title=i18n.t("dialog.src_title"))
        if d:
            source_dir.save_last_source_dir(d, CONFIG_PATH)
            self.source_dir.set(d)
            self.src_hint.configure(text="")
            self.organize_btn.configure(state="disabled")
            self.del_orig_btn.configure(state="disabled")
            self.tree_files.delete(*self.tree_files.get_children())
            self.tree_outputs.delete(*self.tree_outputs.get_children())
            self.file_list = []
            self.output_list = []
            self.has_organized = False
            self.copy_map = {}
            # 选完自动重新扫描，让小白立刻看到结果
            self.master.after(300, self.scan)

    def browse_dest(self):
        d = filedialog.askdirectory(title=i18n.t("dialog.dest_title"))
        if d:
            self.dest_dir.set(d)

    # ---------- 扫描 ----------
    def scan(self):
        if self.scanning:
            return
        root = self.source_dir.get().strip()
        if not root or not os.path.isdir(root):
            messagebox.showerror(i18n.t("err.title"), i18n.t("msg.select_source"))
            return
        self.scanning = True
        self.scan_btn.configure(state="disabled")
        self.organize_btn.configure(state="disabled")
        self.progress.start()
        self.status.set(i18n.t("status.scanning"))
        self.log(i18n.t("log.start_scan") + root)

        # 未检测到传统结构时，自动启用兼容模式
        if not discover_accounts(root) and not self.deep_scan.get():
            self.deep_scan.set(True)
            self.log(i18n.t("log.auto_compat"))

        # 多微信账号合并扫描：把电脑上探测到的其他微信根目录一起纳入
        roots = [root]
        if self.merge_accounts.get():
            for d in find_all_wechat_dirs():
                if os.path.normpath(d).lower() != os.path.normpath(root).lower():
                    roots.append(d)
        self.roots = roots
        if len(roots) > 1:
            self.log(i18n.t("log.merge_on") % len(roots))
            for d in roots:
                self.log("       - " + d)
        else:
            self.log(i18n.t("log.merge_off"))

        threading.Thread(target=self._do_scan, args=(roots,), daemon=True).start()

    def _do_scan(self, roots):
        """扫描一个或多个微信根目录，合并结果并标注每个文件所属账号。"""
        if isinstance(roots, str):
            roots = [roots]
        if not roots:
            roots = [""]
        recursive = self.deep_scan.get()
        self.log(i18n.t("log.scan_mode") % (i18n.t("mode.whole") if recursive
                                       else i18n.t("mode.received")))

        files = []
        seen = set()
        owner = {}          # 文件路径 -> 所属根目录（用于判定账号名）

        def _merge(paths, bucket):
            got = 0
            for p in paths:
                key = os.path.normpath(p).lower()
                if key in seen:
                    continue
                seen.add(key)
                bucket.append(p)
                owner[p] = root
                got += 1
            return got

        for root in roots:
            got = collect_sources(root, include_media=False, scan_all=False,
                                  recursive=recursive)
            self.log(i18n.t("log.per_root") % (root, _merge(got, files)))

        raw_count = len(files)
        files = self._apply_time_filter(files)
        after_time = len(files)
        files = self._apply_size_filter(files)
        after_size = len(files)

        # 收集微信加密内部文件（收藏/附件），这些不计入『可整理』统计，单独成类
        enc = []
        for root in roots:
            _merge(collect_wechat_internal(root), enc)
        enc_count = len(enc)

        if not files and not enc:
            self.master.after(0, self._on_scan_empty, roots, raw_count,
                              after_time, after_size, enc_count)
            return

        default_root = roots[0]

        def _rec(p, cat, encrypted):
            st = os.stat(p)
            return {
                "path": p, "cat": cat, "month": month_of(p),
                "size": st.st_size, "hash": sha256_of(p), "mtime": st.st_mtime,
                "encrypted": encrypted,
                "account": account_label_of(p, owner.get(p, default_root)),
            }

        records = []
        for p in files:
            try:
                records.append(_rec(p, cat_of(p), False))
            except OSError:
                continue
        for p in enc:
            try:
                records.append(_rec(p, ENCRYPTED_CAT, True))
            except OSError:
                continue
        self.records = records
        self.master.after(0, self._on_scan_done, roots, enc_count)

    def _on_scan_empty(self, roots, raw_count=0, after_time=0, after_size=0,
                       enc_count=0):
        root = roots[0] if isinstance(roots, (list, tuple)) and roots else \
            (roots if isinstance(roots, str) else "")
        self.scanning = False
        self.progress.stop()
        self.scan_btn.configure(state="normal")
        self.organize_btn.configure(state="normal")
        self.status.set(i18n.t("status.no_files"))

        # 把无结果原因显示得更具体，方便用户自查
        if raw_count == 0:
            detail = i18n.t("empty.detail_none")
        elif after_time == 0:
            detail = i18n.t("empty.detail_time")
        elif after_size == 0:
            detail = i18n.t("empty.detail_size")
        else:
            detail = i18n.t("empty.detail_ext")
        self.preview_var.set(i18n.t("empty.preview") % detail)
        self.log(i18n.t("log.skip_no_files"))
        self.log(i18n.t("log.scan_stats") % (raw_count, after_time, after_size))
        self.log(i18n.t("log.hint") % detail)
        self.log(i18n.t("log.hint_compat"))
        self.log(i18n.t("log.cur_dir") % root)

    def _on_scan_done(self, roots, enc_count=0):
        self.scanning = False
        self.progress.stop()
        self.scan_btn.configure(state="normal")
        self.organize_btn.configure(state="normal")
        self.del_orig_btn.configure(state="normal")

        # 多账号：扫描到多个账号时才显示「微信账号」列
        accounts = []
        for r in self.records:
            a = r.get("account") or ""
            if a and a not in accounts:
                accounts.append(a)
        if len(accounts) > 1:
            self.tree_files.configure(
                displaycolumns=("name", "cat", "acct", "size", "mtime",
                                "status"))
            self.acct_hint.configure(
                text=i18n.t("log.merged_accounts")
                     % (len(accounts), "、".join(accounts)))
        else:
            self.tree_files.configure(
                displaycolumns=("name", "cat", "size", "mtime", "status"))
            self.acct_hint.configure(text="")

        records = self.records
        total = len(records)
        total_size = sum(r["size"] for r in records)
        by_cat = {}
        for r in records:
            c = by_cat.setdefault(r["cat"], [0, 0])
            c[0] += 1
            c[1] += r["size"]
        groups = {}
        for r in records:
            groups.setdefault(r["hash"], []).append(r)
        dupes = {h: rs for h, rs in groups.items() if len(rs) > 1}
        dup_count = sum(len(rs) - 1 for rs in dupes.values())
        dup_recover = sum(max(x["size"] for x in rs) * (len(rs) - 1)
                          for rs in dupes.values())

        # 类别汇总（仅用于日志，界面用预览文字代替）
        self._populate_file_list(records)
        self._populate_output_list([])

        self._update_preview_count()

        self.log(i18n.t("log.scan_done") % (total, human(total_size)))
        if len(accounts) > 1:
            self.log(i18n.t("log.by_account") + i18n.join_list(
                i18n.t("log.account_entry")
                % (a, sum(1 for r in records if r.get("account") == a))
                for a in accounts))
        self.log(i18n.t("log.by_cat") + i18n.join_list(
            i18n.t("log.cat_entry")
            % (i18n.cat_name(k), v[0])
            for k, v in sorted(by_cat.items(), key=lambda kv: -kv[1][1])))
        if dup_count:
            self.log(i18n.t("log.dup_found") % (dup_count, human(dup_recover)))
        if enc_count:
            self.log(i18n.t("log.enc_found") % enc_count)
        self.log(i18n.t("log.preview_ready"))
        self.status.set(i18n.t("status.scan_done"))

    def _status_of(self, rec):
        if rec["path"] in self.copy_map and os.path.exists(self.copy_map[rec["path"]]):
            return i18n.t("status.organized")
        return i18n.t("status.pending")

    def _populate_file_list(self, records):
        self.tree_files.delete(*self.tree_files.get_children())
        # 只显示已勾选类别的文件；未勾选的类别（如微信加密文件）不进入清单，
        # 保证清单与「开始整理」实际会复制的范围一致。
        visible = [r for r in records if self.cat_enabled[r["cat"]].get()]
        self.file_list = visible
        for i, r in enumerate(visible):
            try:
                mt = datetime.fromtimestamp(r["mtime"]).strftime("%Y-%m-%d %H:%M")
            except OSError:
                mt = i18n.t("unknown")
            name = os.path.basename(r["path"])
            if r.get("encrypted"):
                # 加密文件无原文件名，用哈希名占位并明确标注
                name = i18n.t("enc.suffix") % name
            self.tree_files.insert(
                "", "end", iid=str(i),
                values=(name, i18n.cat_name(r["cat"]), r.get("account", ""),
                        human(r["size"]), mt, self._status_of(r)))

    def _populate_output_list(self, outputs):
        self.tree_outputs.delete(*self.tree_outputs.get_children())
        self.output_list = list(outputs)
        for i, r in enumerate(outputs):
            try:
                mt = datetime.fromtimestamp(r["mtime"]).strftime("%Y-%m-%d %H:%M")
            except OSError:
                mt = i18n.t("unknown")
            self.tree_outputs.insert(
                "", "end", iid="out-%d" % i,
                values=(os.path.basename(r["dst"]), i18n.cat_name(r["cat"]),
                        human(r["size"]), mt, r["src"]))

    def _encrypted_explain_text(self):
        return i18n.t("enc.body")

    def _on_encrypted_toggle(self):
        # 勾选「微信加密文件」时提示一次说明；取消勾选不提示
        if self.cat_enabled[ENCRYPTED_CAT].get() and not self._enc_warned:
            self._enc_warned = True
            messagebox.showinfo(
                i18n.t("enc.dialog_title"), self._encrypted_explain_text())
        self._refresh_will()

    def _explain_encrypted(self):
        messagebox.showinfo(i18n.t("enc.what_title"),
                            self._encrypted_explain_text())

    def _refresh_will(self):
        # 勾选变化会影响「哪些文件进入清单」，因此整表重刷（而非只改某一列）
        self._populate_file_list(self.records)
        self._update_preview_count()

    def _refresh_original_list(self):
        """删除原始文件后刷新列表，移除已不存在的项。"""
        self.file_list = [r for r in self.file_list if os.path.exists(r["path"])]
        self._populate_file_list(self.file_list)

    def _refresh_output_list(self):
        """删除归类副本后刷新列表，移除已不存在的项。"""
        self.output_list = [r for r in self.output_list if os.path.exists(r["dst"])]
        self._populate_output_list(self.output_list)

    def _populate_output_list_from_copy_map(self):
        outputs = []
        for src, dst in self.copy_map.items():
            if not os.path.exists(dst):
                continue
            try:
                st = os.stat(dst)
                outputs.append({
                    "src": src, "dst": dst, "cat": cat_of(dst),
                    "size": st.st_size, "mtime": st.st_mtime,
                })
            except OSError:
                continue
        self._populate_output_list(outputs)

    def _update_preview_count(self):
        """更新 ③ 处的预览文字与文件清单标题。"""
        if not getattr(self, "records", None):
            self.preview_var.set(i18n.t("preview.empty"))
            if getattr(self, "file_list_title", None) is not None:
                self.file_list_title.set(i18n.t("files.title"))
            return
        will_records = [r for r in self.records if self.cat_enabled[r["cat"]].get()]
        will = len(will_records)
        total_size = sum(r["size"] for r in will_records)
        self.preview_var.set(
            i18n.t("preview.count") % (will, human(total_size)))
        if getattr(self, "file_list_title", None) is not None:
            self.file_list_title.set(i18n.t("files.title_count") % will)

    # ---------- 归类 ----------
    def apply_organize(self):
        if not self.records:
            return
        dest = self.dest_dir.get().strip()
        if not dest:
            messagebox.showerror(i18n.t("err.title"), i18n.t("msg.select_dest"))
            return
        enabled = [r for r in self.records if self.cat_enabled[r["cat"]].get()]
        if not enabled:
            messagebox.showwarning(i18n.t("warn.title"),
                                   i18n.t("msg.no_category"))
            return
        n = len(enabled)
        if self.clean_after.get():
            msg = i18n.t("confirm.organize_clean") % (n, dest)
        else:
            msg = i18n.t("confirm.organize_copy") % (n, dest)
        ans = messagebox.askyesno(i18n.t("confirm.organize_title"), msg)
        if not ans:
            return
        self.scan_btn.configure(state="disabled")
        self.organize_btn.configure(state="disabled")
        self.progress.start()
        self.status.set(i18n.t("status.organizing"))
        self.log(i18n.t("log.start_organize") + dest)
        threading.Thread(target=self._do_apply, args=(dest,), daemon=True).start()

    def _do_apply(self, dest):
        scheme = self._scheme_key()
        dedupe = self.dedupe.get()
        os.makedirs(dest, exist_ok=True)
        used = set()
        seen_hash = set()
        copied = skipped_dup = skipped_cat = verify_failed = 0
        self.copy_map = {}
        for r in self.records:
            if not self.cat_enabled[r["cat"]].get():
                skipped_cat += 1
                continue
            if dedupe and r["hash"] in seen_hash:
                skipped_dup += 1
                continue
            seen_hash.add(r["hash"])
            fname = os.path.basename(r["path"])
            rel = preset_rel(scheme, r["cat"], r["month"], fname)
            dp = dest_path(dest, rel, used)
            try:
                os.makedirs(os.path.dirname(dp), exist_ok=True)
                shutil.copy2(r["path"], dp)
            except OSError as e:
                self.master.after(0, lambda m=str(e): self.log(
                    i18n.t("log.copy_failed") + m))
                continue
            # 副本完整性校验：核对复制前后内容哈希，确保副本可安全使用
            if sha256_of(dp) != r["hash"]:
                try:
                    os.remove(dp)
                except OSError:
                    pass
                verify_failed += 1
                self.master.after(0, lambda f=fname: self.log(
                    i18n.t("log.verify_failed") + f))
                continue
            self.copy_map[r["path"]] = dp
            copied += 1
        self.has_organized = True
        self._write_report(dest)
        # 一键归档+清理：勾选后，把已校验复制成功的原始文件移入回收站
        cleaned = 0
        released = 0
        if self.clean_after.get() and self.copy_map:
            srcs = [src for src, dst in self.copy_map.items()
                    if os.path.exists(src) and os.path.exists(dst)]
            if srcs:
                sizes = {src: os.path.getsize(src) for src in srcs
                         if os.path.exists(src)}
                ok, failures = send_to_recycle_bin(srcs)
                cleaned = ok
                released = sum(sz for src, sz in sizes.items()
                               if not os.path.exists(src))
                for p, reason in failures:
                    self.master.after(
                        0, lambda p=p, reason=reason: self.log(
                            i18n.t("log.clean_failed") + p + " (" + reason + ")"))
        self.master.after(0, self._on_apply_done, dest, copied,
                          skipped_dup, skipped_cat, verify_failed,
                          cleaned, released)

    def _write_report(self, dest):
        """在输出目录写入整理清单 CSV，方便用户核对文件去向。"""
        if not self.copy_map:
            return
        import csv
        # 多账号合并扫描时，清单里一并记录每个文件来自哪个微信账号
        acct_of = {}
        for r in (getattr(self, "records", None) or []):
            acct_of[os.path.normpath(r["path"]).lower()] = r.get("account", "")
        path = os.path.join(dest, i18n.t("manifest.name"))
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow([i18n.t("manifest.col_name"),
                            i18n.t("manifest.col_cat"),
                            i18n.t("manifest.col_account"),
                            i18n.t("manifest.col_size"),
                            i18n.t("manifest.col_src"),
                            i18n.t("manifest.col_dst")])
                for src, dst in self.copy_map.items():
                    if not os.path.exists(dst):
                        continue
                    w.writerow([
                        os.path.basename(dst),
                        i18n.cat_name(cat_of(dst)),
                        acct_of.get(os.path.normpath(src).lower(), ""),
                        human(os.path.getsize(dst)),
                        src,
                        dst,
                    ])
            self.master.after(
                0, lambda: self.log(i18n.t("log.manifest_ok") + path))
        except OSError as e:
            self.master.after(0, lambda m=str(e): self.log(
                i18n.t("log.manifest_fail") + m))

    def _on_apply_done(self, dest, copied, skipped_dup, skipped_cat,
                       verify_failed=0, cleaned=0, released=0):
        self.progress.stop()
        self.scan_btn.configure(state="normal")
        self.organize_btn.configure(state="normal")
        self.del_orig_btn.configure(state="normal")
        self._populate_output_list_from_copy_map()
        if cleaned:
            self._refresh_original_list()   # 已清理的原始文件从清单移除
        else:
            self._populate_file_list(self.file_list)  # 刷新「状态」列
        self.file_notebook.select(1)              # 归类完成自动切换到「归类副本」
        self._update_preview_count()
        self.status.set(i18n.t("status.organize_done"))
        self.log(i18n.t("log.organize_done") % (copied, dest))
        if skipped_dup:
            self.log(i18n.t("log.dup_skipped") % skipped_dup)
        if skipped_cat:
            self.log(i18n.t("log.cat_skipped") % skipped_cat)
        if verify_failed:
            self.log(i18n.t("log.verify_n") % verify_failed)
        msg = i18n.t("msg.organized") % (copied, dest)
        if cleaned:
            self.log(i18n.t("log.cleaned") % (cleaned, human(released)))
            msg += i18n.t("msg.cleaned_append") % (cleaned, human(released))
        messagebox.showinfo(i18n.t("done.title"), msg)
        # 归类完成后自动打开输出文件夹，让用户立刻看到结果
        try:
            if os.path.isdir(dest):
                open_in_system(dest)
        except Exception as e:
            self.log(i18n.t("log.open_dest_fail") + str(e))

    # ---------- 预览 / 打开 ----------
    def _rec_from_iid(self, iid, tree=None):
        if tree is None:
            tree = self._current_tree()
        try:
            if tree is self.tree_outputs:
                idx = int(iid.split("-", 1)[1])
                return self.output_list[idx]
            else:
                idx = int(iid)
                return self.file_list[idx]
        except (ValueError, IndexError):
            return None

    def _on_file_double(self, event):
        tree = self._current_tree()
        sel = tree.selection()
        if not sel:
            return
        rec = self._rec_from_iid(sel[0], tree)
        if not rec:
            return
        if rec.get("encrypted"):
            self._explain_encrypted()
            return
        path = rec["dst"] if tree is self.tree_outputs else rec["path"]
        self._preview_file(path)

    def _preview_file(self, path):
        if not os.path.exists(path):
            messagebox.showerror(i18n.t("err.title"), i18n.t("msg.file_missing") + path)
            return
        ext = os.path.splitext(path)[1].lower()
        if ext in IMAGE_PREVIEW_EXTS:
            self._show_image_preview(path)
        else:
            # 其他类型用系统默认程序打开（查看）
            try:
                open_in_system(path)
            except Exception as e:
                self.log(i18n.t("log.preview_fail") + str(e))

    # ---------- 图片缩略图 / 大图预览 ----------
    def _open_with_system(self, path):
        try:
            open_in_system(path)
        except Exception as e:
            self.log(i18n.t("log.open_fail") + str(e))

    def _open_folder_of(self, path):
        try:
            open_in_system(os.path.dirname(path))
        except Exception as e:
            self.log(i18n.t("log.open_folder_fail") + str(e))

    def _load_image(self, path):
        """用 Pillow 读取图片，失败返回 None。"""
        if not PIL_AVAILABLE:
            return None
        try:
            im = Image.open(path)
            im.load()
            return im
        except Exception:
            return None

    @staticmethod
    def _fit_size(w, h, max_w, max_h):
        if w <= 0 or h <= 0:
            return max_w, max_h
        ratio = min(max_w / float(w), max_h / float(h), 1.0)
        return max(1, int(w * ratio)), max(1, int(h * ratio))

    def _clear_thumb(self, msg=i18n.t("thumb.hint")):
        self._thumb_image = None
        try:
            self.thumb_label.configure(image="", text=i18n.t("thumb.placeholder"), bg="#f7f7f7")
            self.thumb_info.configure(text=msg, fg="#666666")
        except tk.TclError:
            pass

    def _on_file_select(self, event=None):
        """清单选中行变化时，内嵌面板显示图片缩略图。"""
        if not PIL_AVAILABLE:
            return
        tree = getattr(event, "widget", None)
        if tree not in (self.tree_files, self.tree_outputs):
            tree = self._current_tree()
        sel = tree.selection()
        if not sel:
            self._clear_thumb()
            return
        rec = self._rec_from_iid(sel[0], tree)
        if not rec:
            self._clear_thumb()
            return
        path = rec.get("dst") if tree is self.tree_outputs else rec.get("path")
        if not path or not os.path.exists(path):
            self._clear_thumb(i18n.t("thumb.gone"))
            return
        if rec.get("encrypted"):
            self._clear_thumb(i18n.t("thumb.encrypted"))
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in IMAGE_PREVIEW_EXTS:
            self._clear_thumb(
                i18n.t("thumb.not_image")
                % i18n.cat_name(rec.get("cat") or OTHER_CAT))
            return
        try:
            size = os.path.getsize(path)
            mtime = int(os.path.getmtime(path))
        except OSError:
            self._clear_thumb()
            return
        if size > THUMB_MAX_BYTES:
            self._clear_thumb(i18n.t("thumb.too_big") % human(size))
            return
        try:
            mt = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
        except OSError:
            mt = i18n.t("unknown")

        key = (path, mtime, size)
        cached = self._thumb_cache.get(key)
        if cached is not None:
            img, info = cached
        else:
            im = self._load_image(path)
            if im is None:
                self._clear_thumb(i18n.t("thumb.decode_fail"))
                return
            w, h = im.size
            tw, th = self._fit_size(w, h, 220, 160)
            try:
                thumb = im.copy()
                thumb.thumbnail((tw, th))
                img = ImageTk.PhotoImage(thumb)
            except Exception:
                self._clear_thumb(i18n.t("thumb.decode_fail"))
                return
            info = (i18n.t("thumb.info")
                    % (os.path.basename(path), w, h, human(size), mt))
            if len(self._thumb_cache) >= THUMB_CACHE_MAX:
                try:
                    self._thumb_cache.pop(next(iter(self._thumb_cache)))
                except (StopIteration, KeyError):
                    pass
            self._thumb_cache[key] = (img, info)

        self._thumb_image = img      # 保持引用，防止被 Python 垃圾回收
        self.thumb_label.configure(image=img, text="", bg="white")
        self.thumb_info.configure(text=info, fg="#333333")

    def _show_image_preview(self, path):
        """双击图片：弹出适配屏幕的大图预览（Pillow 解码，支持 jpg/png/webp）。"""
        win = tk.Toplevel(self.master)
        win.title(i18n.t("preview.win_title") + os.path.basename(path))
        photo = None
        info = ""
        if PIL_AVAILABLE:
            im = self._load_image(path)
            if im is not None:
                w, h = im.size
                tw, th = self._fit_size(w, h,
                                        min(900, win.winfo_screenwidth() - 120),
                                        min(700, win.winfo_screenheight() - 160))
                try:
                    shown = im.copy()
                    shown.thumbnail((tw, th))
                    photo = ImageTk.PhotoImage(shown)
                except Exception:
                    photo = None
                info = "%d × %d　%s" % (w, h, human(os.path.getsize(path)))
        if photo is None:
            # 无 Pillow 或解码失败：回退 Tk 原生格式，再不行用系统程序
            ext = os.path.splitext(path)[1].lower()
            if ext in TK_NATIVE_IMAGE_EXTS:
                try:
                    photo = tk.PhotoImage(file=path)
                except Exception:
                    photo = None
            if photo is None:
                win.destroy()
                self._open_with_system(path)
                return
        lbl = ttk.Label(win, image=photo)
        lbl.image = photo            # 保持引用
        lbl.pack(padx=10, pady=(10, 4))
        if info:
            ttk.Label(win, text=info, foreground="#666666").pack(pady=(0, 4))
        bar = ttk.Frame(win)
        bar.pack(pady=(0, 10))
        ttk.Button(bar, text=i18n.t("btn.open_system"),
                   command=lambda: self._open_with_system(path)).pack(
            side="left", padx=4)
        ttk.Button(bar, text=i18n.t("btn.open_folder"),
                   command=lambda: self._open_folder_of(path)).pack(
            side="left", padx=4)
        ttk.Button(bar, text=i18n.t("btn.close"), command=win.destroy).pack(
            side="left", padx=4)
        win.geometry("%dx%d" % (photo.width() + 48, photo.height() + 120))
        win.transient(self.master)
        win.focus_set()

    def _on_file_right(self, event):
        tree = self._current_tree()
        iid = tree.identify_row(event.y)
        if iid:
            tree.selection_set(iid)
            self._build_context_menu(tree)
            self.file_menu.post(event.x_root, event.y_root)

    def _build_context_menu(self, tree):
        self.file_menu.delete(0, "end")
        sel = tree.selection()
        rec = self._rec_from_iid(sel[0], tree) if sel else None
        encrypted = bool(rec and rec.get("encrypted"))
        if encrypted:
            self.file_menu.add_command(label=i18n.t("menu.what_is"),
                                       command=self._explain_encrypted)
        else:
            self.file_menu.add_command(label=i18n.t("menu.open"), command=self._menu_open)
        self.file_menu.add_command(label=i18n.t("btn.open_folder"), command=self._menu_open_folder)
        self.file_menu.add_command(label=i18n.t("menu.copy_path"), command=self._menu_copy_path)
        self.file_menu.add_separator()
        if tree is self.tree_outputs:
            self.file_menu.add_command(label=i18n.t("menu.del_copy"),
                                       command=self._menu_delete_one)
        else:
            self.file_menu.add_command(label=i18n.t("menu.del_original"),
                                       command=self._menu_delete_original_one)

    def _menu_open(self):
        tree = self._current_tree()
        sel = tree.selection()
        if not sel:
            return
        rec = self._rec_from_iid(sel[0], tree)
        if not rec:
            return
        if rec.get("encrypted"):
            self._explain_encrypted()
            return
        path = rec["dst"] if tree is self.tree_outputs else rec["path"]
        self._preview_file(path)

    def _menu_open_folder(self):
        tree = self._current_tree()
        sel = tree.selection()
        if not sel:
            return
        rec = self._rec_from_iid(sel[0], tree)
        if not rec:
            return
        path = rec["dst"] if tree is self.tree_outputs else rec["path"]
        d = os.path.dirname(path)
        try:
            open_in_system(d)
        except Exception as e:
            self.log(i18n.t("log.open_folder_fail") + str(e))

    def _menu_copy_path(self):
        tree = self._current_tree()
        sel = tree.selection()
        if not sel:
            return
        rec = self._rec_from_iid(sel[0], tree)
        if not rec:
            return
        path = rec["dst"] if tree is self.tree_outputs else rec["path"]
        try:
            self.master.clipboard_clear()
            self.master.clipboard_append(path)
            self.status.set(i18n.t("status.path_copied"))
        except Exception as e:
            self.log(i18n.t("log.copy_path_fail") + str(e))

    # ---------- 删除已归类副本（仅输出目录） ----------
    def _menu_delete_one(self):
        tree = self._current_tree()
        sel = tree.selection()
        if not sel:
            messagebox.showinfo(i18n.t("warn.title"), i18n.t("msg.select_copy"))
            return
        rec = self._rec_from_iid(sel[0], tree)
        if not rec:
            return
        dst = rec["dst"]
        if not os.path.exists(dst):
            messagebox.showinfo(i18n.t("warn.title"), i18n.t("msg.copy_gone"))
            self._refresh_output_list()
            return
        ans = messagebox.askyesno(
            i18n.t("del_copy.title"),
            i18n.t("del_copy.confirm") % dst)
        if not ans:
            return
        try:
            os.remove(dst)
            self.log(i18n.t("log.del_copy") + dst)
            self.status.set(i18n.t("status.del_copy"))
            self._refresh_output_list()
        except OSError as e:
            self.log(i18n.t("log.del_fail") + str(e))

    def clear_output(self):
        dest = self.dest_dir.get().strip()
        if not dest or not os.path.isdir(dest):
            messagebox.showinfo(i18n.t("warn.title"), i18n.t("msg.dest_missing"))
            return
        files = []
        for dp, _, fnames in os.walk(dest):
            for fn in fnames:
                files.append(os.path.join(dp, fn))
        if not files:
            messagebox.showinfo(i18n.t("warn.title"), i18n.t("msg.dest_empty"))
            return
        ans = messagebox.askyesno(
            i18n.t("clear.title"),
            i18n.t("clear.confirm")
            % (len(files), dest))
        if not ans:
            return
        removed = 0
        for f in files:
            try:
                os.remove(f)
                removed += 1
            except OSError as e:
                self.log(i18n.t("log.del_fail") + str(e))
        self.copy_map = {k: v for k, v in self.copy_map.items() if os.path.exists(v)}
        self._refresh_output_list()
        self.log(i18n.t("log.cleared") % (removed, dest))
        self.status.set(i18n.t("status.cleared") % removed)
        messagebox.showinfo(i18n.t("done.title"), i18n.t("msg.cleared") % removed)

    # ---------- 重复文件查找 ----------
    def find_duplicates(self):
        root = self.source_dir.get().strip()
        if not root or not os.path.isdir(root):
            messagebox.showerror(i18n.t("err.title"), i18n.t("msg.select_source"))
            return
        self.dup_btn.configure(state="disabled")
        self.progress.start()
        self.status.set(i18n.t("status.find_dup"))
        self.log(i18n.t("log.dup_start"))
        threading.Thread(target=self._do_find_duplicates, args=(root,),
                         daemon=True).start()

    def _do_find_duplicates(self, root):
        from collections import defaultdict
        files = collect_sources(root, recursive=True)
        groups = defaultdict(list)
        total = 0
        for p in files:
            try:
                st = os.stat(p)
                if st.st_size == 0:
                    continue
            except OSError:
                continue
            h = sha256_of(p)
            if h == "ERR":
                continue
            groups[h].append({"path": p, "size": st.st_size,
                              "mtime": st.st_mtime})
            total += 1
        dups = {h: v for h, v in groups.items() if len(v) > 1}
        self.master.after(0, self._show_duplicates, dups, total)

    def _show_duplicates(self, dups, total):
        self.progress.stop()
        self.dup_btn.configure(state="normal")
        if not dups:
            self.status.set(i18n.t("status.no_dup"))
            self.log(i18n.t("log.dup_none") % total)
            messagebox.showinfo(i18n.t("dup.title"),
                                i18n.t("dup.none_msg") % total)
            return
        n_dup_files = sum(len(v) for v in dups.values())
        reclaim = sum(v[0]["size"] * (len(v) - 1) for v in dups.values())
        self.status.set(i18n.t("status.dup_found") % len(dups))
        self.log(i18n.t("log.dup_done")
                 % (len(dups), n_dup_files, human(reclaim)))

        win = tk.Toplevel(self.master)
        win.title(i18n.t("dup.win_title"))
        win.geometry("880x640")
        win.minsize(720, 480)
        win.transient(self.master)

        top = tk.Frame(win, bg="#1a73e8")
        top.pack(fill="x")
        tk.Label(top,
                 text=i18n.t("dup.head")
                 % (len(dups), human(reclaim)),
                 bg="#1a73e8", fg="white",
                 font=i18n.ui_font(13, "bold"),
                 anchor="w", padx=16).pack(anchor="w", pady=(12, 2))
        tk.Label(top,
                 text=i18n.t("dup.sub"),
                 bg="#1a73e8", fg="#e8f0fe",
                 font=i18n.ui_font(9),
                 anchor="w", padx=16).pack(anchor="w", pady=(0, 12))

        canvas = tk.Canvas(win, highlightthickness=0)
        scroll = ttk.Scrollbar(win, orient="vertical", command=canvas.yview)
        body = ttk.Frame(canvas)
        body.bind("<Configure>", lambda e: canvas.configure(
            scrollregion=canvas.bbox("all")))
        win_id = canvas.create_window((0, 0), window=body, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)

        def _sync(e=None):
            w = canvas.winfo_width()
            if w > 1:
                canvas.itemconfigure(win_id, width=w)
        canvas.bind("<Configure>", _sync)
        canvas.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        scroll.pack(side="right", fill="y", pady=8)

        vars_map = {}
        ordered = sorted(dups.items(), key=lambda kv: -kv[1][0]["size"])
        for gi, (_, items) in enumerate(ordered):
            items.sort(key=lambda x: -x["mtime"])  # 最新在前，保留第一个
            grp = ttk.LabelFrame(
                body,
                text=i18n.t("dup.group")
                % (gi + 1, human(items[0]["size"]), len(items)))
            grp.pack(fill="x", padx=8, pady=6)
            for i, it in enumerate(items):
                v = tk.BooleanVar(value=(i > 0))
                vars_map[it["path"]] = v
                row = ttk.Frame(grp)
                row.pack(fill="x", padx=10, pady=4)
                if i == 0:
                    ttk.Label(row, text=i18n.t("dup.keep"), foreground="#1a7f37",
                              font=i18n.ui_font(9, "bold")).pack(
                        anchor="w")
                else:
                    ttk.Checkbutton(row, text=i18n.t("dup.del"), variable=v).pack(
                        anchor="w")
                ttk.Label(row, text=os.path.basename(it["path"]),
                          font=i18n.ui_font(9, "bold")).pack(anchor="w")
                ttk.Label(row, text=it["path"], foreground="#999999",
                          font=i18n.ui_font(8)).pack(anchor="w")

        def do_delete():
            targets = [p for p, v in vars_map.items() if v.get()]
            if not targets:
                messagebox.showinfo(i18n.t("warn.title"), i18n.t("msg.no_dup_selected"))
                return
            ans = messagebox.askyesno(
                i18n.t("dup.confirm_title"),
                i18n.t("dup.confirm")
                % len(targets))
            if not ans:
                return
            sizes = {p: os.path.getsize(p) for p in targets
                     if os.path.exists(p)}
            ok, failures = send_to_recycle_bin(targets)
            released = sum(sz for p, sz in sizes.items()
                           if not os.path.exists(p))
            self.log(i18n.t("log.dup_cleaned")
                     % (ok, len(targets), human(released)))
            for p, reason in failures:
                self.log(i18n.t("log.dup_del_fail") + p + " (" + reason + ")")
            self.status.set(i18n.t("status.dup_cleaned")
                            % (ok, human(released)))
            win.destroy()
            if failures:
                messagebox.showwarning(
                    i18n.t("partial.title"),
                    i18n.t("dup.partial")
                    % (ok, human(released), len(failures)))
            else:
                messagebox.showinfo(
                    i18n.t("done.title"),
                    i18n.t("dup.done") % (ok, human(released)))
            # 重新扫描，刷新文件清单
            if self.source_dir.get().strip() and \
                    os.path.isdir(self.source_dir.get().strip()):
                self.master.after(500, self.scan)

        bar = ttk.Frame(win)
        bar.pack(fill="x", padx=12, pady=10)
        ttk.Button(bar, text=i18n.t("dup.btn"),
                   command=do_delete).pack(side="left", padx=4)
        ttk.Button(bar, text=i18n.t("btn.close"), command=win.destroy).pack(side="right", padx=4)

    # ---------- 删除原始（源）文件：仅清理已成功复制过的，移入回收站 ----------
    def _verified_original_pairs(self):
        """返回 [(src, dst), ...]，其中 src 仍存在且 dst 已成功复制（可安全清理）。"""
        pairs = []
        for src, dst in self.copy_map.items():
            if os.path.exists(src) and os.path.exists(dst):
                pairs.append((src, dst))
        return pairs

    def _menu_delete_original_one(self):
        tree = self._current_tree()
        sel = tree.selection()
        if not sel:
            return
        rec = self._rec_from_iid(sel[0], tree)
        if not rec:
            return
        src = rec["path"]
        if not os.path.exists(src):
            messagebox.showinfo(i18n.t("warn.title"), i18n.t("msg.orig_gone") + src)
            self._refresh_original_list()
            return
        dst = self.copy_map.get(src)
        has_copy = dst and os.path.exists(dst)
        if has_copy:
            msg = (i18n.t("del_orig.has_copy")) % (src, human(os.path.getsize(src)))
        else:
            msg = (i18n.t("del_orig.no_copy")) % (src, human(os.path.getsize(src)))
        ans = messagebox.askyesno(i18n.t("del_orig.title"), msg)
        if not ans:
            return
        ok, failures = send_to_recycle_bin([src])
        if ok:
            self.log(i18n.t("log.del_orig") + src)
            self.status.set(i18n.t("status.del_orig_one"))
            self._refresh_original_list()
        else:
            for p, r in failures:
                self.log(i18n.t("log.del_orig_fail") + p + " (" + r + ")")

    def delete_originals(self):
        files = [r["path"] for r in self.file_list if os.path.exists(r["path"])]
        if not files:
            messagebox.showinfo(i18n.t("warn.title"), i18n.t("msg.no_orig"))
            return
        pairs = self._verified_original_pairs()
        copied_count = len(pairs)
        total = sum(os.path.getsize(p) for p in files)
        if copied_count:
            msg = (i18n.t("clean_orig.with_copy")
                   % (len(files), copied_count, len(files) - copied_count, human(total)))
        else:
            msg = (i18n.t("clean_orig.no_copy")
                   % (len(files), human(total)))
        ans = messagebox.askyesno(i18n.t("clean_orig.title"), msg)
        if not ans:
            return
        self.scan_btn.configure(state="disabled")
        self.organize_btn.configure(state="disabled")
        self.del_orig_btn.configure(state="disabled")
        self.progress.start()
        self.status.set(i18n.t("status.cleaning"))
        self.log(i18n.t("log.clean_start")
                 % (len(files), human(total)))
        threading.Thread(target=self._do_delete_originals, args=(files,),
                         daemon=True).start()

    def _do_delete_originals(self, files):
        sizes = {p: os.path.getsize(p) for p in files if os.path.exists(p)}
        ok_total, failures = send_to_recycle_bin(files)
        released = sum(sz for p, sz in sizes.items() if not os.path.exists(p))
        self.master.after(0, self._on_delete_originals_done,
                          ok_total, len(files), failures, released)

    def _on_delete_originals_done(self, ok, total, failures, released=0):
        self.progress.stop()
        self.scan_btn.configure(state="normal")
        self.organize_btn.configure(state="normal")
        self._refresh_original_list()
        if self.file_list:
            self.del_orig_btn.configure(state="normal")
        else:
            self.del_orig_btn.configure(state="disabled")
        self.status.set(i18n.t("status.clean_done") % human(released))
        self.log(i18n.t("log.clean_done")
                 % (ok, total, human(released)))
        for p, r in failures:
            self.log(i18n.t("log.del_orig_fail") + p + " (" + r + ")")
        if failures:
            messagebox.showwarning(
                i18n.t("partial.title"),
                i18n.t("clean.partial")
                % (ok, total, human(released), len(failures)))
        else:
            messagebox.showinfo(
                i18n.t("done.title"),
                i18n.t("clean.done")
                % (ok, human(released)))

    # ---------- 界面联动 ----------
    def _on_scheme_change(self, *a):
        self._update_scheme_preview()

    def _on_scan_mode_change(self):
        # 切换扫描范围后立即重新扫描，让结果即时更新
        if self.source_dir.get().strip() and os.path.isdir(self.source_dir.get().strip()):
            self.scan()

    def _on_size_filter_change(self, *a):
        if self._size_key() == "custom":
            self.min_mb_entry.configure(state="normal")
        else:
            self.min_mb_entry.configure(state="disabled")

    def _on_time_range_change(self, *a):
        if self._time_key() == "custom":
            self.date_from_entry.configure(state="normal")
            self.date_to_entry.configure(state="normal")
        else:
            self.date_from_entry.configure(state="disabled")
            self.date_to_entry.configure(state="disabled")

    def _apply_time_filter(self, files):
        """按选择的修改时间范围过滤文件，返回过滤后的列表。"""
        rng = self._time_key()
        now = time.time()
        lo = hi = None
        if rng == "d7":
            lo = now - 7 * 86400
        elif rng == "d30":
            lo = now - 30 * 86400
        elif rng == "d90":
            lo = now - 90 * 86400
        elif rng == "year":
            lo = datetime(datetime.now().year, 1, 1).timestamp()
        elif rng == "custom":
            fs = self.date_from.get().strip()
            ts = self.date_to.get().strip()
            try:
                if fs:
                    lo = datetime.strptime(fs, "%Y-%m-%d").timestamp()
                if ts:
                    hi = datetime.strptime(ts, "%Y-%m-%d").timestamp() + 86400
            except ValueError:
                self.log(i18n.t("filter.time_bad"))
                return files
        if lo is None and hi is None:
            return files
        out, skipped = [], 0
        for p in files:
            try:
                m = os.path.getmtime(p)
            except OSError:
                continue
            if lo is not None and m < lo:
                skipped += 1
                continue
            if hi is not None and m > hi:
                skipped += 1
                continue
            out.append(p)
        if skipped:
            self.log(i18n.t("filter.time_applied")
                     % (i18n.time_label(rng), skipped, len(out)))
        return out

    def _apply_size_filter(self, files):
        """按选择的文件大小下限过滤，返回过滤后的列表。"""
        rng = self._size_key()
        thr = None
        if rng == "mb1":
            thr = 1 * MB
        elif rng == "mb10":
            thr = 10 * MB
        elif rng == "mb100":
            thr = 100 * MB
        elif rng == "custom":
            s = self.min_mb.get().strip()
            if not s:
                return files
            try:
                thr = float(s) * MB
            except ValueError:
                self.log(i18n.t("filter.size_bad"))
                return files
        if thr is None:
            return files
        out, skipped = [], 0
        for p in files:
            try:
                sz = os.path.getsize(p)
            except OSError:
                continue
            if sz < thr:
                skipped += 1
                continue
            out.append(p)
        if skipped:
            self.log(i18n.t("filter.size_applied")
                     % (human(thr), skipped, len(out)))
        return out

    def _update_scheme_preview(self):
        """根据当前选择的整理方式，显示一个普通用户能看懂的示例路径。"""
        key = self._scheme_key()
        sample = preset_rel(key, "documents", "2026-03",
                            i18n.t("scheme.sample_name"))
        hint = i18n.t("scheme.hint." + key)
        sep = "：" if i18n.get_lang() == "zh" else ": "
        self.scheme_preview.configure(
            text="%s%s%s" % (hint, sep, sample.replace("\\", "/")))

    # ---------- 设置记忆 + 打开输出文件夹 ----------
    def _load_config(self):
        """从配置文件恢复上次使用的设置（含上次手动选过的源目录）。

        v1.17.0 起配置里保存的是 ASCII key；旧版本保存过的中文值会自动迁移，
        用户升级后无需重新设置。
        """
        cfg = self._cfg
        if not isinstance(cfg, dict):
            return
        if cfg.get("dedupe") in (True, False):
            self.dedupe.set(cfg["dedupe"])
        if cfg.get("deep_scan") in (True, False):
            self.deep_scan.set(cfg["deep_scan"])
        if cfg.get("merge_accounts") in (True, False):
            self.merge_accounts.set(cfg["merge_accounts"])
        scheme = cfg.get("scheme")
        if scheme in SCHEME_KEYS:
            self.scheme.set(i18n.scheme_label(scheme))
        elif scheme in i18n.SCHEME_MIGRATION:
            self.scheme.set(i18n.scheme_label(i18n.SCHEME_MIGRATION[scheme]))
        time_rng = cfg.get("time_range")
        if time_rng in TIME_RANGE_KEYS:
            self.time_range.set(i18n.time_label(time_rng))
        elif time_rng in i18n.TIME_MIGRATION:
            self.time_range.set(i18n.time_label(i18n.TIME_MIGRATION[time_rng]))
        size_f = cfg.get("size_filter")
        if size_f in SIZE_FILTER_KEYS:
            self.size_filter.set(i18n.size_label(size_f))
        elif size_f in i18n.SIZE_MIGRATION:
            self.size_filter.set(i18n.size_label(i18n.SIZE_MIGRATION[size_f]))
        if isinstance(cfg.get("min_mb"), str):
            self.min_mb.set(cfg["min_mb"])
        if isinstance(cfg.get("dest_dir"), str) and cfg["dest_dir"]:
            self.dest_dir.set(cfg["dest_dir"])
        cats = cfg.get("categories")
        if isinstance(cats, dict):
            for c, v in cats.items():
                key = c if c in self.cat_enabled else \
                    i18n.CATEGORY_MIGRATION.get(c)
                if key in self.cat_enabled and v in (True, False):
                    self.cat_enabled[key].set(v)

    def _save_config(self):
        """保存当前设置到配置文件（一律保存 ASCII key 与语言代码，保留已记忆的源目录）。"""
        cfg = source_dir.read_config(CONFIG_PATH)
        cfg.update({
            "lang": i18n.get_lang(),
            "scheme": self._scheme_key(),
            "dedupe": self.dedupe.get(),
            "deep_scan": self.deep_scan.get(),
            "merge_accounts": self.merge_accounts.get(),
            "time_range": self._time_key(),
            "size_filter": self._size_key(),
            "min_mb": self.min_mb.get(),
            "dest_dir": self.dest_dir.get(),
            "categories": {c: v.get() for c, v in self.cat_enabled.items()},
        })
        self._cfg = cfg
        source_dir.save_config(cfg, CONFIG_PATH)

    def _on_close(self):
        """关闭窗口时保存设置并退出。"""
        self._save_config()
        self.master.destroy()

    def open_dest_folder(self):
        """手动打开输出文件夹。"""
        d = self.dest_dir.get().strip()
        if not d or not os.path.isdir(d):
            messagebox.showinfo(i18n.t("warn.title"), i18n.t("msg.dest_not_ready"))
            return
        try:
            open_in_system(d)
        except Exception as e:
            self.log(i18n.t("log.open_dest_fail") + str(e))

    # ---------- v2.9 完整管理器桥接 ----------
    def open_full_manager(self):
        """启动本地 Web 管理器并在浏览器打开全部 v2 功能（后台线程，不卡 GUI）。"""
        self.status.set(i18n.t("status.web_starting"))

        def _work():
            ok, detail = web_bridge.open_full_manager()
            # 回到主线程更新状态，避免跨线程操作 Tk 控件
            def _done():
                if ok:
                    self.status.set(i18n.t("status.web_ready"))
                    self.log(i18n.t("status.web_ready"))
                else:
                    self.status.set(i18n.t("status.web_starting"))
                    msg = detail if isinstance(detail, str) else ""
                    messagebox.showerror(
                        i18n.t("err.title"),
                        i18n.t("msg.web_fail") % msg)
                    self.log(i18n.t("msg.web_fail") % msg)
            try:
                self.after(0, _done)
            except Exception:
                pass

        threading.Thread(target=_work, daemon=True).start()

    # ---------- 更新检查 ----------
    @staticmethod
    def _parse_ver(s):
        s = s.strip().lstrip("vV")
        out = []
        for p in re.split(r"[.\-]", s):
            m = re.match(r"\d+", p)
            out.append(int(m.group(0)) if m else 0)
        return out

    def _is_newer(self, latest, current):
        return self._parse_ver(latest) > self._parse_ver(current)

    def _check_update(self, verbose=True):
        threading.Thread(target=self._do_check_update, args=(verbose,),
                         daemon=True).start()

    def _do_check_update(self, verbose):
        try:
            url = "https://api.github.com/repos/%s/releases/latest" % UPDATE_REPO
            req = urllib.request.Request(
                url, headers={"User-Agent": "WeChatFileOrganizer"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            tag = data.get("tag_name", "")
            html = data.get("html_url", "")
            if not tag or not self._is_newer(tag, APP_VERSION):
                if verbose:
                    self.master.after(
                        0, lambda: messagebox.showinfo(
                            i18n.t("update.latest_title"), i18n.t("update.latest_msg") % APP_VERSION))
                return
            dl = ""
            for a in data.get("assets", []):
                if a.get("name", "").endswith(".exe"):
                    dl = a.get("browser_download_url", "")
                    break
            self.master.after(
                0, lambda: self.status.set(
                    i18n.t("status.update_found") % tag))
            if verbose:
                msg = (i18n.t("update.found_msg")
                       % (tag, APP_VERSION, dl or html))
                self.master.after(
                    0, lambda: messagebox.showinfo(i18n.t("update.found_title"), msg))
        except Exception as e:
            if verbose:
                self.master.after(
                    0, lambda: messagebox.showwarning(
                        i18n.t("update.fail_title"), i18n.t("update.fail_msg") % e))


def main():
    root = tk.Tk()
    OrganizerApp(root)
    root.mainloop()


if __name__ == "__main__":
    # --web-server 分支已在文件顶部（GUI import 之前）拦截；这里仅桌面 GUI。
    main()
