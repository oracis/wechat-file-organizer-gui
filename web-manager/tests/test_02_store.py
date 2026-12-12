# -*- coding: utf-8 -*-
"""单元测试：本地数据存储（标签、发送人、埋点、报告、配置）与目录迁移。"""
import os
import sys
import json
import shutil
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestTags(unittest.TestCase):
    def test_set_get_replace_clear(self):
        with Sandbox() as sb:
            p = sb.mkfile("dest/文档/a.pdf", b"x")
            self.assertEqual(m.tags_of(p), [])
            m.set_tags(p, ["重要", "待报销"])
            self.assertEqual(m.tags_of(p), ["重要", "待报销"])
            m.set_tags(p, ["已处理"])
            self.assertEqual(m.tags_of(p), ["已处理"])
            m.set_tags(p, [])
            self.assertEqual(m.tags_of(p), [])

    def test_max_eight_tags(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"x")
            m.set_tags(p, ["t%d" % i for i in range(12)])
            self.assertEqual(len(m.tags_of(p)), 8)
            self.assertEqual(m.tags_of(p), ["t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7"])

    def test_persistence_roundtrip(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"x")
            m.set_tags(p, ["合同"])
            with m.TAGS_LOCK:
                m.TAGS.clear()
            m.load_tags()
            self.assertEqual(m.tags_of(p), ["合同"])
            self.assertTrue(os.path.isfile(m.TAGS_PATH))
            with open(m.TAGS_PATH, encoding="utf-8") as f:
                raw = json.load(f)
            self.assertEqual(raw[os.path.abspath(p)], ["合同"])

    def test_corrupt_store_is_ignored(self):
        with Sandbox() as sb:
            os.makedirs(os.path.dirname(m.TAGS_PATH), exist_ok=True)
            with open(m.TAGS_PATH, "w", encoding="utf-8") as f:
                f.write("{ not json")
            m.load_tags()
            self.assertEqual(m.TAGS, {})

    def test_all_tag_values_sorted_by_count(self):
        with Sandbox() as sb:
            a = sb.mkfile("a.pdf", b"a")
            b = sb.mkfile("b.pdf", b"b")
            c = sb.mkfile("c.pdf", b"c")
            m.set_tags(a, ["重点", "合同"])
            m.set_tags(b, ["重点"])
            m.set_tags(c, ["重点"])
            self.assertEqual(m.all_tag_values()[0], "重点")


class TestSenders(unittest.TestCase):
    def test_set_and_persist(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"x")
            with m.SENDERS_LOCK:
                m.SENDERS[os.path.abspath(p)] = "张三"
                self.assertTrue(m.save_senders())
            self.assertTrue(os.path.isfile(m.SENDERS_PATH))
            with m.SENDERS_LOCK:
                m.SENDERS.clear()
            m.load_senders()
            self.assertEqual(m.sender_of(p, "a.pdf"), "张三")

    def test_invalid_values_dropped_on_load(self):
        with Sandbox() as sb:
            os.makedirs(os.path.dirname(m.SENDERS_PATH), exist_ok=True)
            with open(m.SENDERS_PATH, "w", encoding="utf-8") as f:
                json.dump({"a": "甲", "b": 1, "c": "  ", "d": ""}, f, ensure_ascii=False)
            m.load_senders()
            self.assertEqual(m.SENDERS, {"a": "甲"})

    def test_corrupt_store_is_ignored(self):
        with Sandbox() as sb:
            os.makedirs(os.path.dirname(m.SENDERS_PATH), exist_ok=True)
            with open(m.SENDERS_PATH, "w", encoding="utf-8") as f:
                f.write("nope")
            m.load_senders()
            self.assertEqual(m.SENDERS, {})


