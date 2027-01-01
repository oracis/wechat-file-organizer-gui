# -*- coding: utf-8 -*-
"""P2 四件套测试：源-副本腾空间向导 / 别名 CSV 导入 / PDF 状态复核 / 到期提醒与项目视图。"""
import csv
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402
import space_wizard  # noqa: E402
import alias_import  # noqa: E402
import pdf_status  # noqa: E402
import pdfocr  # noqa: E402
import due_reminder  # noqa: E402
import p2_api  # noqa: E402
import web_app_v3  # noqa: E402

BASE = sandbox.BASE_DIR


class TestSpaceWizard(unittest.TestCase):
    def test_item_key_stable_and_case_normalized(self):
        a = space_wizard.item_key(r"C:\A\B.txt", r"C:\Dest\B.txt")
        b = space_wizard.item_key(r"c:\a\b.txt", r"c:\dest\b.txt")
        self.assertEqual(a, b)
        self.assertEqual(len(a), 16)

    def test_analyze_all_reasons(self):
        good = {"src": "/s/ok.txt", "dst": "/d/ok.txt", "sha256": "H", "size": 12,
                "action": "archive", "status": "active"}
        recs = [
            dict(good, src="/s/un.txt"),       # unauthorized
            dict(good, dst="/d/un.txt"),       # copy_denied
            dict(good, dst="/d/missing.txt"),  # dst_missing
            dict(good, src="/s/dch.txt", dst="/d/dch.txt"),    # dst_changed
            dict(good, src="/s/sch.txt", dst="/d/sch.txt"),    # src_changed
            dict(good, src="/s/ok.txt", dst="/d/ok.txt"),      # ready
        ]
        def h(p):
            return "X" if p in ("/d/dch.txt", "/s/sch.txt") else "H"
        auth = lambda p: not p.endswith("un.txt")
        copy = lambda p: not p.endswith("un.txt")
        out = space_wizard.analyze(recs, auth, copy, h,
                                   lambda p: os.path.basename(p) != "missing.txt")
        by_src = {x["src"]: x["reason"] for x in out}
        self.assertEqual(by_src["/s/un.txt"], "unauthorized")
        self.assertEqual(by_src["/s/dch.txt"], "dst_changed")
        self.assertEqual(by_src["/s/sch.txt"], "src_changed")
        self.assertTrue(next(x for x in out if x["src"] == "/s/ok.txt")["ready"])

    def test_undone_records_excluded(self):
        r = {"src": "/s/a.txt", "dst": "/d/a.txt", "sha256": "H",
             "action": "archive", "status": "undone"}
        self.assertEqual(space_wizard.analyze([r], lambda p: True,
                                              lambda p: True, lambda p: "H"), [])

    def test_sandbox_preview_confirm_recycle(self):
        with sandbox.Sandbox() as sb:
            src = os.path.join(sb.src, "工资表.pdf")
            dst = os.path.join(sb.dest, "文档", "工资表.pdf")
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(src, "wb") as f:
                f.write(b"PAYROLL")
            with open(dst, "wb") as f:
                f.write(b"PAYROLL")
            rec = {"action": "archive", "status": "active", "src": src, "dst": dst,
                   "sha256": m.sha256(dst), "size": 7}
            with open(m.ARCHIVE_LOG_PATH, "w", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            pv = space_wizard.preview(m)
            self.assertEqual(pv["summary"]["ready"], 1)
            key = pv["items"][0]["key"]
            cf = space_wizard.confirm([key], m)
            self.assertTrue(cf["ok"])
            tok = cf["confirm_token"]
            self.assertFalse(space_wizard.recycle([key], "bad-token", m)["ok"])
            with mock.patch.object(space_wizard, "recycle_sources",
                                   return_value=(1, [])) as recyc:
                res = space_wizard.recycle([key], tok, m)
                self.assertTrue(res["ok"])
                self.assertEqual(res["recycled"], 1)
                recyc.assert_called_once()
            # 令牌一次性：复用应拒绝
            with mock.patch.object(space_wizard, "recycle_sources", return_value=(1, [])):
                self.assertFalse(space_wizard.recycle([key], tok, m)["ok"])

    def test_recycle_sources_fail_closed_on_non_windows(self):
        if os.name != "nt":
            self.skipTest("非 Windows 平台无系统回收站 API")
        n, fails = space_wizard.recycle_sources(["C:/nonexistent/file.txt"])
        self.assertEqual(n, 0)
        self.assertEqual(fails, [])


class TestAliasCsvImport(unittest.TestCase):
    def test_parse_csv_bom_header(self):
        raw = ("\ufeff发送人,别名,类型,项目\n"
               "张三,张工;zs,contact,华东\n"
               "李四,小李,contact,\n").encode("utf-8")
        groups, stat = alias_import.parse_csv(raw)
        self.assertEqual(stat["skipped"], 0)
        canon = {g["canonical"]: g for g in groups}
        self.assertIn("张三", canon)
        self.assertIn("张工", canon["张三"]["aliases"])

    def test_parse_csv_gb18030_headerless(self):
        raw = "王五,小王,老五\n".encode("gb18030")
        groups, _ = alias_import.parse_csv(raw)
        self.assertEqual(groups[0]["canonical"], "王五")
        self.assertEqual(set(groups[0]["aliases"]), {"小王", "老五"})

    def test_parse_csv_rejects_binary_and_oversize(self):
        with self.assertRaises(ValueError):
            alias_import.parse_csv(b"a\x00b,c")
        with self.assertRaises(ValueError):
            alias_import.parse_csv("x" * (alias_import.MAX_BYTES + 1))

    def test_merge_groups_dedupes_and_caps(self):
        existing = [{"kind": "contact", "canonical": "张三", "aliases": ["张工"]}]
        imported = [{"kind": "contact", "canonical": "张三",
                     "aliases": ["张工", "zs"]},
                    {"kind": "project", "canonical": "华东", "aliases": ["HD"]}]
        merged, stat = alias_import.merge_groups(existing, imported)
        self.assertEqual(stat["added"], 1)
        self.assertEqual(stat["merged"], 1)
        by = {(g["kind"], g["canonical"]): g for g in merged}
        self.assertEqual(by[("contact", "张三")]["aliases"], ["张工", "zs"])

    def test_api_import_saves_and_reports(self):
        with sandbox.Sandbox() as sb:
            res = alias_import.api_import("规范名称,别名\n赵六,小赵\n", "merge", m)
            self.assertTrue(res["ok"])
            self.assertEqual(res["added"], 1)
            self.assertTrue(os.path.isfile(m.ALIASES_PATH))
            self.assertFalse(alias_import.api_import(b"\x00bad", "merge", m)["ok"])


class TestPdfStatus(unittest.TestCase):
    def test_status_reasons(self):
        self.assertTrue(pdf_status.status(lambda: "pymupdf", lambda: object(),
                                          lambda: True)["ready"])
        s = pdf_status.status(lambda: "", lambda: None, lambda: False)
        self.assertEqual(set(s["reasons"]), {"no_renderer", "no_font", "no_ocr"})
        self.assertFalse(s["ready"])

    def test_explain_meta(self):
        self.assertEqual(pdf_status.explain_meta({"encrypted": True, "pages": 9}),
                         ["encrypted", "limit"])
        self.assertEqual(pdf_status.explain_meta({"scanned": True}), ["scanned"])

    def test_api_status_uses_ocr_engine_probe(self):
        # ocr_image 是需要图片路径的识别函数，无参调用恒为空串；
        # 状态接口必须探测 ocr_engine，否则 ready 恒为 false 且误报 no_ocr。
        import p2_api
        with mock.patch.object(m, "ocr_engine", return_value=("windows", "")), \
             mock.patch.object(pdfocr, "available", return_value="pymupdf"), \
             mock.patch.object(pdf_status.pdfout, "find_cjk_font",
                               return_value="C:/Windows/Fonts/msyh.ttc"):
            s = p2_api.dispatch("GET", "/api/p2/pdf/status")
            self.assertTrue(s["ocr"])
            self.assertTrue(s["ready"])
            self.assertEqual(s["reasons"], [])
            self.assertEqual(p2_api.dispatch("GET", "/api/p2/status")["pdf"], s)

    def test_page_review_guard_and_text_layer(self):
        with sandbox.Sandbox() as sb:
            self.assertFalse(pdf_status.page_review("C:/outside/any.pdf", m)["ok"])
            p = os.path.join(sb.dest, "a.pdf")
            with open(p, "wb") as f:
                f.write(b"%PDF-1.4\n")
            with mock.patch.object(pdf_status.pdfout, "pdf_meta_file",
                                   return_value={"pages": 2}), \
                 mock.patch.object(pdf_status.pdfout, "page_texts",
                                   return_value=["第一页字", "第二页字"]):
                res = pdf_status.page_review(p, m)
                self.assertTrue(res["ok"])
                self.assertEqual(res["source"], "text")
                self.assertEqual(len(res["pages"]), 2)
                self.assertEqual(res["pages"][0]["text"], "第一页字")
            with mock.patch.object(pdf_status.pdfout, "pdf_meta_file",
                                   return_value={"encrypted": True}):
                self.assertEqual(pdf_status.page_review(p, m)["error"], "encrypted")


class TestDueReminder(unittest.TestCase):
    def test_extract_due_fields_and_title(self):
        self.assertEqual(due_reminder.extract_due(
            {"fields": {"到期日": "2027-02-15"}}), "2027-02-15")
        self.assertEqual(due_reminder.extract_due(
            {"due_date": "2027/3/1"}), "2027-03-01")
        self.assertEqual(due_reminder.extract_due(
            {"title": "合同有效期至2027年12月31日"}), "2027-12-31")
        self.assertEqual(due_reminder.extract_due({"title": "普通发票"}), "")
        self.assertEqual(due_reminder.extract_due({"fields": {"到期日": "2027-02-30"}}), "")

    def test_due_list_levels_and_exclusions(self):
        recs = [
            {"title": "A", "due_date": "2026-12-01", "status": "pending"},
            {"title": "B", "due_date": "2027-01-10", "status": "pending"},
            {"title": "C", "due_date": "2027-02-10", "status": "submitted"},
            {"title": "D", "due_date": "2028-01-01", "status": "pending"},
            {"title": "E", "due_date": "2026-11-01", "status": "excluded"},
        ]
        res = due_reminder.due_list(recs, today="2027-01-01", window=90)
        levels = [(x["title"], x["level"]) for x in res["items"]]
        self.assertEqual(levels, [("A", "overdue"), ("B", "due_soon"),
                                  ("C", "upcoming")])
        self.assertEqual(res["summary"]["total"], 3)

    def test_views_crud_and_atomic_fallback(self):
        with sandbox.Sandbox() as sb:
            v = due_reminder.normalize_view({"name": "华东差旅", "projects": "华东,差旅",
                                             "months": "2027-01,无效", "due_window": "30"})
            self.assertEqual(v["months"], ["2027-01"])
            self.assertTrue(due_reminder.save_views([v], m.P2_VIEWS_PATH))
            loaded = due_reminder.load_views(m.P2_VIEWS_PATH)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["name"], "华东差旅")
            with open(m.P2_VIEWS_PATH, "w", encoding="utf-8") as f:
                f.write("CORRUPT")
            self.assertEqual(due_reminder.load_views(m.P2_VIEWS_PATH), [])

    def test_match_view_filters(self):
        view = {"projects": ["华东"], "months": ["2027-01"], "doc_types": ["invoice"]}
        recs = [
            {"title": "A", "project": "华东", "month": "2027-01", "doc_type": "invoice"},
            {"title": "B", "project": "华北", "month": "2027-01", "doc_type": "invoice"},
            {"title": "C", "project": "华东", "month": "2027-01", "doc_type": "contract",
             "status": "undone"},
        ]
        res = due_reminder.match_view(recs, view)
        self.assertEqual(res["count"], 1)
        self.assertEqual(res["items"][0]["title"], "A")


