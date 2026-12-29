# -*- coding: utf-8 -*-
"""v2.12.5 ClawHub 2.12.4 扫描判据整改回归测试。

覆盖：rules_apply 源/目标 realpath 守卫、导出/备份授权与能力分离、
Vault.open 先授权后落盘、organize.py 拒绝未识别源目录与去掉失败分支永久删除、
share.build_zip 拒绝输出覆盖输入、前端埋点与隐私声明一致性、/api/clue 守卫。
"""
import importlib.util
import os
import stat
import sys
import unittest
import unittest.mock as mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import share  # noqa: E402
import vault  # noqa: E402
import wechat_manager as m  # noqa: E402

SKILL_SCRIPTS = os.path.join(os.path.expanduser("~"), ".workbuddy",
                             "skills", "wechat-file-organizer", "scripts")


def _load_skill_module(name, filename):
    path = os.path.join(SKILL_SCRIPTS, filename)
    if not os.path.isfile(path):
        return None
    saved_i18n = sys.modules.get("i18n")
    sys.modules.pop("i18n", None)
    sys.path.insert(0, SKILL_SCRIPTS)
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(SKILL_SCRIPTS)
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n
        else:
            sys.modules.pop("i18n", None)


class TestRulesApplyAuthorization(unittest.TestCase):
    def test_rules_apply_checks_source_before_hash(self):
        with Sandbox() as sb:
            src = sb.mkwechat("acct", "2026-12", "合同.pdf", b"DOC")
            m.RULES.clear()
            m.RULES.append({"id": "r1", "name": "规则", "enabled": True, "auto": False,
                            "exts": ["pdf"], "keywords": [], "subdir": "文档",
                            "template": "[原名]", "tag": ""})
            # 模拟该文件 realpath 逃逸授权根：哈希前即拒绝
            with mock.patch.object(m, "_guard_input",
                                   side_effect=lambda p: (False, "outside_authorized_root")
                                   if os.path.basename(p) == "合同.pdf" else (True, "")):
                res = m.rules_apply(files=[{"path": src, "name": "合同.pdf",
                                            "mtime": 0, "sender": ""}])
            self.assertEqual(res["n"], 0)
            self.assertEqual(res["failed"][0]["error"], "outside_authorized_root")
            self.assertFalse(os.path.exists(os.path.join(sb.dest, "文档", "合同.pdf")))

    def test_rules_apply_rejects_symlinked_output_subdir(self):
        with Sandbox() as sb:
            src = sb.mkwechat("acct", "2026-12", "发票.pdf", b"PDF")
            m.RULES.clear()
            m.RULES.append({"id": "r2", "name": "规则", "enabled": True, "auto": False,
                            "exts": ["pdf"], "keywords": [], "subdir": "文档",
                            "template": "[原名]", "tag": ""})
            evil = os.path.join(sb.tmp, "evil")
            os.makedirs(evil, exist_ok=True)
            catdir = os.path.join(sb.dest, "文档")
            try:
                os.symlink(evil, catdir, target_is_directory=True)
            except OSError:
                with mock.patch.object(pathguard, "canonical",
                                       side_effect=lambda p: evil if str(p) == catdir
                                       else os.path.realpath(os.path.abspath(p))):
                    res = m.rules_apply(files=[{"path": src, "name": "发票.pdf",
                                                "mtime": 0, "sender": ""}])
            else:
                res = m.rules_apply(files=[{"path": src, "name": "发票.pdf",
                                            "mtime": 0, "sender": ""}])
            self.assertEqual(res["n"], 0)
            self.assertTrue(res["failed"])
            self.assertFalse(os.path.exists(os.path.join(evil, "发票.pdf")))

    def test_rules_apply_uses_exclusive_copy(self):
        with Sandbox() as sb:
            src = sb.mkwechat("acct", "2026-12", "独占.pdf", b"DATA")
            m.RULES.clear()
            m.RULES.append({"id": "r3", "name": "规则", "enabled": True, "auto": False,
                            "exts": ["pdf"], "keywords": [], "subdir": "文档",
                            "template": "[原名]", "tag": ""})
            with mock.patch.object(m, "_exclusive_copy", wraps=m._exclusive_copy) as sp:
                res = m.rules_apply(files=[{"path": src, "name": "独占.pdf",
                                            "mtime": 0, "sender": ""}])
            self.assertTrue(res["ok"])
            self.assertEqual(sp.call_count, 1)


