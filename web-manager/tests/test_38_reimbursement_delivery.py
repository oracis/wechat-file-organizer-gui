# -*- coding: utf-8 -*-
"""单元测试：P1-2 报销事项分组 / 附单关联 / A4 打印页 / 多 Sheet 对账表。"""
import io
import os
import sys
import json
import zipfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import invoice as iv  # noqa: E402
import share  # noqa: E402
import wechat_manager as m  # noqa: E402


def rec(path, name="", amount=100.0, number="", date="2026-12-16",
        seller="北京华信公司", doc_type="invoice", confidence=90, **kw):
    r = {
        "path": path, "name": name or os.path.basename(path),
        "amount": amount, "number": number, "date": date,
        "seller": seller, "doc_type": doc_type, "confidence": confidence,
        "needs_review": False, "is_invoice": doc_type == "invoice",
    }
    r.update(kw)
    return r


class TestGroupsPure(unittest.TestCase):
    def test_explicit_group_event_and_auto_fallback(self):
        rows = [
            rec("/a/1.pdf", "1.pdf", 100.0, "12345671", seller="甲公司",
                group="12月上海出差"),
            rec("/a/2.pdf", "2.pdf", 200.0, "12345672", seller="乙公司"),
            rec("/a/3.pdf", "3.pdf", 50.0, "12345673", seller="乙公司",
                date="2026-11-03"),
        ]
        g = iv.reimburse_groups(rows)
        by = {x["name"]: x for x in g}
        self.assertEqual(set(by), {"12月上海出差", "2026-12 · 乙公司",
                                   "2026-11 · 乙公司"})
        self.assertFalse(by["12月上海出差"]["auto"])
        self.assertTrue(by["2026-12 · 乙公司"]["auto"])
        self.assertEqual(by["12月上海出差"]["amount"], 100.0)
        g2 = iv.reimburse_groups(rows, event="年底结算")
        self.assertEqual(len(g2), 1)
        self.assertEqual(g2[0]["name"], "年底结算")
        self.assertEqual(g2[0]["amount"], 350.0)
        self.assertFalse(g2[0]["auto"])

    def test_attachment_manual_and_auto_not_double_counted(self):
        rows = [
            rec("/a/inv.pdf", "发票.pdf", 300.0, "12345678", seller="甲公司"),
            rec("/a/bank.pdf", "回单.pdf", 300.0, "", seller="甲公司",
                doc_type="receipt"),
            rec("/a/plan.pdf", "行程单.pdf", 0.0, "", seller="甲公司",
                doc_type="reimbursement", attach_to="/a/inv.pdf"),
        ]
        g = iv.reimburse_groups(rows, event="差旅")
        self.assertEqual(len(g), 1)
        group = g[0]
        self.assertEqual(group["amount"], 300.0, "附单金额不得重复计入合计")
        self.assertEqual(group["attachment_amount"], 300.0)
        self.assertEqual(group["attachment_count"], 2)
        by = {x["path"]: x for x in group["items"]}
        self.assertEqual(by["/a/inv.pdf"]["role"], "primary")
        self.assertEqual(by["/a/bank.pdf"]["role"], "attachment")
        self.assertEqual(by["/a/bank.pdf"]["attached_to"], "/a/inv.pdf")
        self.assertEqual(by["/a/plan.pdf"]["attach_reason"], "手动关联")
        self.assertEqual(by["/a/plan.pdf"]["attached_to"], "/a/inv.pdf")

    def test_invalid_attach_target_does_not_create_attachment(self):
        rows = [rec("/a/inv.pdf", "发票.pdf", 100.0, "12345678",
                    attach_to="/a/outside.pdf")]
        g = iv.reimburse_groups(rows)
        self.assertEqual(g[0]["items"][0]["role"], "primary")
        self.assertEqual(g[0]["items"][0]["attached_to"], "")


class TestDeliveryArtifacts(unittest.TestCase):
    def test_print_html_a4_offline_and_escaped(self):
        rows = [
            rec("/a/inv.pdf", "<img src=x onerror=alert(1)>.pdf", 100.0,
                "12345671", group="出差"),
            rec("/a/bank.pdf", "回单.pdf", 100.0, "", doc_type="receipt",
                group="出差"),
        ]
        html = iv.to_print_html(rows, title="报销事项汇总")
        self.assertIn("@page{size:A4 portrait", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)
        self.assertNotIn("<img src=x", html)
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertIn("报销人签字", html)
        self.assertIn("附单→", html)
        self.assertIn("¥100.00", html)
        self.assertNotIn("¥200.00", html, "附单金额不得重复计入事项合计")

    def test_xlsx_structure_xml_and_formula_injection(self):
        rows = [
            rec("/a/inv.pdf", "=HYPERLINK(\"http://evil\")", 100.0,
                "12345671", seller="=CMD|\"/c calc\"!A1", group="出差"),
            rec("/a/bank.pdf", "回单.pdf", 100.0, "", doc_type="receipt",
                group="出差"),
            rec("/a/inv2.pdf", "另一张.pdf", 100.0, "12345671",
                seller="甲公司", group="出差"),
        ]
        data = iv.to_xlsx(rows)
        self.assertTrue(data.startswith(b"PK"))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            self.assertIn("[Content_Types].xml", names)
            self.assertIn("xl/workbook.xml", names)
            self.assertIn("xl/styles.xml", names)
            sheets = sorted(n for n in names if n.startswith("xl/worksheets/sheet"))
            self.assertEqual(len(sheets), 4)
            for part in names:
                ET.fromstring(z.read(part))
            wb = z.read("xl/workbook.xml").decode("utf-8")
            for label in ("事项汇总", "单据明细", "按月汇总", "查重提示"):
                self.assertIn('name="%s"' % label, wb)
            s2 = z.read("xl/worksheets/sheet2.xml").decode("utf-8")
            self.assertIn("&apos;=HYPERLINK", s2)
            self.assertIn("&apos;=CMD", s2)
            self.assertIn("state=\"frozen\"", s2)
            s1 = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
            self.assertIn("<v>100.00</v>", s1, "金额列应写数值类型")
            self.assertIn("附单金额(元，不重复计入)", z.read(
                "xl/worksheets/sheet1.xml").decode("utf-8"))


