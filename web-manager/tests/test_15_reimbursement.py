# -*- coding: utf-8 -*-
"""单元测试：v2.10 发票台账（查重/汇总/状态）与一键报销包。"""
import os
import sys
import csv
import io
import json
import zipfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import invoice as iv  # noqa: E402
import share  # noqa: E402
import wechat_manager as m  # noqa: E402


def rec(path, name="", amount=100.0, number="", date="2026-12-16",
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


def csv_rows(text):
    return list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))


class TestLedgerPure(unittest.TestCase):
    def test_dedup_by_invoice_number(self):
        rows = [
            rec("/a/low.pdf", "低置信.pdf", 106.0, "24312000000012345678", confidence=60),
            rec("/a/high.pdf", "正本.pdf", 106.0, "24312000000012345678", confidence=95),
            rec("/a/other.pdf", "另一张.pdf", 50.0, "24312000000099999999"),
        ]
        d = iv.ledger(rows)
        self.assertEqual(d["count"], 3)
        self.assertEqual(d["dup_count"], 1)
        self.assertEqual(d["dup_waste"], 106.0)
        self.assertEqual(d["total_amount"], 156.0)
        self.assertEqual(d["reimbursable_count"], 2)
        self.assertEqual(d["reimbursable_amount"], 156.0)
        by = {x["path"]: x for x in d["items"]}
        self.assertEqual(by["/a/high.pdf"]["dup_of"], "")
        self.assertEqual(by["/a/low.pdf"]["dup_of"], "/a/high.pdf")
        self.assertEqual(len(d["duplicates"]), 1)
        self.assertEqual(d["duplicates"][0]["number"], "24312000000012345678")

    def test_summary_by_month_seller_status(self):
        rows = [
            rec("/a/1.pdf", amount=100.0, date="2026-12-01",
                number="12345678", seller="甲公司", status="pending"),
            rec("/a/2.pdf", amount=200.0, date="2026-12-16",
                number="87654321", seller="甲公司", status="submitted"),
            rec("/a/3.pdf", amount=50.0, date="2026-11-03",
                number="11111111", seller="乙公司", status="excluded"),
            rec("/a/4.pdf", amount=None, date="2026-11-04",
                number="22222222", seller="丙公司", needs_review=True),
        ]
        d = iv.ledger(rows)
        self.assertEqual(d["total_amount"], 300.0)
        self.assertEqual(d["reimbursable_amount"], 100.0)
        self.assertEqual(d["reimbursable_count"], 1)
        self.assertEqual(d["review_count"], 1)
        self.assertEqual({x["month"]: x["amount"] for x in d["by_month"]},
                         {"2026-12": 300.0, "2026-11": 0.0})
        self.assertEqual(d["by_seller"][0],
                         {"seller": "甲公司", "count": 2, "amount": 300.0})
        self.assertEqual(d["by_status"]["excluded"], {"count": 1, "amount": 0.0})
        self.assertEqual(d["by_status"]["submitted"], {"count": 1, "amount": 200.0})

    def test_short_or_missing_number_not_deduped(self):
        rows = [rec("/a/1.pdf", amount=10.0, number=""),
                rec("/a/2.pdf", amount=10.0, number="123")]
        d = iv.ledger(rows)
        self.assertEqual(d["dup_count"], 0)
        self.assertEqual(d["duplicates"], [])
        self.assertEqual(d["total_amount"], 20.0)

    def test_fullwidth_number_normalized(self):
        rows = [rec("/a/1.pdf", amount=10.0, number="２４３１２０００００００１２３４５６７８"),
                rec("/a/2.pdf", amount=10.0, number="24312000000012345678")]
        self.assertEqual(iv.ledger(rows)["dup_count"], 1)

    def test_ledger_csv_bom_status_dup_and_formula_safe(self):
        rows = [rec("/a/1.pdf", amount=100.0, number="24312000000012345678",
                    seller="=HYPERLINK(\"http://evil\")"),
                rec("/a/2.pdf", amount=100.0, number="24312000000012345678")]
        text = iv.to_ledger_csv(rows)
        self.assertTrue(text.startswith("\ufeff"))
        table = csv_rows(text)
        self.assertEqual(table[0][0], "文件名")
        self.assertIn("状态", table[0])
        self.assertIn("查重", table[0])
        self.assertEqual(table[1][8], "待报销")
        self.assertEqual(table[2][9], "重复")
        self.assertTrue(table[1][5].startswith("'="))

    def test_pack_basename_sanitizes(self):
        self.assertEqual(iv.pack_basename("../../报销:包", "2026-12"), "报销包-2026-12")
        self.assertEqual(iv.pack_basename("", ""), "报销包")


