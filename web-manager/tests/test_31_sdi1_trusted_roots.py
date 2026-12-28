# -*- coding: utf-8 -*-
"""ClawHub 2.12.9 SDI-1（自指来源证据）的实现级回归测试。

要求：无关的 FileStorage/File 或 msg/file 树即便含微信风格名称与文件名，
在缺乏独立可信微信根（平台标准目录、客户端配置、外部显式声明）时，
不得注册为源、不得读取；CFG['source_dirs'] 也不能为待注册路径自我背书。
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestTrustedWechatRoots(unittest.TestCase):
    def test_unrelated_filestorage_tree_cannot_be_registered_or_read(self):
        with Sandbox() as sb:
            sb.start_server()
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": ""}):
                bogus = os.path.join(sb.tmp, "unrelated", "FileStorage", "File")
                os.makedirs(bogus, exist_ok=True)
                f = os.path.join(bogus, "mmexport_1700000000000.png")
                with open(f, "wb") as fp:
                    fp.write(b"PNG")

                self.assertEqual(m.wechat_receive_roots(bogus), [])
                self.assertNotIn(pathguard.canonical(f), m._input_roots())
                self.assertFalse(m._guard_input(f)[0])
                st, data = sb.api("/api/sources/add", {"path": bogus})
                self.assertFalse(data["ok"])

                # 含 wxid_ 名称的任意目录同样不得自行证明来源
                named = os.path.join(sb.tmp, "unrelated", "wxid_fake", "msg", "file")
                os.makedirs(named, exist_ok=True)
                self.assertEqual(m.wechat_receive_roots(named), [])
                st, data = sb.api("/api/sources/add", {"path": os.path.dirname(os.path.dirname(named))})
                self.assertFalse(data["ok"])

    def test_cfg_source_dirs_cannot_self_endorse(self):
        with Sandbox() as sb:
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": ""}):
                bogus = os.path.join(sb.tmp, "cfg_only", "FileStorage", "File")
                os.makedirs(bogus, exist_ok=True)
                m.CFG["source_dirs"] = [bogus]
                self.assertNotIn(pathguard.canonical(bogus), m._authorized_source_roots())
                self.assertEqual(m.wechat_receive_roots(bogus), [])

    def test_explicit_external_root_authorizes_only_its_receive_subdirs(self):
        with Sandbox() as sb:
            sb.start_server()
            trusted = os.path.join(sb.tmp, "declared_wechat")
            good = os.path.join(trusted, "wxid_real", "msg", "file")
            outside = os.path.join(sb.tmp, "outside", "FileStorage", "File")
            for d in (good, outside):
                os.makedirs(d, exist_ok=True)
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": trusted}):
                self.assertIn(pathguard.canonical(good), m.wechat_receive_roots(good))
                st, data = sb.api("/api/sources/add", {"path": trusted})
                self.assertTrue(data["ok"])
                self.assertIn(pathguard.canonical(good), m._input_roots())
                self.assertEqual(m.wechat_receive_roots(outside), [])
                self.assertFalse(m._guard_input(os.path.join(outside, "a.txt"))[0])

    def test_trusted_roots_exclude_app_config_and_are_canonical(self):
        with Sandbox() as sb:
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": ""}):
                c = pathguard.canonical(sb.src)
                self.assertNotIn(c, m._trusted_wechat_roots())
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": sb.src}):
                self.assertIn(pathguard.canonical(sb.src), m._trusted_wechat_roots())


if __name__ == "__main__":
    unittest.main()
