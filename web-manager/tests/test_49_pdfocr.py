# -*- coding: utf-8 -*-
"""P1：扫描版 PDF OCR 兜底（pdfocr）回归。

渲染器为选装能力（pymupdf/pypdfium2）：本机装了哪个就走哪条真实路径，
没装则相应用例 skip；管线与降级逻辑用假 OCR / 置空探测保证确定性。
"""
import os
import struct
import sys
import tempfile
import unittest
import warnings
import zlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import invoice  # noqa: E402
import pdfocr  # noqa: E402
import pdfout  # noqa: E402
import web_app_v2  # noqa: E402
import wechat_manager as m  # noqa: E402

HAVE_FONT = pdfout.find_cjk_font() is not None
RENDERER = pdfocr.available()


def _make_pdf(path, pages, with_text=True):
    """PdfDoc 自举多页 PDF；with_text=False 模拟扫描件（页面无文本操作）。"""
    font = pdfout.find_cjk_font()
    chars = "甲乙测试第页共0123456789发票内容扫描件"
    doc = pdfout.PdfDoc(font.embedded(set(map(ord, chars))), title="自举")
    for _ in range(pages):
        page = doc.new_page()
        if with_text:
            doc.text(page, 60, 80, 12, "甲乙", (0, 0, 0))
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


def _decode_png(png):
    """纯 stdlib 解 PNG（filter 0），返回 (w, h, 像素RGB rows)。"""
    assert png[:8] == pdfocr._PNG_SIG
    pos, ihdr, idat = 8, None, b""
    while pos < len(png):
        ln = struct.unpack(">I", png[pos:pos + 4])[0]
        tag = png[pos + 4:pos + 8]
        data = png[pos + 8:pos + 8 + ln]
        if tag == b"IHDR":
            ihdr = data
        elif tag == b"IDAT":
            idat += data
        pos += 12 + ln
    w, h, depth, ctype = struct.unpack(">IIBB", ihdr[:10])
    assert (depth, ctype) == (8, 2), (depth, ctype)
    raw = zlib.decompress(idat)
    rows = []
    stride = 1 + 3 * w
    for y in range(h):
        row = raw[y * stride + 1:(y + 1) * stride]
        assert raw[y * stride] == 0  # filter 0
        rows.append(row)
    return w, h, rows


class TestPngEncoder(unittest.TestCase):
    """内置 PNG 编码器（不依赖 Pillow）的往返正确性。"""

    def test_png_bgra_roundtrip(self):
        w, h = 4, 2
        buf = bytearray()
        for y in range(h):
            for x in range(w):
                buf += bytes([x * 40 % 256, y * 120 % 256, 200, 255])  # B G R A
        png = pdfocr._png_from_raw(bytes(buf), w, h, 4 * w, 4, bgr=True)
        iw, ihh, rows = _decode_png(png)
        self.assertEqual((iw, ihh), (w, h))
        for y in range(h):
            for x in range(w):
                r, g, b = rows[y][x * 3:x * 3 + 3]
                self.assertEqual((r, g, b), (200, y * 120 % 256, x * 40 % 256))

    def test_png_rgb_padded(self):
        w, h = 4, 2
        buf = bytearray()
        for _y in range(h):
            buf += bytes([10, 20, 30]) * w + b"\xff"  # 行尾填充 1 字节
        png = pdfocr._png_from_raw(bytes(buf), w, h, 3 * w + 1, 3, bgr=False)
        iw, ihh, rows = _decode_png(png)
        self.assertEqual((iw, ihh), (w, h))
        for row in rows:
            self.assertEqual(row, bytes([10, 20, 30]) * w)

    def test_png_bad_input_raises(self):
        with self.assertRaises(ValueError):
            pdfocr._png_from_raw(b"\0" * 4, 0, 1, 0, 3, False)
        with self.assertRaises(ValueError):
            pdfocr._png_from_raw(b"\0" * 4, 2, 1, 8, 5, False)


