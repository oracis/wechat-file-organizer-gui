# -*- coding: utf-8 -*-
"""单元测试：P1-PDF 报销汇总 PDF（纯 stdlib 生成 + 原件页级合并）与打包集成。"""
import hashlib
import importlib
import io
import os
import re
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import pdfout  # noqa: E402
import wechat_manager as m  # noqa: E402
import web_app_v2  # noqa: E402


def rec(path, name="", amount=100.0, number="12345671", date="2026-12-16",
        seller="北京华信公司", confidence=90, **kw):
    r = {
        "path": path, "name": name or os.path.basename(path),
        "amount": amount, "number": number, "date": date,
        "seller": seller, "confidence": confidence,
        "needs_review": False, "is_invoice": True,
        "suggest_dir": "财务/发票/" + (date[:7] if date else "未标注日期"),
    }
    r.update(kw)
    return r


def _xref_ok(data):
    """校验 startxref 指向 xref 且每个对象偏移都精确命中 N 0 obj。"""
    mm = re.search(rb"startxref\n(\d+)", data)
    if not mm or data[int(mm.group(1)):int(mm.group(1)) + 4] != b"xref":
        return False
    rows = re.findall(rb"(\d{10}) 00000 n \n", data[int(mm.group(1)):])
    for i, o in enumerate(rows, 1):
        if not data[int(o):int(o) + 16].startswith(b"%d 0 obj" % i):
            return False
    return data.rstrip().endswith(b"%%EOF")


def _mk_src_pdf(path, title, w=595.28, h=841.89):
    """用 PdfDoc 自举生成一份「原件」PDF（无第三方依赖的确定性样例）。"""
    font = pdfout.find_cjk_font()
    if font is None:
        return None
    uni = set(map(ord, title)) | set(map(ord, "金额：¥106.00 开票日期 2026-12-16 甲公司 第页共0123456789"))
    doc = pdfout.PdfDoc(font.embedded(uni), title=title)
    p = doc.new_page()
    doc.text(p, 60, 80, 18, title, (0, 0, 0))
    doc.text(p, 60, 130, 11, "金额：¥106.00　开票日期：2026-12-16　甲公司", (0.2, 0.2, 0.25))
    doc.line(p, 60, 160, 500, 160)
    with open(path, "wb") as f:
        f.write(doc.build())
    return path


_FONT = pdfout.find_cjk_font()
HAVE_FONT = _FONT is not None


@unittest.skipUnless(HAVE_FONT, "本机无可嵌入中文字体")
class TestFontSubset(unittest.TestCase):
    def test_subset_roundtrip_keeps_gid_and_cmap(self):
        uni = set(map(ord, "报销汇总测试甲公司ABC123¥（）·｜，。"))
        data, _keep = _FONT.subset(uni)
        self.assertLess(len(data), 1024 * 1024)
        t2 = pdfout._TTF(data)
        self.assertEqual(t2.num_glyphs, _FONT.num_glyphs)   # gid 编号不变
        for cp in uni:
            self.assertEqual(t2.cmap.get(cp), _FONT.cmap.get(cp), hex(cp))
        # loca 单调且 glyf 表边界一致；用到的字形有轮廓
        self.assertTrue(all(t2.loca[i] <= t2.loca[i + 1]
                            for i in range(len(t2.loca) - 1)))
        self.assertEqual(t2.loca[-1], len(t2._tbl("glyf")))
        gid = _FONT.cmap[ord("报")]
        self.assertGreater(t2.loca[gid + 1] - t2.loca[gid], 0)

    def test_empty_subset_minimal(self):
        data, _keep = _FONT.subset({ord("A")})
        t2 = pdfout._TTF(data)
        gid = _FONT.cmap.get(ord("A"))
        if gid:
            self.assertGreater(t2.loca[gid + 1] - t2.loca[gid], 0)


