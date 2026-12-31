#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""桌面 GUI 微信文件目录探测与上次手动选择记忆（纯标准库，无 GUI 依赖）。

探测优先级：
    1. 环境变量 WECHAT_FILES_DIR（显式声明最高）
    2. 上次手动选过的目录（仍存在时）
    3. 常见固定目录（家目录 + Windows 其他固定盘的常见微信目录名）
    4. ~/Documents 下有限深度的特征目录扫描（FileStorage / msg）

只保存用户点「换个文件夹」手动选过的目录；自动探测命中不覆盖记忆。
"""
import json
import os

DEFAULT_CONFIG_PATH = os.path.join(os.path.expanduser("~"),
                                   ".wechat_file_organizer_config.json")
COMMON_NAMES = ("WeChat Files", "Weixin Files", "xwechat_files")
LAST_SOURCE_KEY = "last_source_dir"


def _norm(path):
    return os.path.normpath(os.path.abspath(path)) if isinstance(path, str) and path else ""


def read_config(config_path=None):
    """读取用户设置文件；不存在/损坏时返回 {}。"""
    path = config_path or DEFAULT_CONFIG_PATH
    try:
        with open(path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


def save_config(cfg, config_path=None):
    """原子写入用户设置文件；成功返回 True。"""
    if not isinstance(cfg, dict):
        return False
    path = config_path or DEFAULT_CONFIG_PATH
    try:
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def save_last_source_dir(path, config_path=None):
    """记住用户手动选过的微信文件目录；仅在目录真实存在时写入，保留其他配置项。"""
    if not isinstance(path, str) or not os.path.isdir(path):
        return False
    cfg = read_config(config_path)
    cfg[LAST_SOURCE_KEY] = _norm(path)
    return save_config(cfg, config_path)


def load_last_source_dir(config_path=None):
    """读取上次手动选过的目录；不存在或已失效时返回 None。"""
    cfg = read_config(config_path)
    p = cfg.get(LAST_SOURCE_KEY)
    if isinstance(p, str) and p and os.path.isdir(p):
        return _norm(p)
    return None


def _scan_for_wechat(root, max_depth=4):
    """在 root 下有限深度搜索含 FileStorage 或 msg 特征目录的位置。"""
    if not os.path.isdir(root):
        return None
    for dirpath, dirnames, _ in os.walk(root):
        depth = dirpath[len(root):].count(os.sep)
        if depth > max_depth:
            dirnames[:] = []
            continue
        for marker in ("FileStorage", "msg"):
            if marker in dirnames:
                return dirpath
    return None


def _fixed_drives():
    """Windows 固定盘根目录列表（排除网络盘/可移动盘）；其他平台返回空。"""
    if os.name != "nt":
        return []
    try:
        import ctypes
        get_drive_type = ctypes.windll.kernel32.GetDriveTypeW
    except Exception:
        return []
    out = []
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = letter + ":\\"
        if os.path.isdir(root) and get_drive_type(root) == 3:  # DRIVE_FIXED
            out.append(root)
    return out


def _fixed_candidates(home, drives=None):
    """固定候选目录：家目录常见名 + 其他固定盘常见名（含一层 wechat files 子目录）。"""
    out = []
    for name in COMMON_NAMES:
        out.append(os.path.join(home, "Documents", name))
        out.append(os.path.join(home, name))
    roots = _fixed_drives() if drives is None else list(drives)
    for root in roots:
        # 先查嵌套包裹目录，再查浅层：Windows 大小写不敏感时，
        # D:\wechat files\WeChat Files 否则会被 D:\WeChat Files 误命中为外层目录
        for name in COMMON_NAMES:
            out.append(os.path.join(root, "wechat files", name))
            out.append(os.path.join(root, name, name))
        for name in COMMON_NAMES:
            out.append(os.path.join(root, name))
    return out


def find_wechat_files_dir(config_path=None, home=None, env=None, drives=None,
                          use_memory=True):
    """按优先级探测微信文件目录，找不到返回 None。"""
    home = home or os.path.expanduser("~")
    env = os.environ if env is None else env
    explicit = env.get("WECHAT_FILES_DIR")
    if isinstance(explicit, str) and os.path.isdir(explicit):
        return _norm(explicit)
    if use_memory:
        last = load_last_source_dir(config_path)
        if last:
            return last
    for c in _fixed_candidates(home, drives=drives):
        if os.path.isdir(c):
            return _norm(c)
    found = _scan_for_wechat(os.path.join(home, "Documents"), max_depth=4)
    return _norm(found) if found else None