class TestShareExtras(unittest.TestCase):
    def test_build_zip_includes_extras(self):
        with Sandbox() as sb:
            p = sb.mkfile("发票.pdf", b"%PDF-1.4", base=sb.dest)
            out = os.path.join(sb.tmp, "pack.zip")
            r = share.build_zip([p], out, extras=[("报销台账.csv", "a,b\n1,2\n")])
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["extras"][0]["arc"], "报销台账.csv")
            with zipfile.ZipFile(out) as z:
                self.assertEqual(set(z.namelist()), {"发票.pdf", "报销台账.csv"})
                self.assertIn("a,b", z.read("报销台账.csv").decode("utf-8"))


class TestReimbursementBackend(unittest.TestCase):
    def _seed(self, sb, items):
        for x in items:
            sb.mkfile(os.path.basename(x["path"]), ("内容-" + x["name"]).encode("utf-8"),
                      base=sb.dest)
        return m.save_invoices(items)

    def test_status_update_persists_and_rejects_invalid(self):
        with Sandbox() as sb:
            p = os.path.join(sb.dest, "f1.pdf")
            self._seed(sb, [rec(p, "f1.pdf", 100.0, "24312000000012345678")])
            bad = m.invoice_status([p], "unknown")
            self.assertFalse(bad["ok"])
            r = m.invoice_status([p], "reimbursed", note="已打款")
            self.assertTrue(r["ok"])
            self.assertEqual(r["n"], 1)
            got = m.load_invoices()[0]
            self.assertEqual(got["status"], "reimbursed")
            self.assertEqual(got["note"], "已打款")
            self.assertEqual(m.invoice_ledger()["by_status"]["reimbursed"]["amount"], 100.0)

    def test_pack_auto_selects_pending_writes_ledger_csv_and_history(self):
        with Sandbox() as sb:
            p1 = os.path.join(sb.dest, "f1.pdf")
            p2 = os.path.join(sb.dest, "f2.pdf")
            self._seed(sb, [
                rec(p1, "f1.pdf", 100.0, "24312000000012345678", date="2026-12-01"),
                rec(p2, "f2.pdf", 50.0, "24312000000012345678", date="2026-12-16"),
                rec(os.path.join(sb.dest, "f3.pdf"), "f3.pdf", 80.0,
                    "24312000000099999999", status="reimbursed"),
            ])
            r = m.invoice_pack(title="12月报销")
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["n"], 1)
            self.assertTrue(r["csv"])
            self.assertFalse(r["encrypted"])
            self.assertTrue(os.path.isfile(r["path"]))
            with zipfile.ZipFile(r["path"]) as z:
                names = z.namelist()
                self.assertIn("报销台账.csv", names)
                self.assertTrue(any(n.startswith("发票/2026-12/") for n in names))
                rows = csv_rows(z.read("报销台账.csv").decode("utf-8"))
                self.assertEqual(len(rows), 2)
                self.assertIn("100.0", rows[1][1])
            with open(m.SHARE_HISTORY, encoding="utf-8") as f:
                hist = json.load(f)
            self.assertEqual(hist[-1]["kind"], "reimbursement")

    def test_pack_by_month_and_mark_submitted(self):
        with Sandbox() as sb:
            p1 = os.path.join(sb.dest, "dec.pdf")
            p2 = os.path.join(sb.dest, "nov.pdf")
            self._seed(sb, [
                rec(p1, "dec.pdf", 100.0, "12345671", date="2026-12-01"),
                rec(p2, "nov.pdf", 200.0, "12345672", date="2026-11-01"),
            ])
            r = m.invoice_pack(month="2026-11", mark_submitted=True)
            self.assertTrue(r["ok"], r)
            with zipfile.ZipFile(r["path"]) as z:
                self.assertFalse(any("dec.pdf" in n for n in z.namelist()))
                self.assertTrue(any("nov.pdf" in n for n in z.namelist()))
            self.assertEqual(r["marked"], 1)
            got = {x["name"]: x.get("status", "pending") for x in m.load_invoices()}
            self.assertEqual(got, {"dec.pdf": "pending", "nov.pdf": "submitted"})

    def test_pack_selected_paths_only(self):
        with Sandbox() as sb:
            p1 = os.path.join(sb.dest, "a.pdf")
            p2 = os.path.join(sb.dest, "b.pdf")
            self._seed(sb, [
                rec(p1, "a.pdf", 100.0, "12345671", status="reimbursed"),
                rec(p2, "b.pdf", 200.0, "12345672"),
            ])
            r = m.invoice_pack(paths=[p1], include_csv=False,
                               include_print_html=False, include_xlsx=False,
                               include_print_pdf=False)
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["n"], 1)
            with zipfile.ZipFile(r["path"]) as z:
                self.assertEqual(z.namelist(), ["发票/2026-12/a.pdf"])
            r2 = m.invoice_pack(paths=[p1], include_csv=False,
                                include_print_pdf=False)
            self.assertTrue(r2["ok"], r2)
            with zipfile.ZipFile(r2["path"]) as z:
                self.assertIn("报销事项汇总打印页.html", z.namelist())
                self.assertIn("报销对账表.xlsx", z.namelist())

    def test_pack_rejects_source_and_unlisted_files(self):
        with Sandbox() as sb:
            src = sb.mkfile("from-wechat.pdf", b"src", base=sb.src)
            other = sb.mkfile("not-in-ledger.pdf", b"other", base=sb.dest)
            r = m.invoice_pack(paths=[src, other])
            self.assertFalse(r["ok"])
            self.assertEqual(r["n"], 0)
            m.save_invoices([rec(src, "from-wechat.pdf", 10.0, "12345671")])
            r2 = m.invoice_pack(paths=[src])
            self.assertFalse(r2["ok"], "微信源目录文件绝不能进报销包")

    def test_pack_password_validation(self):
        with Sandbox() as sb:
            p = os.path.join(sb.dest, "a.pdf")
            self._seed(sb, [rec(p, "a.pdf", 100.0, "12345671")])
            self.assertFalse(m.invoice_pack(password="123")["ok"])
            if not share.can_encrypt():
                r = m.invoice_pack(password="secret123")
                self.assertFalse(r["ok"])
                self.assertEqual(r.get("warning_code"), "need_pyzipper")

    @unittest.skipUnless(share.can_encrypt(), "需要 pyzipper 才能验证 AES 加密包")
    def test_pack_encrypted_aes_and_csv_readable_with_password(self):
        import pyzipper
        with Sandbox() as sb:
            p = os.path.join(sb.dest, "a.pdf")
            self._seed(sb, [rec(p, "a.pdf", 100.0, "12345671",
                                seller="=CMD|\"/c calc\"!A1")])
            r = m.invoice_pack(password="secret123")
            self.assertTrue(r["ok"], r)
            self.assertTrue(r["encrypted"])
            with self.assertRaises(RuntimeError):
                zipfile.ZipFile(r["path"]).read("报销台账.csv")
            with pyzipper.AESZipFile(r["path"]) as z:
                z.setpassword(b"secret123")
                text = z.read("报销台账.csv").decode("utf-8")
                self.assertTrue(text.startswith("\ufeff"))
                self.assertIn("'=CMD", text)


