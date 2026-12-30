# -*- coding: utf-8 -*-
"""P1-1 增量游标与默认关闭的可选定时触发回归测试。

覆盖：游标原子读写与校验、dry-run 不写游标、未变更跳过、内容变更重扫、
仅 mtime 变化跳过、损坏游标 fail-safe、游标投毒（授权根外路径）过滤。
所有读写均在临时目录内，不触碰用户真实微信目录与状态目录。
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SKILL_SCRIPTS = os.path.normpath(os.path.join(
    os.path.expanduser("~"), ".workbuddy", "skills",
    "wechat-file-organizer", "scripts"))


def _load_skill_organize():
    path = os.path.join(SKILL_SCRIPTS, "organize.py")
    if not os.path.isfile(path):
        return None
    saved_i18n = sys.modules.get("i18n")
    sys.modules.pop("i18n", None)
    sys.path.insert(0, SKILL_SCRIPTS)
    try:
        spec = importlib.util.spec_from_file_location("wfo_inc_organize", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(SKILL_SCRIPTS)
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n
        else:
            sys.modules.pop("i18n", None)


class TestIncrementalCursor(unittest.TestCase):
    def setUp(self):
        self.org = _load_skill_organize()
        if self.org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        self.tmp = tempfile.mkdtemp(prefix="wfo_inc_test_")
        self.root = os.path.join(self.tmp, "root")
        self.src = os.path.join(self.root, "wxid_inc", "msg", "file", "2026-12")
        self.dest = os.path.join(self.tmp, "dest")
        self.cursor = os.path.join(self.tmp, "cursor.json")
        os.makedirs(self.src)
        self.f1 = os.path.join(self.src, "a.txt")
        self.f2 = os.path.join(self.src, "b.txt")
        self._write(self.f1, b"hello-1")
        self._write(self.f2, b"hello-2")
        self.env_patch = mock.patch.dict(
            os.environ, {"WECHAT_FILES_DIR": self.root})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def _write(path, data):
        with open(path, "wb") as f:
            f.write(data)

    def _run(self, *extra):
        argv = ["organize.py", "--source", self.root, "--dest", self.dest,
                "--incremental", "--cursor", self.cursor, "--json", *extra]
        lines = []
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(self.org, "log", side_effect=lambda *a: lines.append(" ".join(map(str, a)))):
            rc = self.org.main()
        self.assertEqual(rc, 0, "\n".join(lines))
        raw = "\n".join(lines)
        return json.loads(raw[raw.find("{"):]), lines

    def test_cursor_roundtrip_and_validation(self):
        entries = {self.f1: (123456789, 7, "a" * 64)}
        self.assertTrue(self.org.save_cursor(self.cursor, entries))
        data, warn = self.org.load_cursor(self.cursor)
        self.assertIsNone(warn)
        self.assertEqual(data["entries"], entries)
        self.assertTrue(os.path.isfile(self.cursor))
        # 非法 hex 判损坏
        with open(self.cursor, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "entries": {self.f1: [1, 1, "z" * 64]}}, f)
        _, warn = self.org.load_cursor(self.cursor)
        self.assertEqual(warn, "bad_entry")
        # 版本不符判损坏
        with open(self.cursor, "w", encoding="utf-8") as f:
            json.dump({"version": 99, "entries": {}}, f)
        _, warn = self.org.load_cursor(self.cursor)
        self.assertEqual(warn, "unsupported_version")
        # 损坏 JSON fail-safe
        with open(self.cursor, "w", encoding="utf-8") as f:
            f.write("{broken")
        _, warn = self.org.load_cursor(self.cursor)
        self.assertEqual(warn, "unreadable")

    def test_dry_run_does_not_write_cursor(self):
        out, _ = self._run()
        self.assertEqual(out["total_files"], 2)
        self.assertEqual(out["incremental"]["skipped_unchanged"], 0)
        self.assertFalse(out["incremental"]["saved"])
        self.assertFalse(os.path.exists(self.cursor))

    def test_incremental_skip_change_and_mtime_only(self):
        first, _ = self._run("--apply")
        self.assertEqual(first["total_files"], 2)
        self.assertEqual(first["result"]["copied"], 2)
        self.assertTrue(first["incremental"]["saved"])

        repeat, _ = self._run("--apply")
        self.assertEqual(repeat["total_files"], 0)
        self.assertEqual(repeat["incremental"]["skipped_unchanged"], 2)
        self.assertEqual(repeat["result"]["copied"], 0)

        self._write(self.f1, b"hello-1-changed")
        st = os.stat(self.f1)
        os.utime(self.f1, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
        changed, _ = self._run("--apply")
        self.assertEqual(changed["total_files"], 1)
        self.assertEqual(changed["incremental"]["skipped_unchanged"], 1)
        self.assertEqual(changed["result"]["copied"], 1)

        st = os.stat(self.f2)
        os.utime(self.f2, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
        mtime_only, _ = self._run("--apply")
        self.assertEqual(mtime_only["total_files"], 0)
        self.assertEqual(mtime_only["incremental"]["skipped_unchanged"], 2)
        self.assertEqual(mtime_only["result"]["copied"], 0)

    def test_broken_cursor_falls_back_to_full_scan(self):
        first, _ = self._run("--apply")
        self.assertEqual(first["result"]["copied"], 2)
        with open(self.cursor, "w", encoding="utf-8") as f:
            f.write("{broken")
        out, lines = self._run("--apply")
        self.assertEqual(out["total_files"], 2)
        self.assertEqual(out["incremental"]["warning"], "unreadable")
        self.assertTrue(any("WARN" in l for l in lines))

    def test_cursor_poisoning_outside_auth_roots_filtered(self):
        outside = os.path.join(self.tmp, "outside.txt")
        self._write(outside, b"secret")
        with open(self.cursor, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "entries": {outside: [1, 6, "0" * 64]}}, f)
        out, _ = self._run("--apply")
        self.assertEqual(out["total_files"], 2)
        self.assertEqual(out["result"]["copied"], 2)
        with open(self.cursor, encoding="utf-8") as f:
            entries = json.load(f)["entries"]
        self.assertNotIn(outside, entries)
        self.assertEqual(len(entries), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