@unittest.skipUnless(HAVE_FONT, "本机无可嵌入中文字体")
class TestPdfDocBuild(unittest.TestCase):
    def test_gen_page_structure_and_xref(self):
        uni = set(map(ord, "报销汇总 测试标题 ¥106.00 2026-12-16 第页共0123456789"))
        doc = pdfout.PdfDoc(_FONT.embedded(uni), title="测试")
        p = doc.new_page()
        doc.text(p, 50, 60, 14, "报销汇总 测试标题", (0, 0, 0))
        doc.line(p, 40, 90, 500, 90)
        doc.rect(p, 40, 100, 200, 20, fill=(0.9, 0.9, 0.95))
        data = doc.build()
        self.assertTrue(data.startswith(b"%PDF-1.7"))
        self.assertTrue(_xref_ok(data))
        src = pdfout._PdfSource(data)
        self.assertFalse(src.encrypted)
        pages = src.pages()
        self.assertEqual(len(pages), 1)
        pg = pages[0][0]
        self.assertEqual(str(pg.get("Type")), "Page")
        self.assertTrue(pg.get("Resources"))
        self.assertTrue(pg.get("Contents"))

    def test_fontfile_embedded_with_length(self):
        uni = set(map(ord, "字"))
        doc = pdfout.PdfDoc(_FONT.embedded(uni), title="t")
        doc.new_page()
        data = doc.build()
        src = pdfout._PdfSource(data)
        ff = src.streams[6] if 6 in src.streams else None
        self.assertIsNotNone(ff)
        body, raw = ff
        self.assertEqual(body.get("Length1"), len(raw))
        self.assertTrue(raw.startswith(b"\x00\x01\x00\x00"))


@unittest.skipUnless(HAVE_FONT, "本机无可嵌入中文字体")
class TestMerge(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="wfo_pdf_test_")
        self.p1 = _mk_src_pdf(os.path.join(self.tmp, "a.pdf"), "电子发票甲")
        self.p2 = _mk_src_pdf(os.path.join(self.tmp, "b.pdf"), "电子发票乙")

    def test_merge_pages_and_resources(self):
        recs = [rec(self.p1, "a.pdf"), rec(self.p2, "b.pdf", amount=230.0,
                number="98765432")]
        r = pdfout.build_reimburse_pdf(recs, title="合并测试", event="测试事项")
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(r["merged_files"], 2)
        self.assertGreaterEqual(r["merged_pages"], 2)
        self.assertEqual(r["skipped"], [])
        src = pdfout._PdfSource(r["data"])
        pages = src.pages()
        self.assertEqual(len(pages), r["pages"])
        for pg, _chain in pages[2:]:                     # 并入页
            self.assertTrue(pg.get("Resources"))
            self.assertTrue(pg.get("Contents"))
            self.assertEqual([float(x) for x in pg.get("MediaBox")],
                             [0.0, 0.0, 595.28, 841.89])
        self.assertTrue(_xref_ok(r["data"]))

    def test_invalid_and_encrypted_pdf_skipped(self):
        bad = os.path.join(self.tmp, "bad.pdf")
        with open(bad, "wb") as f:
            f.write(b"this is not a pdf at all")
        enc = os.path.join(self.tmp, "enc.pdf")
        with open(enc, "wb") as f:
            f.write(b"%PDF-1.7 /Encrypt ... %%EOF")
        recs = [rec(bad, "bad.pdf", number="11111111"),
                rec(enc, "enc.pdf", number="22222222"), rec(self.p1, "a.pdf")]
        r = pdfout.build_reimburse_pdf(recs, title="降级测试", event="事项")
        self.assertTrue(r["ok"])
        self.assertEqual(r["merged_files"], 1)
        self.assertEqual(len(r["skipped"]), 2)
        self.assertTrue(any("bad.pdf" in s for s in r["skipped"]))
        self.assertTrue(any("enc.pdf" in s for s in r["skipped"]))

    def test_no_font_degrades_with_reason(self):
        orig = pdfout.find_cjk_font
        pdfout.find_cjk_font = lambda: None
        try:
            r = pdfout.build_reimburse_pdf([rec(self.p1, "a.pdf")], title="t")
        finally:
            pdfout.find_cjk_font = orig
        self.assertFalse(r["ok"])
        self.assertIsNone(r["data"])
        self.assertIn("字体", r["error"])

    def test_wrap_no_start_punct(self):
        doc = pdfout.PdfDoc(_FONT.embedded(set(map(ord, "甲公司，）"))), title="t")
        lines = doc.wrap("甲甲甲甲甲甲，甲甲）甲甲", 10, 60)
        for ln in lines[1:]:
            self.assertFalse(ln[:1] in pdfout._NO_START, ln)
        self.assertTrue(all(ln for ln in lines))


