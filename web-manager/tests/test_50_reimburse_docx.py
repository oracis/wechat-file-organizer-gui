# -*- coding: utf-8 -*-
"""单元测试：纯标准库 OOXML 报销汇总 Word（to_docx + 打包开关 + API + 前端绑定）。"""
import io
import os
import sys
import zipfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import invoice as iv  # noqa: E402
import web_app_v2  # noqa: E402
import web_ui  # noqa: E402
import wechat_manager as m  # noqa: E402


def rec(path, name="", amount=100.0, number="", date="2026-12-16",
        seller="北京华信公司", doc_type="invoice", **kw):
    r = {
        "path": path, "name": name or os.path.basename(path),
        "amount": amount, "number": number, "date": date,
        "seller": seller, "doc_type": doc_type, "confidence": 90,
        "needs_review": False, "status": "pending",
    }
    r.update(kw)
    return r


class TestReimburseDocx(unittest.TestCase):
    def test_docx_structure_xml_escaping_and_print_layout(self):
        rows = [
            rec("/a/inv.pdf", "<img src=x onerror=alert(1)>.pdf", 100.0,
                "12345671", seller="=CMD|\"/c calc\"!A1", group="出差"),
            rec("/a/bank.pdf", "回单.pdf", 100.0, "", seller="甲公司",
                doc_type="receipt", group="出差"),
        ]
        data = iv.to_docx(rows, title="报销事项汇总", event="差旅")
        self.assertTrue(data.startswith(b"PK"))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            for part in ("[Content_Types].xml", "_rels/.rels",
                         "word/_rels/document.xml.rels", "word/document.xml",
                         "word/styles.xml"):
                self.assertIn(part, names)
            for part in names:  # 所有 XML 部件必须语法合法
                ET.fromstring(z.read(part))
            doc = z.read("word/document.xml").decode("utf-8")
            self.assertIn("报销事项汇总", doc)
            self.assertIn("¥100.00", doc)
            self.assertNotIn("¥200.00", doc, "附单金额不得重复计入合计")
            self.assertIn("&lt;img src=x onerror=alert(1)&gt;", doc)
            self.assertNotIn("<img src=x", doc)
            self.assertNotIn("<script", doc.lower())
            root = ET.fromstring(doc)
            texts = "".join(t.text or "" for t in root.iter(
                "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
            self.assertNotIn("http://", texts)
            self.assertNotIn("https://", texts)
            # 白皮书风版式预设 + A4 页面
            self.assertIn('w:fill="F6F8FB"', doc, "表头浅纸底色")
            self.assertIn('w:fill="FAFBFD"', doc, "偶数行斑马纹")
            self.assertIn("<w:tblHeader/>", doc, "跨页表头重复")
            self.assertIn('<w:jc w:val="right"/>', doc, "金额列右对齐")
            self.assertIn('<w:pgSz w:w="11906" w:h="16838"/>', doc, "A4 页面")
            self.assertIn("报销人签字", doc)

    def test_docx_submission_and_exceptions(self):
        rows = [rec("/a/inv.pdf", "inv.pdf", 100.0, "12345671", group="出差")]
        sub = {"template_name": "差旅", "buyer": "甲公司",
               "project": "研发", "note": "=CMD|'<&>'!A1"}
        exc = [{"template_name": "差旅", "missing": ["回单"],
                "reason": "<b>已补说明</b>", "created_at": "2026-12-31 10:00:00",
                "paths": ["/a/inv.pdf"]}]
        with zipfile.ZipFile(io.BytesIO(iv.to_docx(
                rows, title="报销清单", event="差旅",
                exceptions=exc, submission=sub))) as z:
            doc = z.read("word/document.xml").decode("utf-8")
            ET.fromstring(doc)
            for kw in ("提交口径", "甲公司", "研发", "例外放行说明",
                       "&lt;b&gt;已补说明&lt;/b&gt;", "&lt;&amp;&gt;"):
                self.assertIn(kw, doc)
            self.assertNotIn("<b>已补说明</b>", doc)

    def test_pack_default_off_and_api_opt_in(self):
        with Sandbox() as sb:
            sb.start_server()
            p = os.path.join(sb.dest, "a.pdf")
            sb.mkfile("a.pdf", b"a", base=sb.dest)
            m.save_invoices([rec(p, "a.pdf", 106.0, "24312000000012345678")])
            r = m.invoice_pack(title="默认包")
            self.assertTrue(r["ok"], r)
            self.assertFalse(r["docx"])
            with zipfile.ZipFile(r["path"]) as z:
                self.assertNotIn("报销事项汇总.docx", z.namelist())
            st, d = sb.api("/api/invoice/pack",
                           {"title": "Word包", "include_docx": True})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            self.assertTrue(d["docx"])
            with zipfile.ZipFile(d["path"]) as z:
                self.assertIn("报销事项汇总.docx", z.namelist())
                with zipfile.ZipFile(io.BytesIO(
                        z.read("报销事项汇总.docx"))) as dz:
                    doc = dz.read("word/document.xml").decode("utf-8")
                    self.assertIn("¥106.00", doc)

    def test_frontend_docx_checkbox_and_i18n(self):
        self.assertIn('id="invpackdocx"', web_ui.HTML)
        self.assertIn('data-i18n="v2.inv_pack_docx"', web_ui.HTML)
        self.assertIn("include_docx:document.getElementById('invpackdocx').checked",
                      web_app_v2.JS_V2)
        self.assertIn("document.getElementById('invpackdocx').checked=to.docx===true",
                      web_app_v2.JS_V2)
        self.assertIn("document.getElementById('invpackdocx').checked=o.docx===true",
                      web_app_v2.JS_V2)
        entry = m.V2_STRINGS["v2.inv_pack_docx"]
        self.assertTrue(entry["zh"].strip() and entry["en"].strip())
        self.assertNotEqual(entry["zh"], entry["en"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
