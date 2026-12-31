# -*- coding: utf-8 -*-
"""月度封账：月度盘点、结清冻结、解封留痕、封账后守卫与导出汇总回归。"""
import os
import sys
import json
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import invoice  # noqa: E402
import reimburse_templates as rt  # noqa: E402
import monthly_close as mc  # noqa: E402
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


def reset_close():
    """沙箱状态目录跨用例复用，封账相关用例先复位精确状态文件。"""
    cp = mc.close_path_of(m.TPL_PATH)
    for f in (cp, cp + ".tmp"):
        if os.path.exists(f):
            os.remove(f)


class TestMonthlyInventory(unittest.TestCase):
    def test_inventory_counts_blockers_and_warnings(self):
        base = os.path.join("D:", "archive")
        p1 = os.path.join(base, "机票.pdf")
        p2 = os.path.join(base, "住宿.pdf")
        pd = os.path.join(base, "重复.pdf")
        recs = [
            rec(p1, amount=800, seller="航司", number="12345671",
                date="2026-12-05"),
            rec(p2, amount=500, date="2026-12-06", status="submitted"),
            rec(pd, amount=800, seller="航司", number="12345671",
                date="2026-12-05"),
            rec(os.path.join(base, "撤销.pdf"), amount=10, undone=True,
                date="2026-12-08"),
            rec(os.path.join(base, "上月.pdf"), amount=30, date="2026-11-01"),
        ]
        packs = [{"kind": "reimbursement", "month": "2026-12", "name": "a.zip",
                  "time": "2026-12-09 10:00:00", "n": 2, "encrypted": False}]
        inv = mc.monthly_inventory(recs, "2026-12", packs=packs,
                                   closings=mc._empty_data())
        self.assertTrue(inv["ok"])
        self.assertEqual(inv["count"], 3)
        self.assertEqual(inv["amount"], 1300.0, "主单据口径：重复单不计金额")
        self.assertEqual(inv["pending_count"], 1)
        self.assertEqual(inv["duplicate_count"], 1)
        self.assertEqual(inv["pack_count"], 1)
        self.assertTrue(inv["blockers"])
        self.assertFalse(inv["can_seal"])
        self.assertEqual(inv["by_status"]["submitted"], 1)

    def test_bad_month_and_clean_text(self):
        self.assertFalse(mc.monthly_inventory([], "2026-13")["ok"])
        self.assertFalse(mc.monthly_inventory([], "abc")["ok"])
        self.assertEqual(mc._clean_text(" a\x00b\n "), "ab")


class TestSealUnseal(unittest.TestCase):
    def test_seal_force_unseal_reseal_and_closed_months(self):
        with Sandbox() as sb:
            reset_close()
            cp = mc.close_path_of(m.TPL_PATH)
            recs = [rec(os.path.join(sb.dest, "inv.pdf"), amount=260,
                        number="12345671")]
            data, closing, err, code = mc.seal_month(cp, "2026-12", recs)
            self.assertTrue(err)
            self.assertEqual(code, "unsettled")
            self.assertFalse(mc.load_closings(cp)["closings"])

            data, closing, err, code = mc.seal_month(
                cp, "2026-12", recs, note=" 结清 ", force=True)
            self.assertIsNone(err)
            self.assertTrue(closing["forced"])
            self.assertEqual(closing["seal_count"], 1)
            self.assertEqual(closing["note"], "结清")
            self.assertEqual(closing["snapshot"]["count"], 1)
            self.assertEqual(mc.load_closed_months(m.TPL_PATH), {"2026-12"})
            self.assertFalse(os.path.exists(cp + ".tmp"), "原子写不得留 tmp")

            _, _, err, code = mc.seal_month(cp, "2026-12", recs, force=True)
            self.assertEqual(code, "already_sealed")
            _, _, err = mc.unseal_month(cp, "2026-12", "")
            self.assertTrue(err, "解封原因必填")
            data, ev, err = mc.unseal_month(cp, "2026-12", " 追加一笔\x00 ")
            self.assertIsNone(err)
            self.assertEqual(ev["reason"], "追加一笔")
            self.assertEqual(mc.load_closed_months(m.TPL_PATH), set())
            self.assertEqual(data["history"][-1]["action"], "unseal")
            self.assertEqual(data["history"][-1]["prev_seal_count"], 1)

            _, closing, err, _ = mc.seal_month(cp, "2026-12", recs, force=True)
            self.assertIsNone(err)
            self.assertEqual(closing["seal_count"], 2, "重封计数递增")

    def test_corrupt_and_invalid_file_fallback(self):
        with Sandbox() as sb:
            reset_close()
            cp = mc.close_path_of(m.TPL_PATH)
            for bad in ("{broken", "[]", '{"version": 9, "closings": {}}',
                        '{"version": 1, "closings": {"2026-99": {}}, "history": []}'):
                with open(cp, "w", encoding="utf-8") as f:
                    f.write(bad)
                self.assertEqual(mc.load_closings(cp), mc._empty_data(),
                                 "损坏/非法结构回退空账：" + bad)
            self.assertTrue(mc.save_closings(mc._empty_data(), cp))
            self.assertFalse(mc.save_closings({}, os.path.join(cp, "no", "such")))


