# -*- coding: utf-8 -*-
"""v2.12.13 回归测试：SDI-1 元数据隔离、SDI-4 源身份复核、T09 无跨端口会话 Cookie。"""
import importlib.util
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402

MAIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
        spec = importlib.util.spec_from_file_location("wfo_skill_organize_21213", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("i18n", None)
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n


class TestSdi1TrashMetadataIsolation(unittest.TestCase):
    def test_meta_json_payload_isolated_and_restored_byte_for_byte(self):
        with Sandbox() as sb:
            meta_named = sb.mkfile("meta.json", b"PAYLOAD-META", base=sb.dest)
            doc = sb.mkfile("a.pdf", b"PAYLOAD-PDF", base=sb.dest)
            res = m.app_trash_add([meta_named, doc])
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["n"], 2)
            box = os.path.join(m.TRASH_DIR, res["id"])
            self.assertEqual(sorted(os.listdir(box)), ["files", "meta.json"])
            with open(os.path.join(box, "meta.json"), encoding="utf-8") as f:
                meta = json.load(f)
            self.assertEqual(meta.get("layout"), "files")
            stored = sorted((os.path.basename(x["stored"]), x["orig"])
                            for x in meta["files"])
            self.assertEqual([n for n, _ in stored], ["0001_meta.json", "0002_a.pdf"])
            self.assertEqual([o for _, o in stored], [meta_named, doc])
            for n, _ in stored:
                with open(os.path.join(box, "files", n), "rb") as f:
                    data = f.read()
                self.assertEqual(data, b"PAYLOAD-META" if n.endswith("meta.json")
                                 else b"PAYLOAD-PDF")
            restored = m.app_trash_restore([res["id"]])
            self.assertTrue(restored["ok"], restored)
            self.assertEqual(restored["n"], 2)
            self.assertEqual(sb.read(meta_named), b"PAYLOAD-META")
            self.assertEqual(sb.read(doc), b"PAYLOAD-PDF")
            self.assertEqual(m.app_trash_list(), [])

    def test_duplicate_basenames_and_nested_meta_json(self):
        with Sandbox() as sb:
            a = sb.mkfile("x/meta.json", b"ONE", base=sb.dest)
            b = sb.mkfile("y/meta.json", b"TWO", base=sb.dest)
            res = m.app_trash_add([a, b])
            self.assertEqual(res["n"], 2)
            with open(os.path.join(m.TRASH_DIR, res["id"], "meta.json"),
                      encoding="utf-8") as f:
                meta = json.load(f)
            self.assertEqual(sorted(os.path.basename(x["stored"]) for x in meta["files"]),
                             ["0001_meta.json", "0002_meta.json"])
            self.assertEqual(m.app_trash_restore([res["id"]])["n"], 2)
            self.assertEqual(sb.read(a), b"ONE")
            self.assertEqual(sb.read(b), b"TWO")

    def test_tampered_meta_can_not_restore_or_purge_metadata_itself(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"DATA", base=sb.dest)
            tid = m.app_trash_add([p])["id"]
            box = os.path.join(m.TRASH_DIR, tid)
            meta_path = os.path.join(box, "meta.json")
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            meta["files"][0]["stored"] = meta_path
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f)
            tok = m.issue_danger_confirm("trash_purge", [tid])
            res = m.app_trash_purge([tid], tok)
            self.assertEqual(res["n"], 0)
            self.assertFalse(res["ok"])
            self.assertTrue(os.path.isfile(meta_path))
            self.assertEqual(len(m.app_trash_list()), 1)
            self.assertEqual(m.app_trash_restore([tid])["n"], 0)

    def test_meta_exclusive_create_failure_rolls_back_moves(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"KEEP-ME", base=sb.dest)
            real_open = os.open

            def blocked(path, flags, *a, **kw):
                if os.path.basename(path) == "meta.json" and (flags & os.O_CREAT):
                    raise FileExistsError("reserved metadata")
                return real_open(path, flags, *a, **kw)

            with mock.patch.object(os, "open", side_effect=blocked):
                res = m.app_trash_add([p])
            self.assertFalse(res["ok"])
            self.assertEqual(res["n"], 0)
            self.assertTrue(os.path.isfile(p))
            self.assertEqual(sb.read(p), b"KEEP-ME")


