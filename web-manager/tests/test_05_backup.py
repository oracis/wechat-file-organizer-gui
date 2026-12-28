# -*- coding: utf-8 -*-
"""单元测试：手动选择性备份（创建、清单、列表、详情、恢复、删除）。"""
import os
import sys
import json
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestBackupCreate(unittest.TestCase):
    def test_create_basic(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/张三-合同.pdf", b"CONTRACT", base=sb.dest)
            res = m.backup_create([p], template="[原名]")
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["n"], 1)
            self.assertEqual(res["bytes"], len(b"CONTRACT"))
            self.assertTrue(os.path.isdir(os.path.join(m.BACKUP_DIR, "bk-" + res["id"])))
            meta_path = os.path.join(m.BACKUP_DIR, "bk-" + res["id"], "manifest.json")
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            self.assertEqual(meta["count"], 1)
            self.assertEqual(meta["dest"], os.path.abspath(m.BACKUP_DIR))
            self.assertEqual(meta["files"][0]["sha256"], m.sha256(p))
            self.assertEqual(meta["files"][0]["orig"], os.path.abspath(p))
            copied = os.path.join(os.path.dirname(meta_path), meta["files"][0]["rel"])
            self.assertEqual(sb.read(copied), b"CONTRACT")

    def test_source_file_not_modified(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"ORIGINAL")
            before = os.stat(p)
            m.backup_create([p])
            self.assertEqual(sb.read(p), b"ORIGINAL")
            self.assertEqual(os.stat(p).st_size, before.st_size)

    def test_invalid_paths_are_skipped(self):
        with Sandbox() as sb:
            good = sb.mkfile("a.pdf", b"A")
            missing = os.path.join(sb.tmp, "gone.pdf")
            res = m.backup_create([missing, None, good])
            self.assertEqual(res["n"], 1)
            self.assertTrue(res["ok"])

    def test_all_invalid_returns_not_ok(self):
        with Sandbox() as sb:
            res = m.backup_create([os.path.join(sb.tmp, "gone.pdf")])
            self.assertFalse(res["ok"])
            self.assertEqual(res["n"], 0)

    def test_template_applied(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            res = m.backup_create([p], template="[日期]-[原名]")
            meta = m._backup_meta(res["id"])[0]
            name = meta["files"][0]["name"]
            self.assertRegex(name, r"^\d{8}-a\.pdf$")

    def test_keep_rel_preserves_structure(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/2026-11/a.pdf", b"A", base=sb.dest)
            res = m.backup_create([p], template="[原名]", keep_rel=True)
            meta = m._backup_meta(res["id"])[0]
            self.assertEqual(meta["files"][0]["rel"], "文档/2026-11/a.pdf")
            task_dir = os.path.join(m.BACKUP_DIR, "bk-" + res["id"])
            self.assertTrue(os.path.isfile(os.path.join(task_dir, "文档", "2026-11", "a.pdf")))

    def test_keep_rel_ignores_files_outside_dest(self):
        with Sandbox() as sb:
            p = sb.mkfile("outside/a.pdf", b"A", base=sb.src)
            res = m.backup_create([p], template="[原名]", keep_rel=True)
            meta = m._backup_meta(res["id"])[0]
            self.assertEqual(meta["files"][0]["rel"], "a.pdf")

    def test_duplicate_names_get_suffix(self):
        with Sandbox() as sb:
            a = sb.mkfile("x/a.pdf", b"AAA")
            b = sb.mkfile("y/a.pdf", b"BBB")
            res = m.backup_create([a, b], template="[原名]")
            names = sorted(x["name"] for x in m._backup_meta(res["id"])[0]["files"])
            self.assertEqual(names, ["a (1).pdf", "a.pdf"])
            task_dir = os.path.join(m.BACKUP_DIR, "bk-" + res["id"])
            self.assertEqual(sb.read(os.path.join(task_dir, "a (1).pdf")), b"BBB")

    def test_custom_dest_is_remembered_and_listed(self):
        with Sandbox() as sb:
            custom = os.path.join(sb.tmp, "my_backups")
            p = sb.mkfile("a.pdf", b"A")
            res = m.backup_create([p], dest=custom, template="[原名]")
            self.assertTrue(res["ok"], res)
            with open(m.BACKUP_TASKS_INDEX, encoding="utf-8") as f:
                dirs = json.load(f)
            self.assertIn(os.path.join(os.path.abspath(custom), "bk-" + res["id"]), dirs)
            self.assertNotIn(os.path.abspath(custom), dirs)
            items = m.backup_list()
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["id"], res["id"])
            self.assertEqual(items[0]["dest"], os.path.abspath(custom))

    def test_default_and_custom_roots_both_listed(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            m.backup_create([p], template="[原名]")
            m.backup_create([p], dest=os.path.join(sb.tmp, "other"), template="[原名]")
            self.assertEqual(len(m.backup_list()), 2)

    def test_report_and_event(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            m.backup_create([p])
            self.assertEqual(m.list_reports()[0]["action"], "backup")
            with open(m.EVENTS_PATH, encoding="utf-8") as f:
                events = [json.loads(x)["event"] for x in f if x.strip()]
            self.assertIn("backup", events)


class TestBackupListDetail(unittest.TestCase):
    def test_list_sorted_newest_first(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            m.backup_create([p])
            m.backup_create([p])
            items = m.backup_list()
            self.assertEqual(len(items), 2)
            if items[0]["time"] != items[1]["time"]:
                self.assertGreater(items[0]["time"], items[1]["time"])

    def test_non_backup_dirs_and_broken_manifest_ignored(self):
        with Sandbox() as sb:
            os.makedirs(os.path.join(m.BACKUP_DIR, "random"), exist_ok=True)
            bad = os.path.join(m.BACKUP_DIR, "bk-broken")
            os.makedirs(bad, exist_ok=True)
            with open(os.path.join(bad, "manifest.json"), "w", encoding="utf-8") as f:
                f.write("{broken")
            self.assertEqual(m.backup_list(), [])

    def test_detail_fields(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"AAAA")
            res = m.backup_create([p], template="[原名]")
            d = m.backup_file_detail(res["id"])
            self.assertEqual(d["id"], res["id"])
            self.assertEqual(d["files"][0]["name"], "a.pdf")
            self.assertEqual(d["files"][0]["size"], 4)
            self.assertTrue(d["files"][0]["exists"])

    def test_detail_missing_returns_none(self):
        with Sandbox() as sb:
            self.assertIsNone(m.backup_file_detail("no-such-id"))
            self.assertEqual(m._backup_meta("no-such-id"), (None, None))


class TestBackupRestore(unittest.TestCase):
    def test_restore_after_original_removed(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/a.pdf", b"CONTENT", base=sb.dest)
            bid = m.backup_create([p], template="[原名]")["id"]
            os.remove(p)
            res = m.backup_restore(bid)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["n"], 1)
            self.assertEqual(sb.read(p), b"CONTENT")
            # 恢复不删除备份
            self.assertEqual(len(m.backup_list()), 1)

    def test_restore_collision_creates_copy(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"OLD")
            bid = m.backup_create([p], template="[原名]")["id"]
            with open(p, "wb") as f:
                f.write(b"NEW")
            res = m.backup_restore(bid)
            self.assertEqual(res["n"], 1)
            self.assertEqual(res["failed"], [])
            self.assertEqual(sb.read(p), b"NEW")
            self.assertEqual(sb.read(os.path.join(sb.src, "a (1).pdf")), b"OLD")

    def test_restore_twice_increments_suffix(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"OLD")
            bid = m.backup_create([p], template="[原名]")["id"]
            os.remove(p)
            self.assertEqual(m.backup_restore(bid)["n"], 1)
            self.assertEqual(m.backup_restore(bid)["n"], 1)
            self.assertTrue(os.path.isfile(os.path.join(sb.src, "a (1).pdf")))

    def test_restore_missing_id(self):
        with Sandbox():
            res = m.backup_restore("nope")
            self.assertFalse(res["ok"])
            self.assertIn("not found", res["error"])

    def test_restore_report(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            bid = m.backup_create([p])["id"]
            os.remove(p)
            m.backup_restore(bid)
            self.assertEqual(m.list_reports()[0]["action"], "backup_restore")


class TestBackupDelete(unittest.TestCase):
    def test_delete_moves_to_recycle_and_hides_from_list(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            bid = m.backup_create([p])["id"]
            task_dir = os.path.join(m.BACKUP_DIR, "bk-" + bid)
            res = m.backup_delete(bid)
            self.assertTrue(res["ok"], res)
            self.assertFalse(os.path.exists(task_dir))
            self.assertEqual(m.backup_list(), [])
            self.assertTrue(any(x.startswith("bk-" + bid) for x in os.listdir(sb.recycle)))

    def test_delete_missing_id(self):
        with Sandbox():
            res = m.backup_delete("nope")
            self.assertFalse(res["ok"])
            self.assertIn("not found", res["error"])

    def test_delete_does_not_touch_original(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            bid = m.backup_create([p])["id"]
            os.remove(p)
            sb.mkfile("a.pdf", b"KEEP")
            m.backup_delete(bid)
            self.assertEqual(sb.read(p), b"KEEP")


if __name__ == "__main__":
    unittest.main(verbosity=2)