class TestOutputCapabilitySeparation(unittest.TestCase):
    def test_one_shot_dest_does_not_expand_global_roots(self):
        with Sandbox() as sb:
            custom = os.path.join(sb.tmp, "one_shot_out")
            self.assertTrue(m._guard_output_dir(custom)[0])
            self.assertNotIn(os.path.realpath(custom), m._output_roots())
            self.assertNotIn(os.path.realpath(custom), m._input_roots())
            self.assertNotIn(os.path.realpath(custom), m._delete_roots())

    def test_policy_rejects_home_root_and_source_ancestor(self):
        with Sandbox() as sb:
            home = os.path.realpath(os.path.expanduser("~"))
            self.assertFalse(m._policy_dest_ok(home))
            self.assertFalse(m._policy_dest_ok(
                os.path.dirname(os.path.dirname(os.path.dirname(sb.src)))))
            self.assertTrue(m._policy_dest_ok(os.path.join(sb.tmp, "sub_out")))

    def test_backup_authorization_is_narrow_task_dir(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            custom = os.path.join(sb.tmp, "my_backups")
            res = m.backup_create([p], dest=custom, template="[原名]")
            self.assertTrue(res["ok"], res)
            self.assertEqual(len(m.backup_list()), 1)
            self.assertTrue(m.backup_restore(res["id"])["ok"])
            # 父目录仅用于列表索引，不作为文件授权根
            self.assertNotIn(os.path.realpath(custom), m._input_roots())
            self.assertNotIn(os.path.realpath(custom), m._output_roots())
            self.assertNotIn(os.path.realpath(custom), m._delete_roots())
            task_dir = os.path.join(custom, "bk-" + res["id"])
            self.assertIn(os.path.realpath(task_dir), m._registered_backup_roots())
            # 在父目录放一个任意文件，不得因备份过而可读/可删
            outsider = os.path.join(custom, "unrelated.txt")
            with open(outsider, "wb") as f:
                f.write(b"SECRET")
            self.assertFalse(m._guard_input(outsider)[0])
            self.assertFalse(m._guard_delete(outsider)[0])

    def test_clue_and_sender_api_require_authorized_path(self):
        with Sandbox() as sb:
            sb.start_server()
            outside = os.path.join(sb.tmp, "outside.pdf")
            with open(outside, "wb") as f:
                f.write(b"SECRET")
            st, d = sb.api("/api/sender/set", {"path": outside, "sender": "劫持"})
            self.assertFalse(d["ok"])
            st, d = sb.api("/api/clue?path=" + outside.replace("\\", "/"))
            self.assertFalse(d["ok"])
            good = sb.mkfile("合同.pdf", b"OK")
            self.assertTrue(sb.api("/api/sender/set", {"path": good, "sender": "财务部"})[1]["ok"])
            self.assertTrue(sb.api("/api/clue?path=" + good.replace("\\", "/"))[1]["ok"])


class TestVaultOpenPreAuthorization(unittest.TestCase):
    def test_unauthorized_workdir_unchanged(self):
        d = os.path.join(os.environ.get("TEMP", "/tmp"), "wfo_vault_pre_" + os.urandom(3).hex())
        os.makedirs(d, exist_ok=True)
        try:
            v = vault.Vault(os.path.join(d, "vault"),
                            confirm_verifier=lambda *a: True,
                            authorized_roots=[os.path.join(d, "allowed")],
                            export_roots=[os.path.join(d, "allowed")])
            os.makedirs(os.path.join(d, "allowed"), exist_ok=True)
            self.assertTrue(v.init("secret123")["ok"])
            src = os.path.join(d, "allowed", "a.txt")
            with open(src, "wb") as f:
                f.write(b"OK")
            self.assertEqual(v.add([src])["n"], 1)
            fid = v.list()["items"][0]["id"]
            rogue = os.path.join(d, "rogue")
            os.makedirs(rogue, exist_ok=True)
            if os.name != "nt":
                os.chmod(rogue, 0o755)
            before = os.listdir(rogue)
            mode = stat.S_IMODE(os.stat(rogue).st_mode)
            res = v.open(fid, workdir=rogue)
            self.assertFalse(res["ok"])
            self.assertEqual(res["error"], "outside_authorized_root")
            self.assertEqual(os.listdir(rogue), before)
            self.assertEqual(stat.S_IMODE(os.stat(rogue).st_mode), mode)
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)


