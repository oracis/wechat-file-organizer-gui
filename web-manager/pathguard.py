# -*- coding: utf-8 -*-
"""实现级路径边界守卫（纯标准库、纯计算，不读写磁盘）。

设计目标：把「只允许操作应用自有副本、绝不触碰微信源文件」从调用方约定
下沉到文件操作本身。所有解析均使用 realpath，能穿透 symlink / junction，
比较使用 normcase 以兼容 Windows 大小写不敏感文件系统。

用法：由调用方（wechat_manager）在每次操作时动态构造 roots 传入，不缓存
模块级路径，确保测试沙箱重定向目录后立即生效。
"""
import os


def canonical(path):
    """规范化为绝对真实路径；失败返回空串。"""
    if not isinstance(path, str) or not path.strip():
        return ""
    try:
        return os.path.realpath(os.path.abspath(path))
    except (OSError, ValueError):
        return ""


def is_within(path, root):
    """path 是否严格位于 root 目录之内（不含 root 本身）。"""
    c, r = canonical(path), canonical(root)
    if not c or not r:
        return False
    try:
        rel = os.path.relpath(c, r)
    except ValueError:
        return False
    if rel == os.curdir or rel.startswith(".." + os.sep) or rel == "..":
        return False
    return os.path.commonpath([os.path.normcase(c),
                               os.path.normcase(r)]) == os.path.normcase(r)


def is_same_or_within(path, root):
    """path 是否等于或位于 root 目录之内（用于目录本身判定）。"""
    c, r = canonical(path), canonical(root)
    if not c or not r:
        return False
    return os.path.normcase(c) == os.path.normcase(r) or is_within(c, r)


def authorized_roots(cfg, app_dirs):
    """返回允许被应用回收/恢复/永久删除的权威根目录。

    仅包含归档目标目录与应用自有数据目录；微信源目录永不加入。
    """
    out = []
    for p in list(app_dirs or []) + [str((cfg or {}).get("dest_dir") or "")]:
        if not p:
            continue
        c = canonical(p)
        if c and c not in out:
            out.append(c)
    return out


def source_roots(cfg):
    """返回禁止触碰的微信源目录。"""
    out = []
    for p in (cfg or {}).get("source_dirs") or []:
        c = canonical(p)
        if c and c not in out:
            out.append(c)
    return out


def guard_file(path, allowed_roots, denied_roots=()):
    """校验一个文件的真实路径：必须在 allowed_roots 内且不在 denied_roots 内。

    返回 (ok: bool, reason: str)。reason 可直接写入操作失败记录。
    """
    c = canonical(path)
    if not c:
        return False, "invalid_path"
    if not os.path.isfile(c):
        return False, "not_a_file"
    for d in denied_roots or ():
        if is_same_or_within(c, d):
            return False, "source_file_protected"
    if not any(is_within(c, a) for a in allowed_roots or ()):
        return False, "outside_authorized_root"
    return True, ""


def guard_inside(path, root):
    """校验路径（文件或目录）严格位于指定根目录内。"""
    c = canonical(path)
    if not c:
        return False, "invalid_path"
    if not is_within(c, root):
        return False, "outside_root"
    return True, ""


def guard_destination(path, allowed_roots, denied_roots=()):
    """校验目标路径边界，不要求文件已存在（用于恢复/写入前检查）。"""
    c = canonical(path)
    if not c:
        return False, "invalid_path"
    for d in denied_roots or ():
        if is_same_or_within(c, d):
            return False, "source_file_protected"
    if not any(is_within(c, a) for a in allowed_roots or ()):
        return False, "outside_authorized_root"
    return True, ""


def is_network_path(path):
    """识别 UNC / 网络挂载路径（fail-closed：判不准时按网络路径处理）。"""
    p = str(path or "")
    if not p or "\x00" in p:
        return True
    if p.startswith("\\\\") or p.startswith("//"):
        return True
    if os.name == "nt":
        import ctypes
        try:
            drive = os.path.splitdrive(os.path.abspath(p))[0] + "\\"
            if ctypes.windll.kernel32.GetDriveTypeW(drive) == 4:  # DRIVE_REMOTE
                return True
        except Exception:
            return True
    return False


def guard_delete_target(path, allowed_roots, denied_roots=()):
    """校验移入系统回收站/永久删除的目标（文件或目录）。

    必须在允许根之内且不等于根本身，绝不可落在微信源目录或网络路径。
    """
    c = canonical(path)
    if not c:
        return False, "invalid_path"
    if not os.path.exists(c):
        return False, "not_found"
    if is_network_path(path):
        return False, "network_path"
    roots = [canonical(x) for x in allowed_roots or ()]
    roots = [x for x in roots if x]
    if os.path.normcase(c) in [os.path.normcase(x) for x in roots]:
        return False, "root_itself_protected"
    for d in denied_roots or ():
        if is_same_or_within(c, d):
            return False, "source_file_protected"
    if not any(is_within(c, a) for a in roots):
        return False, "outside_authorized_root"
    return True, ""


def guard_output_dir(path, allowed_roots, denied_roots=()):
    """校验写入目标目录：必须在已授权根内（或等于根），非网络路径、非源目录。"""
    c = canonical(path)
    if not c or os.path.isfile(c):
        return False, "invalid_dir"
    if is_network_path(path):
        return False, "network_path"
    for d in denied_roots or ():
        if is_same_or_within(c, d):
            return False, "source_file_protected"
    roots = [canonical(x) for x in allowed_roots or ()]
    roots = [x for x in roots if x]
    if not any(os.path.normcase(c) == os.path.normcase(a) or is_within(c, a)
               for a in roots):
        return False, "outside_authorized_root"
    return True, ""


def guard_manifest_rel(rel, root):
    """校验备份清单中的相对路径，拒绝绝对路径、盘符、.. 与逃逸符号链接。

    返回 (ok, 解析后的真实路径)。
    """
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        return False, ""
    if os.path.isabs(rel) or (len(rel) > 1 and rel[1] == ":"):
        return False, ""
    parts = [x for x in rel.replace("\\", "/").split("/") if x != "."]
    if not parts or any(x in ("..", "") for x in parts):
        return False, ""
    p = os.path.join(root, *parts)
    c = canonical(p)
    return bool(c and is_within(c, root)), c
