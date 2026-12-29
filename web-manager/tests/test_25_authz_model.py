# -*- coding: utf-8 -*-
"""v2.12.6 授权模型结构性收口回归测试。"""
import ast
import importlib.util
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import vault  # noqa: E402
import wechat_manager as m  # noqa: E402

SKILL_ORGANIZE = os.path.normpath(os.path.join(
    os.path.expanduser("~"), ".workbuddy", "skills",
    "wechat-file-organizer", "scripts", "organize.py"))


def _load_skill_organize():
    if not os.path.isfile(SKILL_ORGANIZE):
        return None
    sk_dir = os.path.dirname(SKILL_ORGANIZE)
    saved_path = list(sys.path)
    saved_i18n = sys.modules.pop("i18n", None)
    sys.path.insert(0, sk_dir)
    try:
        spec = importlib.util.spec_from_file_location("wfo_skill_organize", SKILL_ORGANIZE)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved_path
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n
        else:
            sys.modules.pop("i18n", None)
    return mod


class TestNarrowSourceAuthorization(unittest.TestCase):
    def test_receive_roots_are_narrow_and_reject_generic_file_dir(self):
        with Sandbox() as sb:
            broad = os.path.join(sb.tmp, "broad")
            acc = os.path.join(broad, "wxid_a")
            os.makedirs(os.path.join(acc, "msg", "file"), exist_ok=True)
            os.makedirs(os.path.join(acc, "FileStorage", "File"), exist_ok=True)
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": broad}):
                roots = m.wechat_receive_roots(broad)
                self.assertEqual(
                    sorted(roots),
                    sorted([os.path.realpath(os.path.join(acc, "msg", "file")),
                            os.path.realpath(os.path.join(acc, "FileStorage", "File"))]))
                self.assertNotIn(os.path.realpath(broad), m._authorized_source_roots())
                self.assertNotIn(os.path.realpath(acc), m._authorized_source_roots())

            generic = os.path.join(sb.tmp, "plain")
            os.makedirs(os.path.join(generic, "File"), exist_ok=True)
            self.assertEqual(m.wechat_receive_roots(generic), [])

    def test_sources_add_rejects_arbitrary_directory_and_authorizes_only_receive_subdir(self):
        with Sandbox() as sb:
            sb.start_server()
            broad = os.path.join(sb.tmp, "added")
            os.makedirs(broad, exist_ok=True)
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": broad}):
                st, data = sb.api("/api/sources/add", {"path": broad})
                self.assertFalse(data["ok"])
                rec = os.path.join(broad, "wxid_b", "msg", "file")
                os.makedirs(rec, exist_ok=True)
                st, data = sb.api("/api/sources/add", {"path": broad})
                self.assertTrue(data["ok"], data)
                self.assertIn(os.path.realpath(rec), m._input_roots())
                inside = os.path.join(rec, "ok.pdf")
                with open(inside, "wb") as f:
                    f.write(b"OK")
                self.assertTrue(m._guard_input(inside)[0])
            self.assertNotIn(os.path.realpath(broad), m._input_roots())
            outsider = os.path.join(broad, "unrelated.pdf")
            with open(outsider, "wb") as f:
                f.write(b"NO")
            self.assertFalse(m._guard_input(outsider)[0])


