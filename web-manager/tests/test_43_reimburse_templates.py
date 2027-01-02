# -*- coding: utf-8 -*-
"""事项模板第一刀：口径定义、本地存取、命中计算与套用预览回归。"""
import os
import sys
import json
import time
import unittest

_CUR = time.strftime("%Y-%m")  # HTTP 层 month_now 取系统当月，夹具须与之对齐

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import invoice  # noqa: E402
import reimburse_templates as rt  # noqa: E402
import web_app_v2  # noqa: E402
import web_ui  # noqa: E402
import wechat_manager as m  # noqa: E402


def rec(path, name="", amount=100.0, seller="甲公司", doc_type="invoice", **kw):
    r = {
        "path": path, "name": name or os.path.basename(path),
        "amount": amount, "number": "", "date": "2026-12-16",
        "seller": seller, "doc_type": doc_type, "confidence": 90,
        "needs_review": False, "status": "pending",
    }
    r.update(kw)
    return r


class TestReimburseTemplates(unittest.TestCase):
    def test_default_templates_and_normalize_rules(self):
        defaults = rt.default_templates()
        self.assertEqual(len(defaults), 3)
        self.assertTrue(all(not x["enabled"] for x in defaults))
        self.assertTrue(all(x["months"] == rt.MONTH_CURRENT for x in defaults))

        t, err = rt.normalize_template({
            "name": " 差旅\x00报销 ", "months": "2026-12",
            "keywords": ["机票", "机票", " 住宿 "], "sellers": ["甲公司"],
            "doc_types": ["invoice", "receipt"], "amount_min": "10.5",
            "amount_max": 2000, "attach_mode": "manual",
            "required_docs": [{"doc_type": "invoice", "label": "交通票", "min": 2}],
            "buyer": "本公司", "project": "项目A", "output": {"print_html": False},
        })
        self.assertIsNone(err)
        self.assertEqual(t["name"], "差旅报销")
        self.assertEqual(t["keywords"], ["机票", "住宿"])
        self.assertEqual(t["amount_min"], 10.5)
        self.assertEqual(t["attach_mode"], "manual")
        self.assertEqual(t["output"]["print_html"], False)
        self.assertEqual(t["output"]["xlsx"], True)
        self.assertTrue(t["id"].startswith("tpl-"))

        bad_cases = (
            {}, {"name": "   "}, {"name": "A", "months": "2026-13"},
            {"name": "A", "amount_min": 100, "amount_max": 10},
            {"name": "A", "doc_types": ["unknown"]},
            {"name": "A", "required_docs": [{"doc_type": "bad", "min": 1}]},
            {"name": "A", "required_docs": [{"doc_type": "invoice", "min": 0}]},
            {"name": "A", "attach_mode": "bad"},
            "not-a-dict",
        )
        for raw in bad_cases:
            _, err = rt.normalize_template(raw)
            self.assertTrue(err, raw)

    def test_atomic_save_corrupt_fallback_and_crud(self):
        with Sandbox() as sb:
            p = m.TPL_PATH
            self.assertEqual(len(rt.load_templates(p)), 3, "文件缺失回退默认模板")
            items, tpl, err = rt.upsert_template([], {"name": "差旅", "enabled": True}, p)
            self.assertIsNone(err)
            self.assertEqual(items[0]["name"], "差旅")
            self.assertTrue(os.path.isfile(p))
            self.assertFalse(os.path.exists(p + ".tmp"), "原子写不得留 tmp")
            self.assertEqual(rt.load_templates(p)[0]["name"], "差旅")

            items, tpl2, err = rt.upsert_template(
                items, {"name": "差旅（改）"}, p, tid=tpl["id"])
            self.assertIsNone(err)
            self.assertEqual(tpl2["created_at"], tpl["created_at"], "更新保留创建时间")
            self.assertEqual(rt.load_templates(p)[0]["name"], "差旅（改）")

            items, err = rt.toggle_template(items, tpl["id"], False, p)
            self.assertIsNone(err)
            self.assertFalse(rt.load_templates(p)[0]["enabled"])
            items, err = rt.delete_template(items, tpl["id"], p)
            self.assertIsNone(err)
            self.assertEqual(rt.load_templates(p), [], "用户删空后应尊重空列表")

            _, err = rt.delete_template(items, "tpl-missing", p)
            self.assertTrue(err)
            _, err = rt.toggle_template(items, "tpl-missing", True, p)
            self.assertTrue(err)
            _, _, err = rt.upsert_template(items, {"name": "X"}, p, tid="tpl-missing")
            self.assertTrue(err)

            for bad in ("{broken", "[]", '{"version": 9, "templates": []}'):
                with open(p, "w", encoding="utf-8") as f:
                    f.write(bad)
                self.assertEqual(len(rt.load_templates(p)), 3, "损坏回退默认：" + bad)

    def test_match_and_fixed_exclusions(self):
        base = os.path.join("D:", "archive")
        p_flight = os.path.join(base, "机票.pdf")
        p_hotel = os.path.join(base, "住宿.pdf")
        p_old = os.path.join(base, "上月机票.pdf")
        p_done = os.path.join(base, "已提交.pdf")
        p_reimb = os.path.join(base, "已报销.pdf")
        p_excl = os.path.join(base, "不报销.pdf")
        p_dup = os.path.join(base, "重复.pdf")
        p_undo = os.path.join(base, "撤销.pdf")
        recs = [
            rec(p_flight, "机票.pdf", 800, "航司", "invoice", date="2026-12-05"),
            rec(p_hotel, "住宿.pdf", 500, "酒店", "invoice", date="2026-12-06"),
            rec(p_old, "上月机票.pdf", 300, "航司", "invoice", date="2026-11-05"),
            rec(p_done, "已提交.pdf", 100, "航司", "invoice", status="submitted"),
            rec(p_reimb, "已报销.pdf", 100, "航司", "invoice", status="reimbursed"),
            rec(p_excl, "不报销.pdf", 100, "航司", "invoice", status="excluded"),
            rec(p_dup, "重复.pdf", 100, "航司", "invoice", dup_of=p_flight),
            rec(p_undo, "撤销.pdf", 100, "航司", "invoice", undone=True),
        ]
        tpl, _ = rt.normalize_template({"name": "差旅", "months": "current",
                                        "keywords": ["机票", "住宿"]})
        cands, meta = rt.match_candidates(recs, tpl, month_now="2026-12")
        self.assertEqual({c["path"] for c in cands}, {p_flight, p_hotel})
        self.assertFalse(meta["too_wide"])
        self.assertTrue(meta["filters_active"])

        tpl2, _ = rt.normalize_template({"name": "11月", "months": "2026-11"})
        cands2, _ = rt.match_candidates(recs, tpl2, month_now="2026-12")
        self.assertEqual({c["path"] for c in cands2}, {p_old})

        tpl3, _ = rt.normalize_template({"name": "金额", "amount_min": 600,
                                         "amount_max": 900, "months": ""})
        cands3, _ = rt.match_candidates(recs, tpl3, month_now="2026-12")
        self.assertEqual({c["path"] for c in cands3}, {p_flight})

    def test_too_wide_and_required_docs_check(self):
        recs = [rec(os.path.join("D:", "a", "f%d.pdf" % i), "f%d.pdf" % i, 10)
                for i in range(rt.WIDE_HIT_LIMIT + 1)]
        tpl, _ = rt.normalize_template({"name": "空口径", "months": ""})
        cands, meta = rt.match_candidates(recs, tpl, month_now="2026-12")
        self.assertEqual(len(cands), rt.WIDE_HIT_LIMIT + 1)
        self.assertTrue(meta["too_wide"], "空口径命中超 50 应提示过宽")

        tpl2, _ = rt.normalize_template({
            "name": "差旅", "months": "current",
            "required_docs": [
                {"doc_type": "invoice", "label": "交通票", "min": 2},
                {"doc_type": "receipt", "label": "回单", "min": 1},
            ]})
        c2, _ = rt.match_candidates(recs[:2], tpl2, month_now="2026-12")
        chk = rt.template_check(tpl2, c2)
        self.assertTrue(chk["items"][0]["ok"])
        self.assertFalse(chk["items"][1]["ok"])
        self.assertFalse(chk["ok"])
        self.assertEqual([x["label"] for x in chk["missing"]], ["回单"])
        self.assertGreaterEqual(chk["review_count"], 0)

    def test_preview_and_summaries(self):
        with Sandbox() as sb:
            p = os.path.join(sb.dest, "inv.pdf")
            m.save_invoices([rec(p, "inv.pdf", 120.0, number="12345671")])
            items, tpl, err = rt.upsert_template(
                [], {"name": "本月", "months": "current", "enabled": True},
                m.TPL_PATH)
            self.assertIsNone(err)
            m.save_invoices([rec(p, "inv.pdf", 120.0, number="12345671", date="2026-12-16")])
            now = m.load_invoices()[0]["date"][:7]
            summaries = rt.template_summaries(items, m.load_invoices(), month_now=now)
            self.assertEqual(summaries[0]["hit_count"], 1)
            self.assertEqual(summaries[0]["total_amount"], 120.0)
            prev = rt.preview_template(items, tpl["id"], m.load_invoices(), month_now=now)
            self.assertTrue(prev["ok"])
            self.assertEqual(prev["count"], 1)
            self.assertEqual(prev["total_amount"], 120.0)
            self.assertEqual(prev["candidates"][0]["path"], p)
            self.assertNotIn("note", prev["candidates"][0])
            self.assertFalse(rt.preview_template(items, "tpl-missing", [])["ok"])

    def test_http_templates_crud_preview_and_auth(self):
        with Sandbox() as sb:
            sb.start_server()
            p = os.path.join(sb.dest, "inv.pdf")
            m.save_invoices([rec(p, "inv.pdf", 260.0, number="12345671",
                                 date=_CUR + "-16")])
            st, d = sb.api("/api/reimburse/templates")
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            self.assertEqual(len(d["templates"]), 3)
            self.assertEqual(len(d["summaries"]), 3)

            st, d = sb.api("/api/reimburse/templates/save",
                           {"name": "差旅", "months": "current", "enabled": True,
                            "keywords": ["inv"]})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            tid = d["template"]["id"]

            st, d = sb.api("/api/reimburse/templates/preview?id=" + tid)
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            self.assertEqual(d["count"], 1)
            self.assertEqual(d["total_amount"], 260.0)

            st, d = sb.api("/api/reimburse/templates/toggle",
                           {"id": tid, "enabled": False})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            st, d = sb.api("/api/reimburse/templates/delete", {"id": tid})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            self.assertEqual(len(d["templates"]), 3)

            st, d = sb.api("/api/reimburse/templates/save", {"name": ""})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])
            with open(m.__file__, encoding="utf-8") as f:
                src = f.read()
            self.assertLess(src.find("if not self.guard()"),
                            src.find('"/api/reimburse/templates"'))
            self.assertLess(src.find("if not self.guard(need_token=True)"),
                            src.find('"/api/reimburse/templates/"'))

    def test_frontend_bindings_i18n_and_static_safety(self):
        html = web_ui.HTML
        for k in ("tplnew", "tplfromsel", "tpltb", "tplmask", "tplsave",
                  "tplcancel", "tplpreview", "tplname", "tplrequired", "tplattach"):
            self.assertIn(k, html)
        js = web_app_v2.JS_V2
        for k in ("/api/reimburse/templates", "loadTemplates", "tplApply",
                  "tplRender", "initTemplates", "tplParseReq"):
            self.assertIn(k, js)
        for k in ("v2.tpl_title", "v2.tpl_count", "v2.tpl_summary",
                  "v2.tpl_missing", "v2.tpl_too_wide", "v2.tpl_del_confirm",
                  "v2.tpl_preview_done", "v2.tpl_preview_empty"):
            self.assertIn(k, m.V2_STRINGS)
            self.assertIn("zh", m.V2_STRINGS[k])
            self.assertIn("en", m.V2_STRINGS[k])
        with open(rt.__file__, encoding="utf-8") as f:
            src = f.read().lower()
        for bad in ("subprocess", "urllib", "requests.", "shutil.rmtree",
                    "os.remove", "os.unlink"):
            self.assertNotIn(bad, src)


    def test_check_duplicates_review_and_need_attention(self):
        base = os.path.join("D:", "archive")
        p1 = os.path.join(base, "发票.pdf")
        p_dup = os.path.join(base, "重复.pdf")
        p_rev = os.path.join(base, "核对.pdf")
        recs = [
            rec(p1, "发票.pdf", 300, "甲公司", "invoice", date="2026-12-05",
                number="12345671"),
            rec(p_dup, "重复.pdf", 300, "甲公司", "invoice", date="2026-12-05",
                number="12345671"),
            rec(p_rev, "核对.pdf", 120, "乙公司", "invoice", date="2026-12-06",
                needs_review=True),
        ]
        tpl, _ = rt.normalize_template({
            "name": "差旅", "months": "current",
            "required_docs": [{"doc_type": "invoice", "label": "交通票", "min": 1},
                              {"doc_type": "receipt", "label": "回单", "min": 1}],
        })
        cands, meta = rt.match_candidates(recs, tpl, month_now="2026-12")
        self.assertEqual({x["path"] for x in cands}, {p1, p_rev})
        self.assertEqual(meta["duplicate_count"], 1)
        self.assertEqual(meta["review_count"], 1)
        chk = rt.template_check(tpl, cands, meta)
        self.assertFalse(chk["ok"])
        self.assertEqual([x["label"] for x in chk["missing"]], ["回单"])
        self.assertEqual(chk["duplicate_count"], 1)
        self.assertEqual(chk["review_count"], 1)
        self.assertTrue(chk["need_attention"])

    def test_exceptions_atomic_save_corrupt_fallback_and_matching(self):
        with Sandbox() as sb:
            p = os.path.join(sb.dest, "inv.pdf")
            recs = [rec(p, "inv.pdf", 100.0, date=_CUR + "-16")]
            items, tpl, err = rt.upsert_template(
                [], {"name": "差旅", "months": "current"}, m.TPL_PATH)
            self.assertIsNone(err)
            exc_p = m.EXC_PATH
            self.assertEqual(exc_p, rt.exc_path_of(m.TPL_PATH))
            self.assertEqual(rt.load_exceptions(exc_p), [])

            items, exc, err = rt.add_exception({
                "template_id": tpl["id"], "paths": [p],
                "missing": ["回单 0/1"], "reason": " 对方\x00尚未开票 "},
                exc_p, items, recs)
            self.assertIsNone(err)
            self.assertEqual(exc["reason"], "对方尚未开票")
            self.assertEqual(exc["template_name"], "差旅")
            self.assertEqual(rt.load_exceptions(exc_p)[0]["id"], exc["id"])
            self.assertFalse(os.path.exists(exc_p + ".tmp"))

            matched = rt.matching_exceptions(rt.load_exceptions(exc_p), {p})
            self.assertEqual(len(matched), 1)
            self.assertEqual(matched[0]["count"], 1)
            self.assertEqual(rt.matching_exceptions(rt.load_exceptions(exc_p), {"D:/other.pdf"}), [])

            for bad in (
                {"template_id": tpl["id"], "paths": [p], "reason": "   "},
                {"template_id": tpl["id"], "paths": ["D:/outside.pdf"], "reason": "原因"},
                {"template_id": "tpl-missing", "paths": [p], "reason": "原因"},
                {"template_id": tpl["id"], "paths": [], "reason": "原因"},
                "not-a-dict",
            ):
                _, _, err = rt.add_exception(bad, exc_p, items, recs)
                self.assertTrue(err, bad)

            for broken in ("{broken", "[]", '{"version": 9, "exceptions": []}'):
                with open(exc_p, "w", encoding="utf-8") as f:
                    f.write(broken)
                self.assertEqual(rt.load_exceptions(exc_p), [], broken)

    def test_exception_html_escapes_reason(self):
        exc = {"template_name": "<b>差旅</b>", "missing": ["回单 0/1"],
               "reason": "<script>alert(1)</script>", "created_at": "2026-12-31 10:00:00",
               "paths": ["D:/a/inv.pdf"]}
        html1 = rt.exception_html([exc])
        html2 = invoice.to_print_html([], title="报销清单", exceptions=[exc])
        self.assertNotIn("<script>alert(1)</script>", html1)
        self.assertNotIn("<script>alert(1)</script>", html2)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html1)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html2)
        self.assertIn("&lt;b&gt;差旅&lt;/b&gt;", html1)

    def test_http_exceptions_checklist_and_pack_leave_trace(self):
        import zipfile
        with Sandbox() as sb:
            sb.start_server()
            p = os.path.join(sb.dest, "inv.pdf")
            sb.mkfile("inv.pdf", b"invoice-bytes", base=sb.dest)
            m.save_index({p: {"mtime": 1.0, "size": 13, "name": "inv.pdf",
                              "cat": "documents", "text": "发票",
                              "source": "text", "ts": 1.0}})
            m.save_invoices([rec(p, "inv.pdf", 260.0, number="12345671",
                                 date=_CUR + "-16")])
            st, d = sb.api("/api/reimburse/templates/save", {
                "name": "差旅", "months": "current", "enabled": True,
                "required_docs": [{"doc_type": "receipt", "label": "回单", "min": 1}]})
            self.assertEqual(st, 200)
            tid = d["template"]["id"]

            st, d = sb.api("/api/reimburse/templates/preview?id=" + tid)
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            self.assertTrue(d["check"]["need_attention"])
            self.assertEqual([x["label"] for x in d["check"]["missing"]], ["回单"])

            reason = "供应商月底补开回单，财务已口头确认"
            st, d = sb.api("/api/reimburse/templates/exception", {
                "template_id": tid, "paths": [p], "missing": ["回单 0/1"],
                "reason": reason})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            self.assertEqual(d["exception"]["reason"], reason)

            st, d = sb.api("/api/reimburse/templates/exceptions")
            self.assertEqual(st, 200)
            self.assertEqual(len(d["exceptions"]), 1)
            st, d = sb.api("/api/reimburse/templates/preview?id=" + tid)
            self.assertEqual(len(d["exceptions"]), 1)

            st, hdr, body = sb.http("/api/invoice/checklist",
                                    {"paths": [p], "format": "html"})
            self.assertEqual(st, 200)
            self.assertIn(reason, body.decode("utf-8"))
            self.assertIn("例外放行说明", body.decode("utf-8"))

            st, pack = sb.api("/api/invoice/pack", {"paths": [p], "event": "差旅"})
            self.assertEqual(st, 200)
            self.assertTrue(pack["ok"], pack)
            with zipfile.ZipFile(pack["path"]) as z:
                names = z.namelist()
                self.assertIn("例外放行说明.html", names)
                self.assertIn("报销事项汇总打印页.html", names)
                self.assertIn(reason, z.read("例外放行说明.html").decode("utf-8"))
                self.assertIn(reason, z.read("报销事项汇总打印页.html").decode("utf-8"))

            with open(m.__file__, encoding="utf-8") as f:
                src = f.read()
            self.assertLess(src.find("if not self.guard()"),
                            src.find('"/api/reimburse/templates"'))
            self.assertLess(src.find("if not self.guard(need_token=True)"),
                            src.find('"/api/reimburse/templates/"'))

    def test_frontend_checkbar_and_exception_bindings(self):
        html = web_ui.HTML
        for k in ("tplcheckbar", "tplchecksum", "tplexc", "tplexcreason",
                  "tplexcsave", "tplexcinfo", "v2.tpl_exception"):
            self.assertIn(k, html)
        js = web_app_v2.JS_V2
        for k in ("tplRenderCheck", "tplSaveException", "TPLACTIVE",
                  "/api/reimburse/templates/exception", "tplcheckbar"):
            self.assertIn(k, js)
        for k in ("v2.tpl_check_ok", "v2.tpl_check_missing", "v2.tpl_check_dup",
                  "v2.tpl_check_review", "v2.tpl_exception", "v2.tpl_exception_ph",
                  "v2.tpl_exception_save", "v2.tpl_exception_need",
                  "v2.tpl_exception_done", "v2.tpl_exception_logged"):
            self.assertIn(k, m.V2_STRINGS)
            self.assertIn("zh", m.V2_STRINGS[k])
            self.assertIn("en", m.V2_STRINGS[k])


