# -*- coding: utf-8 -*-
"""实现级路径边界守卫（纯标准库；只读元数据，不修改任何文件）。

除路径规范化与前后缀比较外，本地卷判定会只读查询文件系统元数据
（statvfs / GetDiskFreeSpaceExW）与系统挂载表（/proc/mounts 或 /etc/mtab），
用于区分本地固定卷与网络/可移动卷；本模块从不写入或修改磁盘文件。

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
    # allowed_roots 通常为目录根，也可为精确文件根（如本应用生成的 ZIP）；
    # c 已确认是普通文件，因此 is_same_or_within 对目录根与 is_within 等价。
    if not any(is_same_or_within(c, a) for a in allowed_roots or ()):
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


# 仅接受明确为本地固定存储的卷类型；其余（远程/可移动/未知/无法分类）一律拒绝。
_WIN_DRIVE_FIXED = 3
# 常见网络/虚拟文件系统魔数（Linux/BSD statvfs.f_type）；命中即拒绝。
_NET_FS_TYPES = frozenset((
    0x6969,       # NFS
    0x517B,       # SMB
    0xFF534D42,   # CIFS
    0xFE7374BE,   # SMB2
    0x61756673,   # AFP
    0x65735546,   # FUSE
))
# 明确可判定为本地文件系统的类型白名单（/proc/mounts fstype）。
_LOCAL_FSTYPES = frozenset((
    "ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "f2fs",
    "ntfs", "ntfs3", "exfat", "fat", "vfat", "msdos",
    "apfs", "hfs", "hfsplus", "tmpfs", "overlay",
))


def _nearest_existing(path):
    """返回 path 自身或最近的已存在祖先，用于新目标路径的卷判定。"""
    cur = os.path.abspath(path)
    while True:
        if os.path.exists(cur):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return ""
        cur = parent


def _posix_local_volume(path):
    """POSIX 侧正向证明本地卷：判不准一律返回 False（即按网络路径拒绝）。"""
    try:
        target = _nearest_existing(path)
        if not target:
            return False
        st = os.statvfs(target)
        flags = getattr(st, "f_flags", 0)
        # macOS/BSD：ST_LOCAL 必须置位，ST_RDONLY 不可置位
        if hasattr(os, "statvfs") and hasattr(st, "f_flags"):
            if hasattr(os, "ST_LOCAL") and not (flags & os.ST_LOCAL):
                return False
            if hasattr(os, "ST_RDONLY") and (flags & os.ST_RDONLY):
                return False
        if getattr(st, "f_type", 0) in _NET_FS_TYPES:
            return False
        # Linux：按最长挂载点匹配 fstype，仅白名单本地类型放行
        mounts = ""
        for m in ("/proc/mounts", "/etc/mtab"):
            try:
                with open(m, encoding="utf-8", errors="replace") as f:
                    mounts = f.read()
                break
            except OSError:
                continue
        if mounts:
            best_len, fstype = -1, ""
            nc = os.path.normcase(os.path.realpath(target))
            for line in mounts.splitlines():
                parts = line.split()
                if len(parts) < 3:
                    continue
                mp = os.path.normcase(parts[1])
                if (nc == mp or nc.startswith(mp.rstrip("/") + "/")) and len(mp) > best_len:
                    best_len, fstype = len(mp), parts[2].lower()
            return fstype in _LOCAL_FSTYPES
        # 无挂载表时，仅 macOS 的 ST_LOCAL 可作为正向证据
        return bool(flags & getattr(os, "ST_LOCAL", 0))
    except (OSError, ValueError):
        return False


def is_network_path(path):
    """识别 UNC / 网络挂载 / 未知或不可分类存储（fail-closed：判不准即拒绝）。"""
    p = str(path or "")
    if not p or "\x00" in p:
        return True
    if p.startswith("\\\\") or p.startswith("//"):
        return True
    if os.name == "nt":
        import ctypes
        try:
            drive = os.path.splitdrive(os.path.abspath(p))[0] + "\\"
            dtype = ctypes.WinDLL("kernel32").GetDriveTypeW(drive)
            return dtype != _WIN_DRIVE_FIXED  # 仅 DRIVE_FIXED 视为本地
        except Exception:
            return True
    return not _posix_local_volume(p)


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