class TestClosedMonthEffects(unittest.TestCase):
    def test_closed_month_excluded_from_template_matching(self):
        base = os.path.join("D:", "archive")
        recs = [rec(os.path.join(base, "机票.pdf"), amount=800, date="2026-12-05")]
        tpl, err = rt.normalize_template({"name": "差旅", "months": "2026-12",
                                          "keywords": ["机票"], "enabled": True})
        self.assertIsNone(err)
        cands, _ = rt.match_candidates(recs, tpl)
        self.assertEqual(len(cands), 1)
        cands, _ = rt.match_candidates(recs, tpl, closed_months={"2026-12"})
        self.assertEqual(cands, [], "已封账月份不得进入模板候选")
        cands, _ = rt.match_candidates(recs, tpl, closed_months={"2026-11"})
        self.assertEqual(len(cands), 1, "其他月份封账不影响")

    def test_export_and_status_guards(self):
        base = os.path.join("D:", "archive")
        p1 = os.path.join(base, "inv.pdf")
        recs = [rec(p1, amount=260, number="12345671")]
        tpl, _ = rt.normalize_template({"name": "差旅", "months": "2026-12",
                                        "keywords": ["inv"], "enabled": True})
        reset_close()
        items, _, _ = rt.upsert_template([], tpl, m.TPL_PATH)
        data, _, err, _ = mc.seal_month(mc.close_path_of(m.TPL_PATH), "2026-12",
                                        recs, templates=items, force=True)
        self.assertIsNone(err)
        fn = lambda: list(recs)  # noqa: E731
        err1 = mc.check_closed([p1], m.TPL_PATH, fn)
        self.assertEqual(err1, "该月已封账，请先解封后再追加单据")
        self.assertEqual(mc.check_closed([p1.swapcase()], m.TPL_PATH, fn), err1,
                         "Windows 大小写不敏感：改写路径大小写不得绕过封账守卫")
        self.assertIn("normcase", open(mc.__file__, encoding="utf-8").read(),
                      "守卫与指纹必须做大小写归一")
        self.assertIsNone(mc.check_closed(["D:/other/zz.pdf"], m.TPL_PATH, fn))
        self.assertEqual(mc.export_guard(None, "2026-12", m.TPL_PATH, fn), err1,
                         "按月导出已封账月份应被拒")
        self.assertIsNone(mc.export_guard(None, "2026-11", m.TPL_PATH, fn))
        self.assertEqual(mc.invoice_route_guard("/api/invoice/status",
                                                {"paths": [p1]}, m.TPL_PATH, fn),
                         {"ok": False, "error": err1, "n": 0})
        self.assertEqual(mc.invoice_route_guard("/api/invoice/pack",
                                                {"paths": [p1]}, m.TPL_PATH, fn),
                         {"ok": False, "error": err1})
        self.assertIsNone(mc.invoice_route_guard("/api/invoice/list", {},
                                                 m.TPL_PATH, fn))

    def test_monthly_closing_does_not_rewrite_invoices(self):
        """封账只写 monthly_closings.json，绝不改写 invoices.json 中的单据。"""
        with Sandbox() as sb:
            recs = [rec(os.path.join(sb.dest, "inv.pdf"), amount=260,
                        number="12345671")]
            m.save_invoices(list(recs))
            before = m.load_invoices()
            mc.seal_month(mc.close_path_of(m.TPL_PATH), "2026-12", recs,
                          force=True)
            self.assertEqual(m.load_invoices(), before)


