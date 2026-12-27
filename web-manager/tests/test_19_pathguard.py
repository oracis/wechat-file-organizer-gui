# -*- coding: utf-8 -*-
"""v2.12.1 实现级路径边界与防覆盖回归测试（ClawHub TP4 / SDI-1 整改）。"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestPathGuardCore(unittest.TestCase):
    def test_is_within_strict_and_canonical(self):
        with Sandbox() as sb:
            root = os.path.join(sb.tmp, "root")
            sub = os.path.join(root, "a", "b.txt")
            os.makedirs(os.path.dirname(sub), exist_ok=True)
            with open(sub, "wb") as f:
                f.write(b"x")
            outside = os.path.join(sb.tmp, "root2", "b.txt")
            self.assertTrue(pathguard.is_within(sub, root))
            self.assertFalse(pathguard.is_within(root, root))
            self.assertFalse(pathguard.is_within(outside, root))
            self.assertFalse(pathguard.is_within(os.path.join(root, "..", "root2", "b.txt"), root))

    def test_guard_file_roots_and_source_exclusion(self):
        with Sandbox() as sb:
            src = sb.mkfile("a.pdf", b"A")                  # 微信源目录
            copy = sb.mkfile("a.pdf", b"A", base=sb.dest)   # 归档副本
            outside = sb.mkfile("outside.pdf", b"O", base=sb.tmp)
            allowed = pathguard.authorized_roots(m.CFG, (m.BACKUP_DIR, m.SHARE_DIR, m.REPORT_DIR))
            denied = pathguard.source_roots(m.CFG)
            self.assertEqual(pathguard.guard_file(src, allowed, denied)[1], "source_file_protected")
            self.assertEqual(pathguard.guard_file(copy, allowed, denied)[0], True)
            self.assertEqual(pathguard.guard_file(outside, allowed, denied)[1],
                             "outside_authorized_root")
            self.assertEqual(pathguard.guard_destination(
                os.path.join(sb.src, "new.pdf"), allowed, denied)[1], "source_file_protected")
            self.assertEqual(pathguard.guard_destination(
                os.path.join(sb.dest, "new.pdf"), allowed, denied)[0], True)
            self.assertEqual(pathguard.guard_inside(os.path.join(sb.tmp, "x"), m.TRASH_DIR)[1],
                             "outside_root")


class TestTrashContainment(unittest.TestCase):
    def test_add_rejects_wechat_source_files(self):
        with Sandbox() as sb:
            src = sb.mkfile("原件.pdf", b"ORIGINAL")
            res = m.app_trash_add([src])
            self.assertEqual(res["n"], 0)
            self.assertFalse(res["ok"])
            self.assertEqual(res["failed"][0]["error"], "source_file_protected")
            self.assertTrue(os.path.isfile(src), "微信源文件必须原封不动")
            copy = sb.mkfile("副本.pdf", b"COPY", base=sb.dest)
            self.assertEqual(m.app_trash_add([copy])["n"], 1)
            self.assertFalse(os.path.exists(copy))

    def test_add_rejects_files_outside_authorized_roots(self):
        with Sandbox() as sb:
            stray = sb.mkfile("stray.pdf", b"S", base=sb.tmp)
            res = m.app_trash_add([stray])
            self.assertEqual(res["n"], 0)
            self.assertEqual(res["failed"][0]["error"], "outside_authorized_root")
            self.assertTrue(os.path.isfile(stray))

    def test_purge_rejects_tampered_meta_path(self):
        with Sandbox() as sb:
            copy = sb.mkfile("a.pdf", b"COPY", base=sb.dest)
            tid = m.app_trash_add([copy])["id"]
            victim = sb.mkfile("victim.pdf", b"VICTIM", base=sb.dest)
            meta_path = os.path.join(m.TRASH_DIR, tid, "meta.json")
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            meta["files"].append({"stored": victim, "orig": victim,
                                  "name": "victim.pdf", "size": 6})
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f)
            tok = m.issue_danger_confirm("trash_purge", [tid])
            res = m.app_trash_purge([tid], tok)
            self.assertEqual(res["n"], 1)
            self.assertFalse(res["ok"])
            self.assertTrue(any(x.get("error") in ("outside_root", "outside_authorized_root")
                                for x in res["failed"]))
            self.assertTrue(os.path.isfile(victim), "元数据篡改不得删除回收站外文件")

    def test_restore_rejects_tampered_meta_target(self):
        with Sandbox() as sb:
            copy = sb.mkfile("a.pdf", b"COPY", base=sb.dest)
            tid = m.app_trash_add([copy])["id"]
            meta_path = os.path.join(m.TRASH_DIR, tid, "meta.json")
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            meta["files"][0]["orig"] = os.path.join(sb.src, "injected.pdf")
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f)
            res = m.app_trash_restore([tid])
            self.assertEqual(res["n"], 0)
            self.assertFalse(res["ok"])
            self.assertFalse(os.path.exists(os.path.join(sb.src, "injected.pdf")))

    def test_http_add_rejects_source_path(self):
        with Sandbox() as sb:
            sb.start_server()
            src = sb.mkfile("原件.pdf", b"ORIGINAL")
            st, d = sb.api("/api/trash/app", {"paths": [src]})
            self.assertEqual(st, 200)
            self.assertEqual(d["n"], 0)
            self.assertTrue(os.path.isfile(src))


class TestNoOverwrite(unittest.TestCase):
    def test_vault_open_never_replaces_existing_file_in_workdir(self):
        with Sandbox() as sb:
            v = m._vault()
            self.assertTrue(v.init("secret123")["ok"])
            p = sb.mkfile("机密.txt", b"SECRET", base=sb.dest)
            self.assertTrue(v.add([p])["ok"])
            fid = v.list()["items"][0]["id"]
            wd = os.path.join(sb.tmp, "preexisting")
            os.makedirs(wd, exist_ok=True)
            keeper = os.path.join(wd, "机密.txt")
            with open(keeper, "wb") as f:
                f.write(b"KEEP-ME")
            res = v.open(fid, workdir=wd)
            self.assertTrue(res["ok"], res)
            self.assertNotEqual(res["path"], keeper)
            with open(keeper, "rb") as f:
                self.assertEqual(f.read(), b"KEEP-ME")
            with open(res["path"], "rb") as f:
                self.assertEqual(f.read(), b"SECRET")
            v.lock()
            self.assertTrue(os.path.isfile(keeper))
            self.assertFalse(os.path.exists(res["path"]))

    def test_run_cmd_rejects_invalid_args(self):
        self.assertEqual(m._run_cmd("echo hi"), "")
        self.assertEqual(m._run_cmd(["echo", "a\x00b"]), "")
        self.assertEqual(m._run_cmd([]), "")

    def test_html_template_extracted(self):
        self.assertIn("<!DOCTYPE html>", m.HTML)
        self.assertIn("function dangerConfirm(", m.HTML)
        self.assertLess(len(open(m.__file__, encoding="utf-8").read()), 250000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
