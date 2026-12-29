# -*- coding: utf-8 -*-
"""单元测试：应用内回收站（移入、列出、恢复、彻底删除）。"""
import os
import sys
import json
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestTrashAdd(unittest.TestCase):
    def test_moves_file_and_writes_meta(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/a.pdf", b"AAA", base=sb.dest)
            res = m.app_trash_add([p], reason="single")
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["n"], 1)
            self.assertFalse(os.path.exists(p))
            meta_path = os.path.join(m.TRASH_DIR, res["id"], "meta.json")
            self.assertTrue(os.path.isfile(meta_path))
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            self.assertEqual(meta["reason"], "single")
            self.assertEqual(meta["files"][0]["orig"], p)
            self.assertTrue(os.path.isfile(meta["files"][0]["stored"]))

    def test_duplicate_names_in_one_batch(self):
        with Sandbox() as sb:
            a = sb.mkfile("x/a.pdf", b"AAA", base=sb.dest)
            b = sb.mkfile("y/a.pdf", b"BBB", base=sb.dest)
            res = m.app_trash_add([a, b])
            self.assertEqual(res["n"], 2)
            box = os.path.join(m.TRASH_DIR, res["id"])
            self.assertEqual(sorted(os.listdir(box)), ["files", "meta.json"])
            self.assertEqual(sorted(os.listdir(os.path.join(box, "files"))),
                             ["0001_a.pdf", "0002_a.pdf"])

    def test_invalid_paths_ignored(self):
        with Sandbox() as sb:
            missing = os.path.join(sb.tmp, "gone.pdf")
            res = m.app_trash_add([missing, None, 123])
            self.assertEqual(res["n"], 0)
            self.assertTrue(res["ok"])
            self.assertEqual(m.app_trash_list()[0]["files"], [])

    def test_report_written(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            m.app_trash_add([p], reason="multi")
            reports = m.list_reports()
            self.assertEqual(reports[0]["action"], "trash")
            self.assertEqual(reports[0]["reason"], "multi")


class TestTrashRestore(unittest.TestCase):
    def test_restore_to_original_path(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/a.pdf", b"AAA", base=sb.dest)
            tid = m.app_trash_add([p])["id"]
            res = m.app_trash_restore([tid])
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["n"], 1)
            self.assertEqual(sb.read(p), b"AAA")
            # 恢复后任务清单被移除，不再出现在列表里
            self.assertEqual(m.app_trash_list(), [])

    def test_restore_collision_uses_suffix(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"OLD", base=sb.dest)
            tid = m.app_trash_add([p])["id"]
            sb.mkfile("a.pdf", b"NEW", base=sb.dest)  # 原位又被占用
            res = m.app_trash_restore([tid])
            self.assertEqual(res["n"], 1)
            target = os.path.join(sb.dest, "a (1).pdf")
            self.assertEqual(sb.read(target), b"OLD")
            self.assertEqual(sb.read(os.path.join(sb.dest, "a.pdf")), b"NEW")

    def test_restore_missing_task_is_noop(self):
        with Sandbox():
            self.assertEqual(m.app_trash_restore(["nope"])["n"], 0)

    def test_restore_twice_only_first_works(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            tid = m.app_trash_add([p])["id"]
            self.assertEqual(m.app_trash_restore([tid])["n"], 1)
            self.assertEqual(m.app_trash_restore([tid])["n"], 0)

    def test_restore_report(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            tid = m.app_trash_add([p])["id"]
            m.app_trash_restore([tid])
            self.assertEqual(m.list_reports()[0]["action"], "restore")


class TestTrashListAndPurge(unittest.TestCase):
    def test_list_order_and_fields(self):
        with Sandbox() as sb:
            p1 = sb.mkfile("a.pdf", b"A", base=sb.dest)
            p2 = sb.mkfile("b.pdf", b"B", base=sb.dest)
            t1 = m.app_trash_add([p1], reason="first")["id"]
            t2 = m.app_trash_add([p2], reason="second")["id"]
            items = m.app_trash_list()
            self.assertEqual([x["id"] for x in items], sorted([t1, t2], reverse=True))
            self.assertEqual({x["reason"] for x in items}, {"first", "second"})

    def test_purge_removes_files_and_box(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"AAA", base=sb.dest)
            tid = m.app_trash_add([p])["id"]
            stored = os.path.join(m.TRASH_DIR, tid, "files", "0001_a.pdf")
            self.assertFalse(m.app_trash_purge([tid])["ok"])
            tok = m.issue_danger_confirm("trash_purge", [tid])
            res = m.app_trash_purge([tid], tok)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["n"], 1)
            self.assertFalse(os.path.exists(stored))
            self.assertFalse(os.path.exists(os.path.join(m.TRASH_DIR, tid)))
            self.assertEqual(m.list_reports()[0]["action"], "purge")

    def test_purge_missing_task_is_noop(self):
        with Sandbox():
            tok = m.issue_danger_confirm("trash_purge", ["nope"])
            res = m.app_trash_purge(["nope"], tok)
            self.assertTrue(res["ok"])
            self.assertEqual(res["n"], 0)

    def test_purge_multiple_tasks(self):
        with Sandbox() as sb:
            tids = []
            for i in range(3):
                p = sb.mkfile("f%d.pdf" % i, b"x", base=sb.dest)
                tids.append(m.app_trash_add([p])["id"])
            tok = m.issue_danger_confirm("trash_purge", tids)
            res = m.app_trash_purge(tids, tok)
            self.assertEqual(res["n"], 3)
            self.assertEqual(m.app_trash_list(), [])

    def test_corrupt_meta_ignored_in_list(self):
        with Sandbox() as sb:
            os.makedirs(os.path.join(m.TRASH_DIR, "bad"), exist_ok=True)
            with open(os.path.join(m.TRASH_DIR, "bad", "meta.json"), "w", encoding="utf-8") as f:
                f.write("{oops")
            self.assertEqual(m.app_trash_list(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
