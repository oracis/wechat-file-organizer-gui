# -*- coding: utf-8 -*-
"""P1-4 离线文档库索引页 + OCR 侧车回归测试。

覆盖：侧车默认关闭、显式开关触发、pathguard 守卫（越界/重解析点/覆盖/
源文件硬链别名/授权根外读取）、HTML 离线索引页全文检索与转义、
Web 端索引侧车与离线索引页导出 API。所有读写均在临时目录内。
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402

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
        spec = importlib.util.spec_from_file_location("wfo_lib_organize", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(SKILL_SCRIPTS)
        if saved_i18n is not None:
            sys.modules["i18n"] = saved_i18n
        else:
            sys.modules.pop("i18n", None)


def _walk_files(root):
    out = []
    for base, _dirs, names in os.walk(root):
        for n in names:
            out.append(os.path.join(base, n))
    return out


class TestCliOfflineLibrary(unittest.TestCase):
    def setUp(self):
        self.org = _load_skill_organize()
        if self.org is None:
            self.skipTest("skill 包 organize.py 不在预期路径")
        self.tmp = tempfile.mkdtemp(prefix="wfo_lib_test_")
        self.root = os.path.join(self.tmp, "root")
        self.src = os.path.join(self.root, "wxid_lib", "msg", "file", "2026-12")
        self.dest = os.path.join(self.tmp, "dest")
        os.makedirs(self.src)
        with open(os.path.join(self.src, "note.txt"), "wb") as f:
            f.write("报销 合同 ALPHA-42 附件 说明".encode("utf-8"))
        with open(os.path.join(self.src, "photo.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
        self.env_patch = mock.patch.dict(
            os.environ, {"WECHAT_FILES_DIR": self.root})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def _run(self, *extra):
        argv = ["organize.py", "--source", self.root, "--dest", self.dest,
                "--json", *extra]
        lines = []
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(self.org, "log",
                                  side_effect=lambda *a: lines.append(" ".join(map(str, a)))):
            rc = self.org.main()
        raw = "\n".join(lines)
        self.assertEqual(rc, 0, raw)
        return json.loads(raw[raw.find("{"):]), lines

    def test_sidecar_off_by_default(self):
        out, _ = self._run("--apply")
        self.assertEqual(out["result"]["copied"], 2)
        self.assertFalse(out["ocr_sidecar"]["enabled"])
        self.assertEqual(out["ocr_sidecar"]["written"], 0)
        self.assertEqual([p for p in _walk_files(self.dest)
                          if p.endswith(".ocr.txt")], [])

        # dry-run 显式开关也不写任何侧车
        out2, _ = self._run("--ocr-sidecar")
        self.assertTrue(out2["ocr_sidecar"]["enabled"])
        self.assertEqual(out2["ocr_sidecar"]["written"], 0)
        self.assertEqual([p for p in _walk_files(self.dest)
                          if p.endswith(".ocr.txt")], [])

    def test_explicit_sidecar_and_offline_html_index(self):
        html_path = os.path.join(self.tmp, "library.html")
        fake = lambda p: ("合同 ALPHA-42 发票明细", "ocr") if p.endswith(".png") \
            else ("报销 合同 ALPHA-42 附件 说明", "text")
        with mock.patch.object(self.org, "_sidecar_extractor", return_value=fake):
            out, _ = self._run("--apply", "--ocr-sidecar", "--html", html_path)
        self.assertEqual(out["result"]["copied"], 2)
        self.assertEqual(out["ocr_sidecar"]["written"], 2)
        self.assertEqual(out["ocr_sidecar"]["failed"], 0)
        self.assertEqual(out["library_entries"], 2)

        sidecars = sorted(p for p in _walk_files(self.dest)
                          if p.endswith(".ocr.txt"))
        self.assertEqual(len(sidecars), 2)
        for sc in sidecars:
            with open(sc, encoding="utf-8") as f:
                raw = f.read()
            self.assertIn("# WFO OCR SIDECAR v1", raw)
            self.assertIn("# source: ", raw)
            self.assertIn("# sha256: ", raw)
            self.assertIn("ALPHA-42", raw)
            body, source = self.org.read_ocr_sidecar(sc, self.dest)
            self.assertIn("ALPHA-42", body)
            self.assertIn(source, ("ocr", "text"))

        with open(html_path, encoding="utf-8") as f:
            doc = f.read()
        self.assertIn("归档文档库索引", doc)
        self.assertIn("ALPHA-42", doc)
        self.assertIn("lib-full", doc)
        self.assertIn("split(/\\s+/)", doc)  # 多关键词 AND 检索
        self.assertNotIn("http://", doc)
        self.assertNotIn("https://", doc)
        self.assertNotIn("<script src=", doc)

        # 侧车已存在时不得覆盖（守卫 O_EXCL）
        with open(sidecars[0], encoding="utf-8") as f:
            before = f.read()
        self.assertEqual(self.org.write_ocr_sidecar(
            self.dest, sidecars[0][:-len(".ocr.txt")], "0" * 64,
            extractor=fake), "")
        with open(sidecars[0], encoding="utf-8") as f:
            self.assertEqual(f.read(), before)

    def test_sidecar_guard_rejects_escape_symlink_and_source_alias(self):
        outside = os.path.join(self.tmp, "outside.ocr.txt")
        self.assertFalse(self.org.guard_sidecar_path(self.dest, outside))
        self.assertFalse(self.org.guard_sidecar_path(
            self.dest, os.path.join(self.dest, "..", "escape", "x.ocr.txt")))
        self.assertEqual(
            self.org.write_ocr_sidecar(self.dest, os.path.join(self.tmp, "x"),
                                       "0" * 64, extractor=lambda p: ("x", "text")),
            "")
        self.assertFalse(os.path.exists(outside))

        # 授权根外侧车读取同样被拒绝
        with open(outside, "w", encoding="utf-8") as f:
            f.write("# source: text\nSECRET\n")
        self.assertEqual(self.org.read_ocr_sidecar(outside, self.dest), ("", ""))

        # 目录符号链接逃逸（Windows 无开发者模式时跳过）
        link = os.path.join(self.dest, "linkdir")
        os.makedirs(self.dest, exist_ok=True)
        if hasattr(os, "symlink"):
            try:
                os.symlink(self.tmp, link)
            except OSError:
                pass
            else:
                self.assertFalse(self.org.guard_sidecar_path(
                    self.dest, os.path.join(link, "a.ocr.txt")))

        # 源文件硬链别名出现在目标目录时拒绝
        src_file = os.path.join(self.src, "note.txt")
        copy_dir = os.path.join(self.dest, "documents")
        os.makedirs(copy_dir, exist_ok=True)
        alias_path = os.path.join(copy_dir, "alias.txt")
        try:
            os.link(src_file, alias_path)
        except OSError:
            self.skipTest("当前文件系统不支持硬链接")
        self.assertFalse(self.org.guard_sidecar_path(
            self.dest, os.path.join(copy_dir, "new.ocr.txt"),
            [{"path": src_file}]))

    def test_html_escapes_filename_and_is_self_contained(self):
        with open(os.path.join(self.src, "a&b'c.txt"), "wb") as f:
            f.write(b"payload")
        html_path = os.path.join(self.tmp, "report.html")
        fake = lambda p: ("<img src=x onerror=1> 全文", "text")
        with mock.patch.object(self.org, "_sidecar_extractor", return_value=fake):
            out, _ = self._run("--apply", "--ocr-sidecar", "--html", html_path)
        self.assertEqual(out["library_entries"], 3)
        with open(html_path, encoding="utf-8") as f:
            doc = f.read()
        self.assertNotIn("<img src=x onerror=1>", doc)
        self.assertIn("&lt;img src=x onerror=1&gt;", doc)
        self.assertIn("a&amp;b&#x27;c.txt", doc)

    def test_scan_skips_sidecar_in_wechat_source_dir(self):
        """即使外部误把 .ocr.txt 放进微信源目录，CLI 三条扫描入口都不得误认。"""
        planted = os.path.join(self.src, "note.txt.ocr.txt")
        with open(planted, "w", encoding="utf-8") as f:
            f.write("# WFO OCR SIDECAR v1\n# source: text\n误放的侧车\n")

        # 常规扫描与 --recursive 扫描
        for kwargs in ({}, {"recursive": True}):
            found = [p for p, _ in self.org.collect_files([self.root], **kwargs)]
            names = [os.path.basename(p) for p in found]
            self.assertIn("note.txt", names)
            self.assertIn("photo.png", names)
            self.assertNotIn("note.txt.ocr.txt", names)

        # macOS 分支
        mac_acct = os.path.join(self.tmp, "mac_acct")
        mac_file = os.path.join(mac_acct, "Message", "MessageTemp", "File")
        os.makedirs(mac_file)
        with open(os.path.join(mac_file, "a.txt"), "w", encoding="utf-8") as f:
            f.write("normal")
        with open(os.path.join(mac_file, "a.txt.ocr.txt"), "w", encoding="utf-8") as f:
            f.write("# WFO OCR SIDECAR v1\n误放\n")
        mac_names = [os.path.basename(p)
                     for p in self.org.collect_mac_files(mac_acct)]
        self.assertEqual(mac_names, ["a.txt"])

        # 端到端 dry-run 报告也不应出现侧车条目
        out, _ = self._run()
        self.assertEqual(out["total_files"], 2)


class TestWebOfflineLibrary(unittest.TestCase):
    def test_sidecar_guard_and_roundtrip(self):
        with Sandbox() as s:
            copy = s.mkfile("归档/a.txt", "合同 ALPHA-42", base=s.dest)
            sc = copy + m.SIDECAR_SUFFIX
            self.assertTrue(m.guard_sidecar_write(sc, copy)[0])
            self.assertTrue(m.write_sidecar(sc, "合同 ALPHA-42", "text", copy)[0])
            body, source = m.read_sidecar(sc)
            self.assertEqual(body, "合同 ALPHA-42")
            self.assertEqual(source, "text")
            # 绝不覆盖
            self.assertEqual(m.write_sidecar(sc, "OTHER", "text", copy),
                             (False, "exists"))
            self.assertEqual(m.read_sidecar(sc)[0], "合同 ALPHA-42")

            # 微信源目录绝不允许写侧车
            src = s.mkfile("a.txt", "源内容")
            self.assertEqual(m.guard_sidecar_write(src + m.SIDECAR_SUFFIX, src),
                             (False, "outside_archive"))

            # 越界路径
            outside = os.path.join(s.tmp, "outside.ocr.txt")
            self.assertEqual(m.guard_sidecar_write(outside),
                             (False, "outside_archive"))
            self.assertEqual(m.guard_sidecar_write(
                os.path.join(s.tmp, "outside.txt")), (False, "invalid_sidecar"))
            self.assertEqual(m.read_sidecar(outside), ("", ""))

            # 符号链接侧车与重解析点目录（Windows 无开发者模式时跳过）
            if hasattr(os, "symlink"):
                link = copy + ".link" + m.SIDECAR_SUFFIX
                try:
                    os.symlink(os.path.join(s.tmp, "outside.ocr.txt"), link)
                except OSError:
                    pass
                else:
                    self.assertEqual(m.guard_sidecar_write(link), (False, "exists"))
                    self.assertEqual(m.read_sidecar(link), ("", ""))

    def test_sidecar_guard_rejects_source_hardlink_alias(self):
        with Sandbox() as s:
            src = s.mkfile("a.txt", "源内容")
            copy = s.mkfile("归档/a.txt", "源内容", base=s.dest)
            alias = os.path.join(os.path.dirname(copy), "alias.txt")
            try:
                os.link(src, alias)
            except OSError:
                self.skipTest("当前文件系统不支持硬链接")
            self.assertEqual(
                m.guard_sidecar_write(copy + m.SIDECAR_SUFFIX, src),
                (False, "source_alias"))

    def test_index_worker_sidecar_is_opt_in_and_archive_only(self):
        with Sandbox() as s:
            src = s.mkfile("a.txt", "源目录文字")
            copy = s.mkfile("归档/b.txt", "归档文字 ALPHA-42", base=s.dest)
            m.index_worker({"include_sources": True, "sidecar": False})
            self.assertEqual(m.index_status()["sidecars"], 0)
            self.assertFalse(os.path.exists(copy + m.SIDECAR_SUFFIX))
            self.assertFalse(os.path.exists(src + m.SIDECAR_SUFFIX))

            m.index_worker({"include_sources": True, "sidecar": True})
            st = m.index_status()
            self.assertEqual(st["sidecars"], 1)
            self.assertEqual(st["sidecar_fail"], 0)
            self.assertTrue(os.path.isfile(copy + m.SIDECAR_SUFFIX))
            self.assertFalse(os.path.exists(src + m.SIDECAR_SUFFIX))
            self.assertEqual(m.read_sidecar(copy + m.SIDECAR_SUFFIX)[0],
                             "归档文字 ALPHA-42")

            # 缓存命中但侧车缺失时补写
            os.unlink(copy + m.SIDECAR_SUFFIX)
            m.index_worker({"sidecar": True})
            self.assertEqual(m.index_status()["sidecars"], 1)
            self.assertTrue(os.path.isfile(copy + m.SIDECAR_SUFFIX))

    def test_library_html_and_api_recheck_authorization(self):
        with Sandbox() as s:
            copy = s.mkfile("归档/b.txt", "合同 ALPHA-42 明细", base=s.dest)
            m.index_worker({"sidecar": True})
            # 越界投毒条目必须被剔除
            outside = os.path.join(s.tmp, "secret.txt")
            with open(outside, "w", encoding="utf-8") as f:
                f.write("OUTSIDE-SECRET")
            idx = m.load_index()
            idx[outside] = {"name": "secret.txt", "text": "OUTSIDE-SECRET",
                            "size": 13, "cat": "documents", "mtime": 0}
            m.save_index(idx)

            doc = m.library_index_html()
            self.assertIn("离线文档库索引", doc)
            self.assertIn("ALPHA-42", doc)
            self.assertNotIn("OUTSIDE-SECRET", doc)
            self.assertIn("split(/\\s+/)", doc)

            # 删除侧车，验证 API 显式开关在缓存命中时补写
            os.unlink(copy + m.SIDECAR_SUFFIX)
            s.start_server()
            st, hd, body = s.http("/api/index/library.html")
            self.assertEqual(st, 200)
            self.assertIn("text/html", hd.get("Content-Type", ""))
            self.assertEqual(hd.get("X-Content-Type-Options"), "nosniff")
            self.assertIn("attachment", hd.get("Content-Disposition", ""))
            self.assertIn("ALPHA-42".encode("utf-8"), body)
            self.assertNotIn(b"OUTSIDE-SECRET", body)

            st, data = s.api("/api/index/start", {"sidecar": True})
            self.assertEqual(st, 200)
            self.assertTrue(data["started"])
            s.wait_task(m.index_status, timeout=20)
            st, status = s.api("/api/index/status")
            self.assertEqual(st, 200)
            self.assertTrue(status["opts"].get("sidecar"))
            self.assertEqual(status["sidecars"], 1)

    def test_source_and_dest_files_skip_sidecar(self):
        with Sandbox() as s:
            src = s.mkfile("a.txt", "源内容")
            s.mkfile("a.txt.ocr.txt", "# WFO OCR SIDECAR v1\n误放\n")
            copy = s.mkfile("归档/b.txt", "归档内容", base=s.dest)
            s.mkfile("归档/b.txt.ocr.txt", "# WFO OCR SIDECAR v1\n侧车\n",
                     base=s.dest)
            self.assertEqual([os.path.normpath(x["path"])
                              for x in m.source_files([s.src])], [src])
            self.assertEqual([os.path.normpath(x["path"])
                              for x in m.dest_files()], [os.path.normpath(copy)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