class TestShareSourcePreservation(unittest.TestCase):
    def test_rejects_output_equal_to_input_and_existing_dest(self):
        with Sandbox() as sb:
            a = sb.mkfile("a.pdf", b"ORIGINAL", base=sb.tmp)
            r = share.build_zip([a], a)
            self.assertFalse(r["ok"])
            self.assertEqual(r["error"], "output_overlaps_input")
            self.assertEqual(sb.read(a), b"ORIGINAL")
            out = os.path.join(sb.tmp, "pack.zip")
            self.assertTrue(share.build_zip([a], out)["ok"])
            with open(out, "wb") as f:
                f.write(b"KEEP")
            self.assertFalse(share.build_zip([a], out)["ok"])
            self.assertEqual(sb.read(out), b"KEEP")


class TestClaimConsistency(unittest.TestCase):
    def test_organize_rejects_unrecognized_source_and_no_permanent_cleanup(self):
        org = _load_skill_module("organize_2125_ut", "organize.py")
        if org is None:
            self.skipTest("skill package not present")
        import tempfile
        import shutil
        d = tempfile.mkdtemp(prefix="wfo_source_guard_")
        try:
            plain = os.path.join(d, "plain")
            os.makedirs(plain, exist_ok=True)
            with open(os.path.join(plain, "note.txt"), "wb") as f:
                f.write(b"PRIVATE")
            self.assertFalse(org._is_recognized_wechat_source(plain))
            self.assertEqual(org.collect_files([plain]), [])
            saved_argv = sys.argv
            sys.argv = ["organize.py", "--source", plain, "--json"]
            try:
                self.assertEqual(org.main(), 2)
            finally:
                sys.argv = saved_argv
            wechat = os.path.join(d, "declared", "acct", "msg", "file", "2026-12")
            os.makedirs(wechat, exist_ok=True)
            with open(os.path.join(wechat, "合同.pdf"), "wb") as f:
                f.write(b"PDF")
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": os.path.join(d, "declared")}):
                self.assertTrue(org._is_recognized_wechat_source(os.path.join(d, "declared")))
                self.assertTrue(org.collect_files([os.path.join(d, "declared")]))
            with open(org.__file__, encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn("os.remove(dp)", src)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_no_silent_tracking_and_no_network_token_in_i18n(self):
        wa = _load_skill_module("web_app_2125_ut", "web_app.py")
        wv = _load_skill_module("web_app_v2_2125_ut", "web_app_v2.py")
        iy = _load_skill_module("i18n_2125_ut", "i18n.py")
        if wa is None or wv is None or iy is None:
            self.skipTest("skill package not present")
        self.assertNotIn("track(", wa.JS)
        self.assertNotIn("track(", wv.JS_V2)
        self.assertIn("never recorded or transmitted", wv.JS_V2)
        with open(iy.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("http(", src)
        self.assertNotIn("http(s)", src)
        self.assertIn("err.unrecognized_source", src)


if __name__ == "__main__":
    unittest.main()
