# -*- coding: utf-8 -*-
"""单元测试：自动归档规则（匹配、预览、执行、增删改查、持久化）。"""
import os
import sys
import json
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


def make_file(name="张三-合同.pdf", cat="documents", month="2026-11",
              sender="张三", mtime=None, path=None):
    return {"path": path or ("C:/fake/" + name), "name": name,
            "size": 10, "mtime": time.time() if mtime is None else mtime,
            "month": month, "cat": cat, "sender": sender}


class TestRuleMatch(unittest.TestCase):
    def test_empty_rule_matches_everything(self):
        self.assertTrue(m.rule_match(make_file(), m._normalize_rule({})))

    def test_disabled_never_matches(self):
        r = m._normalize_rule({"enabled": False})
        self.assertFalse(m.rule_match(make_file(), r))

    def test_sender_substring_case_insensitive(self):
        r = m._normalize_rule({"sender": "家长"})
        self.assertTrue(m.rule_match(make_file(sender="三年级家长群"), r))
        self.assertFalse(m.rule_match(make_file(sender="同事群"), r))
        r2 = m._normalize_rule({"sender": "abc"})
        self.assertTrue(m.rule_match(make_file(sender="ABC群"), r2))

    def test_keyword_in_name(self):
        r = m._normalize_rule({"keyword": "通知"})
        self.assertTrue(m.rule_match(make_file(name="开学通知.pdf"), r))
        self.assertFalse(m.rule_match(make_file(name="合同.pdf"), r))

    def test_category_filter(self):
        r = m._normalize_rule({"cats": ["images"]})
        self.assertTrue(m.rule_match(make_file(cat="images"), r))
        self.assertFalse(m.rule_match(make_file(cat="documents"), r))

    def test_month_range(self):
        r = m._normalize_rule({"month_from": "2026-09", "month_to": "2026-11"})
        self.assertTrue(m.rule_match(make_file(month="2026-09"), r))
        self.assertTrue(m.rule_match(make_file(month="2026-11"), r))
        self.assertFalse(m.rule_match(make_file(month="2026-08"), r))
        self.assertFalse(m.rule_match(make_file(month="2026-12"), r))
        self.assertFalse(m.rule_match(make_file(month=""), r))

    def test_month_derived_from_mtime_when_missing(self):
        r = m._normalize_rule({"month_from": "2026-12"})
        ts = time.mktime((2026, 12, 5, 12, 0, 0, 0, 0, -1))
        f = make_file(month="", mtime=ts)
        self.assertTrue(m.rule_match(f, r))

    def test_days_window(self):
        now = time.time()
        r = m._normalize_rule({"days": 7})
        self.assertTrue(m.rule_match(make_file(mtime=now - 3600), r))
        self.assertFalse(m.rule_match(make_file(mtime=now - 8 * 86400), r))
        self.assertFalse(m.rule_match(make_file(mtime=0), r))  # 无 mtime 视为不匹配

    def test_and_combination(self):
        r = m._normalize_rule({"sender": "张三", "cats": ["documents"],
                               "keyword": "合同", "month_from": "2026-01"})
        self.assertTrue(m.rule_match(make_file(), r))
        self.assertFalse(m.rule_match(make_file(name="张三-报表.xlsx"), r))
        self.assertFalse(m.rule_match(make_file(month="2025-12"), r))


