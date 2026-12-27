# -*- coding: utf-8 -*-
"""单元测试：v2.11 财务单据类型扩展与一键撤销归档。"""
import csv
import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import invoice as iv  # noqa: E402
import wechat_manager as m  # noqa: E402


INVOICE_TEXT = """电子发票（普通发票）
发票号码：24312000000012345678
开票日期：2026年12月16日
价税合计（大写）壹万伍仟元整（小写）￥15000.00
税额：￥400.00
销售方 名称：北京华信科技有限公司
购买方 名称：某某科技有限责任公司
"""

RECEIPT_TEXT = """中国工商银行电子回单
交易流水号：ICBC20261216000188
付款方：北京华信科技有限公司
收款方：上海星辰贸易有限公司
金额：￥8600.00
交易日期：2026-12-16
"""

CONTRACT_TEXT = """采购合同
合同编号：HT-2026-0088
甲方：北京华信科技有限公司
乙方：上海星辰贸易有限公司
签订日期：2026年12月16日
合同金额：￥120000.00
备注：乙方应按约定开具增值税发票，税率 6%。
"""

STATEMENT_TEXT = """2026年12月对账单
往来单位：上海星辰贸易有限公司
账期：2026-12
结算金额：￥8600.00
"""


def csv_rows(text):
    return list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))


