# -*- coding: utf-8 -*-
"""v2.12.7 精确文件级授权与声明一致性回归测试。"""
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
import invoice as iv  # noqa: E402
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
        spec = importlib.util.spec_from_file_location("wfo_skill_organize_2127", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved_path
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n
        else:
            sys.modules.pop("i18n", None)
    return mod


class TestShareExactFileAuthorization(unittest.TestCase):
    def test_custom_share_zip_authorizes_only_exact_file(self):
        with Sandbox() as sb:
            p = sb.mkfile("报价.pdf", b"PDF", base=sb.dest)
            custom = os.path.join(sb.tmp, "custom share")
            r = m.share_zip([p], dest=custom)
            self.assertTrue(r["ok"], r)
            z = os.path.abspath(r["path"])
            neighbor = os.path.join(custom, "neighbor.pdf")
            with open(neighbor, "wb") as f:
                f.write(b"PRIVATE")
            sub = os.path.join(custom, "sub")
            os.makedirs(sub, exist_ok=True)
            inside_sub = os.path.join(sub, "secret.pdf")
            with open(inside_sub, "wb") as f:
                f.write(b"PRIVATE")

            with open(m.SHARE_FILES_INDEX, encoding="utf-8") as f:
                registered = json.load(f)
            self.assertEqual(registered, [z])
            self.assertEqual(m._registered_share_files(), [z])
            self.assertNotIn(os.path.realpath(custom), m._input_roots())
            self.assertTrue(m._guard_input(z)[0])
            self.assertFalse(m._guard_input(neighbor)[0])
            self.assertFalse(m._guard_input(inside_sub)[0])
            self.assertEqual([x["path"] for x in m.share_list()["items"]], [z])

    def test_legacy_broad_dir_registration_ignored(self):
        with Sandbox() as sb:
            custom = os.path.join(sb.tmp, "legacy")
            os.makedirs(custom, exist_ok=True)
            z = os.path.join(custom, "pack.zip")
            with open(z, "wb") as f:
                f.write(b"PK")
            with open(m.SHARE_FILES_INDEX, "w", encoding="utf-8") as f:
                json.dump([custom, z], f)
            self.assertEqual(m._registered_share_files(), [z])
            self.assertNotIn(os.path.realpath(custom), m._input_roots())


class TestRestoreNarrowRoots(unittest.TestCase):
    def _tamper(self, sb, orig):
        src = sb.mkfile("a.pdf", b"OLD")
        bid = m.backup_create([src])["id"]
        meta_path = os.path.join(m.BACKUP_DIR, "bk-" + bid, "manifest.json")
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
        good = meta["files"][0]
        meta["files"].append(dict(good, orig=orig, name="evil.pdf", rel=good["rel"]))
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f)
        return bid

    def test_restore_rejects_wechat_internal_path(self):
        with Sandbox() as sb:
            container = os.path.dirname(os.path.dirname(sb.src))
            internal = os.path.join(container, "msg", "attach", "secret.pdf")
            bid = self._tamper(sb, internal)
            res = m.backup_restore(bid)
            self.assertFalse(os.path.exists(internal))
            self.assertTrue(any(x.get("error") == "outside_restore_root"
                                for x in res["failed"]), res)

    def test_restore_rejects_symlink_escape(self):
        with Sandbox() as sb:
            outside = os.path.join(sb.tmp, "outside")
            os.makedirs(outside, exist_ok=True)
            link = os.path.join(sb.src, "escape")
            try:
                os.symlink(outside, link)
            except (OSError, NotImplementedError):
                try:
                    import _winapi
                    _winapi.CreateJunction(outside, link)
                except (OSError, ImportError, AttributeError):
                    self.skipTest("当前环境不允许创建符号链接或 junction")
            target = os.path.join(link, "evil.pdf")
            bid = self._tamper(sb, target)
            res = m.backup_restore(bid)
            self.assertFalse(os.path.exists(target))
            self.assertTrue(res["failed"], res)


class TestPreviewNarrowRoots(unittest.TestCase):
    def test_preview_allows_receive_subdir_only(self):
        with Sandbox() as sb:
            ok = sb.mkfile("合同.pdf", b"PDF")
            self.assertTrue(m.is_safe_preview(ok))
            container = os.path.dirname(os.path.dirname(sb.src))
            db = os.path.join(container, "msg", "account.db")
            cfg = os.path.join(container, "config.ini")
            for p in (db, cfg):
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(b"PRIVATE")
            self.assertFalse(m.is_safe_preview(db))
            self.assertFalse(m.is_safe_preview(cfg))
            self.assertFalse(m.pathguard.guard_file(
                db, [os.path.realpath(sb.dest)] + m._authorized_source_roots())[0])