class TestClosingOutputs(unittest.TestCase):
    def test_closing_list_html_and_csv(self):
        base = os.path.join("D:", "archive")
        recs = [rec(os.path.join(base, "inv.pdf"), amount=260, number="12345671")]
        reset_close()
        data, closing, err, _ = mc.seal_month(
            mc.close_path_of(m.TPL_PATH), "2026-12", recs,
            note="<script>alert(1)</script>", force=True)
        self.assertIsNone(err)
        rows = mc.closing_list(data)["closings"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["month"], "2026-12")

        html = mc.closing_html(data, "2026-12")
        self.assertIn("2026-12", html)
        self.assertNotIn("<script>", html, "备注必须转义")
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("src=\"http", html.lower(), "汇总页不得有外链")

        csv_text = mc.closing_csv(data, "2026-12")
        self.assertIn("2026-12", csv_text)
        self.assertIn("inv.pdf", csv_text)

        self.assertEqual(mc.closing_html(mc._empty_data(), "2026-11"), "",
                         "未封账月份汇总页为空")

    def test_api_dispatch_and_report_validation(self):
        reset_close()
        fn = lambda: []  # noqa: E731
        self.assertEqual(mc.api_dispatch("GET", "/api/nope", {}, m.TPL_PATH,
                                         fn, lambda: []),
                         {"ok": False, "error": "未知接口"})
        r = mc.api_dispatch("GET", "/api/monthly/close", {"month": ["2026-12"]},
                            m.TPL_PATH, fn, lambda: [])
        self.assertTrue(r["ok"])
        self.assertEqual(r["closings"], [])
        r = mc.api_report({"month": "2026-12", "format": "pdf"}, m.TPL_PATH)
        self.assertFalse(r["ok"])
        r = mc.api_report({"month": "2026-12", "format": "html"}, m.TPL_PATH)
        self.assertFalse(r["ok"], "未封账月份不得导出汇总")