class TestDocTypePure(unittest.TestCase):
    def test_invoice_still_recognized_with_tax_and_biz_key(self):
        r = iv.analyze(INVOICE_TEXT, "电子发票.pdf")
        self.assertEqual(r["doc_type"], "invoice")
        self.assertTrue(r["is_invoice"])
        self.assertEqual(r["amount"], 15000.0)
        self.assertEqual(r["biz_key"], "invoice:24312000000012345678")
        self.assertEqual(r["biz_number"], "24312000000012345678")
        self.assertEqual(r["biz_fields"]["tax"], "400.00")
        self.assertEqual(r["suggest_dir"], "财务/发票/2026-12")
        self.assertFalse(r["needs_review"])

    def test_bank_receipt(self):
        r = iv.analyze(RECEIPT_TEXT, "电子回单.pdf")
        self.assertEqual(r["doc_type"], "receipt")
        self.assertFalse(r["is_invoice"])
        self.assertEqual(r["amount"], 8600.0)
        self.assertEqual(r["date"], "2026-12-16")
        self.assertEqual(r["biz_fields"]["serial"], "ICBC20261216000188")
        self.assertIn("华信", r["biz_fields"]["payer"])
        self.assertIn("星辰", r["biz_fields"]["payee"])
        self.assertTrue(r["biz_key"].startswith("receipt:ICBC20261216000188|8600.0|2026-12-16"))
        self.assertEqual(r["suggest_dir"], "财务/银行回单/2026-12")
        self.assertFalse(r["needs_review"])

    def test_contract_not_confused_by_invoice_mention(self):
        r = iv.analyze(CONTRACT_TEXT, "采购合同.pdf")
        self.assertEqual(r["doc_type"], "contract")
        self.assertFalse(r["is_invoice"])
        self.assertEqual(r["biz_fields"]["contract_no"], "HT-2026-0088")
        self.assertIn("华信", r["biz_fields"]["party"])
        self.assertTrue(r["biz_key"].startswith("contract:HT-2026-0088|"))
        self.assertTrue(r["suggest_dir"].startswith("财务/合同/"))
        self.assertFalse(r["needs_review"])

    def test_statement(self):
        r = iv.analyze(STATEMENT_TEXT, "12月对账单.pdf")
        self.assertEqual(r["doc_type"], "statement")
        self.assertFalse(r["is_invoice"])
        self.assertEqual(r["amount"], 8600.0)
        self.assertEqual(r["biz_fields"]["period"], "2026-12")
        self.assertIn("星辰", r["biz_fields"]["party"])
        self.assertTrue(r["biz_key"].startswith("statement:"))
        self.assertEqual(r["suggest_dir"], "财务/对账单/未标注日期")

    def test_reimbursement_attachment_by_filename(self):
        r = iv.analyze("差旅费用合计 320 元", "12月报销附件.pdf")
        self.assertEqual(r["doc_type"], "reimbursement")
        self.assertEqual(r["amount"], 320.0)

    def test_plain_text_still_other(self):
        r = iv.analyze("今天天气不错，没有业务字段", "note.txt")
        self.assertEqual(r["doc_type"], "other")
        self.assertFalse(r["is_invoice"])
        self.assertTrue(r["needs_review"])
        self.assertIn("no_amount", r["warnings"])

    def test_ledger_dedup_across_doc_types(self):
        a = iv.analyze(RECEIPT_TEXT, "回单1.pdf")
        b = iv.analyze(RECEIPT_TEXT, "回单2.pdf")
        for x, nm in ((a, "回单1.pdf"), (b, "回单2.pdf")):
            x["path"] = "/arch/" + nm
            x["name"] = nm
        d = iv.ledger([a, b])
        self.assertEqual(d["dup_count"], 1)
        self.assertEqual(d["duplicates"][0]["doc_type"], "receipt")
        self.assertTrue(d["duplicates"][0]["biz_key"].startswith("receipt:"))

    def test_same_template_different_seller_not_duplicate(self):
        a = iv.analyze(INVOICE_TEXT, "a.pdf")
        b = iv.analyze(INVOICE_TEXT.replace("24312000000012345678",
                                            "24312000000099999999")
                       .replace("北京华信科技有限公司", "另一家供应链公司"), "b.pdf")
        a["path"], b["path"] = "/arch/a.pdf", "/arch/b.pdf"
        d = iv.ledger([a, b])
        self.assertEqual(d["dup_count"], 0)
        self.assertEqual(d["total_amount"], 30000.0)

    def test_csv_keeps_legacy_columns_and_adds_prd_fields(self):
        r = iv.analyze(RECEIPT_TEXT, "回单.pdf")
        r["path"] = "/arch/回单.pdf"
        r["src"] = "/wechat/回单.pdf"
        r["scanned_at"] = "2026-12-27T10:00:00"
        table = csv_rows(iv.to_ledger_csv([r]))
        head = table[0]
        self.assertEqual(head[0], "文件名")
        self.assertEqual(head[8], "状态")
        self.assertEqual(head[9], "查重")
        for field in ("时间", "源路径", "归档路径", "doc_type", "biz_key",
                      "往来单位", "期间", "置信度", "归档方式"):
            self.assertIn(field, head)
        row = dict(zip(head, table[1]))
        self.assertEqual(row["doc_type"], "receipt")
        self.assertEqual(row["归档方式"], "复制")
        self.assertEqual(row["时间"], "2026-12-27T10:00:00")
        self.assertTrue(row["biz_key"].startswith("receipt:"))

    def test_to_csv_appends_doc_fields_without_shifting(self):
        r = iv.analyze(CONTRACT_TEXT, "合同.pdf")
        r["path"] = "/arch/合同.pdf"
        table = csv_rows(iv.to_csv([r]))
        self.assertEqual(table[0][0], "文件名")
        self.assertEqual(table[1][13], "/arch/合同.pdf")
        row = dict(zip(table[0], table[1]))
        self.assertEqual(row["单据类型"], "合同")
        self.assertEqual(row["合同号"], "HT-2026-0088")


