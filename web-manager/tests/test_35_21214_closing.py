# -*- coding: utf-8 -*-
"""v2.12.14 回归测试：失败副本不永久删除、标签元数据仅登记授权文件。"""
import ast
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
        spec = importlib.util.spec_from_file_location("wfo_skill_organize_21214", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("i18n", None)
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n


class TestNoPermanentDeleteInFailedCopy(unittest.TestCase):
    def test_copy_helper_has_no_delete_api(self):
        for base in (SKILL_DIR,):
            path = os.path.join(base, "organize.py")
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename=path)
            fn = next(n for n in tree.body
                      if isinstance(n, ast.FunctionDef)
                      and n.name == "_exclusive_copy_from_handle")
            banned = set()
            for node in ast.walk(fn):
                if isinstance(node, ast.Call):
                    f = node.func
                    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
                        if f.value.id == "os" and f.attr in ("unlink", "remove"):
                            banned.add("os." + f.attr)
                    if isinstance(f, ast.Attribute) and f.attr == "unlink":
                        banned.add(f.attr)
            self.assertEqual(banned, set(), "copy helper 不得调用永久删除接口")

    def test_failed_copy_keeps_partial_output_and_reports_path(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        with Sandbox() as sb:
            dst = os.path.join(sb.tmp, "partial.pdf")

            src = sb.mkfile("src.pdf", b"PART" * 8, base=sb.tmp)
            with open(src, "rb") as fi:
                orig_read = fi.read
                left = [3]

                def failing_read(size=-1):
                    if left[0] <= 0:
                        raise OSError("read interrupted")
                    left[0] -= 1
                    return orig_read(4)

                fi.read = failing_read
                with self.assertRaises(OSError) as ctx:
                    org._exclusive_copy_from_handle(fi, dst)
            self.assertIn("partial_copy_kept: " + dst, str(ctx.exception))
            self.assertTrue(os.path.isfile(dst))
            with open(dst, "rb") as f:
                self.assertEqual(f.read(), b"PART" * 3)


class TestTagInputAuthorization(unittest.TestCase):
    def test_api_tag_set_rejects_out_of_scope_path(self):
        with Sandbox() as sb:
            outside = os.path.join(sb.tmp, "outside.txt")
            with open(outside, "wb") as f:
                f.write(b"SECRET")
            inside = sb.mkfile("allowed.pdf", b"OK", base=sb.dest)
            sb.start_server()
            st, _hd, body = sb.http("/api/tag/set", method="POST",
                                    data={"path": outside, "tags": "越界"})
            self.assertEqual(st, 200)
            self.assertFalse(json.loads(body)["ok"])
            st, _hd, body = sb.http("/api/tags")
            self.assertNotIn(outside, json.loads(body)["marks"])
            self.assertNotIn("越界", json.loads(body)["values"])
            st, _hd, body = sb.http("/api/tag/set", method="POST",
                                    data={"path": inside, "tags": "重要"})
            self.assertTrue(json.loads(body)["ok"])
            st, _hd, body = sb.http("/api/tags")
            self.assertEqual(json.loads(body)["marks"].get(inside), ["重要"])
            self.assertIn("重要", json.loads(body)["values"])

    def test_set_tags_direct_and_load_tags_filter_out_of_scope(self):
        with Sandbox() as sb:
            outside = os.path.join(sb.tmp, "outside.txt")
            with open(outside, "wb") as f:
                f.write(b"SECRET")
            inside = sb.mkfile("allowed.pdf", b"OK", base=sb.dest)
            self.assertFalse(m.set_tags(outside, ["越界"]))
            self.assertTrue(m.set_tags(inside, ["合同"]))
            # 模拟历史遗留的越界标签记录
            with open(m.TAGS_PATH, "w", encoding="utf-8") as f:
                json.dump({outside: ["越界"], inside: ["合同"]}, f, ensure_ascii=False)
            m.load_tags()
            self.assertNotIn(outside, m.TAGS)
            self.assertEqual(m.tags_of(inside), ["合同"])
            self.assertFalse(m._tag_target_ok(outside))
            self.assertTrue(m._tag_target_ok(inside))
            self.assertFalse(m._tag_target_ok(None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
