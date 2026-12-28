# -*- coding: utf-8 -*-
"""ClawHub 2.12.9 残留 TP4 / LP1 的实现级回归测试。

1. TP4：wechat_receive_roots 的三个分支都拒绝 root 自身路径上层的链接逃逸
2. pathguard._has_reparse_segment(root=None) 从文件系统根逐级检查
3. LP1：技能包 i18n.py 不含网络能力库标识符，语言包结构与键完整
"""
import ast
import importlib.util
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import wechat_manager as m  # noqa: E402
import i18n as main_i18n  # noqa: E402

SKILL_DIR = os.path.normpath(os.path.join(
    os.path.expanduser("~"), ".workbuddy", "skills",
    "wechat-file-organizer", "scripts"))


def _make_link(src, dst):
    try:
        os.symlink(src, dst)
        return True
    except (OSError, NotImplementedError):
        try:
            import _winapi
            _winapi.CreateJunction(src, dst)
            return True
        except (OSError, ImportError, AttributeError):
            return False


def _load_skill_i18n():
    path = os.path.join(SKILL_DIR, "i18n.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("wfo_skill_i18n_21210", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestUpperReparseGuard(unittest.TestCase):
    def test_pathguard_checks_full_path_when_root_omitted(self):
        with Sandbox() as sb:
            real = os.path.join(sb.tmp, "wfo_real_wxid_a")
            os.makedirs(os.path.join(real, "msg", "file"), exist_ok=True)
            alias = os.path.join(sb.tmp, "wfo_alias_wxid_a")
            if not _make_link(real, alias):
                self.skipTest("当前环境不允许创建符号链接/junction")
            good = os.path.join(real, "msg", "file")
            linked = os.path.join(alias, "msg", "file")
            self.assertFalse(pathguard._has_reparse_segment(good))
            self.assertTrue(pathguard._has_reparse_segment(linked))

    def test_receive_roots_reject_upper_link_in_all_branches(self):
        with Sandbox() as sb:
            real = os.path.join(sb.tmp, "wfo_real_wxid_a")
            for rel in (("msg", "file"), ("FileStorage", "File")):
                os.makedirs(os.path.join(real, *rel), exist_ok=True)
            alias = os.path.join(sb.tmp, "wfo_alias_wxid_a")
            if not _make_link(real, alias):
                self.skipTest("当前环境不允许创建符号链接/junction")

            direct = os.path.join(real, "msg", "file")
            storage = os.path.join(real, "FileStorage")
            account = real
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": real}):
                self.assertIn(pathguard.canonical(direct), m.wechat_receive_roots(direct))
                self.assertIn(pathguard.canonical(os.path.join(real, "FileStorage", "File")),
                              m.wechat_receive_roots(storage))
                self.assertIn(pathguard.canonical(direct), m.wechat_receive_roots(account))

                for bad in (os.path.join(alias, "msg", "file"),
                            os.path.join(alias, "FileStorage"),
                            alias):
                    self.assertEqual(m.wechat_receive_roots(bad), [], bad)

    def test_posix_sys_link_aliases_are_exact(self):
        self.assertEqual(set(pathguard._POSIX_SYS_LINK_ALIASES),
                         {("/var", "/private/var"), ("/tmp", "/private/tmp")})


class TestI18nNetworkToken(unittest.TestCase):
    def test_skill_i18n_has_no_network_capability_import_or_tokens(self):
        path = os.path.join(SKILL_DIR, "i18n.py")
        if not os.path.isfile(path):
            self.skipTest("技能包 i18n.py 不存在")
        with open(path, encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.add(node.module.split(".")[0])
        self.assertFalse(mods & {"requests", "urllib", "http", "socket",
                                 "httpx", "aiohttp", "ftplib", "smtplib"})
        words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_.]*", src))
        self.assertNotIn("requests", words)
        self.assertNotIn("urllib.request", words)

        mod = _load_skill_i18n()
        self.assertIsNotNone(mod)
        self.assertIn("html.colophon_1", mod.STRINGS)
        colophon = mod.STRINGS["html.colophon_1"]
        self.assertIn("en", colophon)
        self.assertIn("zh", colophon)
        self.assertNotIn("requests", colophon["en"])
        self.assertIn("recycle-bin", colophon["en"])

    def test_err_request_key_preserved(self):
        self.assertIn("web.err_request", main_i18n.STRINGS)
        skill = _load_skill_i18n()
        if skill is not None:
            self.assertIn("web.err_request", skill.STRINGS)


if __name__ == "__main__":
    unittest.main()