class TestArchiveUndo(unittest.TestCase):
    def test_undo_moves_copy_to_trash_and_keeps_source_untouched(self):
        with Sandbox() as sb:
            src = sb.mkfile("合同.pdf", b"SOURCE-ONLY", base=sb.src)
            dst = sb.mkfile("合同.pdf", b"ARCHIVE-COPY", base=sb.dest)
            src_hash, dst_hash = m.sha256(src), m.sha256(dst)
            log = m.record_archive(src, dst, rule="r1", rule_name="合同规则")
            self.assertIsNotNone(log)
            r = m.archive_undo([dst])
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["n"], 1)
            self.assertFalse(os.path.exists(dst), "撤销后归档副本应移出归档目录")
            self.assertTrue(os.path.isfile(src), "源文件绝不能被触碰")
            self.assertEqual(m.sha256(src), src_hash)
            self.assertEqual(m.sha256(src), src_hash)
            self.assertEqual(dst_hash, log["sha256"])
            entries = m._archive_log()
            self.assertEqual([x["action"] for x in entries], ["archive", "undo"])
            self.assertEqual(entries[1]["orig_log_id"], log["id"])
            self.assertEqual(entries[1]["src"], src)
            self.assertEqual(entries[1]["status"], "undone")
            self.assertTrue(os.path.isfile(entries[1]["stored"]), "应可在应用回收站恢复")
            self.assertIn("undo_archive", [x["action"] for x in m.list_reports()])

    def test_undo_rejects_source_and_unrelated_paths(self):
        with Sandbox() as sb:
            src = sb.mkfile("原始.pdf", b"SRC", base=sb.src)
            outside = sb.mkfile("别处.pdf", b"X", base=sb.tmp)
            r = m.archive_undo([src, outside])
            self.assertFalse(r["ok"])
            self.assertEqual(r["n"], 0)
            self.assertEqual(len(r["failed"]), 2)
            self.assertTrue(os.path.isfile(src))
            self.assertTrue(os.path.isfile(outside))

    def test_undo_rolls_back_invoice_status_and_keeps_audit(self):
        with Sandbox() as sb:
            p = sb.mkfile("发票.pdf", b"PDF", base=sb.dest)
            rec = {
                "path": p, "name": "发票.pdf", "amount": 106.0,
                "number": "24312000000012345678", "date": "2026-12-16",
                "seller": "甲公司", "confidence": 95, "needs_review": False,
                "status": "reimbursed", "is_invoice": True, "doc_type": "invoice",
            }
            m.save_invoices([rec])
            self.assertEqual(m.invoice_ledger()["total_amount"], 106.0)
            r = m.archive_undo([p])
            self.assertTrue(r["ok"], r)
            items = m.load_invoices()
            self.assertEqual(len(items), 1, "留痕记录不删除")
            self.assertTrue(items[0]["undone"])
            self.assertEqual(items[0]["status"], "pending")
            self.assertIn("撤销归档", items[0]["note"])
            led = m.invoice_ledger()
            self.assertEqual(led["total_amount"], 0.0)
            self.assertEqual(led["reimbursable_count"], 0)
            self.assertFalse(m.invoice_pack()["ok"], "已撤销记录不得进入报销包")
            self.assertFalse(m.invoice_status([p], "reimbursed")["ok"])
            m.invoice_scan()
            self.assertTrue(m.load_invoices()[0].get("undone"), "重新扫描不得抹掉撤销留痕")

    def test_rules_apply_records_source_for_undo(self):
        with Sandbox() as sb:
            src = sb.mkwechat("acct1", "2026-12", "报告.pdf", b"DATA")
            m.rule_save({"id": "r-undo", "name": "归档报告", "keyword": "报告",
                         "subdir": "项目A", "enabled": True, "auto": False})
            res = m.rules_apply(ids=["r-undo"], files=m.source_files([sb.src]))
            self.assertEqual(res["n"], 1)
            entries = m._archive_log()
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["src"], src)
            self.assertEqual(entries[0]["rule"], "r-undo")
            self.assertTrue(m.archive_undo([entries[0]["dst"]])["ok"])


class TestUndoApi(unittest.TestCase):
    def test_undo_endpoint_and_session_token(self):
        with Sandbox() as sb:
            sb.start_server()
            src = sb.mkfile("合同.pdf", b"SRC", base=sb.src)
            dst = sb.mkfile("合同.pdf", b"DST", base=sb.dest)
            m.record_archive(src, dst)
            st, _hd, _body = sb.http("/api/archive/undo",
                                     raw=json.dumps({"paths": [dst]}),
                                     headers={"Cookie": "wfom_session=wrong"})
            self.assertEqual(st, 401)
            st, d = sb.api("/api/archive/undo", {"paths": [dst]})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            self.assertEqual(d["n"], 1)
            self.assertFalse(os.path.exists(dst))
            self.assertTrue(os.path.isfile(src))
            st, d2 = sb.api("/api/archive/undo", {"paths": [src]})
            self.assertEqual(st, 200)
            self.assertFalse(d2["ok"])
            self.assertEqual(d2["n"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