class TestRulePreview(unittest.TestCase):
    def test_preview_all_enabled_rules(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            sb.mkwechat("acc1", "2026-11", "李四-报表.xlsx", b"B")
            m.rule_save({"name": "张三", "sender": "张三", "subdir": "张三"})
            res = m.rule_preview()
            self.assertEqual([x["name"] for x in res["items"]], ["张三-合同.pdf"])
            self.assertEqual(len(res["rules"]), 1)

    def test_preview_specific_rule(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            sb.mkwechat("acc1", "2026-11", "李四-报表.xlsx", b"B")
            r1 = m.rule_save({"name": "张三", "sender": "张三"})
            m.rule_save({"name": "李四", "sender": "李四"})
            res = m.rule_preview(rid=r1["id"])
            self.assertEqual(len(res["items"]), 1)
            self.assertEqual(res["items"][0]["sender"], "张三")

    def test_preview_unsaved_rule(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            res = m.rule_preview(rule={"sender": "张三", "subdir": "../../evil"})
            self.assertEqual(len(res["items"]), 1)
            self.assertEqual(res["items"][0]["subdir"], "evil")

    def test_preview_limit_truncates(self):
        with Sandbox() as sb:
            for i in range(5):
                sb.mkwechat("acc1", "2026-11", "张三-%d.pdf" % i, b"x")
            m.rule_save({"name": "张三", "sender": "张三"})
            res = m.rule_preview(limit=3)
            self.assertEqual(len(res["items"]), 3)
            self.assertTrue(res["truncated"])

    def test_preview_without_rules(self):
        with Sandbox():
            self.assertEqual(m.rule_preview(), {"items": [], "rules": [], "truncated": False})

    def test_first_matching_rule_claims_file(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            m.rule_save({"name": "规则一", "sender": "张三"})
            m.rule_save({"name": "规则二", "cats": ["documents"]})
            res = m.rule_preview()
            self.assertEqual(len(res["items"]), 1)
            self.assertEqual(res["items"][0]["rule_name"], "规则一")


class TestRulesApply(unittest.TestCase):
    def test_apply_copies_template_and_tag(self):
        with Sandbox() as sb:
            src = sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"CONTRACT")
            r = m.rule_save({"name": "张三", "sender": "张三", "subdir": "家长群/合同",
                             "template": "[原名]", "tag": "重要"})
            res = m.rules_apply(ids=[r["id"]])
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["n"], 1)
            target = os.path.join(sb.dest, "家长群", "合同", "张三-合同.pdf")
            self.assertTrue(os.path.isfile(target))
            self.assertEqual(sb.read(target), b"CONTRACT")
            self.assertIn("重要", m.tags_of(target))
            # 源文件仍在
            self.assertTrue(os.path.isfile(src))

    def test_apply_skips_existing_content(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"SAME")
            sb.mkfile("已有.pdf", b"SAME", base=sb.dest)
            r = m.rule_save({"name": "张三", "sender": "张三", "subdir": "x"})
            res = m.rules_apply(ids=[r["id"]])
            self.assertEqual(res["n"], 0)
            self.assertEqual(res["skipped"], 1)
            self.assertFalse(os.path.exists(os.path.join(sb.dest, "x", "张三-合同.pdf")))

    def test_second_apply_is_deduped(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            r = m.rule_save({"name": "张三", "sender": "张三", "subdir": "x",
                             "template": "[原名]"})
            self.assertEqual(m.rules_apply(ids=[r["id"]])["n"], 1)
            res = m.rules_apply(ids=[r["id"]])
            self.assertEqual(res["n"], 0)
            self.assertEqual(res["skipped"], 1)

    def test_overlapping_rules_only_first_wins(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            m.rule_save({"name": "规则一", "subdir": "one"})
            m.rule_save({"name": "规则二", "subdir": "two"})
            res = m.rules_apply()
            self.assertEqual(res["n"], 1)
            self.assertTrue(os.path.isfile(os.path.join(sb.dest, "one", "张三-合同.pdf")))
            self.assertFalse(os.path.exists(os.path.join(sb.dest, "two", "张三-合同.pdf")))

    def test_auto_only_runs_auto_rules(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            auto = m.rule_save({"name": "自动", "auto": True, "sender": "张三", "subdir": "auto"})
            manual = m.rule_save({"name": "手动", "sender": "张三", "subdir": "manual"})
            res = m.rules_apply(auto=True)
            self.assertEqual(res["rules"], 1)
            self.assertEqual(res["n"], 1)
            self.assertTrue(os.path.isfile(os.path.join(sb.dest, "auto", "张三-合同.pdf")))
            self.assertFalse(os.path.exists(os.path.join(sb.dest, "manual", "张三-合同.pdf")))
            m.rule_delete(auto["id"])
            self.assertEqual(m.rules_apply(auto=True)["n"], 0)

    def test_ids_filter_and_disabled(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            r1 = m.rule_save({"name": "r1", "subdir": "r1"})
            r2 = m.rule_save({"name": "r2", "subdir": "r2"})
            m.rule_toggle(r2["id"], False)
            res = m.rules_apply(ids=[r2["id"]])
            self.assertEqual(res["rules"], 0)
            self.assertEqual(res["n"], 0)
            res = m.rules_apply(ids=[r1["id"]])
            self.assertEqual(res["n"], 1)

    def test_no_rules_returns_zero(self):
        with Sandbox():
            self.assertEqual(m.rules_apply(),
                             {"ok": True, "n": 0, "skipped": 0, "failed": [], "rules": 0})

    def test_traversal_subdir_stays_inside_dest(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            r = m.rule_save({"name": "x", "subdir": "../../../outside", "template": "[原名]"})
            res = m.rules_apply(ids=[r["id"]])
            self.assertEqual(res["n"], 1)
            self.assertTrue(os.path.isfile(os.path.join(sb.dest, "outside", "张三-合同.pdf")))
            self.assertFalse(os.path.exists(os.path.join(os.path.dirname(sb.dest), "outside")))

    def test_name_collision_in_dest(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            sb.mkfile("x/张三-合同.pdf", b"OTHER", base=sb.dest)
            r = m.rule_save({"name": "x", "subdir": "x", "template": "[原名]"})
            res = m.rules_apply(ids=[r["id"]])
            self.assertEqual(res["n"], 1)
            self.assertTrue(os.path.isfile(os.path.join(sb.dest, "x", "张三-合同 (1).pdf")))

    def test_explicit_files_argument(self):
        with Sandbox() as sb:
            p = sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            m.rule_save({"name": "x", "subdir": "x", "template": "[原名]"})
            st = m.source_files([sb.src])[0]
            res = m.rules_apply(files=[st])
            self.assertEqual(res["n"], 1)
            self.assertTrue(os.path.isfile(os.path.join(sb.dest, "x", "张三-合同.pdf")))

    def test_missing_source_file_is_ignored(self):
        with Sandbox():
            m.rule_save({"name": "x", "subdir": "x"})
            fake = make_file(path="C:/definitely/not/here.pdf")
            res = m.rules_apply(files=[fake])
            self.assertEqual(res["n"], 0)
            self.assertEqual(res["failed"], [])

    def test_apply_writes_report(self):
        with Sandbox() as sb:
            sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
            m.rule_save({"name": "x", "subdir": "x"})
            m.rules_apply()
            rec = m.list_reports()[0]
            self.assertEqual(rec["action"], "rule_apply")
            self.assertEqual(rec["rules"], 1)


class TestRulesCrud(unittest.TestCase):
    def test_save_insert_then_update(self):
        with Sandbox() as sb:
            r = m.rule_save({"name": "原名", "sender": "张三"})
            r2 = m.rule_save({"id": r["id"], "name": "改名", "sender": "李四"})
            self.assertEqual(len(m.rules_list()), 1)
            self.assertEqual(r2["id"], r["id"])
            self.assertEqual(r2["created"], r["created"])
            self.assertEqual(m.rules_list()[0]["name"], "改名")

    def test_save_persists_and_loads(self):
        with Sandbox() as sb:
            r = m.rule_save({"name": "持久化", "subdir": "a/b", "tag": "重点"})
            self.assertTrue(os.path.isfile(m.RULES_PATH))
            m.RULES.clear()
            m.load_rules()
            loaded = m.rules_list()
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["id"], r["id"])
            self.assertEqual(loaded[0]["subdir"], "a/b")
            with open(m.RULES_PATH, encoding="utf-8") as f:
                self.assertEqual(json.load(f)[0]["name"], "持久化")

    def test_load_invalid_file_clears(self):
        with Sandbox() as sb:
            os.makedirs(os.path.dirname(m.RULES_PATH), exist_ok=True)
            with open(m.RULES_PATH, "w", encoding="utf-8") as f:
                f.write("not json")
            m.RULES.append({"id": "x"})
            m.load_rules()
            self.assertEqual(m.RULES, [])

    def test_load_skips_non_dict_entries_and_normalizes(self):
        with Sandbox() as sb:
            os.makedirs(os.path.dirname(m.RULES_PATH), exist_ok=True)
            with open(m.RULES_PATH, "w", encoding="utf-8") as f:
                json.dump([{"name": "a", "subdir": "../x"}, "bad", 1], f)
            m.load_rules()
            self.assertEqual(len(m.RULES), 1)
            self.assertEqual(m.RULES[0]["subdir"], "x")

    def test_delete(self):
        with Sandbox() as sb:
            r = m.rule_save({"name": "x"})
            self.assertTrue(m.rule_delete(r["id"]))
            self.assertFalse(m.rule_delete(r["id"]))
            self.assertEqual(m.rules_list(), [])

    def test_toggle(self):
        with Sandbox() as sb:
            r = m.rule_save({"name": "x"})
            self.assertTrue(m.rule_toggle(r["id"], False))
            self.assertFalse(m.rules_list()[0]["enabled"])
            self.assertTrue(m.rule_toggle(r["id"], True))
            self.assertTrue(m.rules_list()[0]["enabled"])
            self.assertFalse(m.rule_toggle("missing", False))

    def test_list_is_a_copy(self):
        with Sandbox() as sb:
            m.rule_save({"name": "x"})
            snapshot = m.rules_list()
            snapshot[0]["name"] = "被外部篡改"
            self.assertEqual(m.rules_list()[0]["name"], "x")

    def test_save_normalizes_input(self):
        with Sandbox() as sb:
            r = m.rule_save({"name": "", "cats": "documents,bad", "days": -1,
                             "month_to": "2026-99", "subdir": "../../evil"})
            self.assertEqual(r["name"], "未命名规则")
            self.assertEqual(r["cats"], ["documents"])
            self.assertEqual(r["days"], 0)
            self.assertEqual(r["month_to"], "")
            self.assertEqual(r["subdir"], "evil")


if __name__ == "__main__":
    unittest.main(verbosity=2)