class TestP2ApiAndFrontend(unittest.TestCase):
    def test_unknown_route(self):
        self.assertEqual(p2_api.dispatch("GET", "/api/p2/nope")["error"], "unknown_route")

    def test_http_routes_with_auth(self):
        with sandbox.Sandbox() as sb:
            sb.start_server()
            st, d = sb.api("/api/p2/status")
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            self.assertIn("space", d)
            st, d = sb.api("/api/p2/pdf/status")
            self.assertEqual(st, 200)
            self.assertIn("reasons", d)
            st, d = sb.api("/api/p2/views/save", {"name": "本月合同", "due_window": 30})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            st, d = sb.api("/api/p2/views")
            self.assertEqual(st, 200)
            self.assertEqual(len(d["views"]), 1)
            st, d = sb.api("/api/p2/aliases/import",
                           {"csv": "规范名称,别名\n孙七,小孙\n"})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            # 无 CSRF 写操作应被拒
            st, _hd, _body = sb.http("/api/p2/views/delete",
                                     data={"id": "x"},
                                     headers={"X-CSRF-Token": ""})
            self.assertIn(st, (403, 415))

    def test_frontend_strings_and_bindings(self):
        for key in ("v2.sw_title", "v2.ai_import", "v2.ps_title",
                    "v2.dr_title", "v2.dr_view_save"):
            self.assertIn(key, m.V2_STRINGS)
            self.assertEqual(set(m.V2_STRINGS[key]), {"zh", "en"})
        for token in ("loadSpaceWizard", "p2ImportCsv", "loadP2PdfStatus",
                      "loadDueReminders", "p2RecycleSources"):
            self.assertIn(token, web_app_v3.JS_V3)
        self.assertIn("web_app_v3.JS_V3", open(os.path.join(
            BASE, "web_ui.py"), encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main(verbosity=2)
