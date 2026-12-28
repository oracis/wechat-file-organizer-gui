# -*- coding: utf-8 -*-
"""ClawHub 2.12.8 SkillSpector 7 条判据的实现级回归测试。

1. _app_roots 不整体授权默认备份目录，仅精确注册任务目录放行
2. search_content 返回缓存结果前复核当前输入授权
3. wechat_receive_roots 要求微信来源证据并拒绝符号链接/junction 逃逸
4. rules_apply 创建输出目录前先做授权与逐级重解析点校验
5. macOS 回收前置由 IOKit 固定卷正向证明，不再仅判本地可写
"""
import importlib.util
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import wechat_manager as m  # noqa: E402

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
        spec = importlib.util.spec_from_file_location("wfo_skill_organize_2129b", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("i18n", None)
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n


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


class TestScan2128Gaps(unittest.TestCase):
    def test_app_roots_excludes_default_backup_dir(self):
        with Sandbox() as sb:
            roots = [os.path.normcase(x) for x in m._app_roots()]
            bdir = os.path.normcase(os.path.realpath(m.BACKUP_DIR))
            self.assertNotIn(bdir, roots)
            p = os.path.join(m.BACKUP_DIR, "bk-unregistered", "a.txt")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(b"X")
            self.assertFalse(m._guard_input(p)[0])

    def test_search_content_rechecks_input_authorization(self):
        with Sandbox() as sb:
            sb.mkfile("文档/关键词.txt", "关键词 123".encode("utf-8"), base=sb.dest)
            self.assertTrue(m.start_index({}))
            sb.wait_task(m.index_status)
            self.assertTrue(any(x["name"] == "关键词.txt"
                                for x in m.search_content("关键词")))
            with mock.patch.object(m, "_input_roots", return_value=[]):
                self.assertEqual(m.search_content("关键词"), [])

    def test_receive_roots_require_evidence_and_reject_link_escape(self):
        with Sandbox() as sb:
            generic = os.path.join(sb.tmp, "plain")
            rec = os.path.join(generic, "msg", "file")
            os.makedirs(rec, exist_ok=True)
            self.assertEqual(m.wechat_receive_roots(rec), [])

            base = tempfile.mkdtemp(prefix="wfo_rec_wxid_", dir=sb.tmp)
            try:
                with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": base}):
                    good = os.path.join(base, "wxid_a", "msg", "file")
                    os.makedirs(good, exist_ok=True)
                    self.assertIn(os.path.realpath(good), m.wechat_receive_roots(good))
                    # msg 改指可信根内其他目录的 junction/symlink 不得被授权
                    shutil.rmtree(os.path.dirname(good))
                    outside = tempfile.mkdtemp(prefix="wfo_out_", dir=base)
                    try:
                        self.assertTrue(_make_link(outside, os.path.join(base, "wxid_a", "msg")))
                        os.makedirs(os.path.join(outside, "file"), exist_ok=True)
                        self.assertNotIn(os.path.realpath(os.path.join(outside, "file")),
                                         m.wechat_receive_roots(os.path.join(base, "wxid_a")))
                    finally:
                        shutil.rmtree(outside, ignore_errors=True)
            finally:
                shutil.rmtree(base, ignore_errors=True)

    def test_guard_new_dir_checks_before_creation(self):
        with Sandbox() as sb:
            dest = os.path.realpath(sb.dest)
            inside = os.path.join(sb.dest, "new", "sub")
            self.assertTrue(pathguard.guard_new_dir(inside, [dest], [])[0])
            self.assertFalse(pathguard.guard_new_dir(
                os.path.join(sb.tmp, "outside"), [dest], [])[0])
            outside = tempfile.mkdtemp(prefix="wfo_junc_", dir=sb.tmp)
            try:
                link = os.path.join(sb.dest, "escape")
                if _make_link(outside, link):
                    ok, reason = pathguard.guard_new_dir(
                        os.path.join(link, "sub"), [dest], [])
                    self.assertFalse(ok)
                    self.assertIn(reason, ("network_path", "reparse_segment"))
            finally:
                shutil.rmtree(outside, ignore_errors=True)

    def test_mac_volume_safe_requires_fixed_volume(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        fake = types.SimpleNamespace(is_network_path=lambda p: False)
        with mock.patch.dict(sys.modules, {"pathguard": fake}), \
                mock.patch.object(org.os.path, "realpath", side_effect=lambda p: p):
            self.assertTrue(org._mac_volume_safe("/Users/me/Documents"))
            self.assertFalse(org._mac_volume_safe("/Volumes/USB/file"))
            fake.is_network_path = lambda p: True
            self.assertFalse(org._mac_volume_safe("/Users/me/Documents"))


if __name__ == "__main__":
    unittest.main()