class TestSdi4SourceIdentityBeforeRecycle(unittest.TestCase):
    def _run_cli(self, org, src_root, dest, trash=True):
        argv = ["organize.py", "--source", src_root, "--dest", dest, "--apply"]
        if trash:
            argv.append("--trash")
        argv.append("--json")
        saved = sys.argv
        sys.argv = argv
        try:
            org.main()
        finally:
            sys.argv = saved

    def test_source_modified_after_copy_is_never_recycled(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        with Sandbox() as sb:
            rec = os.path.join(os.path.realpath(sb.src), "wxid_a", "msg", "file")
            os.makedirs(rec, exist_ok=True)
            src = os.path.join(rec, "doc.pdf")
            with open(src, "wb") as f:
                f.write(b"ORIGINAL")
            dest = os.path.join(sb.tmp, "organized")
            real_copy = org._exclusive_copy_from_handle

            def tamper(fi, dst):
                result = real_copy(fi, dst)
                with open(src, "wb") as f:
                    f.write(b"TAMPERED")
                return result

            with mock.patch.object(org, "_exclusive_copy_from_handle",
                                   side_effect=tamper), \
                    mock.patch.object(org, "send_to_recycle_bin") as recycle:
                self._run_cli(org, rec, dest)
            recycle.assert_not_called()
            self.assertTrue(os.path.isfile(src))
            self.assertEqual(sb.read(src), b"TAMPERED")

    def test_source_same_size_same_mtime_content_change_is_never_recycled(self):
        """stat 身份完全不变、仅内容被改写时，回收前摘要复核也必须拦下。"""
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        with Sandbox() as sb:
            rec = os.path.join(os.path.realpath(sb.src), "wxid_a", "msg", "file")
            os.makedirs(rec, exist_ok=True)
            src = os.path.join(rec, "doc.pdf")
            with open(src, "wb") as f:
                f.write(b"AAAA")
            st0 = os.stat(src)
            dest = os.path.join(sb.tmp, "organized")
            real_copy = org._exclusive_copy_from_handle

            def tamper_same_stat(fi, dst):
                result = real_copy(fi, dst)
                with open(src, "r+b") as f:
                    f.write(b"BBBB")
                os.utime(src, ns=(st0.st_atime_ns, st0.st_mtime_ns))
                return result

            with mock.patch.object(org, "_exclusive_copy_from_handle",
                                   side_effect=tamper_same_stat), \
                    mock.patch.object(org, "send_to_recycle_bin") as recycle:
                self._run_cli(org, rec, dest)
            recycle.assert_not_called()
            self.assertEqual(sb.read(src), b"BBBB")

    def test_unmodified_source_still_queued_for_recycle(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        with Sandbox() as sb:
            rec = os.path.join(os.path.realpath(sb.src), "wxid_a", "msg", "file")
            os.makedirs(rec, exist_ok=True)
            src = os.path.join(rec, "doc.pdf")
            with open(src, "wb") as f:
                f.write(b"ORIGINAL")
            dest = os.path.join(sb.tmp, "organized")
            with mock.patch.object(org, "send_to_recycle_bin",
                                   return_value=(1, [])) as recycle:
                self._run_cli(org, rec, dest)
            recycle.assert_called_once()
            self.assertEqual(recycle.call_args[0][0], [src])
            produced = [os.path.join(dp, fn) for dp, _, fns in os.walk(dest)
                        for fn in fns]
            self.assertEqual(len(produced), 1)
            self.assertEqual(sb.read(produced[0]), b"ORIGINAL")


class TestT09NoCrossPortSessionCookie(unittest.TestCase):
    def test_no_cookie_in_backend_and_header_in_frontend(self):
        for base in (MAIN_DIR, SKILL_DIR):
            with open(os.path.join(base, "wechat_manager.py"), encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn("Set-Cookie", src)
            self.assertNotIn("_cookie_token", src)
            with open(os.path.join(base, "web_app.py"), encoding="utf-8") as f:
                app = f.read()
            self.assertIn("'X-Session-Token':TOKEN", app)
            self.assertIn('sessionStorage.getItem("wfom_session")', app)
            self.assertNotIn("window.location.href='/api/", app)
            with open(os.path.join(base, "web_app_v2.py"), encoding="utf-8") as f:
                v2 = f.read()
            self.assertNotIn("window.location.href='/api/", v2)
            self.assertIn("downloadAPI", v2)

    def test_preview_still_requires_session_header(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.png", b"\x89PNG\r\n\x1a\n", base=sb.dest)
            sb.start_server()
            st, _hd, _body = sb.http(
                "/api/preview?path=" + p.replace("\\", "/"),
                headers={"Cookie": "wfom_session=" + m.ACCESS_TOKEN,
                         "X-Session-Token": ""})
            self.assertEqual(st, 401)
            st, _hd, body = sb.http("/api/preview?path=" + p.replace("\\", "/"))
            self.assertEqual(st, 200)
            self.assertEqual(body, b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
