# -*- coding: utf-8 -*-
"""P1-增强：检索命中页定位 + 报销包并入图片附件 + 汇总 PDF 财务口径回归。

覆盖：amount_to_cn 人民币大写、pdfout.page_texts 逐页文本层、JPEG/PNG
解析与图片页嵌入（JPEG DCTDecode 直通 / PNG stdlib 解码 FlateDecode）、
raw 页页脚字体名修复（/WFO1）、附件清单页、pdfocr.extract_pdf_pages
分页提取、检索 hp 命中页、打包集成与前端角标。
"""
import os
import re
import struct
import sys
import tempfile
import unittest
import zlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import invoice  # noqa: E402
import pdfocr  # noqa: E402
import pdfout  # noqa: E402
import v2strings  # noqa: E402
import wechat_manager as m  # noqa: E402
import web_app_v2  # noqa: E402

HAVE_FONT = pdfout.find_cjk_font() is not None


def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))


def _png(sig_bytes=True, w=2, h=1, depth=8, ctype=2, plte=b"", idat=b""):
    ihdr = struct.pack(">IIBBBBB", w, h, depth, ctype, 0, 0, 0)
    out = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
    if plte:
        out += _chunk(b"PLTE", plte)
    out += _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    return out


def _lit_bytes(texts):
    """手写最小多页 PDF 字节：每页内容流一个字面串（latin-1 文本层）。"""
    n = len(texts)
    head = b"%PDF-1.4\n"
    body = (b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type/Pages/Kids[" +
            b" ".join(b"%d 0 R" % (5 + 2 * i) for i in range(n)) +
            b"]/Count %d>>endobj\n" % n)
    pages = (b"3 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
             b"4 0 obj<</Type/Font/Subtype/Type1/BaseFont/Times>>endobj\n")
    for i, t in enumerate(texts):
        stream = b"BT/F1 12 Tf 50 700 Td (%s) Tj ET" % t
        pages += (b"%d 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]"
                  b"/Contents %d 0 R/Resources<</Font<</F1 3 0 R>>>>>>endobj\n"
                  % (5 + 2 * i, 6 + 2 * i))
        pages += (b"%d 0 obj<</Length %d>>stream\n%sendstream\nendobj\n"
                  % (6 + 2 * i, len(stream), stream))
    return head + body + pages


def _lit_multipdf(path, texts):
    with open(path, "wb") as f:
        f.write(_lit_bytes(texts))
    return path


def _mini_jpeg(w, h, nc=1):
    sof = b"\xff\xc0" + struct.pack(">H", 11) + b"\x08" + struct.pack(">HHB", h, w, nc)
    return b"\xff\xd8" + sof + b"\xff\xd9"


def _rec(path, name="", amount=100.0, **kw):
    r = {
        "path": path, "name": name or os.path.basename(path),
        "amount": amount, "date": "2027-01-01", "seller": "北京华信公司",
        "confidence": 90, "needs_review": False, "is_invoice": True,
    }
    r.update(kw)
    return r


class TestAmountToCn(unittest.TestCase):
    def test_cases(self):
        cases = [
            (0, "零元整"), (1234.56, "壹仟贰佰叁拾肆元伍角陆分"),
            (1000000.0, "壹佰万元整"), (10.5, "壹拾元伍角"),
            (0.05, "零元零伍分"), (100000001.01, "壹亿零壹元零壹分"),
            (105, "壹佰零伍元整"), (10000, "壹万元整"),
            (1000100.0, "壹佰万零壹佰元整"), (20001, "贰万零壹元整"),
            (123456789.05, "壹亿贰仟叁佰肆拾伍万陆仟柒佰捌拾玖元零伍分"),
            (-3.2, "负叁元贰角"),
        ]
        for v, exp in cases:
            self.assertEqual(pdfout.amount_to_cn(v), exp, v)


class TestPageTexts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wfo_t50_")

    def test_lit_multipdf_per_page(self):
        p = _lit_multipdf(os.path.join(self.tmp, "lit.pdf"),
                          [b"page one alpha", b"page two beta"])
        self.assertEqual([t.strip() for t in pdfout.page_texts(p)],
                         ["page one alpha", "page two beta"])

    def test_garbage_and_missing_degrade(self):
        junk = os.path.join(self.tmp, "junk.pdf")
        with open(junk, "wb") as f:
            f.write(b"not a pdf at all")
        self.assertEqual(pdfout.page_texts(junk), [])
        self.assertEqual(pdfout.page_texts(os.path.join(self.tmp, "none.pdf")), [])

    def test_self_generated_cid_pdf_returns_pages_structure(self):
        """自举 PDF（CID 十六进制）无字面串 → 各页空串但页数正确。"""
        font = pdfout.find_cjk_font()
        doc = pdfout.PdfDoc(font.embedded(set(map(ord, "甲乙"))), title="t")
        doc.new_page()
        doc.new_page()
        data = doc.build()
        p = os.path.join(self.tmp, "gen.pdf")
        with open(p, "wb") as f:
            f.write(data)
        pt = pdfout.page_texts(p)
        self.assertEqual(len(pt), 2)


class TestImageDecode(unittest.TestCase):
    def test_jpeg_size_gray_and_rgb(self):
        self.assertEqual(pdfout._jpeg_size(_mini_jpeg(4, 3)), (4, 3, 1))
        self.assertEqual(pdfout._jpeg_size(_mini_jpeg(640, 480, 3)), (640, 480, 3))
        self.assertIsNone(pdfout._jpeg_size(b"\xff\xd8garbage"))
        self.assertIsNone(pdfout._jpeg_size(b"notjpeg"))
        self.assertIsNone(pdfout._jpeg_size(b""))

    def test_png_decode_rgb_roundtrip(self):
        import pdfocr
        buf = bytes(range(3 * 2 * 2))
        png = pdfocr._png_from_raw(buf, 2, 2, 0, 3, bgr=False)
        w, h, rgb, nch = pdfout._png_decode(png)
        self.assertEqual((w, h, nch), (2, 2, 3))
        self.assertEqual(list(rgb[:3]), [0, 1, 2])

    def test_png_decode_bgra_to_rgb(self):
        buf = bytearray()
        for y in range(2):
            for x in range(2):
                buf += bytes((x * 80, y * 90, 200, 255))
        png = pdfocr._png_from_raw(bytes(buf), 2, 2, 0, 4, bgr=True)
        w, h, rgb, nch = pdfout._png_decode(png)
        self.assertEqual((w, h, nch), (2, 2, 3))
        self.assertEqual(list(rgb[:3]), [200, 0, 0])   # BGR 输入→RGB 输出：B=200 转为 R

    def test_png_decode_gray_palette_and_rejects(self):
        raw = bytes((0, 10, 200))                        # 1 列行 + 两像素
        gray = _png(w=2, h=1, ctype=0, idat=zlib.compress(raw))
        w, h, px, nch = pdfout._png_decode(gray)
        self.assertEqual((w, h, nch, list(px)), (2, 1, 1, [10, 200]))
        plte = bytes((255, 0, 0, 0, 255, 0))
        pal = _png(w=2, h=1, ctype=3, plte=plte,
                   idat=zlib.compress(bytes((0, 0, 1))))
        w, h, px, nch = pdfout._png_decode(pal)
        self.assertEqual((nch, list(px[:3]), list(px[3:])), (3, [255, 0, 0], [0, 255, 0]))
        self.assertIsNone(pdfout._png_decode(b"nope"))
        bad_depth = _png(depth=16, idat=zlib.compress(bytes(8)))
        self.assertIsNone(pdfout._png_decode(bad_depth))
        broken = _png(ctype=2, idat=b"\x00\x01not-zlib")
        self.assertIsNone(pdfout._png_decode(broken))


class TestAddImagePage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wfo_t50_")
        self.font = pdfout.find_cjk_font().embedded(
            set(map(ord, "报销汇总第页共 ")) | set(range(0x20, 0x7F))) \
            if HAVE_FONT else None

    def _doc(self):
        return pdfout.PdfDoc(self.font, title="t")

    def _write(self, name, data):
        p = os.path.join(self.tmp, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    @unittest.skipUnless(HAVE_FONT, "无可嵌入中文字体")
    def test_png_page_structure(self):
        import pdfocr
        png = pdfocr._png_from_raw(bytes(3 * 8 * 6), 8, 6, 0, 3, bgr=False)
        p = self._write("a.png", png)
        doc = self._doc()
        st = {"bytes": 0, "pages": 0}
        self.assertEqual(pdfout.add_image_page(doc, p, st), "")
        self.assertEqual((st["pages"], len(doc.pages)), (1, 1))
        data = doc.build()
        self.assertIn(b"/Subtype /Image", data)
        self.assertIn(b"/FlateDecode", data)
        self.assertIn(b"/DeviceRGB", data)
        self.assertIn(b"/Im0 Do", data)

    @unittest.skipUnless(HAVE_FONT, "无可嵌入中文字体")
    def test_jpeg_passthrough_dctdecode(self):
        p = self._write("b.jpg", _mini_jpeg(4, 3))
        doc = self._doc()
        st = {"bytes": 0, "pages": 0}
        self.assertEqual(pdfout.add_image_page(doc, p, st), "")
        data = doc.build()
        self.assertIn(b"/DCTDecode", data)
        self.assertIn(b"/DeviceGray", data)

    def test_junk_and_unsupported(self):
        p = self._write("c.jpg", b"not a jpeg")
        self.assertEqual(pdfout.add_image_page(self._doc(), p, {"bytes": 0, "pages": 0}),
                         "不支持的图片格式")
        p2 = self._write("d.bmp", b"BMxx")
        self.assertEqual(pdfout.add_image_page(self._doc(), p2, {"bytes": 0, "pages": 0}),
                         "不支持的图片格式")

    @unittest.skipUnless(HAVE_FONT, "无可嵌入中文字体")
    def test_oversize_budget_and_page_cap(self):
        import pdfocr
        png = pdfocr._png_from_raw(bytes(3 * 4 * 4), 4, 4, 0, 3, bgr=False)
        p = self._write("e.png", png)
        st = {"bytes": 0, "pages": 0}
        with mock.patch.object(pdfout, "MAX_SRC_IMG_BYTES", 4):
            self.assertEqual(pdfout.add_image_page(self._doc(), p, st), "文件过大")
        self.assertEqual(st["pages"], 0)
        with mock.patch.object(pdfout, "MAX_MERGE_PAGES", 0):
            self.assertEqual(pdfout.add_image_page(self._doc(), p, st), "页数达上限")
            self.assertIn("stop", st)


class TestBuildIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wfo_t50_")
        import pdfocr
        buf = bytearray()
        for y in range(60):
            for x in range(80):
                buf += bytes((x * 3, y * 4, 180))
        self.png = os.path.join(self.tmp, "photo.png")
        with open(self.png, "wb") as f:
            f.write(pdfocr._png_from_raw(bytes(buf), 80, 60, 0, 3, bgr=False))
        self.pdf2 = _lit_multipdf(os.path.join(self.tmp, "inv.pdf"),
                                  [b"invoice body text", b"second page"])

    @unittest.skipUnless(HAVE_FONT, "无可嵌入中文字体")
    def test_image_and_pdf_merged_with_attach_index(self):
        records = [_rec(self.png, amount=123.45), _rec(self.pdf2, amount=76.55)]
        r = pdfout.build_reimburse_pdf(records)
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(r["pages"], 5)            # 1 排版 + 1 图 + 2 原件 + 1 清单
        att = {nm: (s, e, tp) for nm, s, e, tp in r["attachments"]}
        self.assertEqual(set(att), {"photo.png", "inv.pdf"})
        self.assertEqual(att["photo.png"][2], "图片")
        self.assertEqual(att["inv.pdf"][2], "PDF")
        self.assertEqual(att["photo.png"][1] - att["photo.png"][0] + 1, 1)
        self.assertEqual(att["inv.pdf"][1] - att["inv.pdf"][0] + 1, 2)
        self.assertEqual(sorted(att[nm][0] for nm in att), [2, 3])   # 连续页区间
        data = r["data"]
        self.assertIn(b"/Subtype /Image", data)

    @unittest.skipUnless(HAVE_FONT, "无可嵌入中文字体")
    def test_unsupported_image_registered_in_skipped(self):
        bmp = os.path.join(self.tmp, "x.bmp")
        with open(bmp, "wb") as f:
            f.write(b"BMxx")
        records = [_rec(bmp, amount=1.0)]
        r = pdfout.build_reimburse_pdf(records)
        self.assertTrue(r["ok"])
        self.assertTrue(any("x.bmp" in s and "不支持的图片格式" in s
                            for s in r["skipped"]), r["skipped"])

    @unittest.skipUnless(HAVE_FONT, "无可嵌入中文字体")
    def test_missing_pdf_registered(self):
        records = [_rec(os.path.join(self.tmp, "gone.pdf"), amount=1.0)]
        r = pdfout.build_reimburse_pdf(records)
        self.assertTrue(r["ok"])
        self.assertTrue(any("gone.pdf" in s for s in r["skipped"]), r["skipped"])

    @unittest.skipUnless(HAVE_FONT, "无可嵌入中文字体")
    def test_raw_page_footer_uses_wfo1(self):
        """修复回归：raw 页页脚用注入名 /WFO1，gen 页仍用 /F1。"""
        records = [_rec(self.pdf2, amount=10.0)]
        r = pdfout.build_reimburse_pdf(records)
        data = r["data"]
        self.assertEqual(data.count(b"/WFO1 8.00 Tf"), 2)   # 2 页合并原件
        self.assertGreaterEqual(data.count(b"/F1 8.00 Tf"), 1)  # 排版页/清单页


class TestExtractPdfPages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wfo_t50_")

    def test_text_layer_pages(self):
        p = _lit_multipdf(os.path.join(self.tmp, "lit.pdf"),
                          [b"page one alpha", b"page two beta"])
        text, source, pages = pdfocr.extract_pdf_pages(p, lambda _p: "", lambda _p: "")
        self.assertEqual((source, [t.strip() for t in pages]),
                         ("pdf", ["page one alpha", "page two beta"]))
        self.assertIn("page one alpha", text)

    def test_scanned_ocr_pages(self):
        junk = os.path.join(self.tmp, "scan.pdf")
        with open(junk, "wb") as f:
            f.write(b"junk-not-pdf")
        with mock.patch.object(pdfocr, "render_pngs", return_value=[b"png"]), \
                mock.patch.object(pdfout, "pdf_meta_file", return_value={}), \
                mock.patch.object(pdfocr, "available", return_value="pymupdf"):
            text, source, pages = pdfocr.extract_pdf_pages(
                junk, lambda _p: "", lambda _p: "扫 描 文 字")
        self.assertEqual((source, pages, text), ("pdf-ocr", ["扫描文字"], "扫描文字"))

    def test_encrypted_returns_none_pages(self):
        junk = os.path.join(self.tmp, "enc.pdf")
        with open(junk, "wb") as f:
            f.write(b"junk")
        with mock.patch.object(pdfout, "pdf_meta_file", return_value={"encrypted": True}):
            text, source, pages = pdfocr.extract_pdf_pages(
                junk, lambda _p: "", lambda _p: "x")
        self.assertEqual((source, pages), ("pdf", None))
        self.assertIn("已加密", text)

    def test_extract_pdf_wrapper_two_tuple(self):
        p = _lit_multipdf(os.path.join(self.tmp, "lit.pdf"), [b"hello"])
        self.assertEqual(pdfocr.extract_pdf(p, lambda _p: "", lambda _p: "")[1], "pdf")

    def test_extract_content_pdf_still_two_tuple(self):
        p = _lit_multipdf(os.path.join(self.tmp, "lit.pdf"), [b"alpha content"])
        text, source = m.extract_content(p)
        self.assertEqual(source, "pdf")
        self.assertIn("alpha content", text)


class TestSearchHitPages(unittest.TestCase):
    def _search(self, rec, q="alpha beta"):
        tmp = tempfile.mkdtemp(prefix="wfo_t50_")
        ap = os.path.join(tmp, "a.pdf")
        with open(ap, "wb") as f:
            f.write(b"%PDF-1.4\n")
        rec = dict(rec, name="a.pdf", cat="documents", size=10, mtime=1)
        with mock.patch.object(m, "load_index", return_value={ap: rec}), \
                mock.patch.object(m, "_guard_input", return_value=(True, "")):
            return m.search_content(q)

    def test_hit_pages_from_pt(self):
        rec = {"text": "alpha beta body", "source": "pdf", "pages": 3,
               "pt": ["no hit here", "alpha beta on page two", "only alpha"]}
        out = self._search(rec)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["hp"], [2])

    def test_no_pt_returns_empty_hp(self):
        rec = {"text": "alpha beta body", "source": "text"}
        out = self._search(rec)
        self.assertEqual(out[0]["hp"], [])

    def test_no_match_pages_but_file_match(self):
        rec = {"text": "alpha beta", "source": "pdf", "pt": ["neither term"]}
        out = self._search(rec)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["hp"], [])


