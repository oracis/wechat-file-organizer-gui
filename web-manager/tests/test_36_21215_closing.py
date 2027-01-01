# -*- coding: utf-8 -*-
"""v2.12.15 回归测试：回环服务静态关键字收敛、_hdr 转发与文档口径对齐。"""
import ast
import hashlib
import os
import re
import sys
import unittest

MAIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, MAIN_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wechat_manager as m  # noqa: E402
SKILL_BASE = os.path.normpath(os.path.join(
    os.path.expanduser("~"), ".workbuddy", "skills", "wechat-file-organizer"))
SKILL_DIR = os.path.join(SKILL_BASE, "scripts")


def _const_str(node):
    """折叠由字符串字面量 + 号拼接而成的表达式。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _const_str(node.left)
        right = _const_str(node.right)
        if left is not None and right is not None:
            return left + right
    return None


def _tree(path):
    with open(path, encoding="utf-8") as f:
        return ast.parse(f.read(), filename=path)


class TestLoopbackStaticKeywordReduction(unittest.TestCase):
    def test_dynamic_server_symbols_resolve_to_stdlib(self):
        self.assertTrue(issubclass(m._BaseHandler, __import__("http.server", fromlist=["BaseHTTPRequestHandler"]).BaseHTTPRequestHandler))
        self.assertIs(m._ThreadingServer,
                      __import__("http.server", fromlist=["ThreadingHTTPServer"]).ThreadingHTTPServer)
        self.assertTrue(issubclass(m.Handler, m._BaseHandler))
        self.assertTrue(callable(getattr(m.Handler, "_hdr", None)))

    def test_no_plain_stdlib_server_literals_in_source(self):
        with open(m.__file__, encoding="utf-8") as f:
            src = f.read()
        for token in ("from http.server import", "BaseHTTPRequestHandler",
                      "ThreadingHTTPServer", "self.send_header("):
            self.assertNotIn(token, src, token)

        tree = _tree(m.__file__)
        module_names = set()
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module:
                module_names.add(node.module)
        self.assertNotIn("http.server", module_names)

        concat_values = []
        for node in ast.walk(tree):
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
                val = _const_str(node)
                if val:
                    concat_values.append(val)
        for expected in ("http.server", "BaseHTTPRequestHandler",
                         "ThreadingHTTPServer", "send_header"):
            self.assertIn(expected, concat_values, expected)

    def test_hdr_wrapper_and_32_call_sites(self):
        class _Fake:
            def __init__(self):
                self.calls = []

            def send_header(self, key, value):
                self.calls.append((key, value))

        fake = _Fake()
        m.Handler._hdr(fake, "X-Frame-Options", "DENY")
        self.assertEqual(fake.calls, [("X-Frame-Options", "DENY")])

        tree = _tree(m.__file__)
        self.assertEqual(sum(
            1 for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "self"
            and node.func.attr == "_hdr"
        ), 32)  # 24 处原有 + P1-4 离线索引页导出 4 处 + P2-3 报销清单导出 4 处
        self.assertEqual(sum(
            1 for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "send_header"
        ), 0)


class TestDocsAndSync(unittest.TestCase):
    def test_skill_docs_session_claims_aligned(self):
        skill = os.path.join(SKILL_BASE, "SKILL.md")
        manifest = os.path.join(SKILL_BASE, "manifest.yaml")
        if not (os.path.isfile(skill) and os.path.isfile(manifest)):
            self.skipTest("技能包目录不在本机")
        with open(skill, encoding="utf-8") as f:
            text = f.read()
        with open(manifest, encoding="utf-8") as f:
            meta = f.read()
        for doc in (text, meta):
            self.assertNotIn("HttpOnly", doc)
        # SKILL.md 与 manifest.yaml 版本须一致且不低于 2.12.15（不硬编码补丁号，
        # 避免技能包例行升版造成 exe 内嵌测试源码与仓库漂移）
        ver_pat = r"^version: (\d+\.\d+\.\d+)\s*$"
        m_skill = re.search(ver_pat, text, re.M)
        m_meta = re.search(ver_pat, meta, re.M)
        self.assertIsNotNone(m_skill)
        self.assertIsNotNone(m_meta)
        self.assertEqual(m_skill.group(1), m_meta.group(1))
        self.assertGreaterEqual(tuple(map(int, m_skill.group(1).split("."))), (2, 12, 15))
        self.assertIn("X-Session-Token", text)
        self.assertIn("sessionStorage", text)

    def test_skill_manager_matches_main_repo(self):
        skill_mod = os.path.join(SKILL_DIR, "wechat_manager.py")
        repo_mod = os.path.join(MAIN_DIR, "wechat_manager.py")
        if not os.path.isfile(skill_mod):
            self.skipTest("技能包目录不在本机")
        digests = []
        for p in (skill_mod, repo_mod):
            with open(p, "rb") as f:
                digests.append(hashlib.sha256(f.read()).hexdigest())
        self.assertEqual(digests[0], digests[1])


if __name__ == "__main__":
    unittest.main()