class TestExplicitBackupAndShareRegistry(unittest.TestCase):
    def test_preexisting_bk_dir_is_never_authorized(self):
        with Sandbox() as sb:
            custom = os.path.join(sb.tmp, "ext_backups")
            pre = os.path.join(custom, "bk-preexisting")
            os.makedirs(pre, exist_ok=True)
            with open(os.path.join(pre, "manifest.json"), "w", encoding="utf-8") as f:
                json.dump({"id": "preexisting", "time": "2026-01-01", "files": []}, f)
            leaked = os.path.join(pre, "secret.txt")
            with open(leaked, "wb") as f:
                f.write(b"SECRET")
            self.assertEqual(m._registered_backup_roots(), [])
            self.assertFalse(m._guard_input(leaked)[0])
            self.assertNotIn(os.path.realpath(pre), m._input_roots())
            self.assertNotIn(os.path.realpath(pre), m._output_roots())
            self.assertNotIn(os.path.realpath(pre), m._delete_roots())
            self.assertEqual(m.backup_list(), [])

    def test_backup_creates_and_registers_exact_task_dir(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            custom = os.path.join(sb.tmp, "my_backups")
            res = m.backup_create([p], dest=custom)
            self.assertTrue(res["ok"], res)
            task = os.path.join(os.path.realpath(custom), "bk-" + res["id"])
            self.assertEqual(m._registered_backup_roots(), [task])
            self.assertNotIn(os.path.realpath(custom), m._input_roots())
            self.assertNotIn(os.path.realpath(custom), m._output_roots())

    def test_share_list_ignores_unregistered_history_paths(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            r = m.share_zip([p])
            self.assertTrue(r["ok"], r)
            outsider = os.path.join(sb.tmp, "unregistered.zip")
            with open(outsider, "wb") as f:
                f.write(b"ZIP")
            with m.SHARE_HISTORY_LOCK:
                m._share_history_add({"path": outsider, "name": "unregistered.zip",
                                      "time": "2026-12-28", "n": 0, "bytes": 3})
            paths = [x["path"] for x in m.share_list()["items"]]
            self.assertIn(os.path.abspath(r["path"]), paths)
            self.assertNotIn(os.path.abspath(outsider), paths)


class TestVaultStrictPolicyAndStorage(unittest.TestCase):
    def test_policy_is_required(self):
        d = os.path.join(os.environ.get("TEMP", "/tmp"), "wfo_vpol_" + os.urandom(3).hex())
        os.makedirs(d, exist_ok=True)
        try:
            v = vault.Vault(os.path.join(d, "vault"))
            self.assertTrue(v.init("secret123")["ok"])
            src = os.path.join(d, "a.txt")
            with open(src, "wb") as f:
                f.write(b"DATA")
            res = v.add([src])
            self.assertEqual(res["n"], 0)
            self.assertIn("outside_authorized_root", str(res["failed"]))
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_storage_symlink_is_rejected(self):
        from unittest import mock
        d = os.path.join(os.environ.get("TEMP", "/tmp"), "wfo_vsym_" + os.urandom(3).hex())
        os.makedirs(d, exist_ok=True)
        try:
            v = vault.Vault(os.path.join(d, "vault"),
                            authorized_roots=[d], export_roots=[d])
            self.assertTrue(v.init("secret123")["ok"])
            blob = os.path.join(v.blob_dir, "0123456789ab-0123456789ab.bin")
            with mock.patch("os.path.islink", side_effect=lambda p: p == v.blob_dir):
                ok, reason = v._guard_storage(blob)
                self.assertFalse(ok)
                self.assertEqual(reason, "storage_symlink")
                with self.assertRaises(ValueError):
                    v._blob_path("0123456789ab-0123456789ab")
                self.assertFalse(v.unlock("secret123")["ok"])
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)


class TestSystemOpenAndDestGuards(unittest.TestCase):
    def test_no_webbrowser_import_and_local_url_only(self):
        with open(m.__file__, encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn("webbrowser", [a.name for a in node.names])
            elif isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, "webbrowser")
        self.assertFalse(m._open_local_url("https://example.com/"))
        self.assertFalse(m._open_local_url("http://127.0.0.1:8765/../../etc"))
        self.assertTrue(hasattr(m, "_open_local_url"))

    def test_export_target_guard_rejects_outside_path(self):
        with Sandbox() as sb:
            outside = os.path.join(sb.tmp, "outside_dir")
            os.makedirs(outside, exist_ok=True)
            self.assertFalse(m.pathguard.guard_destination(
                os.path.join(outside, "x.pdf"), [os.path.realpath(sb.dest)], [])[0])
            self.assertTrue(m.pathguard.guard_destination(
                os.path.join(sb.dest, "x.pdf"), [os.path.realpath(sb.dest)], [])[0])


class TestSkillOrganizeStrictSource(unittest.TestCase):
    def test_generic_file_child_is_rejected(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = os.path.join(os.environ.get("TEMP", "/tmp"),
                            "wfo_src_" + os.urandom(3).hex())
        os.makedirs(os.path.join(base, "File"), exist_ok=True)
        with open(os.path.join(base, "unrelated.pdf"), "wb") as f:
            f.write(b"NO")
        try:
            self.assertFalse(org._is_recognized_wechat_source(base))
            self.assertEqual(org.discover_accounts(base), [])
        finally:
            import shutil
            shutil.rmtree(base, ignore_errors=True)

    def test_real_wechat_layout_collects_only_receive_dir(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = os.path.join(os.environ.get("TEMP", "/tmp"),
                            "wfo_wx_" + os.urandom(3).hex())
        rec = os.path.join(base, "acct_a", "msg", "file")
        os.makedirs(rec, exist_ok=True)
        os.makedirs(os.path.join(base, "acct_a", "msg", "attach"), exist_ok=True)
        with open(os.path.join(rec, "a.pdf"), "wb") as f:
            f.write(b"OK")
        with open(os.path.join(base, "acct_a", "msg", "attach", "b.pdf"), "wb") as f:
            f.write(b"NO")
        try:
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": base}):
                self.assertTrue(org._is_recognized_wechat_source(base))
                files = [p for p, _ in org.collect_files([base])]
                self.assertEqual([os.path.basename(p) for p in files], ["a.pdf"])
        finally:
            import shutil
            shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
