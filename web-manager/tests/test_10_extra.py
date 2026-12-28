# -*- coding: utf-8 -*-
"""补充测试：安全边界、错误路径、并发、OCR 探测、检索限量等零散但重要的场景。"""
import os
import sys
import json
import time
import shutil
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestSafePreview(unittest.TestCase):
    def test_allows_dest_and_source_only(self):
        with Sandbox() as sb:
            in_dest = sb.mkfile("文档/a.pdf", b"A", base=sb.dest)
            in_src = sb.mkwechat("acc1", "2026-11", "b.pdf", b"B")
            outside = sb.mkfile("secret.txt", b"S", base=sb.tmp)
            sibling = sb.mkfile("dest_evil/x.pdf", b"X", base=sb.tmp)
            self.assertTrue(m.is_safe_preview(in_dest))
            self.assertTrue(m.is_safe_preview(in_src))
            self.assertFalse(m.is_safe_preview(outside))
            self.assertFalse(m.is_safe_preview(sibling), "同前缀的兄弟目录不应放行")
            self.assertFalse(m.is_safe_preview(sb.dest), "目录本身不是文件")
            self.assertFalse(m.is_safe_preview(None))
            self.assertFalse(m.is_safe_preview(123))

    def test_traversal_inside_dest_is_normalized(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/a.pdf", b"A", base=sb.dest)
            tricky = os.path.join(sb.dest, "文档", "..", "文档", "a.pdf")
            self.assertTrue(m.is_safe_preview(tricky))


class TestDetectSources(unittest.TestCase):
    def test_env_override_is_honored(self):
        tmp = tempfile.mkdtemp(prefix="wdm_detect_")
        old = os.environ.get("WECHAT_FILES_DIR")
        os.environ["WECHAT_FILES_DIR"] = tmp
        try:
            roots = [os.path.abspath(x) for x in m.detect_sources()]
            self.assertIn(os.path.abspath(tmp), roots)
        finally:
            if old is None:
                os.environ.pop("WECHAT_FILES_DIR", None)
            else:
                os.environ["WECHAT_FILES_DIR"] = old
            shutil.rmtree(tmp, ignore_errors=True)

    def test_missing_env_ignored(self):
        old = os.environ.get("WECHAT_FILES_DIR")
        os.environ["WECHAT_FILES_DIR"] = os.path.join(tempfile.gettempdir(), "wdm_nope_xyz")
        try:
            roots = [os.path.abspath(x) for x in m.detect_sources()]
            self.assertNotIn(os.path.abspath(os.environ["WECHAT_FILES_DIR"]), roots)
        finally:
            if old is None:
                os.environ.pop("WECHAT_FILES_DIR", None)
            else:
                os.environ["WECHAT_FILES_DIR"] = old


class TestOcrEngine(unittest.TestCase):
    def test_find_tesseract_returns_path_or_empty(self):
        exe = m._find_tesseract()
        self.assertIsInstance(exe, str)
        if exe:
            self.assertTrue(os.path.isfile(exe))

    def test_ocr_engine_shape(self):
        kind, exe = m.ocr_engine()
        self.assertIn(kind, ("tesseract", "windows"))
        if kind == "tesseract":
            self.assertTrue(exe)
        else:
            self.assertEqual(exe, "")

    def test_engine_is_cached(self):
        self.assertIs(m.ocr_engine(), m.ocr_engine())


class TestSearchLimit(unittest.TestCase):
    def test_limit_and_ordering(self):
        with Sandbox() as sb:
            records = {}
            for i in range(3):
                p = sb.mkfile("文档/r%d.txt" % i, b"x", base=sb.dest)
                records[os.path.abspath(p)] = {
                    "mtime": 1000 + i, "size": 1, "name": "r%d.txt" % i,
                    "cat": "documents", "text": "关键词 内容 %d" % i, "source": "text"}
            os.makedirs(os.path.dirname(m.INDEX_PATH), exist_ok=True)
            with open(m.INDEX_PATH, "w", encoding="utf-8") as f:
                json.dump(records, f, ensure_ascii=False)
            self.assertEqual(len(m.search_content("关键词")), 3)
            self.assertEqual(len(m.search_content("关键词", limit=2)), 2)
            # 按 mtime 倒序：r2 最新
            self.assertEqual(m.search_content("关键词")[0]["name"], "r2.txt")
            self.assertTrue(m.search_content("关键词")[0]["snippet"])

    def test_snippet_is_clipped(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/long.txt", b"x", base=sb.dest)
            text = "前缀" * 100 + "关键词" + "后缀" * 100
            records = {os.path.abspath(p): {"mtime": 1, "size": 1, "name": "long.txt",
                                            "cat": "documents", "text": text, "source": "text"}}
            with open(m.INDEX_PATH, "w", encoding="utf-8") as f:
                json.dump(records, f, ensure_ascii=False)
            snippet = m.search_content("关键词")[0]["snippet"]
            self.assertIn("关键词", snippet)
            self.assertLessEqual(len(snippet), 200)


class TestErrorPaths(unittest.TestCase):
    def test_backup_copy_failure_recorded(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            real = shutil.copy2

            def broken(src, dst, *a, **k):
                raise OSError("mock copy failure")

            try:
                m.shutil.copy2 = broken
                res = m.backup_create([p])
            finally:
                m.shutil.copy2 = real
            self.assertFalse(res["ok"])
            self.assertEqual(res["n"], 0)
            self.assertEqual(len(res["failed"]), 1)
            self.assertEqual(res["failed"][0]["path"], p)

    def test_rule_copy_failure_recorded(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            m.rule_save({"name": "x", "subdir": "x"})
            # v2.12.5：规则归档改用 O_EXCL 独占复制，模拟该复制接口失败
            real = m._exclusive_copy

            def broken(*a, **k):
                raise OSError("mock copy failure")

            try:
                m._exclusive_copy = broken
                res = m.rules_apply()
            finally:
                m._exclusive_copy = real
            self.assertFalse(res["ok"])
            self.assertEqual(res["n"], 0)
            self.assertEqual(len(res["failed"]), 1)

    def test_trash_restore_recreates_missing_parent(self):
        with Sandbox() as sb:
            p = sb.mkfile("深/层/a.pdf", b"A", base=sb.dest)
            tid = m.app_trash_add([p])["id"]
            shutil.rmtree(os.path.dirname(p))
            res = m.app_trash_restore([tid])
            self.assertEqual(res["n"], 1)
            self.assertTrue(os.path.isfile(p))

    def test_corrupt_ooxml_returns_empty(self):
        with Sandbox() as sb:
            p = sb.mkfile("bad.docx", b"not a zip")
            self.assertEqual(m.extract_content(p), ("", "ooxml"))

    def test_report_dir_auto_created(self):
        with Sandbox() as sb:
            shutil.rmtree(m.REPORT_DIR, ignore_errors=True)
            m.write_report("x", [], [])
            self.assertTrue(os.path.isfile(os.path.join(m.REPORT_DIR, "report.jsonl")))

    def test_corrupt_backup_index_does_not_break_list(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            bid = m.backup_create([p])["id"]
            with open(m.BACKUP_INDEX, "w", encoding="utf-8") as f:
                f.write("{not json")
            ids = [x["id"] for x in m.backup_list()]
            self.assertEqual(ids, [bid])

    def test_event_name_truncated_by_api(self):
        with Sandbox() as sb:
            sb.start_server()
            sb.api("/api/track", {"event": "e" * 100, "n": 1})
            with open(m.EVENTS_PATH, encoding="utf-8") as f:
                rec = json.loads(f.readline())
            self.assertEqual(len(rec["event"]), 40)

    def test_missing_index_file(self):
        with Sandbox():
            self.assertEqual(m.load_index(), {})
            self.assertEqual(m.search_content("x"), [])


class TestConcurrency(unittest.TestCase):
    def test_parallel_backup_creates_unique_tasks(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            ids, errors = [], []

            def work():
                try:
                    ids.append(m.backup_create([p], template="[原名]")["id"])
                except Exception as e:  # pragma: no cover
                    errors.append(e)

            threads = [threading.Thread(target=work) for _ in range(5)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            self.assertEqual(len(set(ids)), 5)
            self.assertEqual(len(m.backup_list()), 5)

    def test_parallel_tag_writes_keep_all(self):
        with Sandbox() as sb:
            paths = [sb.mkfile("f%d.txt" % i, b"x") for i in range(10)]
            errors = []

            def work(i):
                try:
                    m.set_tags(paths[i], ["t%d" % i])
                except Exception as e:  # pragma: no cover - 并发写失败要能被发现
                    errors.append(e)

            threads = [threading.Thread(target=work, args=(i,)) for i in range(10)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            self.assertEqual(len(m.TAGS), 10)

    def test_parallel_scan_start_only_one_wins(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "a.pdf", b"A")
            results = []
            gate = threading.Event()

            def slow_worker(opts):
                """占住任务槽，确保并发调用都能看到 running=True（不受扫描速度影响）。"""
                m._scan_set(running=True, phase="collect")
                gate.wait(5)
                m._scan_set(running=False, phase="done")

            def start():
                results.append(m.start_scan({}))

            orig, m.scan_worker = m.scan_worker, slow_worker
            try:
                threads = [threading.Thread(target=start) for _ in range(4)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
            finally:
                m.scan_worker = orig
            self.assertEqual(sorted(results), [False, False, False, True])
            gate.set()


class TestConfigPersistenceViaApi(unittest.TestCase):
    def test_language_saved_to_config(self):
        with Sandbox() as sb:
            sb.start_server()
            sb.api("/api/lang", {"lang": "en"})
            cfg = m.load_config()
            self.assertEqual(cfg.get("lang"), "en")


if __name__ == "__main__":
    unittest.main(verbosity=2)