class TestOrganizeReceiveContainment(unittest.TestCase):
    def test_symlink_inside_receive_dir_to_account_file_rejected(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = tempfile.mkdtemp(prefix="wfo_receive_")
        try:
            rec = os.path.join(base, "acct_a", "msg", "file")
            os.makedirs(rec, exist_ok=True)
            os.makedirs(os.path.join(base, "acct_a", "msg", "attach"), exist_ok=True)
            with open(os.path.join(rec, "ok.pdf"), "wb") as f:
                f.write(b"OK")
            secret = os.path.join(base, "acct_a", "private.pdf")
            with open(secret, "wb") as f:
                f.write(b"SECRET")
            link = os.path.join(rec, "linked.pdf")
            try:
                os.symlink(secret, link)
            except (OSError, NotImplementedError):
                # Windows 无提权时改用目录 junction 制造同账号内逃逸路径
                attach = os.path.join(base, "acct_a", "msg", "attach")
                os.makedirs(attach, exist_ok=True)
                with open(os.path.join(attach, "inside.pdf"), "wb") as f:
                    f.write(b"SECRET")
                try:
                    import _winapi
                    _winapi.CreateJunction(attach, os.path.join(rec, "junc"))
                except (OSError, ImportError, AttributeError):
                    self.skipTest("当前环境不允许创建符号链接或 junction")
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": base}):
                roots = org.authorized_receive_roots([base])
                self.assertEqual([os.path.normcase(r) for r in roots],
                                 [os.path.normcase(os.path.realpath(rec))])
                files = [p for p, _ in org.collect_files([base])]
                self.assertEqual([os.path.basename(p) for p in files], ["ok.pdf"])
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_apply_trash_never_recycles_outside_receive_root(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = tempfile.mkdtemp(prefix="wfo_trash_")
        try:
            rec = os.path.join(base, "acct_a", "msg", "file")
            os.makedirs(rec, exist_ok=True)
            with open(os.path.join(rec, "ok.pdf"), "wb") as f:
                f.write(b"OK")
            dest = os.path.join(base, "organized")
            saved_argv = sys.argv
            sys.argv = ["organize.py", "--source", rec, "--dest", dest,
                        "--apply", "--trash", "--json"]
            try:
                with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": base}):
                    self.assertEqual(org.main(), 0)
            finally:
                sys.argv = saved_argv
            produced = [os.path.join(dp, fn) for dp, _, fns in os.walk(dest)
                        for fn in fns]
            self.assertEqual([os.path.basename(p) for p in produced], ["ok.pdf"])
        finally:
            shutil.rmtree(base, ignore_errors=True)


INVOICE_TEXT = (
    "增值税专用发票\n"
    "发票号码：24312000000012345678\n"
    "开票日期：2026年12月20日\n"
    "购买方：测试科技有限公司\n"
    "销售方：北京华信科技有限公司\n"
    "价税合计（小写）：¥30000.00\n"
)


class TestInvoiceUndoDedupe(unittest.TestCase):
    def _rec(self, name, **kw):
        r = iv.analyze(INVOICE_TEXT, name)
        r.update({"path": "/arch/" + name, "name": name})
        r.update(kw)
        return r

    def test_undone_high_confidence_record_does_not_shadow_active(self):
        undone = self._rec("undone.pdf", confidence=99, undone=True)
        active = self._rec("active.pdf", confidence=50, undone=False)
        d = iv.ledger([undone, active])
        self.assertEqual(d["dup_count"], 0)
        self.assertEqual(d["duplicates"], [])
        self.assertEqual(d["total_amount"], 30000.0)
        self.assertEqual(d["reimbursable_amount"], 30000.0)
        self.assertEqual([x["dup_of"] for x in d["items"]], ["", ""])
        self.assertTrue(d["items"][0]["undone"])

    def test_only_undone_group_produces_no_duplicates(self):
        a = self._rec("u1.pdf", confidence=99, undone=True)
        b = self._rec("u2.pdf", confidence=80, undone=True)
        d = iv.ledger([a, b])
        self.assertEqual(d["duplicates"], [])
        self.assertEqual(d["dup_count"], 0)
        self.assertEqual(d["total_amount"], 0.0)
        self.assertEqual(d["count"], 2)

    def test_multiple_active_records_still_dedupe(self):
        a = self._rec("a.pdf", confidence=99)
        b = self._rec("b.pdf", confidence=50)
        d = iv.ledger([a, b])
        self.assertEqual(d["dup_count"], 1)
        self.assertEqual(len(d["duplicates"]), 1)
        self.assertEqual(d["total_amount"], 30000.0)


class TestClaimConsistency(unittest.TestCase):
    def test_pathguard_docstring_discloses_read_only_metadata(self):
        doc = pathguard.__doc__ or ""
        self.assertNotIn("不读写磁盘", doc)
        self.assertIn("不修改", doc)
        self.assertIn("/proc/mounts", doc)

    def test_skill_claims_and_i18n_aligned(self):
        skill_md = os.path.join(os.path.dirname(SKILL_DIR), "SKILL.md")
        with open(skill_md, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("不启动外部命令或子进程", text)
        self.assertIn("可能唤起系统默认程序或浏览器", text)
        with open(os.path.join(SKILL_DIR, "i18n.py"), encoding="utf-8") as f:
            i18n_src = f.read().lower()
        for token in ("network", "http", "download link", "update server", "remote address"):
            self.assertNotIn(token, i18n_src)
        with open(os.path.join(SKILL_DIR, "wechat_manager.py"), encoding="utf-8") as f:
            wm = f.read()
        self.assertNotIn("SHARE_DIRS_INDEX", wm)
        self.assertNotIn("_remember_share_dir", wm)


if __name__ == "__main__":
    unittest.main()