class TestPackWithImage(unittest.TestCase):
    @unittest.skipUnless(HAVE_FONT, "无可嵌入中文字体")
    def test_pack_includes_image_in_summary_pdf(self):
        import pdfocr
        with Sandbox() as sb:
            sb.start_server()
            buf = bytearray()
            for y in range(40):
                for x in range(40):
                    buf += bytes((x * 6, y * 6, 120))
            png = pdfocr._png_from_raw(bytes(buf), 40, 40, 0, 3, bgr=False)
            img_p = os.path.join(sb.dest, "receipt.png")
            sb.mkfile("receipt.png", png, base=sb.dest)
            pdf_p = os.path.join(sb.dest, "inv.pdf")
            sb.mkfile("inv.pdf", _lit_bytes([b"invoice body"]), base=sb.dest)
            m.save_invoices([_rec(img_p, amount=88.0), _rec(pdf_p, amount=12.0)])
            st, d = sb.api("/api/invoice/pack",
                           {"paths": [img_p, pdf_p], "title": "1月"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            import zipfile
            zdata = zipfile.ZipFile(d["path"]).read("报销汇总.pdf")
            self.assertIn(b"/Subtype /Image", zdata)
            self.assertIn(b"/WFO1 8.00 Tf", zdata)


class TestFrontend(unittest.TestCase):
    def test_v2strings_hits_entry(self):
        self.assertIn("v2.pdf_hits", m.V2_STRINGS)
        self.assertEqual(set(v2strings.HIT_STRINGS.get("v2.pdf_hits", {"zh": "", "en": ""})),
                         {"zh", "en"}) if hasattr(v2strings, "HIT_STRINGS") else None
        self.assertEqual(set(m.V2_STRINGS["v2.pdf_hits"]), {"zh", "en"})

    def test_js_badge_uses_hp(self):
        js = web_app_v2.JS_V2
        self.assertIn("v2.pdf_hits", js)
        self.assertIn("x.hp&&x.hp.length", js)
        self.assertIn("x.hp.join(',')", js)


if __name__ == "__main__":
    unittest.main()
