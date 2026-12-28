# -*- coding: utf-8 -*-
"""v2.12.4 授权边界与能力声明一致性回归测试。"""
import importlib.util
import os
import sys
import unittest
import unittest.mock as mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import vault  # noqa: E402
import wechat_manager as m  # noqa: E402

SKILL_SCRIPTS = os.path.join(os.path.expanduser("~"), ".workbuddy",
                             "skills", "wechat-file-organizer", "scripts")


def _load_skill_module(name, filename):
    path = os.path.join(SKILL_SCRIPTS, filename)
    if not os.path.isfile(path):
        return None
    # 独立加载 skill 包配套 i18n，避免与 GUI 版 i18n 冲突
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


def _try_symlink(src, dst, is_dir=False):
    try:
        os.symlink(src, dst, target_is_directory=is_dir)
        return True
    except OSError:
        return False


class TestAuthorizedRoots(unittest.TestCase):
    def test_app_roots_excludes_home_dir(self):
        with Sandbox() as sb:
            roots = m._app_roots()
            home = os.path.realpath(os.path.expanduser("~"))
            self.assertNotIn(home, roots)
            self.assertNotIn(os.path.realpath(os.path.dirname(m.CONFIG_PATH)), roots)
            self.assertTrue(all(pathguard.is_same_or_within(r, sb.tmp) for r in roots))

    def test_apply_rejects_external_and_symlink_sources(self):
        with Sandbox() as sb:
            sb.start_server()
            outside = os.path.join(sb.tmp, "outside.txt")
            with open(outside, "wb") as f:
                f.write(b"SECRET")
            st, data = sb.api("/api/apply", {"paths": [outside]})
            self.assertEqual(data["copied"], 0)
            self.assertTrue(data["errors"])
            self.assertFalse(os.path.exists(os.path.join(sb.dest, "文档", "outside.txt")))

            # 模拟符号链接解析到授权根外（兼容无 symlink 权限的 Windows）
            inside = sb.mkfile("inside.pdf", b"OK")
            with mock.patch.object(pathguard, "canonical",
                                   side_effect=lambda p: outside if "escape.pdf" in str(p)
                                   else os.path.realpath(os.path.abspath(p))):
                self.assertFalse(m._guard_input(os.path.join(sb.src, "escape.pdf"))[0])
            self.assertTrue(m._guard_input(inside)[0])

    def test_apply_rejects_symlinked_destination_subdir(self):
        with Sandbox() as sb:
            sb.start_server()
            src = sb.mkfile("a.pdf", b"AAA")
            evil = os.path.join(sb.tmp, "evil")
            os.makedirs(evil, exist_ok=True)
            catdir = os.path.join(sb.dest, "文档")
            if _try_symlink(evil, catdir, is_dir=True):
                st, data = sb.api("/api/apply", {"paths": [src]})
                self.assertEqual(data["copied"], 0)
                self.assertTrue(data["errors"])
                self.assertFalse(os.path.exists(os.path.join(evil, "a.pdf")))
            else:
                # 无 symlink 权限时：模拟输出分类目录 realpath 逃逸
                with mock.patch.object(pathguard, "canonical",
                                       side_effect=lambda p: evil if str(p) == catdir
                                       else os.path.realpath(os.path.abspath(p))):
                    ok, reason = pathguard.guard_output_dir(
                        catdir, m._output_roots(), m._source_roots_guard())
                    self.assertFalse(ok)

    def test_preview_uses_realpath_boundary(self):
        with Sandbox() as sb:
            outside = os.path.join(sb.tmp, "outside.pdf")
            with open(outside, "wb") as f:
                f.write(b"X")
            link = os.path.join(sb.dest, "link.pdf")
            if _try_symlink(outside, link):
                self.assertFalse(m.is_safe_preview(link))
            else:
                with mock.patch.object(pathguard, "canonical", return_value=outside):
                    self.assertFalse(m.is_safe_preview(link))
            sibling = os.path.join(sb.tmp, "dest_sibling", "a.pdf")
            os.makedirs(os.path.dirname(sibling), exist_ok=True)
            with open(sibling, "wb") as f:
                f.write(b"Y")
            self.assertFalse(m.is_safe_preview(sibling))
            self.assertTrue(m.is_safe_preview(sb.mkfile("ok.pdf", b"Z")))

    def test_vault_enforces_explicit_policy(self):
        with Sandbox() as sb:
            v = vault.Vault(os.path.join(sb.state, "vault"),
                            authorized_roots=[sb.dest], export_roots=[sb.dest])
            self.assertTrue(v.init("secret123")["ok"])
            outside = os.path.join(sb.tmp, "outside.pdf")
            with open(outside, "wb") as f:
                f.write(b"SECRET")
            res = v.add([outside])
            self.assertEqual(res["n"], 0)
            self.assertIn("outside_authorized_root", str(res["failed"]))
            good = sb.mkfile("good.pdf", b"OK", base=sb.dest)
            self.assertEqual(v.add([good])["n"], 1)
            fid = v.list()["items"][0]["id"]
            exp = v.export(fid, sb.tmp)
            self.assertFalse(exp["ok"])
            self.assertIn("outside_authorized_root", exp["error"])
            self.assertEqual(v.export(fid, sb.dest)["ok"], True)

    def test_network_path_fail_closed(self):
        with Sandbox() as sb:
            self.assertTrue(pathguard.is_network_path(r"\\server\share\x"))
            with mock.patch.object(pathguard, "_posix_local_volume", return_value=False), \
                 mock.patch.object(pathguard.os, "name", "posix"):
                self.assertTrue(pathguard.is_network_path(sb.dest))
            with mock.patch.object(pathguard.os, "statvfs", side_effect=OSError("n/a"),
                                   create=True), \
                 mock.patch.object(pathguard.os, "name", "posix"):
                self.assertTrue(pathguard.is_network_path(sb.dest))


class TestClaimConsistency(unittest.TestCase):
    def test_launcher_has_no_external_diagnostics(self):
        mod = _load_skill_module("make_launcher_ut", "make_launcher.py")
        if mod is None:
            self.skipTest("skill package not present")
        self.assertNotIn("netstat", mod.BAT.lower())
        self.assertNotIn("findstr", mod.BAT.lower())
        self.assertTrue(callable(getattr(m, "_service_already_running", None)))

    def test_frontend_no_silent_interaction_tracking_and_has_notice(self):
        wa = _load_skill_module("web_app_ut", "web_app.py")
        wv = _load_skill_module("web_app_v2_ut", "web_app_v2.py")
        if wa is None or wv is None:
            self.skipTest("skill package not present")
        self.assertNotIn("track('search'", wa.JS)
        self.assertNotIn("track('star'", wa.JS)
        self.assertIn("never recorded or transmitted", wv.JS_V2)
        self.assertIn("不被记录或上传", wv.JS_V2)

    def test_organize_output_dest_guard(self):
        org = _load_skill_module("organize_ut", "organize.py")
        if org is None:
            self.skipTest("skill package not present")
        import tempfile
        d = tempfile.mkdtemp(prefix="wfo_dest_guard_")
        try:
            evil = os.path.join(d, "evil")
            os.makedirs(evil, exist_ok=True)
            target = os.path.join(d, "文档", "a.pdf")
            self.assertTrue(org._safe_output_dest(d, target))
            if _try_symlink(evil, os.path.join(d, "文档"), is_dir=True):
                self.assertFalse(org._safe_output_dest(d, target))
            else:
                with mock.patch.object(org.os.path, "islink", return_value=True):
                    self.assertFalse(org._safe_output_dest(d, target))
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
