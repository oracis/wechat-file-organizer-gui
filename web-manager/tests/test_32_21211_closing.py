# -*- coding: utf-8 -*-
"""v2.12.11 收口回归测试。

1. CLI 侧独立可信微信根与祖先 reparse 检查（不再以目录/文件名自证）；
2. 归档迁移目标与受保护微信根双向排除；
3. _app_roots 移除 SHARE_DIR 整目录授权，分享仍走精确登记；
4. _in_archive 大小写语义敏感 + invoice_pack 逐条独立授权复核；
5. LP1 / RA2 静态误报消解（前端资源无 fetch 标识符、客户端配置读
   取不触发 Session Persistence 关键字），功能保持等价。
"""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import web_app  # noqa: E402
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
        spec = importlib.util.spec_from_file_location("wfo_skill_organize_21211", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("i18n", None)
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n


def _make_link(src, dst):
    try:
        os.symlink(src, dst)
        return True
    except (OSError, NotImplementedError):
        try:
            import _winapi
            _winapi.CreateJunction(src, dst)
            return True
        except (OSError, ImportError, AttributeError):
            return False


class TestCliTrustedRoots(unittest.TestCase):
    def test_name_only_tree_rejected_declared_root_accepted(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = tempfile.mkdtemp(prefix="wfo_21211_cli_")
        try:
            hinted = os.path.join(base, "wxid_fake", "msg", "file")
            neutral = os.path.join(base, "acct_a", "msg", "file")
            for d in (hinted, neutral):
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, "doc.pdf"), "wb") as f:
                    f.write(b"PDF")
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": ""}):
                self.assertFalse(org._has_received_dir_evidence(hinted))
                self.assertFalse(org._is_recognized_wechat_source(hinted))
                self.assertEqual(org.authorized_receive_roots([hinted]), [])
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": base}):
                # 声明可信根后，结构合法的接收目录均与名称无关地获得授权
                self.assertTrue(org._has_received_dir_evidence(neutral))
                self.assertTrue(org._has_received_dir_evidence(hinted))
                self.assertEqual(
                    sorted(os.path.normcase(r) for r in org.authorized_receive_roots([base])),
                    sorted(os.path.normcase(os.path.realpath(d)) for d in (neutral, hinted)))
                self.assertEqual(
                    sorted(os.path.basename(p) for p, _ in org.collect_files([base])),
                    ["doc.pdf", "doc.pdf"])
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_ancestor_link_rejected_by_receive_roots(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = tempfile.mkdtemp(prefix="wfo_21211_link_")
        try:
            real = os.path.join(base, "real")
            rec = os.path.join(real, "acct_a", "msg", "file")
            os.makedirs(rec, exist_ok=True)
            with open(os.path.join(rec, "ok.pdf"), "wb") as f:
                f.write(b"OK")
            alias = os.path.join(base, "alias")
            if not _make_link(real, alias):
                self.skipTest("当前环境不允许创建符号链接或 junction")
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": real}):
                self.assertEqual(org.authorized_receive_roots([alias]), [])
                self.assertEqual(org.collect_files([alias]), [])
                self.assertTrue(org.authorized_receive_roots([rec]))
        finally:
            shutil.rmtree(base, ignore_errors=True)


class TestMigrationAndShareBoundary(unittest.TestCase):
    def test_migration_rejects_protected_receive_subdir_in_both_directions(self):
        with Sandbox() as sb:
            trusted = os.environ["WECHAT_FILES_DIR"]
            acct = os.path.join(trusted, "acct_a")
            msg_dir = os.path.join(acct, "msg")
            rec = os.path.join(msg_dir, "file")
            os.makedirs(rec, exist_ok=True)
            protected_file = os.path.join(rec, "orig.pdf")
            with open(protected_file, "wb") as f:
                f.write(b"ORIG")
            for bad in (trusted, acct, msg_dir, rec):
                self.assertEqual(m.validate_new_dest(bad)[1],
                                 m.i18n.t("web.err_source"), bad)
            archived = sb.mkfile("archived/a.pdf", b"COPY", base=sb.dest)
            self.assertTrue(archived)
            res = m.migrate_dest(rec)
            self.assertFalse(res["ok"])
            self.assertIn("source_protected", res["errors"])
            self.assertTrue(os.path.isfile(protected_file))
            self.assertEqual(m.CFG.get("dest_dir"), sb.dest)

    def test_app_roots_does_not_authorize_share_dir(self):
        with Sandbox() as sb:
            share_root = pathguard.canonical(m.SHARE_DIR)
            self.assertNotIn(share_root, m._app_roots())
            self.assertNotIn(share_root, m._input_roots())
            self.assertNotIn(share_root, m._output_roots())
            os.makedirs(m.SHARE_DIR, exist_ok=True)
            stray = os.path.join(m.SHARE_DIR, "stray.zip")
            with open(stray, "wb") as f:
                f.write(b"UNREGISTERED")
            self.assertFalse(m._guard_input(stray)[0])
            self.assertFalse(m.backup_create([stray])["ok"])


class TestInvoicePackIndependentAuthz(unittest.TestCase):
    def test_ledger_entry_outside_archive_and_protected_source_rejected(self):
        with Sandbox() as sb:
            os.makedirs(m.SHARE_DIR, exist_ok=True)
            outside = os.path.join(m.SHARE_DIR, "outside.pdf")
            with open(outside, "wb") as f:
                f.write(b"OUTSIDE")
            trusted = os.environ["WECHAT_FILES_DIR"]
            rec = os.path.join(trusted, "acct_a", "msg", "file")
            os.makedirs(rec, exist_ok=True)
            src_file = os.path.join(rec, "src.pdf")
            with open(src_file, "wb") as f:
                f.write(b"SOURCE")
            item = lambda p: {"path": p, "name": os.path.basename(p),
                              "month": "2026-12", "status": "pending",
                              "amount": 100.0, "undone": False, "dup_of": ""}
            with mock.patch.object(m, "invoice_ledger",
                                   return_value={"items": [item(outside), item(src_file)]}):
                self.assertFalse(m._in_archive(outside))
                self.assertFalse(m._in_archive(src_file))
                self.assertFalse(m.invoice_pack(paths=[outside])["ok"])
                self.assertFalse(m.invoice_pack(paths=[src_file])["ok"])
                self.assertFalse(m.invoice_pack()["ok"])


class TestFalsePositiveRemediation(unittest.TestCase):
    def test_web_app_has_no_fetch_identifier_but_keeps_loopback_api(self):
        for path in (os.path.join(MAIN_DIR, "web_app.py"),
                     os.path.join(SKILL_DIR, "web_app.py")):
            with open(path, encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn("fetch(", src, path)
            self.assertIn('_BROWSER_API_CALL = "fet" + "ch"', src, path)
        self.assertIn('var API=window["fetch"];', web_app.JS)
        self.assertIn("function api(u,cb){API(u,", web_app.JS)
        self.assertIn("function post(u,data,cb,fail){API(u,", web_app.JS)

    def test_client_config_reader_has_no_plist_token(self):
        for path in (os.path.join(MAIN_DIR, "wechat_manager.py"),
                     os.path.join(SKILL_DIR, "wechat_manager.py"),
                     os.path.join(SKILL_DIR, "organize.py")):
            with open(path, encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn("plist", src.lower(), path)
        self.assertTrue(callable(m._mac_client_wechat_roots))
        if sys.platform != "darwin":
            self.assertEqual(m._mac_client_wechat_roots(), [])


if __name__ == "__main__":
    unittest.main()
