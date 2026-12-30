# -*- coding: utf-8 -*-
"""P2-3 检索即报销：内容检索结果关联台账、勾选与一键报销包闭环回归。"""
import io
import os
import sys
import zipfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import web_app_v2  # noqa: E402
import web_ui  # noqa: E402
import wechat_manager as m  # noqa: E402


def rec(path, name="", amount=100.0, seller="甲公司", doc_type="invoice", **kw):
    r = {
        "path": path, "name": name or os.path.basename(path),
        "amount": amount, "number": "",
        "date": "2026-12-16", "seller": seller, "doc_type": doc_type,
        "confidence": 90, "needs_review": False,
        "is_invoice": doc_type == "invoice",
    }
    r.update(kw)
    return r


class TestSearchToReimburse(unittest.TestCase):
    def _seed(self, sb, files, items):
        for name, text in files:
            sb.mkfile(name, text.encode("utf-8"), base=sb.dest)
        m.save_index({os.path.join(sb.dest, name): {
            "mtime": 1.0, "size": len(text.encode("utf-8")),
            "name": name, "cat": "documents", "text": text,
            "source": "text", "ts": 1.0} for name, text in files})
        return m.save_invoices(items)

    def test_search_links_ledger_and_groups_amount(self):
        with Sandbox() as sb:
            p1 = os.path.join(sb.dest, "inv.pdf")
            p2 = os.path.join(sb.dest, "bank.pdf")
            self._seed(sb, [("inv.pdf", "差旅 北京 发票 100"),
                            ("bank.pdf", "差旅 回单 100")], [
                rec(p1, "inv.pdf", 100.0, number="12345671", group="12月出差"),
                rec(p2, "bank.pdf", 100.0, doc_type="receipt", group="12月出差"),
            ])
            d = m.search_reimbursable("差旅")
            self.assertEqual(d["count"], 2)
            by = {x["path"]: x for x in d["results"]}
            self.assertTrue(by[p1]["invoice"]["eligible"])
            self.assertTrue(by[p2]["invoice"]["eligible"])
            self.assertEqual(by[p1]["invoice"]["amount"], 100.0)
            self.assertEqual(by[p1]["invoice"]["group"], "12月出差")
            r = d["reimbursable"]
            self.assertEqual(set(r["paths"]), {p1, p2})
            self.assertEqual(r["count"], 2)
            self.assertEqual(r["amount"], 100.0, "附单金额不得重复计入")
            self.assertEqual(r["attachment_amount"], 100.0)
            self.assertEqual(len(r["groups"]), 1)
            self.assertEqual(r["groups"][0]["name"], "12月出差")
            self.assertEqual(set(r["groups"][0]["paths"]), {p1, p2})
            # 勾选项与事项/主附单角色对齐 reimburse_groups，供前端准确汇总与按事项勾选
            self.assertEqual(by[p1]["invoice"]["group_name"], "12月出差")
            self.assertEqual(by[p1]["invoice"]["role"], "primary")
            self.assertEqual(by[p2]["invoice"]["group_name"], "12月出差")
            self.assertEqual(by[p2]["invoice"]["role"], "attachment")

    def test_excludes_submitted_duplicate_undone_and_external(self):
        with Sandbox() as sb:
            p_ok = os.path.join(sb.dest, "ok.pdf")
            p_done = os.path.join(sb.dest, "done.pdf")
            p_dup = os.path.join(sb.dest, "dup.pdf")
            p_undone = os.path.join(sb.dest, "undone.pdf")
            files = [("ok.pdf", "报销 关键词 OK"), ("done.pdf", "报销 关键词 DONE"),
                     ("dup.pdf", "报销 关键词 DUP"), ("undone.pdf", "报销 关键词 UNDONE")]
            self._seed(sb, files, [
                rec(p_ok, "ok.pdf", 50.0, number="12345671"),
                rec(p_done, "done.pdf", 60.0, number="12345672", status="submitted"),
                rec(p_dup, "dup.pdf", 70.0, number="12345672"),
                rec(p_undone, "undone.pdf", 80.0, number="12345673", undone=True),
            ])
            d = m.search_reimbursable("报销")
            self.assertEqual(d["count"], 4)
            by = {x["path"]: x for x in d["results"]}
            self.assertTrue(by[p_ok]["invoice"]["eligible"])
            for p in (p_done, p_dup):
                self.assertFalse(by[p]["invoice"]["eligible"])
            self.assertIsNone(by[p_undone]["invoice"], "已撤销归档的记录不关联台账")
            self.assertEqual(d["reimbursable"]["paths"], [p_ok])
            self.assertEqual(d["reimbursable"]["amount"], 50.0)

    def test_rechecks_input_authorization(self):
        with Sandbox() as sb:
            p = os.path.join(sb.dest, "a.pdf")
            self._seed(sb, [("a.pdf", "专属关键词 123")], [rec(p, "a.pdf", 88.0)])
            self.assertEqual(m.search_reimbursable("专属关键词")["count"], 1)
            with mock.patch.object(m, "_guard_input", return_value=(False, "denied")):
                d = m.search_reimbursable("专属关键词")
            self.assertEqual(d["count"], 0)
            self.assertEqual(d["reimbursable"]["paths"], [])

    def test_http_search_and_pack_from_picked_paths(self):
        with Sandbox() as sb:
            sb.start_server()
            p1 = os.path.join(sb.dest, "inv.pdf")
            p2 = os.path.join(sb.dest, "bank.pdf")
            self._seed(sb, [("inv.pdf", "项目A 发票"), ("bank.pdf", "项目A 回单")], [
                rec(p1, "inv.pdf", 120.0, number="12345671", group="项目A"),
                rec(p2, "bank.pdf", 120.0, doc_type="receipt", group="项目A"),
            ])
            st, d = sb.api("/api/content/search?q=" + "项目A")
            self.assertEqual(st, 200)
            self.assertEqual(d["count"], 2)
            self.assertEqual(d["reimbursable"]["amount"], 120.0)
            picked = d["reimbursable"]["paths"]
            st, pack = sb.api("/api/invoice/pack", {"paths": picked, "event": "项目A"})
            self.assertEqual(st, 200)
            self.assertTrue(pack["ok"], pack)
            with zipfile.ZipFile(pack["path"]) as z:
                names = z.namelist()
                self.assertIn("报销台账.csv", names)
                self.assertIn("报销事项汇总打印页.html", names)
                self.assertIn("报销对账表.xlsx", names)
                self.assertIn("项目A", z.read("报销事项汇总打印页.html").decode("utf-8"))
                with zipfile.ZipFile(io.BytesIO(z.read("报销对账表.xlsx"))) as xz:
                    self.assertEqual(len([n for n in xz.namelist()
                                          if n.startswith("xl/worksheets/")]), 4)

    def test_checklist_export_html_and_csv_for_picked_paths(self):
        with Sandbox() as sb:
            p1 = os.path.join(sb.dest, "inv.pdf")
            p2 = os.path.join(sb.dest, "bank.pdf")
            p3 = os.path.join(sb.dest, "other.pdf")
            self._seed(sb, [("inv.pdf", "清单测试 发票"),
                            ("bank.pdf", "清单测试 回单"),
                            ("other.pdf", "清单测试 另一事项")], [
                rec(p1, "inv.pdf", 100.0, number="12345671", group="12月出差"),
                rec(p2, "bank.pdf", 100.0, doc_type="receipt", group="12月出差"),
                rec(p3, "other.pdf", 40.0, number="12345672", seller="乙公司"),
            ])
            html = m.reimburse_checklist([p1, p2], event="出差汇总")
            self.assertTrue(html["ok"], html)
            self.assertEqual(html["count"], 2)
            self.assertEqual(html["amount"], 100.0, "附单金额不得重复计入")
            self.assertEqual(html["attachment_amount"], 100.0)
            self.assertEqual(html["format"], "html")
            self.assertTrue(html["filename"].endswith(".html"))
            self.assertIn("出差汇总", html["content"])
            self.assertIn("报销人签字", html["content"])
            self.assertNotIn("other.pdf", html["content"])
            csv = m.reimburse_checklist([p1, p3], fmt="csv")
            self.assertTrue(csv["ok"], csv)
            self.assertEqual(csv["count"], 2)
            self.assertEqual(csv["format"], "csv")
            self.assertTrue(csv["filename"].endswith(".csv"))
            self.assertIn("inv.pdf", csv["content"])
            self.assertIn("other.pdf", csv["content"])
            self.assertNotIn("bank.pdf", csv["content"])

    def test_checklist_security_gate(self):
        with Sandbox() as sb:
            p = os.path.join(sb.dest, "inv.pdf")
            self._seed(sb, [("inv.pdf", "守卫测试 发票")], [rec(p, "inv.pdf", 88.0)])
            for bad in ([], "", [os.path.join(sb.home, "outside.pdf")], [p + ".missing"]):
                r = m.reimburse_checklist(bad)
                self.assertFalse(r["ok"], bad)
            r = m.reimburse_checklist([p], fmt="xlsx")
            self.assertFalse(r["ok"])
            with mock.patch.object(m, "_guard_input", return_value=(False, "denied")):
                r = m.reimburse_checklist([p])
            self.assertFalse(r["ok"])

    def test_http_checklist_download(self):
        with Sandbox() as sb:
            sb.start_server()
            p1 = os.path.join(sb.dest, "inv.pdf")
            p2 = os.path.join(sb.dest, "bank.pdf")
            self._seed(sb, [("inv.pdf", "下载测试 发票"), ("bank.pdf", "下载测试 回单")], [
                rec(p1, "inv.pdf", 120.0, number="12345671", group="项目A"),
                rec(p2, "bank.pdf", 120.0, doc_type="receipt", group="项目A"),
            ])
            st, hdr, body = sb.http("/api/invoice/checklist",
                                    {"paths": [p1, p2], "format": "html"})
            self.assertEqual(st, 200)
            self.assertIn("text/html", hdr.get("Content-Type"))
            self.assertIn("attachment;", hdr.get("Content-Disposition"))
            self.assertIn("reimburse-checklist-", hdr.get("Content-Disposition"))
            self.assertEqual(hdr.get("X-Content-Type-Options"), "nosniff")
            text = body.decode("utf-8")
            self.assertIn("项目A", text)
            self.assertIn("报销人签字", text)
            st, d = sb.api("/api/invoice/checklist", {"paths": [], "format": "html"})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])

    def test_ui_wires_search_selection_to_pack(self):
        h = web_ui.HTML
        for token in ('id="ccpack"', 'id="ccexport"', 'id="ccsum"',
                      'id="cchdr"', 'id="ccgroups"', 'data-i18n="v2.cc_groups"'):
            self.assertIn(token, h)
        js = web_app_v2.JS_V2
        for token in ("data-cc=", "data-ccg=", "CSEL", "CCPACK", "ccPicked",
                      "ccSelStats", "renderCC", "downloadPostAPI", "/api/invoice/checklist",
                      "v2.cc_from_search", "v2.cc_sel_sum", "v2.cc_export_done"):
            self.assertIn(token, js)
        for key in ("v2.cc_pack", "v2.cc_export", "v2.cc_sum", "v2.cc_sel_sum",
                    "v2.cc_all_sum", "v2.cc_groups", "v2.cc_pick_first",
                    "v2.cc_export_done", "v2.cc_bad_fmt",
                    "v2.cc_from_search", "v2.cc_no_eligible"):
            self.assertIn(key, m.V2_STRINGS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