class TestPackAndApi(unittest.TestCase):
    def _seed(self, sb, items):
        for x in items:
            sb.mkfile(os.path.basename(x["path"]), ("内容-" + x["name"]).encode("utf-8"),
                      base=sb.dest)
        return m.save_invoices(items)

    def test_pack_default_includes_delivery_files_and_event(self):
        with Sandbox() as sb:
            p1 = os.path.join(sb.dest, "inv.pdf")
            p2 = os.path.join(sb.dest, "bank.pdf")
            self._seed(sb, [
                rec(p1, "inv.pdf", 100.0, "12345671", seller="甲公司"),
                rec(p2, "bank.pdf", 100.0, "", seller="甲公司", doc_type="receipt"),
            ])
            r = m.invoice_pack(title="12月报销", event="上海出差")
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["event"], "上海出差")
            self.assertEqual(r["group_count"], 1)
            self.assertTrue(r["print_html"])
            self.assertTrue(r["xlsx"])
            with zipfile.ZipFile(r["path"]) as z:
                names = z.namelist()
                self.assertIn("报销台账.csv", names)
                self.assertIn("报销事项汇总打印页.html", names)
                self.assertIn("报销对账表.xlsx", names)
                html = z.read("报销事项汇总打印页.html").decode("utf-8")
                self.assertIn("上海出差", html)
                self.assertIn("附单→", html)
                xdata = z.read("报销对账表.xlsx")
                with zipfile.ZipFile(io.BytesIO(xdata)) as xz:
                    self.assertEqual(len([n for n in xz.namelist()
                                          if n.startswith("xl/worksheets/")]), 4)
            # 关闭开关后不附带交付文件（仅原件 + CSV）
            r2 = m.invoice_pack(title="12月报销", include_print_html=False,
                                include_xlsx=False)
            self.assertTrue(r2["ok"], r2)
            with zipfile.ZipFile(r2["path"]) as z:
                self.assertNotIn("报销事项汇总打印页.html", z.namelist())
                self.assertNotIn("报销对账表.xlsx", z.namelist())

    @unittest.skipUnless(share.can_encrypt(), "需要 pyzipper 才能验证 AES 加密包")
    def test_pack_encrypted_includes_delivery_files(self):
        import pyzipper
        with Sandbox() as sb:
            p = os.path.join(sb.dest, "a.pdf")
            self._seed(sb, [rec(p, "a.pdf", 100.0, "12345671", group="出差")])
            r = m.invoice_pack(password="secret123")
            self.assertTrue(r["ok"], r)
            self.assertTrue(r["encrypted"])
            with self.assertRaises(RuntimeError):
                zipfile.ZipFile(r["path"]).read("报销事项汇总打印页.html")
            with pyzipper.AESZipFile(r["path"]) as z:
                z.setpassword(b"secret123")
                self.assertIn("出差", z.read("报销事项汇总打印页.html").decode("utf-8"))
                self.assertTrue(z.read("报销对账表.xlsx").startswith(b"PK"))

    def test_status_can_set_group_and_attach_without_changing_status(self):
        with Sandbox() as sb:
            p1 = os.path.join(sb.dest, "inv.pdf")
            p2 = os.path.join(sb.dest, "bank.pdf")
            self._seed(sb, [
                rec(p1, "inv.pdf", 100.0, "12345671", status="pending"),
                rec(p2, "bank.pdf", 100.0, "", doc_type="receipt", status="pending"),
            ])
            r = m.invoice_status([p1], "", group="出差报销")
            self.assertTrue(r["ok"], r)
            r2 = m.invoice_status([p2], "", attach_to=p1)
            self.assertTrue(r2["ok"], r2)
            by = {x["path"]: x for x in m.load_invoices()}
            self.assertEqual(by[p1]["group"], "出差报销")
            self.assertEqual(by[p1]["status"], "pending")
            self.assertEqual(by[p2]["attach_to"], p1)
            # 清空 group / attach_to
            m.invoice_status([p1], "", group="")
            m.invoice_status([p2], "", attach_to="")
            by = {x["path"]: x for x in m.load_invoices()}
            self.assertNotIn("group", by[p1])
            self.assertNotIn("attach_to", by[p2])

    def test_status_and_pack_api_support_new_fields(self):
        with Sandbox() as sb:
            sb.start_server()
            p1 = os.path.join(sb.dest, "a.pdf")
            sb.mkfile("a.pdf", b"a", base=sb.dest)
            m.save_invoices([rec(p1, "a.pdf", 106.0, "24312000000012345678")])
            st, d = sb.api("/api/invoice/status", {"path": p1, "group": "项目A"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            st, d = sb.api("/api/invoice/pack", {"event": "项目A", "title": "对账"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            self.assertEqual(d["event"], "项目A")
            with zipfile.ZipFile(d["path"]) as z:
                self.assertIn("报销事项汇总打印页.html", z.namelist())
                self.assertIn("报销对账表.xlsx", z.namelist())


if __name__ == "__main__":
    unittest.main(verbosity=2)