class TestEvents(unittest.TestCase):
    def test_only_numeric_props_are_recorded(self):
        with Sandbox() as sb:
            m.track_event("demo", n=3, ok=True, ratio=0.5,
                          fname="合同.pdf", note="敏感")
            with open(m.EVENTS_PATH, encoding="utf-8") as f:
                lines = [json.loads(x) for x in f if x.strip()]
            self.assertEqual(len(lines), 1)
            rec = lines[0]
            self.assertEqual(rec["event"], "demo")
            self.assertEqual(rec["n"], 3)
            self.assertTrue(rec["ok"])
            self.assertEqual(rec["ratio"], 0.5)
            # 埋点不得记录路径/文件名/文本
            self.assertNotIn("fname", rec)
            self.assertNotIn("note", rec)
            self.assertNotIn("secret", json.dumps(rec, ensure_ascii=False))
            self.assertNotIn("合同", json.dumps(rec, ensure_ascii=False))

    def test_event_stats_counts_and_ignores_bad_lines(self):
        with Sandbox() as sb:
            m.track_event("a")
            m.track_event("a", n=1)
            m.track_event("b")
            with open(m.EVENTS_PATH, "a", encoding="utf-8") as f:
                f.write("not-json\n\n")
            self.assertEqual(m.event_stats(), {"a": 2, "b": 1})

    def test_empty_stats(self):
        with Sandbox():
            self.assertEqual(m.event_stats(), {})

    def test_concurrent_writes_do_not_lose_records(self):
        import threading
        with Sandbox() as sb:
            threads = [threading.Thread(target=m.track_event, args=("c",), kwargs={"n": 1})
                       for _ in range(20)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            with open(m.EVENTS_PATH, encoding="utf-8") as f:
                lines = [x for x in f if x.strip()]
            self.assertEqual(len(lines), 20)
            for line in lines:
                json.loads(line)


class TestReports(unittest.TestCase):
    def test_write_and_read_back(self):
        with Sandbox() as sb:
            rec = m.write_report("apply", [{"path": "a", "size": 10},
                                           {"path": "b", "size": 5}],
                                 [{"path": "c", "error": "x"}], {"n": 2})
            self.assertEqual(rec["bytes"], 15)
            self.assertEqual(rec["action"], "apply")
            reports = m.list_reports()
            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0]["n"], 2)

    def test_only_last_30_newest_first(self):
        with Sandbox():
            for i in range(35):
                m.write_report("r%d" % i, [], [])
            reports = m.list_reports()
            self.assertEqual(len(reports), 30)
            self.assertEqual(reports[0]["action"], "r34")
            self.assertEqual(reports[-1]["action"], "r5")

    def test_missing_file_returns_empty(self):
        with Sandbox():
            self.assertEqual(m.list_reports(), [])

    def test_report_file_is_jsonl(self):
        with Sandbox() as sb:
            m.write_report("x", [], [])
            path = os.path.join(m.REPORT_DIR, "report.jsonl")
            with open(path, encoding="utf-8") as f:
                lines = [x for x in f if x.strip()]
            json.loads(lines[0])
            self.assertIn("time", json.loads(lines[0]))


class TestConfig(unittest.TestCase):
    def test_load_config_defaults_when_missing(self):
        with Sandbox():
            cfg = m.load_config()
            self.assertEqual(cfg["scheme"], "type")
            self.assertTrue(cfg["dest_dir"].endswith(os.path.join("Desktop", "微信文件整理")))

    def test_save_and_reload(self):
        with Sandbox() as sb:
            m.CFG["dest_dir"] = sb.dest
            m.CFG["lang"] = "en"
            m.save_config()
            cfg = m.load_config()
            self.assertEqual(cfg["dest_dir"], sb.dest)
            self.assertEqual(cfg["lang"], "en")
            self.assertTrue(os.path.isfile(m.CONFIG_PATH))

    def test_dest_dir_relative_falls_back(self):
        with Sandbox():
            m.CFG["dest_dir"] = "relative/dir"
            self.assertTrue(m.dest_dir().endswith(os.path.join("Desktop", "微信文件整理")))

    def test_dest_dir_absolute_used_as_is(self):
        with Sandbox() as sb:
            m.CFG["dest_dir"] = sb.dest
            self.assertEqual(m.dest_dir(), sb.dest)


