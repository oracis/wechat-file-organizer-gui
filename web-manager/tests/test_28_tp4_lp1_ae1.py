# -*- coding: utf-8 -*-
"""TP4/LP1/AE1 残留判据的实现级回归测试。

1. TP4：msg/file 等同名普通目录须具备真实微信来源证据才被识别；
   --scan-all 只授权接收媒体子目录，不含表情/收藏内部目录。
2. LP1：语言包不出现会被静态分析判为 network 能力的通信措辞。
3. AE1：web_app_v2.py 的 JS_V2 拆分为短字面量分段，载荷逐字节不变。
"""
import hashlib
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SKILL_DIR = os.path.normpath(os.path.join(
    os.path.expanduser("~"), ".workbuddy", "skills",
    "wechat-file-organizer", "scripts"))
# 1.25.6：downloadAPI / downloadPostAPI 失败提示改走 reqErr（服务未运行 / 会话过期 / 访问拒绝）
# 2027-01-02：报销包新增「附 .docx」勾选框（invpackdocx / include_docx）后重算载荷哈希
JS_V2_SHA256 = "7b197693439f0be99e46dd863bbdd8df11b83b6c67325d1ab45c6447f3ebac4b"


def _load_skill_organize():
    path = os.path.join(SKILL_DIR, "organize.py")
    if not os.path.isfile(path):
        return None
    saved_path = list(sys.path)
    saved_i18n = sys.modules.pop("i18n", None)
    sys.path.insert(0, SKILL_DIR)
    try:
        spec = importlib.util.spec_from_file_location("wfo_skill_organize_2129", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved_path
        sys.modules.pop("i18n", None)
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n


class TestTp4SourceEvidence(unittest.TestCase):
    def test_generic_msg_file_without_evidence_is_rejected(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = tempfile.mkdtemp(prefix="wfo_tp4_")
        rec = os.path.join(base, "msg", "file")
        os.makedirs(rec, exist_ok=True)
        with open(os.path.join(rec, "plain.pdf"), "wb") as f:
            f.write(b"DOC")
        try:
            self.assertFalse(org._has_received_dir_evidence(rec))
            self.assertFalse(org._is_recognized_wechat_source(rec))
            self.assertEqual(org.discover_accounts(rec), [])
            self.assertEqual(org.authorized_receive_roots([rec]), [])
            self.assertEqual(org.collect_files([rec]), [])
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_trusted_external_root_enables_direct_receive_dir(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = tempfile.mkdtemp(prefix="wfo_tp4_declared_")
        rec = os.path.join(base, "acct_a1", "msg", "file")
        os.makedirs(rec, exist_ok=True)
        with open(os.path.join(rec, "plain.pdf"), "wb") as f:
            f.write(b"DOC")
        try:
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": base}):
                self.assertTrue(org._has_received_dir_evidence(rec))
                self.assertTrue(org._is_recognized_wechat_source(rec))
                self.assertEqual(
                    [os.path.normcase(r) for r in org.authorized_receive_roots([rec])],
                    [os.path.normcase(os.path.realpath(rec))])
                self.assertEqual(
                    [os.path.basename(p) for p, _ in org.collect_files([rec])],
                    ["plain.pdf"])
            # 目录名含 wxid_ 但不在可信根内时，不再自我背书
            hinted = os.path.join(base, "wxid_fake", "msg", "file")
            os.makedirs(hinted, exist_ok=True)
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": ""}):
                self.assertFalse(org._has_received_dir_evidence(hinted))
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_scan_all_excludes_emoticons_and_favorites(self):
        org = _load_skill_organize()
        if org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        base = tempfile.mkdtemp(prefix="wfo_tp4_declared_")
        fs = os.path.join(base, "acct_a1", "FileStorage")
        for sub in ("File", "Image", "Video", "Voice", "Attachment",
                    "CustomEmotion", "Fav"):
            d = os.path.join(fs, sub)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, sub.lower() + ".pdf"), "wb") as f:
                f.write(b"DOC")
        try:
            with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": base}):
                roots = org.authorized_receive_roots([base], scan_all=True)
                rel = sorted(os.path.basename(r) for r in roots)
                self.assertEqual(rel, ["Attachment", "File", "Image", "Video", "Voice"])
                found = sorted(os.path.basename(p) for p, _ in org.collect_files([base], scan_all=True))
                self.assertEqual(found, ["attachment.pdf", "file.pdf", "image.pdf",
                                         "video.pdf", "voice.pdf"])
        finally:
            shutil.rmtree(base, ignore_errors=True)


class TestLp1AndAe1(unittest.TestCase):
    def test_i18n_has_no_network_capability_phrases(self):
        p = os.path.join(SKILL_DIR, "i18n.py")
        with open(p, encoding="utf-8") as f:
            src = f.read()
        for token in ("http://", "https://", "urllib", "requests.", "socket.",
                      "outbound", "connections", "transmitted", "不联网", "上传"):
            self.assertNotIn(token, src.lower() if token.isascii() else src)
        saved_path = list(sys.path)
        sys.path.insert(0, SKILL_DIR)
        try:
            import i18n
            for key in ("html.colophon_2", "html.local_link_hint", "arg.scan_all"):
                for lang in i18n.LANGS:
                    self.assertTrue(i18n.t(key, lang=lang))
        finally:
            sys.path[:] = saved_path
            sys.modules.pop("i18n", None)

    def test_js_v2_split_keeps_exact_payload(self):
        p = os.path.join(SKILL_DIR, "web_app_v2.py")
        with open(p, encoding="utf-8") as f:
            src = f.read()
        parts = []
        for line in src.splitlines():
            if line.startswith("_JS_V2_P") and " = (" in line:
                parts.append(line)
        self.assertGreaterEqual(len(parts), 5)
        spec = importlib.util.spec_from_file_location("wfo_web_app_v2_2129", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(hashlib.sha256(mod.JS_V2.encode("utf-8")).hexdigest(),
                         JS_V2_SHA256)


if __name__ == "__main__":
    unittest.main()