class TestHttpMonthlyClose(unittest.TestCase):
    def test_http_full_flow_and_guards(self):
        with Sandbox() as sb:
            sb.start_server()
            reset_close()
            p = os.path.join(sb.dest, "inv.pdf")
            m.save_invoices([rec(p, "inv.pdf", 260.0, number="12345671")])

            st, d = sb.api("/api/monthly/close?month=2026-12")
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            self.assertEqual(d["count"], 1)
            self.assertFalse(d["sealed"])
            self.assertTrue(d["blockers"])

            st, d = sb.api("/api/monthly/close/seal", {"month": "2026-12"})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])
            self.assertEqual(d.get("warning_code"), "unsettled")

            st, d = sb.api("/api/monthly/close/seal",
                           {"month": "2026-12", "force": True, "note": "结清"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            self.assertEqual(len(d["closings"]), 1)
            self.assertEqual(d["closings"][0]["month"], "2026-12")

            # 封账后：状态变更、打包、清单导出均被守卫拒绝
            st, d = sb.api("/api/invoice/status",
                           {"paths": [p], "status": "reimbursed"})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])
            st, d = sb.api("/api/invoice/pack", {"paths": [p]})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])
            st, d = sb.api("/api/invoice/checklist", {"paths": [p]})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])
            # 模板候选同样排除已封账月份
            st, d = sb.api("/api/reimburse/templates/save",
                           {"name": "差旅", "months": "2026-12", "enabled": True,
                            "keywords": ["inv"]})
            self.assertTrue(d["ok"], d)
            st, d = sb.api("/api/reimburse/templates/preview?id=" +
                           d["template"]["id"])
            self.assertEqual(st, 200)
            self.assertEqual(d["count"], 0, "已封账月份不进入模板候选")

            st, d = sb.api("/api/monthly/close/report",
                           {"month": "2026-12", "format": "html"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            self.assertTrue(d["attachment"])
            self.assertIn("2026-12", d["content"])

            st, d = sb.api("/api/monthly/close/unseal",
                           {"month": "2026-12", "reason": "补一张单据"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            st, d = sb.api("/api/invoice/status",
                           {"paths": [p], "status": "reimbursed"})
            self.assertTrue(d["ok"], "解封后状态变更恢复")
            st, d = sb.api("/api/monthly/close?month=2026-12")
            self.assertFalse(d["sealed"])

            # 未封账月份不得导出汇总；守卫位于鉴权之后
            st, d = sb.api("/api/monthly/close/report",
                           {"month": "2026-11", "format": "html"})
            self.assertFalse(d["ok"])
            with open(m.__file__, encoding="utf-8") as f:
                src = f.read()
            self.assertLess(src.find("if not self.guard()"),
                            src.find('"/api/monthly/close"'))
            self.assertLess(src.find("if not self.guard(need_token=True)"),
                            src.find('monthly_close.api_dispatch("POST"'))

    def test_http_month_and_format_validation(self):
        with Sandbox() as sb:
            sb.start_server()
            st, d = sb.api("/api/monthly/close/seal", {"month": "2026-99"})
            self.assertFalse(d["ok"])
            st, d = sb.api("/api/monthly/close/unseal",
                           {"month": "2026-12", "reason": ""})
            self.assertFalse(d["ok"])
            st, d = sb.api("/api/monthly/close/report",
                           {"month": "2026-12", "format": "pdf"})
            self.assertFalse(d["ok"])


class TestFrontendAndStaticSafety(unittest.TestCase):
    def test_frontend_bindings_i18n_and_static_safety(self):
        html = web_ui.HTML
        for k in ("mcmonth", "mcinv", "mcreport", "mcstate", "mcinvbox",
                  "mcforce", "mcnote", "mcseal", "mctb", "mcempty"):
            self.assertIn(k, html)
        js = web_app_v2.JS_V2
        for k in ("/api/monthly/close", "loadClose", "mcRenderInv",
                  "mcRenderList", "initClose", "mcReport"):
            self.assertIn(k, js)
        for k in ("v2.mc_title", "v2.mc_hint", "v2.mc_seal", "v2.mc_unseal",
                  "v2.mc_seal_confirm", "v2.mc_unseal_confirm",
                  "v2.mc_state_sealed", "v2.mc_state_open", "v2.mc_stat",
                  "v2.mc_block", "v2.mc_sealed", "v2.mc_unsealed",
                  "v2.mc_reason_need", "v2.mc_report_done", "v2.mc_empty"):
            self.assertIn(k, m.V2_STRINGS)
            self.assertIn("zh", m.V2_STRINGS[k])
            self.assertIn("en", m.V2_STRINGS[k])
        with open(mc.__file__, encoding="utf-8") as f:
            src = f.read().lower()
        for bad in ("subprocess", "urllib", "requests.", "shutil.rmtree",
                    "os.remove", "os.unlink"):
            self.assertNotIn(bad, src)
        # 封账只写精确状态文件，绝不触碰归档与源目录写操作
        self.assertNotIn("shutil.copy", src)
        self.assertNotIn("guard_destination", src)

    def test_v2_strings_merge_and_budget(self):
        self.assertIn("v2.mc_title", m.V2_STRINGS)
        src = open(m.__file__, encoding="utf-8").read()
        self.assertLessEqual(len(src), 250000, "test_19 主模块体积上限")
        # 安全加固回归：CSRF 常量时间比较、请求体 32MB 上限
        self.assertIn('hmac.compare_digest(self.headers.get("X-CSRF-Token") '
                      'or "", CSRF_TOKEN)', src)
        self.assertIn("min(n, 1 << 25)", src)


if __name__ == "__main__":
    unittest.main()
