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

# 带明细行的标准发票：明细「金额 ¥100.00」出现在「价税合计 ￥106.00」之前
ITEMIZED = """增值税电子普通发票
发票代码：011002000611
发票号码：12345678
开票日期：2026年12月16日
购买方名称：北京某某科技有限公司
销售方名称：上海某某服务有限公司
项目名称 规格 单位 数量 单价 金额 税率 税额
*技术服务* 1 100.00 金额 ¥100.00 税率 6% 税额 ¥6.00
价税合计（大写）壹佰零陆元整 （小写）￥106.00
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

    def test_amount_prefers_total_over_line_item(self):
        # 回归：明细行「金额 ¥100.00」在价税合计之前，曾误取 100 并导致大小写冲突
        r = iv.analyze(ITEMIZED, "发票.pdf")
        self.assertEqual(r["amount"], 106.0)
        self.assertEqual(r["amount_lower"], 106.0)
        self.assertEqual(r["amount_upper"], 106.0)
        self.assertIs(r["amount_consistent"], True)
        self.assertFalse(r["needs_review"])
        self.assertNotIn("amount_mismatch", r["warnings"])
        self.assertIn("106.00", r["amount_raw"])

    def test_lower_amount_integer_and_one_decimal(self):
        cases = {
            "价税合计 ￥106": 106.0,
            "小写 106.5": 106.5,
            "价税合计（小写）¥1,234.5": 1234.5,
            "价税合计: 2000": 2000.0,
        }
        for s, want in cases.items():
            with self.subTest(s=s):
                val, _raw = iv._extract_amount_lower(s)
                self.assertEqual(val, want)

    def test_amount_prefers_currency_over_plain_label_without_total(self):
        t = "项目 *服务* 金额 ¥100.00\n合计 ￥106.00"
        val, _ = iv._extract_amount_lower(iv.normalize_text(t))
        self.assertEqual(val, 106.0)

    def test_detail_tax_inclusive_label_does_not_beat_total(self):
        # 明细行含「含税金额 / 含税价」且排在前面时，仍须取后面的价税合计
        for label in ("含税金额", "含税价"):
            with self.subTest(label=label):
                t = ("电子发票（普通发票）\n"
                     "*信息技术服务* %s ¥100.00\n"
                     "价税合计（大写）壹佰零陆元整 （小写）¥106.00\n" % label)
                r = iv.analyze(t, "发票.pdf")
                self.assertEqual(r["amount"], 106.0)
                self.assertEqual(r["amount_lower"], 106.0)
                self.assertIs(r["amount_consistent"], True)
                self.assertNotIn("amount_mismatch", r["warnings"])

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

    def test_to_csv_escapes_formula_injection(self):
        r = {
            "name": "=HYPERLINK(\"http://evil\")", "is_invoice": True,
            "amount": 10.5, "date": "+2026-01-01", "number": "@SUM(A1:A2)",
            "code": "-1+1", "seller": "  =cmd|' /C calc'!A0", "buyer": "正常公司",
            "type": "电子发票", "confidence": 0.9, "needs_review": False,
            "suggest_dir": "财务/发票/2026-01", "source": "pdf",
            "path": "C:/a/发票.pdf",
        }
        text = iv.to_csv([r])
        rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
        row = rows[1]
        self.assertEqual(row[0], "'" + r["name"])
        self.assertEqual(row[2], "10.5")              # 数值金额不转义
        self.assertEqual(row[3], "'" + r["date"])
        self.assertEqual(row[4], "'" + r["number"])
        self.assertEqual(row[5], "'" + r["code"])
        self.assertEqual(row[6], "'" + r["seller"])
        self.assertEqual(row[7], "正常公司")
        self.assertEqual(row[13], "C:/a/发票.pdf")
        # 所有文本单元格都不以公式起始字符开头
        for cell in row:
            self.assertNotIn(cell[:1], ("=", "+", "-", "@", "\t", "\r"),
                             "CSV 单元格存在公式注入风险: %r" % cell)

    def test_scan_files(self):
        recs = iv.scan_files(
            ["/fake/a.pdf", "/fake/b.jpg"],
            lambda p: (SAMPLE if p.endswith(".pdf") else "无关文本", "pdf"),
        )
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["name"], "a.pdf")
        self.assertEqual(recs[0]["amount"], 15000.0)
        self.assertEqual(recs[0]["source"], "pdf")

    def test_scan_files_limit_and_stats(self):
        stats = {}
        recs = iv.scan_files(
            ["/fake/%d.pdf" % i for i in range(5)] + ["/fake/0.pdf"],
            lambda p: (SAMPLE, "pdf"), limit=2, stats=stats)
        self.assertEqual(len(recs), 2)
        self.assertEqual(stats, {"total": 5, "processed": 2, "truncated": True})
        stats2 = {}
        iv.scan_files(["/fake/a.pdf"], lambda p: (SAMPLE, "pdf"), limit=2, stats=stats2)
        self.assertEqual(stats2, {"total": 1, "processed": 1, "truncated": False})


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

    def test_rescan_prunes_deleted_files(self):
        with Sandbox() as sb:
            sb.start_server()
            p = sb.mkfile("documents/发票-办公.txt", SAMPLE.encode("utf-8"), base=sb.dest)
            st, d = sb.api("/api/invoice/scan", {})
            self.assertEqual(len(d["items"]), 1)
            self.assertIn("truncated", d)
            self.assertFalse(d["truncated"])
            self.assertEqual(d["total"], 1)
            os.remove(p)
            st, d = sb.api("/api/invoice/scan", {})
            self.assertEqual(d["scanned"], 0)
            self.assertEqual(d["items"], [])
            st, d = sb.api("/api/invoice/list")
            self.assertEqual(d["items"], [])

    def test_scan_reports_truncation(self):
        with Sandbox() as sb:
            sb.start_server()
            for i in range(3):
                sb.mkfile("documents/发票-%d.txt" % i, SAMPLE.encode("utf-8"), base=sb.dest)
            res = m.invoice_scan(limit=2)
            self.assertEqual(res["total"], 3)
            self.assertEqual(res["scanned"], 2)
            self.assertTrue(res["truncated"])
            self.assertEqual(res["found"], 2)

    def test_scan_button_restores_on_request_failure(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "wechat_manager.py")
        with open(path, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("post('/api/invoice/scan',{},function(d){", src)
        self.assertIn("},done);", src)
        self.assertIn("v2.inv_scanned_trunc", src)

    def test_sandbox_isolated(self):
        """真实 INVOICE_PATH 不被测试污染：沙箱内 INVOICE_PATH 指向临时目录。"""
        with Sandbox() as sb:
            self.assertTrue(sb.state in m.INVOICE_PATH)
        self.assertTrue(os.path.isabs(m.INVOICE_PATH))


if __name__ == "__main__":
    unittest.main(verbosity=2)
