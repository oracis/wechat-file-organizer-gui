# -*- coding: utf-8 -*-
"""桌面 GUI 微信文件目录探测增强与上次手动选择记忆回归测试。"""
import ast
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WEBMGR = os.path.dirname(HERE)
ROOT = os.path.dirname(WEBMGR)
for p in (ROOT, WEBMGR):
    if p not in sys.path:
        sys.path.insert(0, p)

import source_dir as sd


class TestSourceMemory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="wfo_srcmem_")
        self.base = self.tmp.name
        self.cfg = os.path.join(self.base, "config.json")
        self.home = os.path.join(self.base, "home")
        os.makedirs(self.home, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()

    def _dir(self, *parts):
        p = os.path.join(self.base, *parts)
        os.makedirs(p, exist_ok=True)
        return p

    def test_save_and_load_last_source_dir_preserves_other_config(self):
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write('{"lang": "zh", "scheme": "type"}')
        picked = self._dir("custom", "wechat_files")
        self.assertTrue(sd.save_last_source_dir(picked, self.cfg))
        self.assertEqual(sd.load_last_source_dir(self.cfg), os.path.normpath(picked))
        cfg = sd.read_config(self.cfg)
        self.assertEqual(cfg["lang"], "zh")
        self.assertEqual(cfg["scheme"], "type")
        self.assertEqual(cfg[sd.LAST_SOURCE_KEY], os.path.normpath(picked))

    def test_invalid_or_missing_picked_dir_is_ignored(self):
        self.assertFalse(sd.save_last_source_dir(os.path.join(self.base, "nope"), self.cfg))
        self.assertFalse(sd.save_last_source_dir(123, self.cfg))
        self.assertIsNone(sd.load_last_source_dir(self.cfg))
        picked = self._dir("custom", "wechat")
        sd.save_last_source_dir(picked, self.cfg)
        os.rmdir(picked)
        self.assertIsNone(sd.load_last_source_dir(self.cfg))

    def test_corrupt_config_fails_safe(self):
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(sd.read_config(self.cfg), {})
        self.assertIsNone(sd.load_last_source_dir(self.cfg))
        picked = self._dir("custom", "wechat")
        self.assertTrue(sd.save_last_source_dir(picked, self.cfg))
        self.assertEqual(sd.load_last_source_dir(self.cfg), os.path.normpath(picked))

    def test_priority_env_then_memory_then_fixed_then_scan(self):
        candidate = self._dir("home", "Documents", "xwechat_files")
        picked = self._dir("picked", "wx_files")
        explicit = self._dir("explicit", "wx_files")
        sd.save_last_source_dir(picked, self.cfg)
        empty_env = {}
        self.assertEqual(
            sd.find_wechat_files_dir(self.cfg, home=self.home, env=empty_env, drives=[]),
            os.path.normpath(picked))
        self.assertEqual(
            sd.find_wechat_files_dir(self.cfg, home=self.home,
                                     env={"WECHAT_FILES_DIR": explicit}, drives=[]),
            os.path.normpath(explicit))
        # use_memory=False 时忽略记忆，直接命中固定候选
        self.assertEqual(
            sd.find_wechat_files_dir(self.cfg, home=self.home, env=empty_env,
                                     drives=[], use_memory=False),
            os.path.normpath(candidate))
        # 记忆目录失效后回退到固定候选
        os.rmdir(picked)
        self.assertEqual(
            sd.find_wechat_files_dir(self.cfg, home=self.home, env=empty_env, drives=[]),
            os.path.normpath(candidate))

    def test_fixed_candidate_on_other_drive(self):
        drive = self._dir("D")
        custom = self._dir("D", "wechat files", "WeChat Files")
        got = sd.find_wechat_files_dir(self.cfg, home=self.home, env={},
                                       drives=[drive], use_memory=False)
        self.assertEqual(got, os.path.normpath(custom))

    def test_feature_scan_fallback_in_documents(self):
        acct = self._dir("home", "Documents", "Tencent", "acct_a")
        self._dir("home", "Documents", "Tencent", "acct_a", "msg", "file")
        got = sd.find_wechat_files_dir(self.cfg, home=self.home, env={},
                                       drives=[], use_memory=False)
        self.assertEqual(got, os.path.normpath(acct))

    def test_gui_wires_memory_into_browse_and_save_config(self):
        """静态核验 main.py：手动选目录后记忆、保存设置时合并保留记忆，避免回归。"""
        with open(os.path.join(ROOT, "main.py"), encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
        funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
        methods = {}
        for cls in classes.values():
            for n in cls.body:
                if isinstance(n, ast.FunctionDef):
                    methods[n.name] = n
        self.assertIn("source_dir.save_last_source_dir", ast.get_source_segment(src, methods["browse_source"]))
        save_cfg = ast.get_source_segment(src, methods["_save_config"])
        self.assertIn("source_dir.read_config", save_cfg)
        self.assertIn("source_dir.save_config", save_cfg)
        self.assertIn("source_dir.load_last_source_dir", ast.get_source_segment(src, funcs["find_wechat_files_dir"]))


if __name__ == "__main__":
    unittest.main()
