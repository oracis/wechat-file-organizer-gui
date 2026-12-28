# -*- coding: utf-8 -*-
"""单元测试：进程内 OCR（AST4/TT2 消除，不启动任何外部进程）。"""
import ast
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestInProcOCR(unittest.TestCase):
    def test_ocr_subprocess_call_sites_restricted(self):
        with open(m.__file__, encoding="utf-8") as f:
            src = f.read()
        for token in ("_run_cmd(", "WIN_OCR_PS", "powershell.exe",
                      "osascript", "-ExecutionPolicy"):
            self.assertNotIn(token, src)
        tree = ast.parse(src)
        sites = []
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("run", "Popen")
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "subprocess"):
                sites.append(node.lineno)
        # 全模块 zero-subprocess：OCR 与桌面打开均走系统原生 API
        self.assertEqual(sites, [], sites)
        self.assertNotIn("import subprocess", src)
        self.assertNotIn("_launch_external", src)

    def test_ocr_rejects_invalid_paths(self):
        with Sandbox():
            for bad in (None, "", 123, "a\x00b.png",
                        os.path.join(os.environ.get("TEMP", "."), "wfo_no_such_ocr.png")):
                self.assertEqual(m.ocr_image(bad), "")

    def test_inproc_ocr_fail_closed(self):
        with Sandbox():
            missing = os.path.join(os.environ.get("TEMP", "."), "wfo_missing_ocr.png")
            self.assertEqual(m._tesseract_inproc(missing), "")
            if os.name == "nt":
                self.assertEqual(m._win_ocr_inproc(missing), "")
                self.assertTrue(hasattr(m._WinRTCom, "wait_async"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
