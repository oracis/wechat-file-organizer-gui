# -*- coding: utf-8 -*-
"""v2.12.7 ClawHub 新暴露 5 处缺口的实现级回归测试。

1. Windows 回收前置按实际卷判定（GetVolumePathNameW / 卷 GUID）
2. POSIX 固定卷正向证明（sysfs / IOKit），可移动与未知卷 fail-closed
3. 回收站元数据先做 realpath 校验再读取
4. 分享列表只认精确注册文件，不枚举 SHARE_DIR
5. 备份列表/详情/恢复只认显式注册任务，不发现默认根 bk-*
"""
import ctypes
import importlib.util
import io
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import wechat_manager as m  # noqa: E402

SKILL_DIR = os.path.normpath(os.path.join(
    os.path.expanduser("~"), ".workbuddy", "skills",
    "wechat-file-organizer", "scripts"))


def _load_skill_organize():
    path = os.path.join(SKILL_DIR, "organize.py")
    if not os.path.isfile(path):
        return None
    saved_path = list(sys.path)
    saved_i18n = sys.modules.pop("i18n", None)
    sys.path.insert(0, SKILL_DIR)
    try:
        spec = importlib.util.spec_from_file_location("wfo_skill_organize_2127b", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved_path
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n
        else:
            sys.modules.pop("i18n", None)
    return mod


def _fake_kernel32(dtype=3, vol="C:\\",
                   guid=r"\\?\Volume{11111111-2222-3333-4444-555555555555}\\",
                   attrs=0x80, vol_ok=True, guid_ok=True):
    def GetVolumePathNameW(path, buf, n):
        if not vol_ok:
            return 0
        buf.value = vol
        return 1

    def GetVolumeNameForVolumeMountPointW(mount, buf, n):
        if not guid_ok:
            return 0
        buf.value = guid
        return 1

    def GetDriveTypeW(mount):
        return dtype

    def GetFileAttributesW(path):
        return attrs

    return types.SimpleNamespace(
        GetVolumePathNameW=GetVolumePathNameW,
        GetVolumeNameForVolumeMountPointW=GetVolumeNameForVolumeMountPointW,
        GetDriveTypeW=GetDriveTypeW,
        GetFileAttributesW=GetFileAttributesW,
    )


class TestWindowsActualVolume(unittest.TestCase):
    @unittest.skipUnless(hasattr(ctypes, "WinDLL"), "仅 Windows")
    def test_recycle_volume_uses_actual_volume_and_rejects_unsafe_cases(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        target = os.path.join(tempfile.gettempdir(), "wfo_volume_probe.txt")
        with mock.patch.object(ctypes, "WinDLL", return_value=_fake_kernel32()), \
             mock.patch.object(org.os.path, "isdir", return_value=True):
            self.assertEqual(org._win_recycle_volume(target),
                             (True, "", "C:\\"))
            self.assertEqual(org._recycle_available(target), (True, ""))

        # 目录卷挂载点（GetVolumePathNameW 返回非盘符根）
        with mock.patch.object(ctypes, "WinDLL",
                               return_value=_fake_kernel32(vol="C:\\mnt\\usb\\")), \
             mock.patch.object(org.os.path, "isdir", return_value=True):
            self.assertEqual(org._win_recycle_volume(target)[1],
                             "volume_mount_point")
            self.assertEqual(org._recycle_available(target)[1],
                             "volume_mount_point")

        # 重解析点（junction / symlink）
        with mock.patch.object(ctypes, "WinDLL",
                               return_value=_fake_kernel32(attrs=0x400)):
            self.assertEqual(org._win_recycle_volume(target)[1], "reparse_point")

        # 非固定盘
        with mock.patch.object(ctypes, "WinDLL",
                               return_value=_fake_kernel32(dtype=2)):
            self.assertEqual(org._win_recycle_volume(target)[1],
                             "non_fixed_volume")

        # 卷 GUID 查询失败 / 回收站目录不存在
        with mock.patch.object(ctypes, "WinDLL",
                               return_value=_fake_kernel32(guid_ok=False)):
            self.assertEqual(org._win_recycle_volume(target)[1], "unknown_volume")
        with mock.patch.object(ctypes, "WinDLL",
                               return_value=_fake_kernel32()), \
             mock.patch.object(org.os.path, "isdir", return_value=False):
            self.assertEqual(org._win_recycle_volume(target)[1],
                             "no_recycle_bin_volume")

    @unittest.skipUnless(hasattr(ctypes, "WinDLL"), "仅 Windows")
    def test_pathguard_windows_rejects_mount_point_and_reparse(self):
        target = os.path.join(tempfile.gettempdir(), "wfo_pathguard_probe.txt")
        with mock.patch.object(ctypes, "WinDLL", return_value=_fake_kernel32()):
            self.assertFalse(pathguard.is_network_path(target))
        with mock.patch.object(ctypes, "WinDLL",
                               return_value=_fake_kernel32(vol="C:\\mnt\\usb\\")):
            self.assertTrue(pathguard.is_network_path(target))
        with mock.patch.object(ctypes, "WinDLL",
                               return_value=_fake_kernel32(attrs=0x400)):
            self.assertTrue(pathguard.is_network_path(target))


class TestPosixFixedVolume(unittest.TestCase):
    def test_linux_sysfs_distinguishes_fixed_and_removable(self):
        with mock.patch.object(pathguard.os, "listdir", return_value=["sda", "sdb"]), \
             mock.patch.object(pathguard, "_read_sysfs",
                               side_effect=lambda p, limit=64: (
                                   "0" if "/sda/" in p else "1")):
            self.assertTrue(pathguard._linux_fixed_device("/dev/sda1", "rw"))
            self.assertTrue(pathguard._linux_fixed_device("/dev/sda", "rw"))
            self.assertFalse(pathguard._linux_fixed_device("/dev/sdb1", "rw"))
            self.assertFalse(pathguard._linux_fixed_device("/dev/sda1", "rw,removable"))
            self.assertFalse(pathguard._linux_fixed_device("/dev/root", "rw"))
            self.assertFalse(pathguard._linux_fixed_device("/dev/mapper/x", "rw"))
        # 逻辑卷仅在所有底层设备固定时放行
        with mock.patch.object(pathguard.os, "listdir",
                               side_effect=lambda p: ["sda", "sdb"] if "slaves" in p else []), \
             mock.patch.object(pathguard, "_read_sysfs",
                               side_effect=lambda p, limit=64: (
                                   "0" if "/sda/" in p else "1")):
            self.assertFalse(pathguard._linux_fixed_device("/dev/dm-0", "rw"))
        with mock.patch.object(pathguard.os, "listdir",
                               side_effect=lambda p: ["sda"] if "slaves" in p else []), \
             mock.patch.object(pathguard, "_read_sysfs", return_value="0"):
            self.assertTrue(pathguard._linux_fixed_device("/dev/dm-0", "rw"))

    def test_posix_guards_reject_removable_and_unknown_mounts(self):
        base = tempfile.mkdtemp(prefix="wfo_fixed_")
        try:
            mp = os.path.normcase(os.path.realpath(base))
            real_open = open

            def fake_mounts(text):
                def _open(path, *a, **kw):
                    if path in ("/proc/mounts", "/etc/mtab"):
                        return io.StringIO(text)
                    return real_open(path, *a, **kw)
                return _open

            stat_fixed = types.SimpleNamespace(
                f_flags=0, f_type=0xEF53, f_mntfromname="/dev/sda1")
            stat_removable = types.SimpleNamespace(
                f_flags=0, f_type=0xEF53, f_mntfromname="/dev/sdb1")
            with mock.patch.object(pathguard.os, "name", "posix"), \
                 mock.patch.object(pathguard.sys, "platform", "linux"), \
                 mock.patch.object(pathguard.os, "statvfs",
                                   return_value=stat_removable, create=True), \
                 mock.patch.object(pathguard.os.path, "isdir",
                                   side_effect=lambda p: p == "/sys/block"), \
                 mock.patch.object(pathguard.os, "listdir", return_value=["sda", "sdb"]), \
                 mock.patch.object(pathguard, "_read_sysfs",
                                   side_effect=lambda p, limit=64: (
                                       "0" if "/sda/" in p else "1")), \
                 mock.patch("builtins.open",
                            side_effect=fake_mounts("/dev/sdb1 %s ext4 rw 0 0\n" % mp)):
                self.assertFalse(pathguard._posix_local_volume(base))
                self.assertTrue(pathguard.is_network_path(base))
                self.assertEqual(pathguard.guard_output_dir(base, [base])[1],
                                 "network_path")
                self.assertEqual(pathguard.guard_delete_target(base, [base])[1],
                                 "network_path")

            # 固定卷（设备 sysfs 明确 removable=0）则放行
            with mock.patch.object(pathguard.os, "name", "posix"), \
                 mock.patch.object(pathguard.sys, "platform", "linux"), \
                 mock.patch.object(pathguard.os, "statvfs",
                                   return_value=stat_fixed, create=True), \
                 mock.patch.object(pathguard.os.path, "isdir",
                                   side_effect=lambda p: p == "/sys/block"), \
                 mock.patch.object(pathguard.os, "listdir", return_value=["sda", "sdb"]), \
                 mock.patch.object(pathguard, "_read_sysfs", return_value="0"), \
                 mock.patch("builtins.open",
                            side_effect=fake_mounts("/dev/sda1 %s ext4 rw 0 0\n" % mp)):
                self.assertTrue(pathguard._posix_local_volume(base))
                self.assertFalse(pathguard.is_network_path(base))

            # 无挂载表 / 无设备元数据时 fail-closed
            with mock.patch.object(pathguard.os, "name", "posix"), \
                 mock.patch.object(pathguard.sys, "platform", "linux"), \
                 mock.patch.object(pathguard.os, "statvfs",
                                   return_value=stat_fixed, create=True), \
                 mock.patch("builtins.open", side_effect=OSError("no mounts")):
                self.assertFalse(pathguard._posix_local_volume(base))
        finally:
            import shutil
            shutil.rmtree(base, ignore_errors=True)

    def test_macos_requires_positive_device_metadata(self):
        base = tempfile.mkdtemp(prefix="wfo_macvol_")
        try:
            stat_local = types.SimpleNamespace(f_flags=0x100, f_type=0x1F,
                                               f_mntfromname="/dev/disk3s1")
            mounts = "/dev/disk3s1 %s apfs rw 0 0\n" % os.path.normcase(
                os.path.realpath(base))
            real_open = open

            def fake_open(path, *a, **kw):
                if path in ("/proc/mounts", "/etc/mtab"):
                    return io.StringIO(mounts)
                return real_open(path, *a, **kw)

            with mock.patch.object(pathguard.os, "name", "posix"), \
                 mock.patch.object(pathguard.sys, "platform", "darwin"), \
                 mock.patch.object(pathguard.os, "statvfs",
                                   return_value=stat_local, create=True), \
                 mock.patch("builtins.open", side_effect=fake_open), \
                 mock.patch.object(pathguard, "_macos_fixed_device",
                                   return_value=False):
                self.assertFalse(pathguard._posix_local_volume(base))
            with mock.patch.object(pathguard.os, "name", "posix"), \
                 mock.patch.object(pathguard.sys, "platform", "darwin"), \
                 mock.patch.object(pathguard.os, "statvfs",
                                   return_value=stat_local, create=True), \
                 mock.patch("builtins.open", side_effect=fake_open), \
                 mock.patch.object(pathguard, "_macos_fixed_device",
                                   return_value=True):
                self.assertTrue(pathguard._posix_local_volume(base))
            # MNT_REMOVABLE 置位时直接拒绝
            with mock.patch.object(pathguard.os, "name", "posix"), \
                 mock.patch.object(pathguard.sys, "platform", "darwin"), \
                 mock.patch.object(pathguard.os, "statvfs",
                                   return_value=types.SimpleNamespace(
                                       f_flags=0x104, f_type=0x1F,
                                       f_mntfromname="/dev/disk3s1"), create=True), \
                 mock.patch("builtins.open", side_effect=fake_open), \
                 mock.patch.object(pathguard, "_macos_fixed_device",
                                   return_value=True):
                self.assertFalse(pathguard._posix_local_volume(base))
        finally:
            import shutil
            shutil.rmtree(base, ignore_errors=True)


class TestTrashMetaValidatedBeforeRead(unittest.TestCase):
    def _link(self, src, dst):
        try:
            os.symlink(src, dst)
            return
        except (OSError, NotImplementedError):
            pass
        if os.path.isdir(src):
            try:
                import _winapi
                _winapi.CreateJunction(src, dst)
                return
            except (OSError, ImportError, AttributeError):
                pass
        self.skipTest("当前环境不允许创建符号链接或 junction")

    def test_planted_box_and_meta_symlink_are_never_read(self):
        with Sandbox() as sb:
            os.makedirs(m.TRASH_DIR, exist_ok=True)
            outside = os.path.join(sb.tmp, "outside")
            os.makedirs(outside, exist_ok=True)
            secret = os.path.join(outside, "meta.json")
            with open(secret, "w", encoding="utf-8") as f:
                json.dump({"id": "LEAKED", "files": []}, f)
            self._link(outside, os.path.join(m.TRASH_DIR, "planted-box"))
            good = os.path.join(m.TRASH_DIR, "20261228-210000-aabbcc")
            os.makedirs(good, exist_ok=True)
            with open(os.path.join(good, "meta.json"), "w",
                      encoding="utf-8") as f:
                json.dump({"id": "LOCAL"}, f)

            self.assertEqual([x["id"] for x in m.app_trash_list()], ["LOCAL"])
            self.assertEqual(m._load_trash_meta("planted-box"), (None, None))
            # meta.json 为符号链接时，即使指向 TRASH_DIR 内也不得读取
            with mock.patch.object(os.path, "islink",
                                   side_effect=lambda p: os.path.basename(p) == "meta.json"):
                self.assertEqual(m._load_trash_meta("20261228-210000-aabbcc"),
                                 (None, None))
                self.assertEqual(m.app_trash_list(), [])
            for bad in ("..", "../outside", "a/b", "a\\b", ".", ""):
                self.assertFalse(m._valid_trash_id(bad))
                self.assertEqual(m._load_trash_meta(bad), (None, None))

    def test_valid_trash_entry_still_lists(self):
        with Sandbox() as sb:
            p = sb.mkfile("doc.pdf", b"PDF", base=sb.dest)
            tid = m.app_trash_add([p])["id"]
            items = m.app_trash_list()
            self.assertEqual([x["id"] for x in items], [tid])


class TestShareExactRegisteredOnly(unittest.TestCase):
    def test_unregistered_zip_never_stat_or_read(self):
        with Sandbox() as sb:
            os.makedirs(m.SHARE_DIR, exist_ok=True)
            planted = os.path.join(m.SHARE_DIR, "planted.zip")
            with open(planted, "wb") as f:
                f.write(b"PK\x05\x06" + b"\x00" * 18)
            with m.SHARE_HISTORY_LOCK:
                m._share_history_add({"path": planted, "name": "planted.zip",
                                      "time": "2026-12-28", "n": 0, "bytes": 22})
            with mock.patch.object(m, "_zip_meta", wraps=m._zip_meta) as meta_read:
                self.assertEqual(m.share_list()["items"], [])
                meta_read.assert_not_called()
            self.assertFalse(m._share_in_scope(planted))

            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            r = m.share_zip([p])
            self.assertTrue(r["ok"], r)
            registered = pathguard.canonical(r["path"])
            with mock.patch.object(m, "_zip_meta", wraps=m._zip_meta) as meta_read:
                items = m.share_list()["items"]
                self.assertEqual([x["path"] for x in items], [registered])
                self.assertEqual(meta_read.call_count, 1)
                meta_read.assert_called_once_with(registered, mock.ANY)


class TestBackupExplicitRegistryOnly(unittest.TestCase):
    def test_default_dir_planted_task_is_never_listed_loaded_or_restored(self):
        with Sandbox() as sb:
            os.makedirs(m.BACKUP_DIR, exist_ok=True)
            planted = os.path.join(m.BACKUP_DIR, "bk-planted")
            os.makedirs(planted, exist_ok=True)
            with open(os.path.join(planted, "manifest.json"), "w",
                      encoding="utf-8") as f:
                json.dump({"id": "planted", "time": "2026-12-28",
                           "files": [{"orig": os.path.join(sb.dest, "x.pdf"),
                                      "rel": "x.pdf", "name": "x.pdf", "size": 1}]}, f)
            with open(os.path.join(planted, "x.pdf"), "wb") as f:
                f.write(b"X")
            self.assertEqual(m.backup_list(), [])
            self.assertEqual(m._backup_meta("planted"), (None, None))
            self.assertIsNone(m.backup_file_detail("planted"))
            self.assertFalse(m.backup_restore("planted")["ok"])
            self.assertFalse(m.backup_delete("planted")["ok"])
            self.assertTrue(os.path.isfile(os.path.join(planted, "x.pdf")))

            # 合法创建并登记后方可读取
            p = sb.mkfile("real.pdf", b"REAL", base=sb.src)
            r = m.backup_create([p])
            self.assertTrue(r["ok"], r)
            self.assertEqual([x["id"] for x in m.backup_list()], [r["id"]])
            meta, task = m._backup_meta(r["id"])
            self.assertEqual(meta["id"], r["id"])
            self.assertTrue(task.endswith("bk-" + r["id"]))
            self.assertEqual(len(m.backup_file_detail(r["id"])["files"]), 1)

    def test_registered_manifest_symlink_and_manifest_rel_escape_rejected(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.src)
            bid = m.backup_create([p])["id"]
            task = os.path.join(os.path.realpath(m.BACKUP_DIR), "bk-" + bid)
            meta_path = os.path.join(task, "manifest.json")
            outside = os.path.join(sb.tmp, "external.json")
            with open(outside, "w", encoding="utf-8") as f:
                json.dump({"id": "external", "files": []}, f)
            try:
                os.symlink(outside, meta_path)
                linked = True
            except (OSError, NotImplementedError):
                linked = False
                with mock.patch.object(os.path, "islink",
                                       side_effect=lambda p: p == meta_path):
                    self.assertEqual(m._backup_meta(bid), (None, None))
                    self.assertEqual(m.backup_list(), [])
            if linked:
                self.assertEqual(m._backup_meta(bid), (None, None))
                self.assertEqual(m.backup_list(), [])
                os.remove(meta_path)
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump({"id": bid, "time": "2026-12-28",
                           "files": [{"rel": "../outside.txt", "name": "evil.txt"}]}, f)
            self.assertEqual(m.backup_file_detail(bid)["files"], [])


if __name__ == "__main__":
    unittest.main()
