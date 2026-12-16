# -*- coding: utf-8 -*-
"""单元测试：v2.7 发票识别与金额提取（纯函数 + API 端到端）。"""
import os
import sys
import csv
import io
import json
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import invoice as iv  # noqa: E402
import wechat_manager as m  # noqa: E402


SAMPLE = """电子发票（普通发票）
发票号码：24312000000012345678
开票日期：2026年12月16日
购买方名称：上海某某科技有限公司
销售方名称：北京华信办公设备有限公司
价税合计（大写）壹万伍仟圆整   （小写）¥15000.00
"""


class TestChineseAmount(unittest.TestCase):
    def test_basic_amounts(self):
        cases = {
            "壹万伍仟元整": 15000.0,
            "壹佰贰拾叁元肆角伍分": 123.45,
            "人民币玖仟玖佰捌拾元整": 9980.0,
            "贰万零伍拾元陆角": 20050.6,
            "叁角伍分": 0.35,
            "壹亿贰仟万圆整": 120000000.0,
            "伍元整": 5.0,
        }
        for s, want in cases.items():
            with self.subTest(s=s):
                self.assertEqual(iv.cn_amount_to_float(s), want)

    def test_none_and_empty(self):
        self.assertIsNone(iv.cn_amount_to_float(""))
        self.assertIsNone(iv.cn_amount_to_float(None))
        self.assertIsNone(iv.cn_amount_to_float("无金额"))


class TestAnalyze(unittest.TestCase):
    def test_full_invoice(self):
        r = iv.analyze(SAMPLE, "发票.pdf")
        self.assertTrue(r["is_invoice"])
        self.assertGreaterEqual(r["confidence"], 80)
        self.assertEqual(r["amount"], 15000.0)
        self.assertEqual(r["amount_lower"], 15000.0)
        self.assertEqual(r["amount_upper"], 15000.0)
        self.assertTrue(r["amount_consistent"])
        self.assertEqual(r["date"], "2026-12-16")
        self.assertEqual(r["number"], "24312000000012345678")
        self.assertIn("华信", r["seller"])
        self.assertIn("某某科技", r["buyer"])
        self.assertIn("普通发票", r["type"])
        self.assertFalse(r["needs_review"])
        self.assertEqual(r["suggest_dir"], "财务/发票/2026-12")

    def test_amount_mismatch_flags_review(self):
        t = SAMPLE.replace("¥15000.00", "¥14000.00")
        r = iv.analyze(t)
        self.assertIs(r["amount_consistent"], False)
        self.assertTrue(r["needs_review"])
        self.assertIn("amount_mismatch", r["warnings"])
        self.assertEqual(r["amount"], 14000.0)  # 小写优先

    def test_low_quality_not_invoice(self):
        r = iv.analyze("收到一张发票 金额 300 元 日期 12/16/2026")
        self.assertFalse(r["is_invoice"])
        self.assertTrue(r["needs_review"])
        self.assertIn("no_amount", r["warnings"])

    def test_date_formats(self):
        for s in ("2026-12-16", "2026/12/16", "2026年12月16日", "2026.12.16"):
            with self.subTest(s=s):
                self.assertEqual(iv._extract_date("开票日期:" + s), "2026-12-16")
        self.assertEqual(iv._extract_date("二〇二六年十二月十六日"), "2026-12-16")
        self.assertEqual(iv._extract_date("2026年13月40日"), "")  # 非法日期

    def test_lower_amount_formats(self):
        for s in ("价税合计 ¥1234.56", "金额: ￥9.90", "小写 888.00"):
            with self.subTest(s=s):
                val, _ = iv._extract_amount_lower(s)
                self.assertIsNotNone(val, s)

    def test_normalize_keeps_newline(self):
        n = iv.normalize_text("销售方名称：北京公司\n购买方名称：上海公司")
        self.assertIn("\n", n)

    def test_to_csv(self):
        r = iv.analyze(SAMPLE, "发票.pdf")
        r["path"] = "C:/a/发票.pdf"
        r["source"] = "pdf"
        text = iv.to_csv([r])
        self.assertTrue(text.startswith("\ufeff"))
        rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
        self.assertEqual(rows[0][0], "文件名")
        self.assertEqual(rows[1][0], "发票.pdf")
        self.assertEqual(rows[1][2], "15000.0")

    def test_scan_files(self):
        recs = iv.scan_files(
            ["/fake/a.pdf", "/fake/b.jpg"],
            lambda p: (SAMPLE if p.endswith(".pdf") else "无关文本", "pdf"),
        )
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["name"], "a.pdf")
        self.assertEqual(recs[0]["amount"], 15000.0)
        self.assertEqual(recs[0]["source"], "pdf")


class TestInvoiceAPI(unittest.TestCase):
    def test_scan_list_report_clear(self):
        with Sandbox() as sb:
            sb.start_server()
            p = sb.mkfile("documents/发票-办公.txt", SAMPLE.encode("utf-8"), base=sb.dest)
            st, d = sb.api("/api/invoice/list")
            self.assertEqual(st, 200)
            self.assertEqual(d["items"], [])
            st, d = sb.api("/api/invoice/scan", {})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            self.assertEqual(d["scanned"], 1)
            self.assertEqual(d["found"], 1)
            self.assertEqual(len(d["items"]), 1)
            self.assertEqual(d["items"][0]["amount"], 15000.0)
            st, d = sb.api("/api/invoice/list")
            self.assertEqual(len(d["items"]), 1)
            st, hd, body = sb.http("/api/invoice/report")
            self.assertEqual(st, 200)
            self.assertIn("text/csv", hd.get("Content-Type", ""))
            self.assertTrue(body.startswith(b"\xef\xbb\xbf"))
            st, d = sb.api("/api/invoice/clear", {})
            self.assertTrue(d["ok"])
            st, d = sb.api("/api/invoice/list")
            self.assertEqual(d["items"], [])

    def test_scan_ignores_non_invoice(self):
        with Sandbox() as sb:
            sb.start_server()
            sb.mkfile("documents/普通.txt", "这是一段普通文档内容".encode("utf-8"), base=sb.dest)
            st, d = sb.api("/api/invoice/scan", {})
            self.assertEqual(d["found"], 0)

    def test_sandbox_isolated(self):
        """真实 INVOICE_PATH 不被测试污染：沙箱内 INVOICE_PATH 指向临时目录。"""
        with Sandbox() as sb:
            self.assertTrue(sb.state in m.INVOICE_PATH)
        self.assertTrue(os.path.isabs(m.INVOICE_PATH))


if __name__ == "__main__":
    unittest.main(verbosity=2)