@unittest.skipUnless(HAVE_FONT, "本机无可嵌入中文字体")
class TestPackIntegration(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="wfo_pdf_pack_")
        self.p1 = _mk_src_pdf(os.path.join(self.tmp, "src_a.pdf"), "电子发票甲")

    def _seed(self, sb, src_pdf, name="inv.pdf"):
        """按 test_15 口径：写归档副本 + save_invoices 落台账。"""
        p = os.path.join(sb.dest, name)
        with open(src_pdf, "rb") as f:
            data = f.read()
        sb.mkfile(name, data, base=sb.dest)
        m.save_invoices([rec(p, name, 100.0, "12345671")])
        return p

    def test_pack_includes_summary_pdf(self):
        with Sandbox() as sb:
            sb.start_server()
            p = self._seed(sb, self.p1)
            st, d = sb.api("/api/invoice/pack", {"paths": [p], "title": "12月"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            self.assertTrue(d["print_pdf"])
            self.assertEqual(d.get("pdf_warn", ""), "")
            names = zipfile.ZipFile(d["path"]).namelist()
            self.assertIn("报销汇总.pdf", names)
            zdata = zipfile.ZipFile(d["path"]).read("报销汇总.pdf")
            self.assertTrue(_xref_ok(zdata))
            self.assertGreater(len(zdata), 1000)

    def test_pack_without_pdf_flag(self):
        with Sandbox() as sb:
            sb.start_server()
            p = self._seed(sb, self.p1)
            st, d = sb.api("/api/invoice/pack",
                           {"paths": [p], "include_print_pdf": False})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            self.assertFalse(d["print_pdf"])
            self.assertEqual(d.get("pdf_warn"), "")
            self.assertNotIn("报销汇总.pdf",
                             zipfile.ZipFile(d["path"]).namelist())

    def test_pack_unparseable_pdf_still_has_ledger_pdf(self):
        """原件是假 PDF 时台账页照常生成、原件按「解析失败」如实登记。"""
        with Sandbox() as sb:
            sb.start_server()
            p = self._seed(sb, self.p1, "fake.pdf")
            with open(p, "wb") as f:
                f.write(b"this is not a pdf")
            st, d = sb.api("/api/invoice/pack", {"paths": [p]})
            self.assertTrue(d["ok"], d)
            self.assertEqual(d.get("pdf_warn"), "")
            names = zipfile.ZipFile(d["path"]).namelist()
            self.assertIn("报销汇总.pdf", names)


class TestFrontendAndStrings(unittest.TestCase):
    def test_v2strings_migrated_and_merged(self):
        import v2strings
        self.assertTrue(v2strings.INV_STRINGS)
        for k, v in v2strings.INV_STRINGS.items():
            self.assertIn(k, m.V2_STRINGS)
            self.assertEqual(set(v), {"zh", "en"})
        for key in ("v2.cc_pack", "v2.cc_export", "v2.cc_bad_fmt"):
            self.assertIn(key, m.V2_STRINGS)
        self.assertIn("v2.inv_pack_pdf", m.V2_STRINGS)

    def test_ui_checkbox_and_js_payload(self):
        import web_ui
        self.assertIn("invpackpdf", web_ui.HTML)
        self.assertIn("v2.inv_pack_pdf", web_ui.HTML)
        js = web_app_v2.JS_V2
        self.assertIn("include_print_pdf:document.getElementById('invpackpdf').checked",
                      js)
        self.assertIn("if(d.pdf_warn)toast(d.pdf_warn)", js)
        self.assertIn("ts.output.print_pdf===false", js)
        digest = hashlib.sha256(js.encode("utf-8")).hexdigest()
        self.assertNotEqual(digest, "42ebecc590deada698da97883accb324517920e01a0d0a2ce315844ef4e4369b")

    def test_pack_route_reads_new_flag(self):
        src = open(m.__file__, encoding="utf-8").read()
        self.assertIn("include_print_pdf=bool(data.get(\"include_print_pdf\", True))",
                      src)


class TestParserRobustness(unittest.TestCase):
    def test_binary_junk_no_hang(self):
        import time
        junk = b"%PDF-1.7\n" + bytes(range(256)) * 64 + b"1 0 obj\n[[[[[["
        junk += b"\x00\x01\x02" * 128
        t0 = time.time()
        src = pdfout._PdfSource(junk)
        self.assertLess(time.time() - t0, 5.0)
        self.assertEqual(src.pages(), [])

    def test_ref_number_not_generation(self):
        v = pdfout._Parser(b"<</A 12 0 R /B [3 0 R]>>").parse()
        self.assertEqual(v["A"].num, 12)
        self.assertEqual(v["B"][0].num, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
