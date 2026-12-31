# -*- coding: utf-8 -*-
"""P2：PDF 元数据提取（pdfout.pdf_meta）、扫描件标记与检索标题加权回归。"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import pdfout  # noqa: E402
import invoice  # noqa: E402
import pdfocr  # noqa: E402
import web_app  # noqa: E402
import web_app_v2  # noqa: E402
import wechat_manager as m  # noqa: E402

HAVE_FONT = pdfout.find_cjk_font() is not None


def _boot_pdf(path, title, with_text=True):
    """用 PdfDoc 自举一份 PDF；with_text=False 时页面无文本操作（模拟扫描件）。

    注意：PdfDoc 绘制的是 Identity-H CID 十六进制文本（<...> Tj），_pdf_text
    只认字面串 (..) Tj，故「有文本层」夹具用 _lit_pdf。
    """
    font = pdfout.find_cjk_font()
    if font is None:
        return None
    chars = "甲乙测试第页共0123456789" + (title or "")
    doc = pdfout.PdfDoc(font.embedded(set(map(ord, chars))), title=title)
    page = doc.new_page()
    if with_text:
        doc.text(page, 60, 80, 12, title or "甲乙", (0, 0, 0))
    else:
        doc.line(page, 50, 100, 500, 100, 0.8, (0.4, 0.45, 0.5))
    with open(path, "wb") as f:
        f.write(doc.build())
    return path


def _lit_pdf(path, text="Hello Invoice"):
    """手写最小 PDF：内容流含字面串文本，供 _pdf_text 提取（latin-1 文本层）。"""
    content = ("BT /F1 12 Tf 60 760 Td (%s) Tj ET\n" % text).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (b"<< /Length %d >>\nstream\n" % len(content)) + content + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offs:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objs) + 1, xref)
    with open(path, "wb") as f:
        f.write(bytes(out))
    return path


@unittest.skipUnless(HAVE_FONT, "本机无可嵌入中文字体")
class TestPdfMeta(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="wfo_pdfmeta_")

    def test_bootstrap_pdf_meta_fields(self):
        p = _boot_pdf(os.path.join(self.tmp, "a.pdf"), "元数据标题甲")
        r = pdfout.pdf_meta_file(p)
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(r["pages"], 1)
        self.assertEqual(r["title"], "元数据标题甲")
        self.assertIn("pdfout", r["producer"])
        self.assertRegex(r["created"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        self.assertFalse(r["encrypted"])

    def test_lit_pdf_pages_and_meta(self):
        p = _lit_pdf(os.path.join(self.tmp, "lit.pdf"), "Hello Invoice")
        r = pdfout.pdf_meta_file(p)
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(r["pages"], 1)
        text, source = m.extract_content(p)
        self.assertEqual(source, "pdf")
        self.assertIn("Hello Invoice", text)

    def test_utf16_title_and_date_variants(self):
        raw = (b"%PDF-1.4\n4 0 obj\n<< /Title <FEFF680798986D4B8BD57532>"
               b" /Author (Bob) /CreationDate (D:20261231220732+08\x2700\x27)"
               b" /ModDate (D:20260101) >>\nendobj\ntrailer\n<< /Root 1 0 R"
               b" /Info 4 0 R >>\n%%EOF")
        r = pdfout.pdf_meta(raw)
        self.assertEqual(r["title"], "标题测试甲")
        self.assertEqual(r["author"], "Bob")
        self.assertEqual(r["created"], "2026-12-31 22:07:32")
        self.assertEqual(r["modified"], "2026-01-01 00:00:00")

    def test_info_via_xref_stream_dict(self):
        raw = (b"%PDF-1.5\n5 0 obj\n<< /Type /XRef /Size 6 /Root 1 0 R"
               b" /Info 4 0 R /W [1 2 2] /Length 10 >>\nstream\nabcdefghij\n"
               b"endstream\nendobj\n4 0 obj\n<< /Title (XRefInfo) >>\nendobj")
        r = pdfout.pdf_meta(raw)
        self.assertTrue(r["ok"])
        self.assertEqual(r["title"], "XRefInfo")

    def test_info_heuristic_fallback(self):
        raw = (b"%PDF-1.4\n7 0 obj\n<< /Title (HeurInfo) /Producer (P) >>\n"
               b"endobj\n%%EOF")
        r = pdfout.pdf_meta(raw)
        self.assertEqual(r["title"], "HeurInfo")
        self.assertEqual(r["producer"], "P")

    def test_encrypted_and_junk_degrade(self):
        r = pdfout.pdf_meta(b"%PDF-1.4\ntrailer\n<< /Root 1 0 R /Encrypt 9 0 R >>\n%%EOF")
        self.assertTrue(r["encrypted"])
        self.assertFalse(pdfout.pdf_meta(b"not a pdf at all")["ok"])
        self.assertFalse(pdfout.pdf_meta(b"")["ok"])
        self.assertFalse(pdfout.pdf_meta_file(
            os.path.join(self.tmp, "missing.pdf"))["ok"])
        big = os.path.join(self.tmp, "big.pdf")
        with open(big, "wb") as f:
            f.write(b"%PDF-1.4\n" + b"\0" * (pdfout.MAX_SRC_PDF_BYTES + 1))
        self.assertFalse(pdfout.pdf_meta_file(big)["ok"])


class TestScannedMarker(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="wfo_scan_")

    @unittest.skipUnless(HAVE_FONT, "本机无可嵌入中文字体")
    def test_extract_content_marks_scanned_pdf(self):
        # 渲染器探测置空：OCR 兜底（P1）关闭，验证「扫描件标记」现状行为确定性
        with mock.patch.object(m.pdfocr, "available", return_value=""):
            p = _boot_pdf(os.path.join(self.tmp, "scan.pdf"), "扫描件甲",
                          with_text=False)
            text, source = m.extract_content(p)
            self.assertEqual(source, "pdf")
            self.assertIn(invoice.SCANNED_PDF_MARK, text)
            # 有文本层的 PDF（字面串文本）不打标记
            p2 = _lit_pdf(os.path.join(self.tmp, "text.pdf"), "Hello Invoice")
            text2, _src2 = m.extract_content(p2)
            self.assertNotIn(invoice.SCANNED_PDF_MARK, text2)
            self.assertIn("Hello Invoice", text2)

    def test_extract_content_marks_encrypted_pdf(self):
        p = os.path.join(self.tmp, "enc.pdf")
        with open(p, "wb") as f:
            f.write(b"%PDF-1.4\ntrailer\n<< /Root 1 0 R /Encrypt 9 0 R >>\n%%EOF")
        text, source = m.extract_content(p)
        self.assertEqual(source, "pdf")
        self.assertIn("加密", text)
        self.assertNotIn(invoice.SCANNED_PDF_MARK, text)

    def test_scan_files_keeps_scanned_as_needs_review(self):
        def ext(_p):
            return "[%s：未提取到可检索文字]" % invoice.SCANNED_PDF_MARK, "pdf"
        recs = invoice.scan_files([os.path.join(self.tmp, "s1.pdf")], ext)
        self.assertEqual(len(recs), 1)
        self.assertTrue(recs[0]["scanned"])
        self.assertTrue(recs[0]["needs_review"])

    def test_scan_files_normal_pdf_not_flagged(self):
        def ext2(_p):
            return "电子发票 金额￥100.00 发票号码12345678", "pdf"
        recs2 = invoice.scan_files([os.path.join(self.tmp, "s2.pdf")], ext2)
        if recs2:
            self.assertFalse(recs2[0].get("scanned"))


class TestSearchTitleBoost(unittest.TestCase):
    def _rec(self, path, name, text, title="", pages=0):
        return {"mtime": 1.0, "size": len(text.encode("utf-8")),
                "name": name, "cat": "documents", "text": text,
                "source": "pdf", "ts": 1.0, "title": title, "pages": pages}

    def test_title_hit_ranks_first_and_matches_title_only(self):
        with Sandbox() as sb:
            old = os.path.join(sb.dest, "old.pdf")
            new = os.path.join(sb.dest, "new.pdf")
            sb.mkfile("old.pdf", b"x", base=sb.dest)
            sb.mkfile("new.pdf", b"x", base=sb.dest)
            # old：标题命中（旧）；new：仅正文命中（新）→ 标题命中应排前
            m.save_index({
                old: self._rec(old, "old.pdf", "其他背景内容", title="华信合同"),
                new: self._rec(new, "new.pdf", "华信在正文里出现"),
            })
            res = m.search_content("华信")
            self.assertEqual([x["path"] for x in res], [old, new])
            self.assertTrue(res[0]["title"])
            self.assertEqual(res[0]["pages"], 0)
            # 标题独有命中：正文没有该词也能检索到（元数据进匹配域）
            res2 = m.search_content("合同")
            self.assertEqual([x["path"] for x in res2], [old])
            # 纯正文命中的词行为不变
            res3 = m.search_content("背景")
            self.assertEqual([x["path"] for x in res3], [old])
            res4 = m.search_content("出现")
            self.assertEqual([x["path"] for x in res4], [new])


class TestFrontendAndEndpoint(unittest.TestCase):
    def test_ui_and_strings(self):
        self.assertIn("detpdfmeta", web_app.JS)
        self.assertIn("/api/pdfmeta", web_app.JS)
        self.assertIn("v2.pdf_pages", web_app_v2.JS_V2)
        self.assertIn("v2.pdf_pages", m.V2_STRINGS)
        import v2strings
        self.assertIn("v2.pdf_pages", v2strings.MISC_STRINGS)
        for key in ("v2.backup_intro", "v2.backup_restore_confirm",
                    "v2.port_hint", "v2.port_restore_confirm"):
            self.assertIn(key, m.V2_STRINGS)
        src = open(m.__file__, encoding="utf-8").read()
        self.assertIn('path == "/api/pdfmeta"', src)
        self.assertIn("pdfout.pdf_meta_file(p)", src)
        self.assertIn("pdfocr.extract_pdf", src)  # PDF 分支已移交 pdfocr（P1 OCR 兜底）
        pocr = open(pdfocr.__file__, encoding="utf-8").read()
        self.assertIn("invoice.SCANNED_PDF_MARK", pocr)  # 扫描件标记实现在 pdfocr
        self.assertIn('"title": (meta or {}).get("title", "")', src)

    def test_pdfmeta_endpoint_guarded(self):
        with Sandbox() as sb:
            p = os.path.join(sb.dest, "x.pdf")
            sb.mkfile("x.pdf", b"not a real pdf but guarded", base=sb.dest)
            sb.start_server()
            st, d = sb.api("/api/pdfmeta?path=" + p.replace("\\", "/"))
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])          # 内容非 PDF：ok=False 而非报错
            outside = os.path.join(sb.tmp, "outside.pdf")
            sb.mkfile(outside, b"%PDF-1.4 junk", base=sb.tmp)
            st2, d2 = sb.api("/api/pdfmeta?path=" + outside.replace("\\", "/"))
            self.assertFalse(d2["ok"])
            self.assertTrue(d2.get("error"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