class TestValidateNewDest(unittest.TestCase):
    def test_invalid_inputs(self):
        with Sandbox() as sb:
            for raw in ("", "   ", None, 123):
                path, err = m.validate_new_dest(raw)
                self.assertIsNone(path)
                self.assertTrue(err)

            path, err = m.validate_new_dest(sb.dest)
            self.assertIsNone(path)
            self.assertTrue(err)

            path, err = m.validate_new_dest(os.path.dirname(sb.dest.rstrip("\\/")))
            self.assertIsNone(path)
            self.assertTrue(err)

            path, err = m.validate_new_dest(os.path.join(sb.dest, "child"))
            self.assertIsNone(path)
            self.assertTrue(err)

            path, err = m.validate_new_dest(m.os.path.expanduser("~"))
            self.assertIsNone(path)
            self.assertTrue(err)

            path, err = m.validate_new_dest(os.environ.get("SystemRoot", "C:\\Windows"))
            self.assertIsNone(path)
            self.assertTrue(err)

    def test_accepts_valid_new_directory(self):
        with Sandbox() as sb:
            target = os.path.join(sb.tmp, "newdest")
            path, err = m.validate_new_dest(target)
            self.assertIsNone(err)
            self.assertEqual(path, os.path.abspath(target))

    def test_rejects_wechat_source_root(self):
        with Sandbox() as sb:
            old = m.detect_sources
            try:
                m.detect_sources = lambda: [sb.src]
                path, err = m.validate_new_dest(sb.src)
            finally:
                m.detect_sources = old
            self.assertIsNone(path)
            self.assertTrue(err)

    def test_cross_drive_if_available(self):
        drives = [d for d in ("D:\\", "E:\\", "F:\\") if os.path.isdir(d)]
        if not drives:
            self.skipTest("本机没有第二个磁盘，跳过跨盘校验")
        with Sandbox():
            path, err = m.validate_new_dest(os.path.join(drives[0], "wdm_cross_drive_test"))
            self.assertIsNone(path)
            self.assertTrue(err)


class TestMigrateDest(unittest.TestCase):
    def test_moves_files_and_updates_config(self):
        with Sandbox() as sb:
            a = sb.mkfile("doc/a.pdf", b"AAA", base=sb.dest)
            b = sb.mkfile("img/x.jpg", b"BBB", base=sb.dest)
            new = os.path.join(sb.tmp, "newdest")
            res = m.migrate_dest(new)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["moved"], 2)
            self.assertFalse(os.path.exists(a))
            self.assertFalse(os.path.exists(b))
            self.assertEqual(sb.read(os.path.join(new, "doc", "a.pdf")), b"AAA")
            self.assertEqual(m.CFG["dest_dir"], os.path.abspath(new))
            with open(m.CONFIG_PATH, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["dest_dir"], os.path.abspath(new))

    def test_identical_target_is_skipped(self):
        with Sandbox() as sb:
            sb.mkfile("doc/a.pdf", b"AAA", base=sb.dest)
            sb.mkfile("doc/b.pdf", b"BBB", base=sb.dest)
            new = os.path.join(sb.tmp, "newdest")
            sb.mkfile("doc/a.pdf", b"AAA", base=new)
            res = m.migrate_dest(new)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["skipped"], 1)
            self.assertEqual(res["moved"], 1)

    def test_name_collision_renamed(self):
        with Sandbox() as sb:
            sb.mkfile("doc/a.pdf", b"AAA", base=sb.dest)
            new = os.path.join(sb.tmp, "newdest")
            sb.mkfile("doc/a.pdf", b"different", base=new)
            res = m.migrate_dest(new)
            self.assertTrue(res["ok"], res)
            self.assertTrue(os.path.isfile(os.path.join(new, "doc", "a (1).pdf")))
            self.assertEqual(sb.read(os.path.join(new, "doc", "a (1).pdf")), b"AAA")

    def test_failure_rolls_back_and_keeps_config(self):
        with Sandbox() as sb:
            a = sb.mkfile("doc/a.pdf", b"AAA", base=sb.dest)
            b = sb.mkfile("doc/b.pdf", b"BBB", base=sb.dest)
            new = os.path.join(sb.tmp, "newdest")
            old_cfg = m.CFG["dest_dir"]
            real_move = shutil.move

            def broken_move(src, dst, *args, **kwargs):
                if os.path.basename(src) == "b.pdf" and not broken_move.rolling:
                    raise OSError("mock move failure")
                return real_move(src, dst, *args, **kwargs)

            broken_move.rolling = False
            try:
                m.shutil.move = broken_move
                res = m.migrate_dest(new)
            finally:
                m.shutil.move = real_move
            self.assertFalse(res["ok"], res)
            self.assertEqual(m.CFG["dest_dir"], old_cfg)
            self.assertTrue(os.path.isfile(a), "a.pdf 应被回滚")
            self.assertTrue(os.path.isfile(b), "b.pdf 未被移动，应仍在原处")

    def test_empty_source_is_noop(self):
        with Sandbox() as sb:
            new = os.path.join(sb.tmp, "newdest")
            res = m.migrate_dest(new)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["moved"], 0)
            self.assertEqual(res["files"], 0)
            self.assertTrue(os.path.isdir(new))


if __name__ == "__main__":
    unittest.main(verbosity=2)