class TestRendererProbe(unittest.TestCase):
    def test_available_idempotent(self):
        self.assertIn(pdfocr.available(), ("", "pymupdf", "pypdfium2"))
        self.assertEqual(pdfocr.available(), pdfocr.available())

    def test_pymupdf_import_prefers_new_module(self):
        # PyMuPDF 2.x 对 import fitz 发 FutureWarning；主路径必须先试 import pymupdf
        with open(pdfocr.__file__, "r", encoding="utf-8") as f:
            import_lines = [(i, ln.strip()) for i, ln in enumerate(f)
                            if ln.strip().startswith("import ")]
        new_at = next(i for i, ln in import_lines
                      if ln.startswith("import pymupdf"))
        old_at = next(i for i, ln in import_lines
                      if ln.startswith("import fitz"))
        self.assertLess(new_at, old_at)

    @unittest.skipUnless(RENDERER == "pymupdf", "本机未装 pymupdf")
    def test_pymupdf_loader_has_no_future_warning(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", FutureWarning)
            mod = pdfocr._pymupdf()
        self.assertTrue(hasattr(mod, "open"))
        self.assertEqual([str(w.message) for w in caught
                          if issubclass(w.category, FutureWarning)], [])


@unittest.skipUnless(RENDERER and HAVE_FONT, "本机无渲染器或无可嵌入中文字体")
class TestRender(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wfo_pdfocr_")

    def test_render_page_limit(self):
        p = _make_pdf(os.path.join(self.tmp, "mp.pdf"), 3)
        one = pdfocr.render_pngs(p, max_pages=1)
        self.assertEqual(len(one), 1)
        allp = pdfocr.render_pngs(p)
        self.assertEqual(len(allp), 3)
        for png in allp:
            self.assertEqual(png[:8], pdfocr._PNG_SIG)
            w, h, rows = _decode_png(png)
            self.assertGreater(w * h, 10000)  # A4 级分辨率

    def test_render_degrade(self):
        p = os.path.join(self.tmp, "junk.pdf")
        with open(p, "wb") as f:
            f.write(b"%PDF-1.4 not really a pdf \x00\x01")
        self.assertEqual(pdfocr.render_pngs(p), [])
        self.assertEqual(pdfocr.render_pngs(os.path.join(self.tmp, "no.pdf")), [])


class TestOcrPdf(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wfo_pdfocr2_")

    @unittest.skipUnless(RENDERER and HAVE_FONT, "本机无渲染器或无可嵌入中文字体")
    def test_pipeline_join_and_cleanup(self):
        p = _make_pdf(os.path.join(self.tmp, "mp.pdf"), 2, with_text=False)
        seen = []

        def fake_ocr(path):
            seen.append(path)
            self.assertTrue(os.path.isfile(path))
            self.assertTrue(path.endswith(".png"))
            return "发票 内容 %d" % len(seen)

        text = pdfocr.ocr_pdf(p, fake_ocr, max_pages=2)
        self.assertEqual(len(seen), 2)
        self.assertEqual(text, "发票内容 1\n发票内容 2")  # 汉字间空格归一
        for path in seen:  # 临时 PNG 用完即删
            self.assertFalse(os.path.exists(path))

    @unittest.skipUnless(RENDERER and HAVE_FONT, "本机无渲染器或无可嵌入中文字体")
    def test_max_pages_respected(self):
        p = _make_pdf(os.path.join(self.tmp, "mp.pdf"), 3, with_text=False)
        calls = []
        text = pdfocr.ocr_pdf(p, lambda q: (calls.append(q), "第%d页" % len(calls))[1],
                              max_pages=1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(text, "第1页")

    @unittest.skipUnless(RENDERER and HAVE_FONT, "本机无渲染器或无可嵌入中文字体")
    def test_all_empty_ocr_degrades(self):
        p = _make_pdf(os.path.join(self.tmp, "mp.pdf"), 1, with_text=False)
        self.assertEqual(pdfocr.ocr_pdf(p, lambda _q: ""), "")

    def test_no_renderer_returns_empty(self):
        p = os.path.join(self.tmp, "x.pdf")
        with open(p, "wb") as f:
            f.write(b"%PDF-1.4 placeholder")
        called = []
        with mock.patch.object(pdfocr, "available", return_value=""):
            self.assertEqual(pdfocr.ocr_pdf(p, lambda q: called.append(q) or "x"), "")
        self.assertEqual(called, [])


class TestExtractPdf(unittest.TestCase):
    """extract_pdf 四分支：文本层 / 加密 / OCR 兜底 / 扫描件标记。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wfo_extract_")
        self._ocr_calls = []

    def _fake_ocr(self, _p):
        self._ocr_calls.append(_p)
        return "发票号码 12345678 金额 ￥100.00"

    def test_text_layer_wins(self):
        text, source = pdfocr.extract_pdf(
            _lit_pdf(os.path.join(self.tmp, "lit.pdf")),
            m._pdf_text, self._fake_ocr)
        self.assertEqual(source, "pdf")
        self.assertIn("Hello Invoice", text)
        self.assertEqual(self._ocr_calls, [])  # 有文本层不触发 OCR

    def test_encrypted_takes_precedence(self):
        p = os.path.join(self.tmp, "enc.pdf")
        with open(p, "wb") as f:
            f.write(b"%PDF-1.4\ntrailer\n<< /Root 1 0 R /Encrypt 9 0 R >>\n%%EOF")
        text, source = pdfocr.extract_pdf(p, m._pdf_text, self._fake_ocr)
        self.assertEqual(source, "pdf")
        self.assertIn("加密", text)
        self.assertEqual(self._ocr_calls, [])  # 加密件不尝试 OCR

    def test_ocr_fallback_source(self):
        p = _make_pdf(os.path.join(self.tmp, "scan.pdf"), 1, with_text=False)
        with mock.patch.object(pdfocr, "_ocr_pages",
                               return_value=["发票号码12345678 金额￥100.00"]):
            text, source = pdfocr.extract_pdf(p, m._pdf_text, self._fake_ocr)
        self.assertEqual(source, "pdf-ocr")
        self.assertIn("发票号码12345678", text)

    def test_scanned_marker_when_no_renderer(self):
        p = _make_pdf(os.path.join(self.tmp, "scan.pdf"), 1, with_text=False)
        with mock.patch.object(pdfocr, "available", return_value=""):
            text, source = pdfocr.extract_pdf(p, m._pdf_text, self._fake_ocr)
        self.assertEqual(source, "pdf")
        self.assertIn(invoice.SCANNED_PDF_MARK, text)
        self.assertEqual(self._ocr_calls, [])  # 无渲染器不产生 OCR 调用


class TestIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wfo_int_")

    def test_extract_content_pdf_ocr_source(self):
        p = os.path.join(self.tmp, "s.pdf")
        with open(p, "wb") as f:
            f.write(b"%PDF-1.4 placeholder")
        with mock.patch.object(m.pdfocr, "_ocr_pages",
                               return_value=["合同 编号 HT-2026-001"]):
            text, source = m.extract_content(p)
        self.assertEqual(source, "pdf-ocr")
        self.assertEqual(text, "合同 编号 HT-2026-001")

    def test_extract_content_text_layer_untouched(self):
        text, source = m.extract_content(
            _lit_pdf(os.path.join(self.tmp, "lit.pdf")))
        self.assertEqual(source, "pdf")
        self.assertIn("Hello Invoice", text)

    def test_scan_files_analyzes_pdf_ocr(self):
        def ext(_p):
            return "电子发票 发票号码12345678 金额￥100.00", "pdf-ocr"
        recs = invoice.scan_files([os.path.join(self.tmp, "a.pdf")], ext)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["source"], "pdf-ocr")
        self.assertFalse(recs[0].get("scanned"))
        self.assertEqual(recs[0]["doc_type"], "invoice")

    def test_index_stats_and_meta_cover_pdf_ocr(self):
        src = open(m.__file__, encoding="utf-8").read()
        self.assertIn('source.startswith("pdf")', src)  # meta 条件覆盖 pdf-ocr
        self.assertIn('"pdf-ocr"', src)  # OCR 统计纳入 pdf-ocr
        self.assertIn("pdfocr.extract_pdf", src)  # PDF 分支已移交 pdfocr

    def test_frontend_pdf_ocr_badge(self):
        self.assertIn("pdf-ocr", web_app_v2.JS_V2)
        self.assertIn("==='pdf'||x.source==='pdf-ocr')?'t-documents'",
                      web_app_v2.JS_V2)


if __name__ == "__main__":
    unittest.main()
