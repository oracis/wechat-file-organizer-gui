# -*- coding: utf-8 -*-
"""v2.12.12 收口回归：macOS 可信根、应用回收站精确授权、/api/apply 无永久删除。"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import wechat_manager as m  # noqa: E402

SKILL_DIR = os.path.normpath(os.path.join(
    os.path.expanduser("~"), ".workbuddy", "skills",
    "wechat-file-organizer", "scripts"))
MAIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_skill_organize():
    path = os.path.join(SKILL_DIR, "organize.py")
    if not os.path.isfile(path):
        return None
    saved_path = list(sys.path)
    saved_i18n = sys.modules.pop("i18n", None)
    sys.path.insert(0, SKILL_DIR)
    try:
        spec = importlib.util.spec_from_file_location("wfo_skill_organize_21212", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("i18n", None)
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n


class TestMacTrustedRootPolicy(unittest.TestCase):
    def test_mac_structure_outside_trusted_root_rejected(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = tempfile.mkdtemp(prefix="wfo_21212_mac_")
        try:
            outside = os.path.join(base, "outside", "acct", "Message",
                                   "MessageTemp", "File")
            os.makedirs(outside, exist_ok=True)
            with open(os.path.join(outside, "note.pdf"), "wb") as f:
                f.write(b"NO")
            declared = os.path.join(base, "declared", "acct", "Message",
                                    "MessageTemp", "File")
            os.makedirs(declared, exist_ok=True)
            with open(os.path.join(declared, "ok.pdf"), "wb") as f:
                f.write(b"OK")
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": ""}), \
                    mock.patch.object(org, "PLATFORM", "mac"):
                self.assertFalse(org._is_recognized_wechat_source(
                    os.path.join(base, "outside")))
                self.assertEqual(org.authorized_receive_roots(
                    [os.path.join(base, "outside")]), [])
                self.assertEqual(org.collect_files(
                    [os.path.join(base, "outside")]), [])
            with mock.patch.dict(os.environ,
                                 {"WECHAT_FILES_DIR": os.path.join(base, "declared")}), \
                    mock.patch.object(org, "PLATFORM", "mac"):
                self.assertTrue(org._is_recognized_wechat_source(
                    os.path.join(base, "declared")))
                self.assertIn(os.path.normcase(os.path.realpath(declared)),
                              [os.path.normcase(r) for r in org.authorized_receive_roots(
                                  [os.path.join(base, "declared")])])
        finally:
            shutil.rmtree(base, ignore_errors=True)


class TestArchiveTrashExactRegistration(unittest.TestCase):
    def test_roots_exclude_backup_and_share_directories(self):
        with Sandbox() as sb:
            roots = [os.path.normcase(r) for r in m._archive_roots()]
            self.assertNotIn(os.path.normcase(pathguard.canonical(m.BACKUP_DIR)), roots)
            self.assertNotIn(os.path.normcase(pathguard.canonical(m.SHARE_DIR)), roots)

    def test_app_trash_rejects_unregistered_share_zip_and_restores_registered(self):
        with Sandbox() as sb:
            os.makedirs(m.SHARE_DIR, exist_ok=True)
            stray = os.path.join(m.SHARE_DIR, "stray.zip")
            with open(stray, "wb") as f:
                f.write(b"UNREGISTERED")
            self.assertEqual(m.app_trash_add([stray])["n"], 0)
            self.assertTrue(os.path.isfile(stray))

            # 归档内副本打包成已登记分享 ZIP
            src = sb.mkfile("invoice.pdf", b"INVOICE", base=sb.dest)
            packed = m.share_zip([src], name="report")
            self.assertTrue(packed["ok"], packed)
            registered = [p for p in m._registered_share_files()
                          if os.path.basename(p) == packed.get("name", "")]
            if not registered:
                registered = m._registered_share_files()
            self.assertTrue(registered)
            target = registered[0]
            tid = m.app_trash_add([target])["id"]
            self.assertFalse(os.path.exists(target))
            restored = m.app_trash_restore([tid])
            self.assertEqual(restored["n"], 1, restored)
            self.assertTrue(os.path.isfile(target))

    def test_restore_rejects_unregistered_share_path_even_via_tampered_meta(self):
        with Sandbox() as sb:
            copy = sb.mkfile("copy.pdf", b"COPY", base=sb.dest)
            tid = m.app_trash_add([copy])["id"]
            os.makedirs(m.SHARE_DIR, exist_ok=True)
            unreg = os.path.join(m.SHARE_DIR, "stray.zip")
            with open(unreg, "wb") as f:
                f.write(b"UNREGISTERED")
            meta_path = os.path.join(m.TRASH_DIR, tid, "meta.json")
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            meta["files"][0]["orig"] = unreg
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f)
            res = m.app_trash_restore([tid])
            self.assertEqual(res["n"], 0)
            self.assertTrue(os.path.isfile(unreg))


class TestApplyNoPermanentDelete(unittest.TestCase):
    def test_api_apply_has_no_os_remove_on_failed_target(self):
        for path in (os.path.join(MAIN_DIR, "wechat_manager.py"),
                     os.path.join(SKILL_DIR, "wechat_manager.py")):
            with open(path, encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn("os.remove(target)", src, path)


if __name__ == "__main__":
    unittest.main()
