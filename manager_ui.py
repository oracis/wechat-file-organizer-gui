#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""微信文档管理页 —— Tkinter 原生重画 wechat_manager.py 的管理界面。

复刻的功能与样式（与 Web 管理页一一对应）：
  - 红白对开侧栏：巨字归档计数、体积 + 目录名、四色方块分类筛选、待归类计数
  - 双页签：已整理文件 / 待归类新文件（badge）
  - 已整理页：搜索、分类筛选、跨页多选、批量打开/删除、列排序、分页（默认 30 条）、
              单行 打开/定位/复制/删除
  - 待归类页：扫描微信源目录、全选/归类选中、列排序、分页、空状态提示
  - 归类目录设置：路径校验 → 预览 → 迁移并应用（sha256 去重、冲突改名、失败回滚）
  - Toast 轻提示

设计约束：
  - 零第三方依赖（仅 tkinter + 标准库）
  - 后端口径与 wechat_manager.py 一致：只扫 msg/file 与 FileStorage/File，跳过缓存
  - 删除/打开/震屏等平台操作通过回调复用主程序已实现的跨平台逻辑
  - 自带 zh/en 文案，跟随主程序语言切换
"""
import os
import sys
import json
import hashlib
import shutil
import subprocess
from datetime import datetime

try:
    import tkinter as tk
    from tkinter import ttk, messagebox
except ImportError:
    tk = None
    ttk = None
    messagebox = None


# ---------------- 常量（与 wechat_manager.py 对齐） ----------------
CATEGORIES = {
    "documents": ["pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt",
                  "md", "csv", "rtf", "wps", "ofd", "pages", "key", "numbers",
                  "epub", "mobi"],
    "images": ["png", "jpg", "jpeg", "gif", "bmp", "webp", "heic", "tiff",
               "tif", "svg"],
    "archives": ["zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz", "zst"],
    "videos": ["mp4", "mov", "avi", "mkv", "wmv", "flv", "webm", "m4v"],
    "audio": ["mp3", "wav", "m4a", "aac", "flac", "ogg", "wma"],
    "others": [],
}
CAT_ZH = {"documents": "文档", "images": "图片", "archives": "压缩包",
          "videos": "视频", "audio": "音频", "others": "其他"}
EXT_TO_CAT = {e: c for c, exts in CATEGORIES.items() for e in exts}
SKIP_EXT = {"dat", "tmp", "temp", "bak", "ini", "db", "log"}
SYSTEM_DIRS = {"all_users", "db_storage", "apm_record", "business", "resource",
               "cache", "backup", "temp", "tmp", "logs", "log", "config",
               "mmkv", "thumb", "thumbs", ".thumbnails", "favorite", "emoticon",
               "sns", "xweb", "xeditor", "migrate", "InputTemp", "MsgAttach"}

RED = "#e60012"
BLACK = "#111111"
BLUE = "#1a5fd6"
GREY = "#767676"


# ---------------- 双语文案（内聚，不污染 i18n.py） ----------------
STRINGS = {
    "zh": {
        "side_top": "微信文件 / 已归档",
        "side_giant_lbl": "份文件已归档",
        "side_pending": "待归类",
        "quad_all": "全", "quad_all_lbl": "全部",
        "quad_doc": "文档", "quad_audio": "音频", "quad_arch": "压缩包",
        "title": "文档管理",
        "open_full": "打开完整管理器 →",
        "path_hint": "点击更改",
        "tab_a": "已整理文件", "tab_b": "待归类新文件",
        "search_ph": "搜索文件名 / 路径",
        "filter_all": "全部分类",
        "select_all": "全选", "select_none": "全不选",
        "open_sel": "打开选中", "locate_sel": "定位选中", "copy_sel": "复制路径", "del_sel": "删除选中",
        "scan": "扫描微信源目录", "scanning": "扫描中…",
        "apply": "归类选中", "applying": "归类中有…",
        "col_sel": "", "col_name": "文件名", "col_cat": "分类",
        "col_size": "大小", "col_mtime": "修改时间",
        "col_account": "账号", "col_month": "月份",
        "col_act": "操作",
        "act_open": "打开", "act_locate": "定位", "act_copy": "复制", "act_del": "删除",
        "first": "首页", "prev": "上一页", "next": "下一页", "last": "末页",
        "page_info": "第 {p} / {n} 页 · 共 {t} 条",
        "per_page": "{n} 条/页", "all_pages": "全部",
        "empty_b": "点击「扫描微信源目录」查找尚未归类的新文件",
        "scan_msg": "扫描 {roots} 个源目录 / {src} 个源文件，发现 {new} 个未归类文件（已有 {have} 个内容哈希）",
        "toast_no_sel": "没有选中文件",
        "toast_opened": "已打开 {n} 个文件",
        "toast_open_many": "一次打开 {n} 个文件可能导致卡顿，仍要继续？",
        "toast_trash": "确定将选中的 {n} 个文件移入回收站？\n{files}",
        "toast_trashed": "已移入回收站 {n} 个",
        "toast_copied": "已复制 {copied} 个，跳过 {skipped} 个",
        "toast_path_copied": "路径已复制",
        "toast_scan_done": "扫描完成",
        "toast_apply_confirm": "将 {n} 个文件复制到归类目录？源文件保持不变。",
        "toast_open_fail": "打开失败", "toast_locate_fail": "定位失败",
        "toast_trash_fail": "删除失败", "toast_request_fail": "请求失败",
        "dlg_title": "更改归类目录",
        "dlg_hint": "修改后，当前归类目录里的所有文件会自动迁移到新目录。源文件（微信接收目录）不受影响。",
        "dlg_label": "新目录路径",
        "dlg_ph": "例如 D:\\我的微信文件",
        "dlg_pv_init": "输入路径后点「预览」查看将迁移的文件",
        "dlg_pv": "迁移至：{dest}\n将迁移 {files} 个文件（{size}）{extra}",
        "dlg_pv_exists": "\n目标目录已存在，同名文件按内容校验、冲突自动改名",
        "dlg_cancel": "取消", "dlg_preview": "预览", "dlg_apply": "迁移并应用",
        "dlg_migrating": "迁移中…",
        "dlg_confirm": "确定把归类目录改为：\n{dest}\n\n当前目录的所有文件会移动到新目录。此操作不可自动撤销，请确认路径无误。",
        "dlg_migrated": "已迁移 {moved} 个文件，跳过 {skipped} 个",
        "dlg_fail": "迁移失败：{err}",
        "err_empty": "路径不能为空",
        "err_same": "新路径与当前路径相同",
        "err_root": "路径不能是磁盘根目录",
        "err_nested": "新路径不能是当前目录的父目录或子目录",
        "err_drive": "路径不在同一磁盘，无法安全迁移",
        "err_system": "不能设置为系统或用户主目录",
        "err_source": "不能设置为微信源目录",
        "err_invalid": "路径无效",
        "err_not_exist": "文件不存在",
    },
    "en": {
        "side_top": "WeChat files / archived",
        "side_giant_lbl": "files archived",
        "side_pending": "Pending",
        "quad_all": "A", "quad_all_lbl": "All",
        "quad_doc": "Docs", "quad_audio": "Audio", "quad_arch": "Archives",
        "title": "Document manager",
        "open_full": "Open full manager →",
        "path_hint": "click to change",
        "tab_a": "Organized files", "tab_b": "New files",
        "search_ph": "Search name / path",
        "filter_all": "All categories",
        "select_all": "Select all", "select_none": "Clear",
        "open_sel": "Open selected", "locate_sel": "Reveal selected", "copy_sel": "Copy paths", "del_sel": "Delete selected",
        "scan": "Scan WeChat source", "scanning": "Scanning…",
        "apply": "Organize selected", "applying": "Organizing…",
        "col_sel": "", "col_name": "Name", "col_cat": "Category",
        "col_size": "Size", "col_mtime": "Modified",
        "col_account": "Account", "col_month": "Month",
        "col_act": "Actions",
        "act_open": "Open", "act_locate": "Reveal", "act_copy": "Copy", "act_del": "Delete",
        "first": "First", "prev": "Prev", "next": "Next", "last": "Last",
        "page_info": "Page {p} / {n} · {t} items",
        "per_page": "{n} / page", "all_pages": "All",
        "empty_b": "Click \"Scan WeChat source\" to find unorganized files",
        "scan_msg": "Scanned {roots} roots / {src} files, found {new} unorganized ({have} known hashes)",
        "toast_no_sel": "Nothing selected",
        "toast_opened": "Opened {n} files",
        "toast_open_many": "Opening {n} files at once may lag. Continue?",
        "toast_trash": "Move {n} selected files to recycle bin?\n{files}",
        "toast_trashed": "Moved {n} files to recycle bin",
        "toast_copied": "Copied {copied}, skipped {skipped}",
        "toast_path_copied": "Path copied",
        "toast_scan_done": "Scan complete",
        "toast_apply_confirm": "Copy {n} files to the organized folder? Source files stay untouched.",
        "toast_open_fail": "Open failed", "toast_locate_fail": "Reveal failed",
        "toast_trash_fail": "Delete failed", "toast_request_fail": "Request failed",
        "dlg_title": "Change organized folder",
        "dlg_hint": "All files in the current folder will be migrated. Source files are not affected.",
        "dlg_label": "New folder path",
        "dlg_ph": "e.g. D:\\MyWeChatFiles",
        "dlg_pv_init": "Enter a path, then click Preview",
        "dlg_pv": "Move to: {dest}\n{files} files ({size}) will be moved{extra}",
        "dlg_pv_exists": "\nTarget exists: same-content files skipped, conflicts renamed",
        "dlg_cancel": "Cancel", "dlg_preview": "Preview", "dlg_apply": "Migrate & apply",
        "dlg_migrating": "Migrating…",
        "dlg_confirm": "Change organized folder to:\n{dest}\n\nAll files will be moved. This cannot be undone automatically.",
        "dlg_migrated": "Moved {moved} files, skipped {skipped}",
        "dlg_fail": "Migration failed: {err}",
        "err_empty": "Path cannot be empty",
        "err_same": "Same as current path",
        "err_root": "Root drive is not allowed",
        "err_nested": "Cannot be a parent or child of the current folder",
        "err_drive": "Different drive, unsafe to migrate",
        "err_system": "System or home folder is not allowed",
        "err_source": "Cannot be a WeChat source folder",
        "err_invalid": "Invalid path",
        "err_not_exist": "File does not exist",
    },
}


def tr(lang, key, **kw):
    s = STRINGS.get(lang, STRINGS["zh"]).get(key, STRINGS["zh"].get(key, key))
    try:
        return s.format(**kw)
    except Exception:
        return s


def _font(size, weight="normal"):
    if sys.platform == "darwin":
        fam = "PingFang SC"
    else:
        fam = "Microsoft YaHei"
    return (fam, size, weight)


# ---------------- 后端（口径与 wechat_manager.py 一致） ----------------
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def category_of(path):
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    return EXT_TO_CAT.get(ext, "others")


def detect_sources():
    home = os.path.expanduser("~")
    cands = []
    env = os.environ.get("WECHAT_FILES_DIR")
    if env and os.path.isdir(env):
        cands.append(env)
    for p in [os.path.join(home, "Documents", "xwechat_files"),
              os.path.join(home, "Documents", "WeChat Files"),
              os.path.join(home, "Documents", "Weixin Files")]:
        if os.path.isdir(p):
            cands.append(p)
    doc = os.path.join(home, "Documents")
    if os.path.isdir(doc):
        try:
            for name in os.listdir(doc):
                p = os.path.join(doc, name)
                if p in cands or not os.path.isdir(p):
                    continue
                try:
                    subs = os.listdir(p)
                    if any(s.lower() in ("filestorage", "msg") for s in subs):
                        cands.append(p)
                except Exception:
                    pass
        except Exception:
            pass
    return cands


def source_files(roots):
    """只扫微信「用户接收文件」目录：新版 msg/file、旧版 FileStorage/File。"""
    out = []
    for root in roots:
        file_dirs = []
        for dp, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            base = os.path.basename(dp)
            parent = os.path.basename(os.path.dirname(dp)).lower()
            if ((parent == "msg" and base == "file") or
                    (parent == "filestorage" and base == "file")):
                file_dirs.append(dp)
                dirs[:] = []
        accounts = set()
        for d in file_dirs:
            p = os.path.dirname(os.path.dirname(d))
            accounts.add(os.path.basename(p) or os.path.basename(root))
        if not accounts:
            accounts.add(os.path.basename(root))
        account = "/".join(sorted(accounts))
        for fdir in file_dirs:
            for dp, dirs, files in os.walk(fdir):
                dirs[:] = [d for d in dirs
                           if d not in SYSTEM_DIRS and not d.startswith(".")]
                rel = os.path.relpath(dp, root).replace("\\", "/")
                for fn in files:
                    ext = os.path.splitext(fn)[1].lstrip(".").lower()
                    if ext in SKIP_EXT or fn.endswith("_thumb.jpg"):
                        continue
                    full = os.path.join(dp, fn)
                    try:
                        st = os.stat(full)
                    except Exception:
                        continue
                    month = ""
                    for part in rel.split("/"):
                        if len(part) == 7 and part[4] == "-" and part[:4].isdigit():
                            month = part
                            break
                    out.append({"path": full, "name": fn, "size": st.st_size,
                                "mtime": st.st_mtime, "month": month,
                                "account": account, "cat": category_of(fn),
                                "root": root})
    return out


def dest_files(root):
    out = []
    root = os.path.abspath(root) if root else ""
    if not root or not os.path.isdir(root):
        return out
    for dp, dirs, files in os.walk(root):
        for fn in files:
            full = os.path.join(dp, fn)
            try:
                st = os.stat(full)
            except Exception:
                continue
            rel = os.path.relpath(full, root).replace("\\", "/")
            parts = rel.split("/")
            cat_zh = parts[0] if len(parts) > 1 else ""
            cat = next((k for k, v in CAT_ZH.items() if v == cat_zh), "others")
            out.append({"path": full, "name": fn, "size": st.st_size,
                        "mtime": st.st_mtime, "cat": cat, "cat_zh": CAT_ZH[cat],
                        "rel": rel})
    return out


def dest_hashes(root):
    h = set()
    for f in dest_files(root):
        try:
            h.add(sha256(f["path"]))
        except Exception:
            pass
    return h


class ManagerFrame(tk.Frame):
    """管理页主控件。

    参数：
      parent       父控件
      lang         'zh' / 'en'
      get_dest     callable -> 当前归类目录
      set_dest     callable(new_path) -> 持久化新目录（由主程序同步 StringVar + 配置）
      recycle      callable(list_of_paths) -> (ok_count, fails)  复用主程序跨平台回收站
      open_path    callable(path)  复用主程序跨平台打开
      reveal_path  callable(path)  复用主程序跨平台定位
      save_config  callable()  迁移成功后让主程序重存配置
      open_web     callable()  打开完整 Web 管理器（v2.9 桥接）
    """

    def __init__(self, parent, lang="zh", get_dest=None, set_dest=None,
                 recycle=None, open_path=None, reveal_path=None,
                 save_config=None, open_web=None):
        super().__init__(parent, bg="#ffffff")
        self.lang = lang if lang in STRINGS else "zh"
        self.get_dest = get_dest or (lambda: "")
        self.set_dest = set_dest or (lambda p: None)
        self.recycle = recycle or (lambda paths: (0, [(p, "n/a") for p in paths]))
        self.open_path = open_path or (lambda p: None)
        self.reveal_path = reveal_path or (lambda p: None)
        self.save_config = save_config or (lambda: None)
        self.open_web = open_web or (lambda: None)

        self.AF = []          # 已整理文件
        self.BF = []          # 待归类文件
        self.SEL = set()      # 已整理页选中路径（跨页/筛选持久）
        self.BSEL = set()     # 待归类页选中路径
        self.SORT = {"a": ["", 1], "b": ["", 1]}
        self.PAGE = {"a": 1, "b": 1}
        self.PS = 30
        self._toast_job = None
        self._scanning = False
        self._built = False

        self.pack(fill="both", expand=True)
        self._build()
        self._built = True
        self.load_a()
        self.after(300, self.scan)

    # ---------- 文案 ----------
    def s(self, key, **kw):
        return tr(self.lang, key, **kw)

    # ---------- 工具 ----------
    def toast(self, msg):
        lbl = self._toast
        lbl.configure(text=msg, bg=BLACK)
        lbl.lift()
        if self._toast_job:
            try:
                self.after_cancel(self._toast_job)
            except Exception:
                pass
        self._toast_job = self.after(2200, lambda: lbl.configure(text="", bg="#ffffff"))

    @staticmethod
    def _fmt_size(n):
        return human(n)

    @staticmethod
    def _fmt_time(ts):
        try:
            d = datetime.fromtimestamp(ts)
            return d.strftime("%Y-%m-%d %H:%M")
        except Exception:
            return ""

    def _cat_name(self, cat):
        if self.lang == "en":
            return {"documents": "Docs", "images": "Images", "archives": "Archives",
                    "videos": "Videos", "audio": "Audio", "others": "Other"}.get(cat, cat)
        return CAT_ZH.get(cat, "其他")

    # ---------- 界面骨架 ----------
    def _build(self):
        # 红白对开：左侧红栏固定宽度，右侧主区自适应
        self.sym = tk.Frame(self, bg=RED, width=330)
        self.sym.pack(side="left", fill="y")
        self.sym.pack_propagate(False)
        self._build_sidebar()

        self.main_area = tk.Frame(self, bg="#ffffff")
        self.main_area.pack(side="left", fill="both", expand=True)
        self._build_main()

        # 底部 toast
        self._toast = tk.Label(self, text="", bg="#ffffff", fg="#ffffff",
                               font=_font(11, "bold"), padx=14, pady=6)
        self._toast.place(relx=0.5, rely=1.0, anchor="s")

    def _build_sidebar(self):
        s = self.sym
        tk.Label(s, text=self.s("side_top"), bg=RED, fg="#ffffff",
                 font=_font(11, "bold"), anchor="w").pack(
                     anchor="w", padx=22, pady=(26, 0))
        self.n1 = tk.Label(s, text="—", bg=RED, fg="#ffffff",
                           font=("Arial", 108, "bold"), anchor="w")
        self.n1.pack(anchor="w", padx=18, pady=(18, 0))
        lf = tk.Frame(s, bg=RED)
        lf.pack(fill="x", padx=22, pady=(6, 0))
        tk.Label(lf, text=self.s("side_giant_lbl"), bg=RED, fg="#ffffff",
                 font=_font(18, "bold"), anchor="w").pack(anchor="w")
        self.n2 = tk.Label(lf, text="—", bg=RED, fg="#ffffff",
                           font=_font(11), anchor="w", wraplength=280,
                           justify="left")
        self.n2.pack(anchor="w", pady=(4, 0))

        quad = tk.Frame(s, bg=RED)
        quad.pack(fill="x", padx=18, pady=(22, 0))
        self.qbtns = []
        specs = [("", self.s("quad_all_lbl"), "#ffffff", RED, "all"),
                 ("documents", self.s("quad_doc"), BLACK, "#ffffff", "doc"),
                 ("audio", self.s("quad_audio"), BLUE, "#ffffff", "audio"),
                 ("archives", self.s("quad_arch"), "#ffffff", BLACK, "arch")]
        for i, (cat, label, bg, fg, key) in enumerate(specs):
            b = tk.Button(quad, text=label, bg=bg, fg=fg,
                          font=_font(11, "bold"), relief="flat",
                          activebackground=bg, cursor="hand2",
                          width=8, height=3,
                          command=lambda c=cat: self._quad_click(c))
            b.grid(row=0, column=i, padx=3, sticky="nsew")
            quad.columnconfigure(i, weight=1)
            self.qbtns.append((key, b))

        self.sym_foot = tk.Label(s, text="", bg=RED, fg="#ffffff",
                                 font=_font(10), anchor="w")
        self.sym_foot.pack(anchor="w", padx=22, pady=(14, 8))

        # v2.9：完整管理器入口（侧栏底部白色高亮按钮）
        self.full_btn = tk.Button(
            s, text=self.s("open_full"), command=self.open_web,
            bg="#ffffff", fg=RED, font=_font(10, "bold"),
            relief="flat", bd=0, cursor="hand2", padx=10, pady=4,
            activebackground="#fff0f0", activeforeground=RED)
        self.full_btn.pack(fill="x", padx=18, pady=(0, 18))

    def _build_main(self):
        m = self.main_area
        top = tk.Frame(m, bg="#ffffff")
        top.pack(fill="x", padx=24, pady=(22, 0))
        tk.Label(top, text=self.s("title"), bg="#ffffff", fg=BLACK,
                 font=_font(24, "bold"), anchor="w").pack(side="left")
        # 四色方块装饰（对齐 Web 页右上 swatches）
        sw = tk.Frame(top, bg="#ffffff")
        sw.pack(side="right")
        for c in (RED, BLACK, "#ffffff", BLUE):
            tk.Label(sw, bg=c, width=2, height=1, relief="solid",
                     bd=1).pack(side="left", padx=2)

        self.path_lbl = tk.Label(
            m, text="", bg="#ffffff", fg=GREY, font=_font(11),
            anchor="w", cursor="hand2")
        self.path_lbl.pack(anchor="w", padx=24, pady=(3, 0))
        self.path_lbl.bind("<Button-1>", lambda e: self.open_settings())
        self._refresh_path_label()

        # 自定义页签（红下划线，对齐 Web 页样式）
        tabbar = tk.Frame(m, bg="#ffffff")
        tabbar.pack(fill="x", padx=24, pady=(18, 0))
        self.tabs = {}
        self.tab_line = {}
        for key, label, cmd in (
                ("a", self.s("tab_a"), lambda: self.switch_tab("a")),
                ("b", self.s("tab_b"), lambda: self.switch_tab("b"))):
            f = tk.Frame(tabbar, bg="#ffffff")
            f.pack(side="left", padx=(0, 22))
            b = tk.Label(f, text=label, bg="#ffffff", fg=GREY,
                         font=_font(13, "bold"), cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, k=key: self.switch_tab(k))
            line = tk.Frame(f, bg="#ffffff", height=3)
            line.pack(fill="x", pady=(2, 0))
            self.tabs[key] = (f, b)
            self.tab_line[key] = line
        tk.Frame(m, bg=BLACK, height=2).pack(fill="x", padx=24, pady=(0, 0))

        self.pane_a = tk.Frame(m, bg="#ffffff")
        self.pane_b = tk.Frame(m, bg="#ffffff")
        self.pane_a.pack(fill="both", expand=True)
        self._build_pane_a()
        self._build_pane_b()
        self.switch_tab("a")

        # 快捷键：/ 聚焦搜索；Esc 清空
        self.bind_all("<KeyPress>", self._on_key)

    def _build_pane_a(self):
        p = self.pane_a
        tools = tk.Frame(p, bg="#ffffff")
        tools.pack(fill="x", padx=24, pady=(12, 6))
        self.qa = tk.Entry(tools, font=_font(11), width=32, fg=BLACK)
        self.qa.pack(side="left", padx=(0, 6), ipady=3)
        # Tkinter Entry 无原生 placeholder，用灰字模拟（聚焦/有内容时清除）
        self._qa_ph = self.s("search_ph")
        self.qa.insert(0, self._qa_ph)
        self.qa.configure(fg="#aaaaaa")

        def _qa_focus_in(_e=None):
            if self.qa.get() == self._qa_ph:
                self.qa.delete(0, "end")
                self.qa.configure(fg=BLACK)

        def _qa_focus_out(_e=None):
            if not self.qa.get().strip():
                self.qa.insert(0, self._qa_ph)
                self.qa.configure(fg="#aaaaaa")

        self.qa.bind("<FocusIn>", _qa_focus_in)
        self.qa.bind("<FocusOut>", _qa_focus_out)
        self.qa.bind("<KeyRelease>", lambda e: self.render_a())
        self.fa = ttk.Combobox(tools, width=14, state="readonly",
                               values=[""] + [self._cat_name(c) for c in CAT_ZH])
        self.fa.set("")
        self.fa.pack(side="left", padx=(0, 6))
        self.fa.bind("<<ComboboxSelected>>", lambda e: self.render_a())
        self.ca = tk.Label(tools, text="", bg="#ffffff", fg=GREY,
                           font=_font(10), width=22, anchor="e")
        self.ca.pack(side="right", padx=(6, 0))

        # 操作按钮单独一行，移到表格上方并高亮显示（针对勾选文件）
        ops = tk.Frame(p, bg="#ffffff")
        ops.pack(fill="x", padx=24, pady=(0, 6))
        for key, cmd in (("select_all", self._a_all), ("select_none", self._a_none)):
            tk.Button(ops, text=self.s(key), font=_font(10, "bold"),
                      relief="solid", bd=1, cursor="hand2",
                      command=cmd).pack(side="left", padx=(0, 6))
        # 高亮操作按钮：打开(蓝) 定位(黑) 复制(红) 删除(红实心)
        self.op_btns = {}
        hi = (("open_sel", self._a_open_sel, BLUE, "#ffffff"),
              ("locate_sel", self._a_locate_sel, BLACK, "#ffffff"),
              ("copy_sel", self._a_copy_sel, RED, "#ffffff"),
              ("del_sel", self._a_del_sel, RED, "#ffffff"))
        for key, cmd, bg, fg in hi:
            b = tk.Button(ops, text=self.s(key), bg=bg, fg=fg,
                          font=_font(10, "bold"), relief="flat", bd=0,
                          activebackground=bg, activeforeground=fg,
                          cursor="hand2", padx=10, command=cmd)
            b.pack(side="left", padx=(0, 6))
            self.op_btns[key] = b
        self.aopen_btn = self.op_btns["open_sel"]
        self.adel_btn = self.op_btns["del_sel"]

        tw = tk.Frame(p, bg="#ffffff")
        tw.pack(fill="both", expand=True, padx=24, pady=(2, 0))
        cols = ("sel", "name", "cat", "size", "mtime")
        self.tree_a = ttk.Treeview(tw, columns=cols, show="headings",
                                    selectmode="none", height=12)
        heads = [("sel", "☑", 42), ("name", self.s("col_name"), 420),
                 ("cat", self.s("col_cat"), 96), ("size", self.s("col_size"), 108),
                 ("mtime", self.s("col_mtime"), 150)]
        for col, text, w in heads:
            self.tree_a.heading(col, text=text,
                                command=lambda c=col: self._sort_click("a", c))
            self.tree_a.column(col, width=w, anchor="center" if col in ("sel", "cat", "size") else "w")
        vs = ttk.Scrollbar(tw, orient="vertical", command=self.tree_a.yview)
        self.tree_a.configure(yscrollcommand=vs.set)
        self.tree_a.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree_a.bind("<Button-1>", self._on_tree_a_click)
        self.tree_a.bind("<Motion>", lambda e: self._tree_cursor(e, self.tree_a, None))
        self.tree_a.bind("<Leave>", lambda e: self.tree_a.configure(cursor=""))
        self.tree_a.tag_configure("odd", background="#fafafa")
        self.tree_a.tag_configure("sel", background="#fff0f0")

        self.pager_a = tk.Frame(p, bg="#ffffff")
        self.pager_a.pack(fill="x", padx=24, pady=(6, 12))

    def _build_pane_b(self):
        p = self.pane_b
        self.scanmsg = tk.Label(p, text="", bg="#fff5f5", fg=BLACK,
                                font=_font(10), anchor="w", wraplength=760,
                                justify="left", padx=10, pady=6)
        self.scanmsg.pack(fill="x", padx=24, pady=(12, 0))
        self.scanmsg.pack_forget()

        tools = tk.Frame(p, bg="#ffffff")
        tools.pack(fill="x", padx=24, pady=(12, 6))
        self.scan_btn = tk.Button(tools, text=self.s("scan"), bg=RED, fg="#ffffff",
                                  font=_font(10, "bold"), relief="flat",
                                  cursor="hand2", command=self.scan)
        self.scan_btn.pack(side="left", padx=(0, 6))
        for key, cmd in (("select_all", self._b_all), ("select_none", self._b_none)):
            tk.Button(tools, text=self.s(key), font=_font(10, "bold"),
                      relief="solid", bd=1, cursor="hand2",
                      command=cmd).pack(side="left", padx=(0, 5))
        self.apply_btn = tk.Button(tools, text=self.s("apply"), bg=RED,
                                   fg="#ffffff", font=_font(10, "bold"),
                                   relief="flat", cursor="hand2",
                                   command=self.apply_selected, state="disabled")
        self.apply_btn.pack(side="left", padx=(0, 6))
        self.cb = tk.Label(tools, text="", bg="#ffffff", fg=GREY, font=_font(10))
        self.cb.pack(side="right")

        tw = tk.Frame(p, bg="#ffffff")
        tw.pack(fill="both", expand=True, padx=24, pady=(2, 0))
        cols = ("sel", "name", "account", "month", "size", "cat")
        self.tree_b = ttk.Treeview(tw, columns=cols, show="headings",
                                    selectmode="none", height=12)
        heads = [("sel", "☑", 34), ("name", self.s("col_name"), 300),
                 ("account", self.s("col_account"), 120), ("month", self.s("col_month"), 84),
                 ("size", self.s("col_size"), 92), ("cat", self.s("col_cat"), 78)]
        for col, text, w in heads:
            self.tree_b.heading(col, text=text,
                                command=lambda c=col: self._sort_click("b", c))
            self.tree_b.column(col, width=w,
                               anchor="center" if col in ("sel", "month", "size", "cat") else "w")
        vs = ttk.Scrollbar(tw, orient="vertical", command=self.tree_b.yview)
        self.tree_b.configure(yscrollcommand=vs.set)
        self.tree_b.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree_b.bind("<Button-1>", self._on_tree_b_click)
        self.tree_b.bind("<Motion>", lambda e: self._tree_cursor(e, self.tree_b, None))
        self.tree_b.bind("<Leave>", lambda e: self.tree_b.configure(cursor=""))
        self.tree_b.tag_configure("odd", background="#fafafa")
        self.tree_b.tag_configure("sel", background="#fff0f0")

        self.empty_b = tk.Label(p, text=self.s("empty_b"), bg="#ffffff",
                                fg="#999999", font=_font(11))
        self.empty_b.pack(pady=(10, 0))
        self.pager_b = tk.Frame(p, bg="#ffffff")
        self.pager_b.pack(fill="x", padx=24, pady=(6, 12))

    # ---------- 页签 / 分类方块 ----------
    def switch_tab(self, which):
        for key, pane in (("a", self.pane_a), ("b", self.pane_b)):
            if key == which:
                pane.pack(fill="both", expand=True)
            else:
                pane.pack_forget()
            f, lbl = self.tabs[key]
            on = (key == which)
            lbl.configure(fg=BLACK if on else GREY)
            self.tab_line[key].configure(bg=RED if on else "#ffffff")

    def _quad_click(self, cat):
        # 方块筛选 → 落到「已整理文件」页并同步下拉
        zh = cat if cat else ""
        if cat and cat in CAT_ZH:
            self.fa.set(CAT_ZH[cat])
        else:
            self.fa.set("")
        for key, b in self.qbtns:
            b.configure(relief="flat")
        self.switch_tab("a")
        self.render_a()

    def _refresh_path_label(self):
        dest = os.path.abspath(self.get_dest() or "")
        name = dest.split(os.sep)[-1] if dest else "—"
        self.path_lbl.configure(text=f"{name} · {self.s('path_hint')}")

    # ---------- 数据加载 ----------
    def load_a(self):
        self.AF = dest_files(self.get_dest())
        total = sum(f["size"] for f in self.AF)
        self.n1.configure(text=str(len(self.AF)))
        if total >= (1 << 30):
            val, unit = total / (1 << 30), "GB"
        elif total >= (1 << 20):
            val, unit = total / (1 << 20), "MB"
        elif total >= (1 << 10):
            val, unit = total / (1 << 10), "KB"
        else:
            val, unit = total, "B"
        dest = os.path.abspath(self.get_dest() or "")
        name = dest.split(os.sep)[-1] if dest else "—"
        self.n2.configure(text=f"{val:.1f} {unit} · {name}")
        cnt = {"documents": 0, "audio": 0, "archives": 0}
        for f in self.AF:
            if f["cat"] in cnt:
                cnt[f["cat"]] += 1
        for key, b in self.qbtns:
            if key in cnt:
                # 方块上叠加计数（保留文字，追加数字）
                base = self.s({"doc": "quad_doc", "audio": "quad_audio",
                               "arch": "quad_arch"}[key])
                b.configure(text=f"{base} {cnt[key]}")
        self.SEL.intersection_update(f["path"] for f in self.AF)
        self._refresh_path_label()
        self.render_a()

    def scan(self):
        if self._scanning or not self._built:
            return
        self._scanning = True
        self.scan_btn.configure(text=self.s("scanning"), state="disabled")

        def work():
            roots = detect_sources()
            srcs = source_files(roots)
            have = dest_hashes(self.get_dest())
            new, seen = [], set()
            for f in srcs:
                try:
                    h = sha256(f["path"])
                except Exception:
                    continue
                key = (h, f["name"])
                if h in have or key in seen:
                    continue
                seen.add(key)
                new.append(f)
            return roots, srcs, have, new

        def done(result):
            self._scanning = False
            self.scan_btn.configure(text=self.s("scan"), state="normal")
            if not result:
                self.toast(self.s("toast_request_fail"))
                return
            roots, srcs, have, new = result
            self.BF = new
            self.BSEL = {f["path"] for f in new}
            self.sym_foot.configure(text=f"{self.s('side_pending')} {len(new)} · 127.0.0.1")
            self.scanmsg.configure(
                text=self.s("scan_msg", roots=len(roots), src=len(srcs),
                            new=len(new), have=len(have)))
            self.scanmsg.pack(fill="x", padx=24, pady=(12, 0))
            self.render_b()
            self.toast(self.s("toast_scan_done"))

        def run():
            try:
                res = work()
            except Exception:
                res = None
            self.after(0, lambda: done(res))

        import threading
        threading.Thread(target=run, daemon=True).start()

    def apply_selected(self):
        sel = [f for f in self.BF if f["path"] in self.BSEL]
        if not sel:
            self.toast(self.s("toast_no_sel"))
            return
        if not messagebox.askyesno(self.s("title"),
                                   self.s("toast_apply_confirm", n=len(sel))):
            return
        self.apply_btn.configure(text=self.s("applying"), state="disabled")
        root = self.get_dest()
        copied = skipped = 0
        errs = []
        for f in sel:
            cat_zh = CAT_ZH.get(f["cat"], "其他")
            outdir = os.path.join(root, cat_zh)
            try:
                os.makedirs(outdir, exist_ok=True)
                target = os.path.join(outdir, f["name"])
                if os.path.exists(target) and sha256(target) == sha256(f["path"]):
                    skipped += 1
                    continue
                if os.path.exists(target):
                    base, ext = os.path.splitext(f["name"])
                    i = 1
                    while os.path.exists(os.path.join(outdir, f"{base} ({i}){ext}")):
                        i += 1
                    target = os.path.join(outdir, f"{base} ({i}){ext}")
                shutil.copy2(f["path"], target)
                copied += 1
            except Exception as e:
                errs.append(f"{f['name']}: {e}")
        self.apply_btn.configure(text=self.s("apply"), state="normal")
        self.toast(self.s("toast_copied", copied=copied, skipped=skipped))
        self.load_a()
        self.scan()

    # ---------- 筛选 / 排序 / 分页 ----------
    def _af_rows(self):
        q = self.qa.get().strip() if self._built else ""
        if q == getattr(self, "_qa_ph", None):
            q = ""
        q = q.lower()
        f = self.fa.get() if self._built else ""
        return [x for x in self.AF
                if (not q or q in x["rel"].lower()) and
                (not f or x["cat_zh"] == f)]

    def _sort_rows(self, rows, which):
        key, d = self.SORT[which]
        if not key:
            return rows
        def sk(x):
            v = x.get(key)
            if key == "cat":
                return CAT_ZH.get(v, str(v))
            if key == "cat_zh":
                return str(v)
            if isinstance(v, (int, float)):
                return v
            return str(v or "")
        try:
            return sorted(rows, key=sk, reverse=(d < 0))
        except Exception:
            return rows

    def _sort_click(self, which, col):
        key = {"sel": "", "act": ""}.get(col, col)
        if not key:
            return
        s = self.SORT[which]
        if s[0] == key:
            s[1] *= -1
        else:
            s[0], s[1] = key, 1
        tree = self.tree_a if which == "a" else self.tree_b
        arrow = " ▲" if s[1] > 0 else " ▼"
        for c in tree["columns"]:
            base = {"sel": "☑", "name": self.s("col_name"), "cat": self.s("col_cat"),
                    "size": self.s("col_size"), "mtime": self.s("col_mtime"),
                    "account": self.s("col_account"), "month": self.s("col_month"),
                    "act": self.s("col_act")}.get(c, c)
            tree.heading(c, text=base + (arrow if c == key else ""))
        if which == "a":
            self.render_a()
        else:
            self.render_b()

    def _page(self, rows, which):
        total = len(rows)
        pages = max(1, (total + self.PS - 1) // self.PS)
        self.PAGE[which] = max(1, min(pages, self.PAGE[which]))
        start = (self.PAGE[which] - 1) * self.PS
        return rows[start:start + self.PS], total, pages

    def _render_pager(self, which, total, pages, host):
        for w in host.winfo_children():
            w.destroy()
        if not total:
            return
        now = self.PAGE[which]
        for text, act, dis in (
                (self.s("first"), "first", now <= 1),
                (self.s("prev"), "prev", now <= 1),
                (self.s("next"), "next", now >= pages),
                (self.s("last"), "last", now >= pages)):
            b = tk.Button(host, text=text, font=_font(10), relief="solid", bd=1,
                          cursor="hand2",
                          state="disabled" if dis else "normal",
                          command=lambda a=act: self._page_act(which, a, pages))
            b.pack(side="left", padx=(0, 4))
        tk.Label(host, text=self.s("page_info", p=now, n=pages, t=total),
                 bg="#ffffff", fg=GREY, font=_font(10)).pack(side="left", padx=10)
        opts = [30, 50, 100]
        values = [self.s("per_page", n=n) for n in opts] + [self.s("all_pages")]
        cb = ttk.Combobox(host, width=10, state="readonly", values=values)
        cb.set(self.s("all_pages") if self.PS >= 1000000
               else self.s("per_page", n=self.PS))
        cb.bind("<<ComboboxSelected>>", lambda e: self._change_ps(cb.get()))
        cb.pack(side="left")

    def _page_act(self, which, act, pages):
        if act == "first":
            self.PAGE[which] = 1
        elif act == "prev":
            self.PAGE[which] -= 1
        elif act == "next":
            self.PAGE[which] += 1
        else:
            self.PAGE[which] = pages
        self.PAGE[which] = max(1, min(pages, self.PAGE[which]))
        if which == "a":
            self.render_a()
        else:
            self.render_b()

    def _change_ps(self, val):
        if val == self.s("all_pages"):
            self.PS = 1000000
        else:
            for n in (30, 50, 100):
                if val == self.s("per_page", n=n):
                    self.PS = n
                    break
        self.PAGE["a"] = self.PAGE["b"] = 1
        self.render_a()
        self.render_b()

    # ---------- 渲染表格 ----------
    def render_a(self):
        rows = self._sort_rows(self._af_rows(), "a")
        slice_, total, pages = self._page(rows, "a")
        tree = self.tree_a
        tree.delete(*tree.get_children())
        for i, f in enumerate(slice_):
            path = f["path"]
            tags = []
            if path in self.SEL:
                tags.append("sel")
            elif i % 2:
                tags.append("odd")
            tree.insert("", "end", iid=str(i),
                        values=("☑" if path in self.SEL else "☐",
                                f["name"], self._cat_name(f["cat"]),
                                self._fmt_size(f["size"]), self._fmt_time(f["mtime"])),
                        tags=tags)
        self._render_pager("a", total, pages, self.pager_a)
        all_rows = self._af_rows()
        chosen = sum(1 for x in all_rows if x["path"] in self.SEL)
        self.ca.configure(text=f"{len(all_rows)} / {len(self.AF)}"
                               + (f" · {chosen}" if chosen else ""))
        for btn in self.op_btns.values():
            btn.configure(state="normal" if self.SEL else "disabled")

    def render_b(self):
        rows = self._sort_rows(self.BF, "b")
        slice_, total, pages = self._page(rows, "b")
        tree = self.tree_b
        tree.delete(*tree.get_children())
        for i, f in enumerate(slice_):
            path = f["path"]
            tags = []
            if path in self.BSEL:
                tags.append("sel")
            elif i % 2:
                tags.append("odd")
            tree.insert("", "end", iid=str(i),
                        values=("☑" if path in self.BSEL else "☐",
                                f["name"], f.get("account", ""), f.get("month", "") or "—",
                                self._fmt_size(f["size"]), self._cat_name(f["cat"])),
                        tags=tags)
        self._render_pager("b", total, pages, self.pager_b)
        self.empty_b.pack_forget() if rows else self.empty_b.pack(pady=(10, 0))
        self.cb.configure(text=f"{len(rows)}" + (f" · {len(self.BSEL)}" if self.BSEL else ""))
        self.apply_btn.configure(state="normal" if self.BSEL else "disabled")

    # ---------- 选中与行操作 ----------
    def _a_all(self):
        for f in self._af_rows():
            self.SEL.add(f["path"])
        self.render_a()

    def _a_none(self):
        self.SEL.clear()
        self.render_a()

    def _b_all(self):
        for f in self.BF:
            self.BSEL.add(f["path"])
        self.render_b()

    def _b_none(self):
        self.BSEL.clear()
        self.render_b()

    def _visible_a(self):
        rows = self._sort_rows(self._af_rows(), "a")
        slice_, _, _ = self._page(rows, "a")
        return slice_

    def _visible_b(self):
        rows = self._sort_rows(self.BF, "b")
        slice_, _, _ = self._page(rows, "b")
        return slice_

    def _tree_cursor(self, event, tree, act_col):
        """鼠标移到可点击区域（表头 / 复选框列 / 操作列）时显示手型光标。"""
        try:
            region = tree.identify_region(event.x, event.y)
        except Exception:
            tree.configure(cursor="")
            return
        if region == "heading":
            tree.configure(cursor="hand2")
            return
        if region == "cell":
            col = tree.identify_column(event.x)
            if col == "#1" or (act_col and col == act_col):
                tree.configure(cursor="hand2")
                return
        tree.configure(cursor="")

    def _on_tree_a_click(self, event):
        item = self.tree_a.identify_row(event.y)
        if not item:
            return
        col = self.tree_a.identify_column(event.x)
        idx = int(item)
        vis = self._visible_a()
        if idx >= len(vis):
            return
        f = vis[idx]
        if col == "#1":
            if f["path"] in self.SEL:
                self.SEL.discard(f["path"])
            else:
                self.SEL.add(f["path"])
            self.render_a()

    def _on_tree_b_click(self, event):
        item = self.tree_b.identify_row(event.y)
        if not item:
            return
        col = self.tree_b.identify_column(event.x)
        idx = int(item)
        vis = self._visible_b()
        if idx >= len(vis):
            return
        f = vis[idx]
        if col == "#1":
            if f["path"] in self.BSEL:
                self.BSEL.discard(f["path"])
            else:
                self.BSEL.add(f["path"])
            self.render_b()

    def _row_action(self, action, path):
        if action == "open":
            try:
                self.open_path(path)
            except Exception as e:
                self.toast(f"{self.s('toast_open_fail')}: {e}")
        elif action == "locate":
            try:
                self.reveal_path(path)
            except Exception as e:
                self.toast(f"{self.s('toast_locate_fail')}: {e}")
        elif action == "copy":
            self.clipboard_clear()
            self.clipboard_append(path)
            self.toast(self.s("toast_path_copied"))
        elif action == "del":
            if not messagebox.askyesno(self.s("title"),
                                       f"{self.s('act_del')}?\n{path}"):
                return
            ok, fails = self.recycle([path])
            if fails:
                self.toast(self.s("toast_trash_fail") + f": {fails[0][1]}")
            else:
                self.toast(self.s("toast_trashed", n=ok))
                self.SEL.discard(path)
                self.load_a()

    def _a_open_sel(self):
        paths = list(self.SEL)
        if not paths:
            self.toast(self.s("toast_no_sel"))
            return
        if len(paths) > 12 and not messagebox.askyesno(
                self.s("title"), self.s("toast_open_many", n=len(paths))):
            return
        n = 0
        for p in paths:
            try:
                self.open_path(p)
                n += 1
            except Exception:
                pass
        self.toast(self.s("toast_opened", n=n))

    def _a_locate_sel(self):
        paths = list(self.SEL)
        if not paths:
            self.toast(self.s("toast_no_sel"))
            return
        # 定位只针对首个：资源管理器一次只能聚焦一个文件
        try:
            self.reveal_path(paths[0])
            if len(paths) > 1:
                self.toast(self.s("act_locate") + f": {os.path.basename(paths[0])} (+{len(paths)-1})")
        except Exception as e:
            self.toast(f"{self.s('toast_locate_fail')}: {e}")

    def _a_copy_sel(self):
        paths = list(self.SEL)
        if not paths:
            self.toast(self.s("toast_no_sel"))
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(paths))
        self.toast(self.s("toast_path_copied") + f" ({len(paths)})")

    def _a_del_sel(self):
        paths = list(self.SEL)
        if not paths:
            self.toast(self.s("toast_no_sel"))
            return
        preview = "\n".join(os.path.basename(p) for p in paths[:5])
        if len(paths) > 5:
            preview += "\n…"
        if not messagebox.askyesno(
                self.s("title"), self.s("toast_trash", n=len(paths), files=preview)):
            return
        ok, fails = self.recycle(paths)
        if fails:
            self.toast(self.s("toast_trash_fail") + f": {fails[0][1]}")
        else:
            self.toast(self.s("toast_trashed", n=ok))
            self.SEL.clear()
            self.load_a()

    def _on_key(self, event):
        # 仅在管理页可见时响应，避免干扰「整理向导」页的输入
        if not self.winfo_ismapped():
            return
        if event.keycode == 47 and not isinstance(
                self.focus_get(), (tk.Entry, ttk.Combobox)):
            self.switch_tab("a")
            self.qa.focus_set()
        elif event.keysym == "Escape" and isinstance(self.focus_get(), tk.Entry):
            self.qa.delete(0, "end")
            self.qa.insert(0, self._qa_ph)
            self.qa.configure(fg="#aaaaaa")
            self.render_a()

    # ---------- 归类目录设置与迁移 ----------
    def open_settings(self):
        dlg = tk.Toplevel(self)
        dlg.title(self.s("dlg_title"))
        dlg.resizable(False, False)
        dlg.transient(self.winfo_toplevel())
        dlg.grab_set()
        f = ttk.Frame(dlg, padding=18)
        f.pack(fill="both", expand=True)
        tk.Label(f, text=self.s("dlg_title"), font=_font(16, "bold"),
                 anchor="w").pack(anchor="w")
        tk.Label(f, text=self.s("dlg_hint"), font=_font(10), fg=GREY,
                 wraplength=420, justify="left", anchor="w").pack(
                     anchor="w", pady=(3, 12))
        tk.Label(f, text=self.s("dlg_label"), font=_font(10, "bold"),
                 anchor="w").pack(anchor="w")
        ent = tk.Entry(f, font=_font(11), width=48)
        ent.insert(0, os.path.abspath(self.get_dest() or ""))
        ent.pack(fill="x", pady=(4, 8), ipady=3)
        pv = tk.Label(f, text=self.s("dlg_pv_init"), font=_font(10), fg="#444444",
                      bg="#fafafa", wraplength=420, justify="left", anchor="w",
                      padx=8, pady=8, relief="solid", bd=1)
        pv.pack(fill="x")
        row = tk.Frame(f)
        row.pack(fill="x", pady=(14, 0))
        state = {"dest": None}
        apply_btn = tk.Button(row, text=self.s("dlg_apply"), bg=RED, fg="#ffffff",
                              font=_font(10, "bold"), relief="flat",
                              state="disabled", cursor="hand2")
        tk.Button(row, text=self.s("dlg_cancel"), font=_font(10),
                  relief="solid", bd=1, cursor="hand2",
                  command=dlg.destroy).pack(side="right", padx=(0, 6))
        apply_btn.pack(side="right", padx=(0, 6))

        def preview():
            state["dest"] = None
            apply_btn.configure(state="disabled")
            err, dest = self._validate_dest(ent.get())
            if err:
                pv.configure(text=err)
                return
            files = dest_files(self.get_dest())
            exists = os.path.exists(dest)
            extra = self.s("dlg_pv_exists") if exists else ""
            pv.configure(text=self.s("dlg_pv", dest=dest, files=len(files),
                                     size=human(sum(f["size"] for f in files)),
                                     extra=extra))
            if files or exists:
                state["dest"] = dest
                apply_btn.configure(state="normal")

        def apply():
            dest = state["dest"]
            if not dest:
                return
            if not messagebox.askyesno(self.s("title"),
                                       self.s("dlg_confirm", dest=dest)):
                return
            apply_btn.configure(text=self.s("dlg_migrating"), state="disabled")
            ok, moved, skipped, err = self._migrate(dest)
            if not ok:
                apply_btn.configure(text=self.s("dlg_apply"), state="normal")
                pv.configure(text=self.s("dlg_fail", err=err))
                return
            self.set_dest(dest)
            self.save_config()
            dlg.destroy()
            self.toast(self.s("dlg_migrated", moved=moved, skipped=skipped))
            self.load_a()
            self.scan()

        tk.Button(row, text=self.s("dlg_preview"), font=_font(10, "bold"),
                  relief="solid", bd=1, cursor="hand2",
                  command=preview).pack(side="right", padx=(0, 6))
        apply_btn.configure(command=apply)
        ent.bind("<Return>", lambda e: preview())
        ent.focus_set()

    def _validate_dest(self, raw):
        lang = self.lang
        if not isinstance(raw, str) or not raw.strip():
            return tr(lang, "err_empty"), None
        p = os.path.abspath(os.path.expanduser(os.path.expandvars(raw.strip())))
        old = os.path.abspath(self.get_dest() or "")
        if old and p == old:
            return tr(lang, "err_same"), None
        if os.path.dirname(p) == p:
            return tr(lang, "err_root"), None
        if old:
            try:
                common = os.path.commonpath([old, p])
                if common == p or common == old:
                    return tr(lang, "err_nested"), None
            except ValueError:
                return tr(lang, "err_drive"), None
        low = p.lower().rstrip(os.sep)
        banned = [os.path.expanduser("~").lower().rstrip(os.sep),
                  os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "").lower().rstrip(os.sep)]
        if low in banned:
            return tr(lang, "err_system"), None
        for root in detect_sources():
            if low == os.path.abspath(root).lower().rstrip(os.sep):
                return tr(lang, "err_source"), None
        return None, p

    def _migrate(self, new_dir):
        old = os.path.abspath(self.get_dest() or "")
        new = os.path.abspath(new_dir)
        files = []
        for dp, ds, fs in os.walk(old) if os.path.isdir(old) else []:
            for fn in fs:
                full = os.path.join(dp, fn)
                files.append((os.path.relpath(full, old), full))
        moved = skipped = 0
        errors = []
        done = []
        try:
            os.makedirs(new, exist_ok=True)
            for rel, src in files:
                dst = os.path.join(new, rel)
                try:
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    if os.path.exists(dst):
                        if sha256(dst) == sha256(src):
                            skipped += 1
                            continue
                        base, ext = os.path.splitext(dst)
                        i = 1
                        while os.path.exists(f"{base} ({i}){ext}"):
                            i += 1
                        dst = f"{base} ({i}){ext}"
                    shutil.move(src, dst)
                    done.append((src, dst))
                    moved += 1
                except Exception as e:
                    errors.append(f"{rel}: {e}")
            if errors:
                raise RuntimeError("; ".join(errors[:3]))
        except Exception as e:
            for src, dst in reversed(done):
                try:
                    os.makedirs(os.path.dirname(src), exist_ok=True)
                    shutil.move(dst, src)
                except Exception:
                    pass
            return False, 0, 0, str(e)
        return True, moved, skipped, ""

    def set_lang(self, lang):
        """语言切换：重建整个管理页（保留筛选/分页状态）。"""
        self.lang = lang if lang in STRINGS else "zh"
        for w in list(self.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        self._toast_job = None
        self._built = False
        self._build()
        self._built = True
        self.load_a()
        self.after(300, self.scan)


__all__ = ["ManagerFrame", "CATEGORIES", "CAT_ZH"]
