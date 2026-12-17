# -*- coding: utf-8 -*-
"""单元测试：纯函数与文本提取（不依赖磁盘状态，或少量的临时文件）。"""
import os
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestHumanSize(unittest.TestCase):
    def test_units_and_rounding(self):
        self.assertEqual(m.human(0), "0 B")
        self.assertEqual(m.human(1023), "1023 B")
        self.assertEqual(m.human(1024), "1.0 KB")
        self.assertEqual(m.human(1536), "1.5 KB")
        self.assertEqual(m.human(1048576), "1.0 MB")
        self.assertEqual(m.human(1024 ** 3), "1.0 GB")
        self.assertEqual(m.human(1024 ** 4), "1.0 TB")


class TestCategory(unittest.TestCase):
    def test_known_extensions(self):
        cases = {
            "a.PDF": "documents", "b.docx": "documents", "c.xlsx": "documents",
            "d.JPG": "images", "e.webp": "images", "f.zip": "archives",
            "g.7z": "archives", "h.mp4": "videos", "i.mov": "videos",
            "j.mp3": "audio", "k.flac": "audio",
        }
        for name, cat in cases.items():
            self.assertEqual(m.category_of(name), cat, name)

    def test_unknown_and_no_extension(self):
        self.assertEqual(m.category_of("setup.exe"), "others")
        self.assertEqual(m.category_of("README"), "others")
        self.assertEqual(m.category_of(""), "others")

    def test_every_extension_maps_back_to_its_category(self):
        for cat, exts in m.CATEGORIES.items():
            for ext in exts:
                self.assertEqual(m.category_of("x." + ext), cat)