class TestSubmissionInjection(unittest.TestCase):
    """第三刀：提交口径与输出偏好注入导出交付物。"""

    def test_placeholders_and_submission_of(self):
        ctx = {"月份": "2026-12", "份数": "2", "金额": "200.00",
               "事项": "差旅报销", "抬头": "甲公司", "费用归属": "市场部"}
        self.assertEqual(rt.render_placeholders(
            "{月份} {事项} 共{份数}份 ¥{金额} {抬头}/{费用归属}", ctx),
            "2026-12 差旅报销 共2份 ¥200.00 甲公司/市场部")
        self.assertEqual(rt.render_placeholders("{未知} {月份}\x00", ctx),
                         "{未知} 2026-12")
        self.assertEqual(rt.render_placeholders(
            "{month} {event} {count} {amount} {buyer} {project}", ctx),
            "2026-12 差旅报销 2 200.00 甲公司 市场部")
        tpl = rt.default_templates()[0]
        tpl.update({"buyer": "乙公司", "project": "研发部",
                    "note_tpl": "{月份} {事项} ¥{金额}",
                    "title_tpl": "{月份} {事项}汇总",
                    "output": {"print_html": True, "xlsx": True,
                               "csv": False, "encrypt": True}})
        sub = rt.submission_of(tpl, [{"amount": 100}, {"amount": 50}],
                               month_now="2026-12")
        self.assertEqual(sub["note"], "2026-12 差旅报销 ¥150.00")
        self.assertEqual(sub["title"], "2026-12 差旅报销汇总")
        self.assertEqual(sub["event"], "差旅报销")
        self.assertTrue(sub["output"]["encrypt"])
        self.assertFalse(sub["output"]["csv"])
        self.assertIn("加密包", rt.submission_text(sub))
        self.assertIn("至少 6 位密码", rt.encrypt_pref_error(sub, ""))
        self.assertIsNone(rt.encrypt_pref_error(sub, "secret123"))
        tpl["title_tpl"] = ""
        self.assertIn("报销汇总", rt.submission_of(tpl, [], month_now="2026-12")["title"])

    def test_attach_mode_manual(self):
        base = os.path.join("D:", "archive")
        p1 = os.path.join(base, "f.pdf")
        p2 = os.path.join(base, "bank.pdf")
        p3 = os.path.join(base, "manual.pdf")
        recs = [
            rec(p1, "f.pdf", 100.0, number="12345671", group="差旅"),
            rec(p2, "bank.pdf", 100.0, doc_type="receipt", group="差旅"),
            rec(p3, "manual.pdf", 50.0, doc_type="receipt", group="差旅",
                attach_to=p1),
        ]
        auto = invoice.reimburse_groups(recs, event="差旅", attach_mode="auto")[0]
        self.assertEqual(auto["attachment_count"], 2)
        self.assertEqual(auto["amount"], 100.0)
        manual = invoice.reimburse_groups(recs, event="差旅", attach_mode="manual")[0]
        self.assertEqual(manual["attachment_count"], 1, "manual 只保留显式关联附单")
        self.assertEqual(manual["amount"], 200.0, "未关联回单按主单据计金额")

    def test_print_html_and_xlsx_submission_injection(self):
        import io
        import zipfile
        base = os.path.join("D:", "archive")
        p = os.path.join(base, "f.pdf")
        recs = [rec(p, "f.pdf", 100.0, number="12345671")]
        sub = {"template_name": "差旅", "buyer": "甲公司", "project": "研发",
               "note": "=CMD|'<img src=x onerror=1>'!A1", "attach_mode": "auto",
               "month": "2026-12"}
        html = invoice.to_print_html(recs, title="报销清单", event="差旅",
                                     submission=sub)
        self.assertIn("提交口径", html)
        self.assertIn("甲公司", html)
        self.assertIn("研发", html)
        self.assertNotIn("<img src=x", html, "打印页必须全量 HTML 转义")
        data = invoice.to_xlsx(recs, title="报销对账表", event="差旅",
                               submission=sub)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            wb = z.read("xl/workbook.xml").decode("utf-8")
            self.assertIn("提交口径", wb)
            sheets = [n for n in z.namelist() if n.startswith("xl/worksheets/sheet")]
            self.assertEqual(len(sheets), 5)
            s5 = z.read("xl/worksheets/sheet5.xml").decode("utf-8")
            self.assertIn("甲公司", s5)
            self.assertNotIn("<img", s5)
            self.assertIn("&apos;=CMD|", s5, "公式注入须加引号并转义")
        with zipfile.ZipFile(io.BytesIO(invoice.to_xlsx(recs))) as z:
            self.assertEqual(len([n for n in z.namelist()
                                  if n.startswith("xl/worksheets/sheet")]), 4)

    def test_http_export_with_template_id_and_preferences(self):
        import io
        import zipfile
        with Sandbox() as sb:
            sb.start_server()
            sb.mkfile("inv.pdf", b"invoice-bytes", base=sb.dest)
            sb.mkfile("bank.pdf", b"receipt-bytes", base=sb.dest)
            p = os.path.join(sb.dest, "inv.pdf")
            p2 = os.path.join(sb.dest, "bank.pdf")
            m.save_index({p: {"mtime": 1.0, "size": 13, "name": "inv.pdf",
                              "cat": "documents", "text": "差旅 发票",
                              "source": "text", "ts": 1.0},
                          p2: {"mtime": 1.0, "size": 14, "name": "bank.pdf",
                               "cat": "documents", "text": "差旅 回单",
                               "source": "text", "ts": 1.0}})
            m.save_invoices([
                rec(p, "inv.pdf", 260.0, number="12345671", date=_CUR + "-16"),
                rec(p2, "bank.pdf", 260.0, doc_type="receipt",
                    date=_CUR + "-16"),
            ])
            st, d = sb.api("/api/reimburse/templates/save", {
                "name": "差旅报销", "months": "current", "enabled": True,
                "buyer": "甲公司", "project": "市场部",
                "note_tpl": "{月份} {事项} 共{份数}份 ¥{金额}",
                "title_tpl": "{月份} {事项}汇总",
                "output": {"print_html": True, "xlsx": True,
                           "csv": False, "encrypt": False}})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            tid = d["template"]["id"]

            st, prev = sb.api("/api/reimburse/templates/preview?id=" + tid)
            self.assertEqual(st, 200)
            sub = prev["submission"]
            self.assertEqual(sub["buyer"], "甲公司")
            self.assertEqual(sub["note"], _CUR + " 差旅报销 共2份 ¥520.00")
            self.assertEqual(sub["title"], _CUR + " 差旅报销汇总")

            st, hdr, body = sb.http("/api/invoice/checklist", {
                "paths": [p, p2], "format": "html", "template_id": tid})
            self.assertEqual(st, 200)
            text = body.decode("utf-8")
            self.assertIn("提交口径", text)
            self.assertIn("甲公司", text)
            self.assertIn("市场部", text)
            self.assertIn(_CUR + " 差旅报销 共2份 ¥520.00", text)

            st, pack = sb.api("/api/invoice/pack", {
                "paths": [p, p2], "event": "差旅报销", "template_id": tid})
            self.assertEqual(st, 200)
            self.assertTrue(pack["ok"], pack)
            self.assertEqual(pack["submission"]["template_name"], "差旅报销")
            with zipfile.ZipFile(pack["path"]) as z:
                names = z.namelist()
                self.assertIn("提交口径.txt", names)
                self.assertIn("报销事项汇总打印页.html", names)
                self.assertIn("报销对账表.xlsx", names)
                self.assertIn("甲公司", z.read("提交口径.txt").decode("utf-8"))
                self.assertIn("提交口径", z.read("报销事项汇总打印页.html").decode("utf-8"))
                with zipfile.ZipFile(io.BytesIO(z.read("报销对账表.xlsx"))) as xz:
                    wb = xz.read("xl/workbook.xml").decode("utf-8")
                    self.assertIn("提交口径", wb)
                    self.assertIn("5", wb)
            hist = m._share_history_load()
            self.assertTrue(any(x.get("template") == "差旅报销" for x in hist))

    def test_export_security_gates(self):
        import zipfile
        with Sandbox() as sb:
            sb.start_server()
            sb.mkfile("inv.pdf", b"invoice-bytes", base=sb.dest)
            p = os.path.join(sb.dest, "inv.pdf")
            m.save_index({p: {"mtime": 1.0, "size": 13, "name": "inv.pdf",
                              "cat": "documents", "text": "发票",
                              "source": "text", "ts": 1.0}})
            m.save_invoices([rec(p, "inv.pdf", 260.0, number="12345671",
                                 date="2026-12-16")])
            st, d = sb.api("/api/reimburse/templates/save", {
                "name": "加密差旅", "months": "current", "enabled": True,
                "buyer": "<img src=x onerror=alert(1)>",
                "output": {"print_html": True, "xlsx": True, "csv": False,
                           "encrypt": True}})
            tid = d["template"]["id"]
            st, d = sb.api("/api/invoice/pack", {"paths": [p],
                                                 "template_id": "tpl-missing"})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])
            st, hdr, body = sb.http("/api/invoice/checklist", {
                "paths": [p], "format": "html", "template_id": "tpl-missing"})
            self.assertEqual(st, 200)
            self.assertIn("未找到该模板", body.decode("utf-8"))
            st, d = sb.api("/api/invoice/pack", {"paths": [p],
                                                 "template_id": tid})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])
            self.assertEqual(d["warning_code"], "encrypt_pref")
            outside = os.path.join(os.path.expanduser("~"), "outside-inv.pdf")
            st, d = sb.api("/api/invoice/pack", {"paths": [outside],
                                                 "template_id": tid})
            self.assertFalse(d["ok"])
            if m.share.can_encrypt():
                st, d = sb.api("/api/invoice/pack", {
                    "paths": [p], "template_id": tid, "password": "secret123"})
                self.assertEqual(st, 200)
                self.assertTrue(d["ok"], d)
                import pyzipper
                with pyzipper.AESZipFile(d["path"]) as z:
                    z.setpassword(b"secret123")
                    text = z.read("报销事项汇总打印页.html").decode("utf-8")
                    self.assertIn("提交口径", text)
                    self.assertNotIn("<img src=x", text)

    def test_frontend_submission_bindings(self):
        html = web_ui.HTML
        for k in ("tplnotetpl", "tpltitletpl", "tplouthtml", "tploutxlsx",
                  "tploutcsv", "tploutenc", "tplsubsum"):
            self.assertIn(k, html)
        js = web_app_v2.JS_V2
        for k in ("note_tpl", "title_tpl", "template_id:tid",
                  "tpl_enc_need", "tplsubsum", "TPLACTIVE.submission"):
            self.assertIn(k, js)
        for k in ("v2.tpl_note_tpl", "v2.tpl_title_tpl", "v2.tpl_output",
                  "v2.tpl_out_html", "v2.tpl_out_xlsx", "v2.tpl_out_csv",
                  "v2.tpl_out_enc", "v2.tpl_submission",
                  "v2.tpl_enc_need", "v2.tpl_not_found"):
            self.assertIn(k, m.V2_STRINGS)
            self.assertIn("zh", m.V2_STRINGS[k])
            self.assertIn("en", m.V2_STRINGS[k])

    def test_print_html_report_theme_keeps_offline_and_print_rules(self):
        html = invoice.to_print_html([], title="报销清单")
        # 白皮书风排版 token（参考 huashu-md-html / report 主题，MIT）
        for token in ("--ink:#14181f", "--paper-soft:#f6f8fb",
                      "--accent:#1f4ea8", "line-height:1.75",
                      "PingFang SC", "tbody tr:nth-child(even)"):
            self.assertIn(token, html)
        # 打印分页、金额数字对齐、离线无外链/无脚本底线不变
        for rule in ("@page{size:A4 portrait;margin:14mm}",
                     "@media print{", ".noprint{display:none}",
                     "thead{display:table-header-group}",
                     "tr{page-break-inside:avoid}",
                     "h2{font-size:13px", "page-break-after:avoid",
                     "font-variant-numeric:tabular-nums"):
            self.assertIn(rule, html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("<script", html)


if __name__ == "__main__":
    unittest.main()