class TestReimbursementApi(unittest.TestCase):
    def test_ledger_and_csv_endpoints(self):
        with Sandbox() as sb:
            sb.start_server()
            p = os.path.join(sb.dest, "a.pdf")
            sb.mkfile(os.path.basename(p), b"data", base=sb.dest)
            m.save_invoices([rec(p, "a.pdf", 106.0, "24312000000012345678")])
            st, d = sb.api("/api/invoice/ledger")
            self.assertEqual(st, 200)
            self.assertEqual(d["total_amount"], 106.0)
            self.assertEqual(d["reimbursable_count"], 1)
            st, hd, body = sb.http("/api/invoice/ledger.csv")
            self.assertEqual(st, 200)
            self.assertIn("text/csv", hd.get("Content-Type", ""))
            self.assertTrue(body.startswith(b"\xef\xbb\xbf"))
            self.assertIn("状态".encode("utf-8"), body)

    def test_status_and_pack_endpoints(self):
        with Sandbox() as sb:
            sb.start_server()
            p1 = os.path.join(sb.dest, "a.pdf")
            p2 = os.path.join(sb.dest, "b.pdf")
            sb.mkfile("a.pdf", b"a", base=sb.dest)
            sb.mkfile("b.pdf", b"b", base=sb.dest)
            m.save_invoices([
                rec(p1, "a.pdf", 106.0, "24312000000012345678", date="2026-12-01"),
                rec(p2, "b.pdf", 50.0, "24312000000099999999", date="2026-11-01"),
            ])
            st, d = sb.api("/api/invoice/status", {"path": p2, "status": "excluded"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            st, d = sb.api("/api/invoice/pack", {"month": "2026-12", "title": "12月"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            self.assertEqual(d["n"], 1)
            self.assertIn("报销台账.csv",
                          zipfile.ZipFile(d["path"]).namelist())

    def test_endpoints_require_session_token(self):
        with Sandbox() as sb:
            sb.start_server()
            st, _hd, _body = sb.http("/api/invoice/ledger",
                                     headers={"X-Session-Token": "wrong"})
            self.assertEqual(st, 401)


if __name__ == "__main__":
    unittest.main(verbosity=2)