class TestSha256(unittest.TestCase):
    def test_known_vector(self):
        with Sandbox() as sb:
            p = sb.mkfile("abc.bin", b"abc")
            self.assertEqual(m.sha256(p),
                             "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_empty_file(self):
        with Sandbox() as sb:
            p = sb.mkfile("empty.bin", b"")
            self.assertEqual(m.sha256(p),
                             "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")

    def test_missing_file_raises(self):
        with self.assertRaises(OSError):
            m.sha256(os.path.join(os.path.dirname(__file__), "no_such_file.bin"))


class TestInferSender(unittest.TestCase):
    def test_positive_patterns(self):
        cases = {
            "张三-合同.pdf": "张三",
            "李四_报告.docx": "李四",
            "王五—账单.xlsx": "王五",
            "欧阳娜娜-照片.jpg": "欧阳娜娜",
            "张三- 带空格.pdf": "张三",
            "【家长群】通知.pdf": "家长群",
            "[项目组]周报.docx": "项目组",
            "（赵六）作业.pdf": "赵六",
        }
        for name, expect in cases.items():
            self.assertEqual(m.infer_sender(name), expect, name)

    def test_false_positive_guards(self):
        # 宁可漏判也不把普通文件名当成人名
        for name in ("Unit1-学情.pdf", "6A英语U1-4.pdf", "2026-12-12-会议.pdf",
                     "abc-def.pdf", "张三.pdf", "-文件.pdf", "阿-文件.pdf",
                     "第1章-绪论.pdf", "1-2-3.xlsx", ""):
            self.assertEqual(m.infer_sender(name), "", name)

    def test_path_is_stripped(self):
        self.assertEqual(m.infer_sender("C:/tmp/张三-合同.pdf"), "张三")


class TestSenderOf(unittest.TestCase):
    def test_manual_mark_wins_over_inference(self):
        with Sandbox() as sb:
            p = sb.mkfile("dest/文档/张三-合同.pdf", b"x")
            self.assertEqual(m.sender_of(p, os.path.basename(p)), "张三")
            with m.SENDERS_LOCK:
                m.SENDERS[os.path.abspath(p)] = "财务部"
            self.assertEqual(m.sender_of(p, os.path.basename(p)), "财务部")

    def test_manual_mark_is_keyed_by_absolute_path(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.txt", b"x")
            with m.SENDERS_LOCK:
                m.SENDERS[os.path.abspath(p)] = "甲"
            self.assertEqual(m.sender_of("a.txt" if False else p, "a.txt"), "甲")


class TestRenderExportName(unittest.TestCase):
    def test_default_template(self):
        name = m.render_export_name("", "合同.pdf", 1767225600, "张三")  # 2026-01-01
        self.assertTrue(name.startswith("20260101-张三-合同"), name)
        self.assertTrue(name.endswith(".pdf"))

    def test_all_placeholders(self):
        name = m.render_export_name("[日期]_[发送人]_[原名去扩展]", "报告.docx",
                                    1767225600, "李四")
        self.assertEqual(name, "20260101_李四_报告.docx")

    def test_illegal_characters_removed(self):
        name = m.render_export_name("[发送人]-[原名]", "a.pdf", 1767225600, 'a/b:c*?"<>|')
        self.assertNotRegex(name, r'[\\/:*?"<>|]')
        self.assertTrue(name.endswith(".pdf"))

    def test_extension_not_duplicated(self):
        name = m.render_export_name("[原名]", "a.PDF", 1767225600, "")
        self.assertEqual(name, "a.PDF")

    def test_empty_template_result_falls_back_to_name(self):
        self.assertEqual(m.render_export_name("...", "原始.docx", 1767225600, ""),
                         "原始.docx")

    def test_repeated_separators_collapse(self):
        name = m.render_export_name("[日期]--[原名]", "x.txt", 1767225600, "")
        self.assertNotIn("--", name)

    def test_sender_empty_does_not_leave_double_dash(self):
        name = m.render_export_name("[日期]-[发送人]-[原名]", "x.txt", 1767225600, "")
        self.assertEqual(name, "20260101-x.txt")


class TestCleanLevel(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(m.clean_level({"name": "setup.exe", "rel": "x.exe"}), "risk")
        self.assertEqual(m.clean_level({"name": "a.msi", "rel": "a.msi"}), "risk")
        self.assertEqual(m.clean_level({"name": "a_thumb.jpg", "rel": "a_thumb.jpg"}), "safe")
        self.assertEqual(m.clean_level({"name": "a.tmp", "rel": "cache/a.tmp"}), "safe")
        self.assertEqual(m.clean_level({"name": "a.pdf", "rel": "文档/a.pdf"}), "normal")


class TestSafeSubdir(unittest.TestCase):
    def test_traversal_is_neutralized(self):
        self.assertEqual(m._safe_subdir("../../evil"), "evil")
        self.assertEqual(m._safe_subdir("a/../../../b"), "a/b")
        self.assertEqual(m._safe_subdir(".."), "")
        self.assertEqual(m._safe_subdir("/etc"), "etc")

    def test_separators_and_illegal_chars(self):
        self.assertEqual(m._safe_subdir("a\\b"), "a/b")
        self.assertEqual(m._safe_subdir('a:b*c?"<>|d'), "abcd")
        self.assertEqual(m._safe_subdir(" a / b "), "a/b")
        self.assertEqual(m._safe_subdir("a//b"), "a/b")

    def test_limits(self):
        self.assertEqual(len(m._safe_subdir("x" * 100)), 40)
        self.assertEqual(len(m._safe_subdir("/".join("p%d" % i for i in range(9))).split("/")), 6)

    def test_empty(self):
        for v in (None, "", "   ", "/"):
            self.assertEqual(m._safe_subdir(v), "")


class TestNormalizeRule(unittest.TestCase):
    def test_defaults(self):
        r = m._normalize_rule({})
        self.assertTrue(r["id"].startswith("r-"))
        self.assertEqual(r["name"], "未命名规则")
        self.assertTrue(r["enabled"])
        self.assertFalse(r["auto"])
        self.assertEqual(r["cats"], [])
        self.assertEqual(r["subdir"], "")

    def test_full_normalization(self):
        r = m._normalize_rule({
            "id": "r-fixed", "name": "  家长群归档  ", "enabled": 0, "auto": 1,
            "sender": " 家长群 ", "keyword": " 通知 ", "cats": "documents，images；bad",
            "month_from": "2026-01", "month_to": "2026-13", "days": "99999",
            "subdir": "../../家长群/通知", "template": "[日期]-[原名]", "tag": "重要",
        })
        self.assertEqual(r["id"], "r-fixed")
        self.assertEqual(r["name"], "家长群归档")
        self.assertFalse(r["enabled"])
        self.assertTrue(r["auto"])
        self.assertEqual(r["sender"], "家长群")
        self.assertEqual(r["keyword"], "通知")
        self.assertEqual(r["cats"], ["documents", "images"])
        self.assertEqual(r["month_from"], "2026-01")
        self.assertEqual(r["month_to"], "")      # 非法月份被丢弃
        self.assertEqual(r["days"], 3650)
        self.assertEqual(r["subdir"], "家长群/通知")
        self.assertEqual(r["tag"], "重要")

    def test_cats_accepts_list_and_drops_unknown(self):
        r = m._normalize_rule({"cats": ["documents", "nope", "videos"]})
        self.assertEqual(r["cats"], ["documents", "videos"])

    def test_days_clamped_at_zero(self):
        for v in (-5, "abc", None):
            self.assertEqual(m._normalize_rule({"days": v})["days"], 0)

    def test_string_truncation(self):
        r = m._normalize_rule({"name": "名" * 100, "sender": "人" * 100,
                               "keyword": "k" * 200, "template": "t" * 300,
                               "tag": "g" * 50})
        self.assertEqual(len(r["name"]), 60)
        self.assertEqual(len(r["sender"]), 60)
        self.assertEqual(len(r["keyword"]), 80)
        self.assertEqual(len(r["template"]), 100)
        self.assertEqual(len(r["tag"]), 24)

    def test_id_generated_is_unique(self):
        self.assertNotEqual(m._normalize_rule({})["id"], m._normalize_rule({})["id"])


class TestTextExtraction(unittest.TestCase):
    def test_decode_bytes(self):
        self.assertEqual(m._decode_bytes("你好".encode("utf-8")), "你好")
        self.assertEqual(m._decode_bytes(b"\xef\xbb\xbfabc"), "abc")
        self.assertEqual(m._decode_bytes("中文".encode("gbk")), "中文")
        self.assertEqual(m._decode_bytes(b"\xff\xfe"), "ÿþ")

    def test_read_text_file_limit(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.txt", "0123456789".encode("utf-8"))
            self.assertEqual(m._read_text_file(p, limit=4), "0123")

    def test_xml_plain(self):
        self.assertEqual(m._xml_plain("<a><b>你好</b><b>世界</b></a>"), "你好\n世界")
        self.assertIn("你好", m._xml_plain("<a>你好"))  # 非法 XML 退化为去标签

    def test_ooxml_docx(self):
        with Sandbox() as sb:
            p = os.path.join(sb.tmp, "a.docx")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("word/document.xml",
                           '<w:document xmlns:w="urn:w"><w:body><w:p><w:r>'
                           '<w:t>合同正文</w:t></w:r></w:p></w:body></w:document>')
            self.assertIn("合同正文", m._ooxml_text(p, "docx"))
            self.assertEqual(m.extract_content(p)[1], "ooxml")

    def test_ooxml_xlsx(self):
        with Sandbox() as sb:
            p = os.path.join(sb.tmp, "a.xlsx")
            ns = 'xmlns="urn:x"'
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("xl/sharedStrings.xml",
                           "<sst %s><si><t>苹果</t></si><si><t>香蕉</t></si></sst>" % ns)
                z.writestr("xl/worksheets/sheet1.xml",
                           "<worksheet %s><sheetData><row><c t=\"s\"><v>0</v></c>"
                           "<c t=\"s\"><v>1</v></c>"
                           "<c t=\"inlineStr\"><is><t>直接输入</t></is></c>"
                           "<c><v>42</v></c></row></sheetData></worksheet>" % ns)
            text = m._ooxml_text(p, "xlsx")
            for token in ("苹果", "香蕉", "直接输入", "42"):
                self.assertIn(token, text)

    def test_ooxml_pptx(self):
        with Sandbox() as sb:
            p = os.path.join(sb.tmp, "a.pptx")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("ppt/slides/slide1.xml",
                           '<p:sld xmlns:p="urn:p" xmlns:a="urn:a"><p:cSld><p:sp><p:txBody>'
                           '<a:p><a:r><a:t>幻灯片文字</a:t></a:r></a:p></p:txBody></p:sp>'
                           '</p:cSld></p:sld>')
            self.assertIn("幻灯片文字", m._ooxml_text(p, "pptx"))

    def test_pdf_text_layer(self):
        with Sandbox() as sb:
            body = b"BT /F1 12 Tf (Hello PDF) Tj ET\n"
            raw = (b"%PDF-1.4\n1 0 obj << /Length " + str(len(body)).encode()
                   + b" >>\nstream\n" + body + b"endstream\nendobj\n%%EOF\n")
            p = sb.mkfile("a.pdf", raw)
            self.assertIn("Hello PDF", m._pdf_text(p))

    def test_plain_text_and_svg(self):
        with Sandbox() as sb:
            t = sb.mkfile("a.txt", "发票 金额 9999".encode("utf-8"))
            self.assertEqual(m.extract_content(t), ("发票 金额 9999", "text"))
            s = sb.mkfile("b.svg", "<svg><text>矢量文字</text></svg>")
            text, source = m.extract_content(s)
            self.assertEqual(source, "svg")
            self.assertIn("矢量文字", text)

    def test_ooxml_decompression_is_bounded(self):
        # 压缩炸弹防护：单个成员与整包解压都有上限
        with Sandbox() as sb:
            p = os.path.join(sb.tmp, "bomb.docx")
            with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
                body = "<w:t>" + "A" * 5000 + "</w:t>"
                z.writestr("word/document.xml",
                           '<w:document xmlns:w="urn:w"><w:body>' + body + "</w:body></w:document>")
                z.writestr("word/header1.xml", "<h>" + "B" * 5000 + "</h>")
            with zipfile.ZipFile(p) as z:
                self.assertEqual(
                    len(m._zip_read_capped(z, "word/document.xml", 64)), 64)
            old_part, old_total = m.MAX_OOXML_PART, m.MAX_OOXML_TOTAL
            try:
                m.MAX_OOXML_PART = 128
                m.MAX_OOXML_TOTAL = 200
                text = m._ooxml_text(p, "docx")
            finally:
                m.MAX_OOXML_PART, m.MAX_OOXML_TOTAL = old_part, old_total
            self.assertLess(len(text), 5000)

    def test_pdf_inflate_is_bounded(self):
        import zlib
        raw = zlib.compress(b"BT " + b"A" * (1 << 20) + b" Tj ET")
        out = m._inflate_capped(raw, limit=1024)
        self.assertEqual(len(out), 1024)
        small = zlib.compress(b"BT (ok) Tj ET")
        self.assertEqual(m._inflate_capped(small), b"BT (ok) Tj ET")

    def test_unsupported_returns_empty(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.bin", b"\x00\x01")
            self.assertEqual(m.extract_content(p), ("", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
