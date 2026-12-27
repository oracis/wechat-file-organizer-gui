# -*- coding: utf-8 -*-
"""单元测试：v2.12 联系人/项目别名映射与可解释归属线索。"""
import os
import sys
import json
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import alias  # noqa: E402
import wechat_manager as m  # noqa: E402


def contact(canonical, terms=(), project="", kind="contact"):
    return {"kind": kind, "canonical": canonical, "aliases": list(terms),
            "project": project}


class TestAliasPure(unittest.TestCase):
    def test_normalize_groups_filters_and_dedups(self):
        raw = [
            contact("张三", ["张工", "张", "1234", "a*b", "zs", "张工"]),
            contact("张三", ["另一个"]),
            contact("华东项目", ["华东", "hd"], kind="project", project="不该保留"),
            {"kind": "weird", "canonical": "李四", "aliases": ["李工"]},
            {"canonical": "  "},
        ]
        groups = alias.normalize_groups(raw)
        self.assertEqual(len(groups), 3)
        self.assertEqual(groups[0]["aliases"], ["张工", "zs"])
        self.assertEqual(groups[1]["canonical"], "华东项目")
        self.assertEqual(groups[1]["project"], "")
        self.assertEqual(groups[2]["kind"], "contact")
        self.assertEqual(groups[0]["id"], alias.group_id({"kind": "contact", "canonical": "张三"}))
        for g in groups:
            self.assertTrue(g["id"].startswith("a"))
            self.assertNotIn("/", g["id"])

    def test_normalize_groups_respects_limits(self):
        many = [contact("项目%d" % i, ["别名%d" % i], kind="project") for i in range(150)]
        self.assertEqual(len(alias.normalize_groups(many)), alias.MAX_GROUPS)
        g = contact("张三", ["甲%d" % i for i in range(30)])
        self.assertEqual(len(alias.normalize_groups([g])[0]["aliases"]), alias.MAX_ALIASES)
        self.assertEqual(alias.normalize_groups("not a list"), [])

    def test_contact_alias_hit_and_evidence(self):
        groups = alias.normalize_groups([contact("张三", ["张工", "zs"], project="华东项目")])
        c = alias.explain("张工-报价单.pdf", "/archive/文档/张工-报价单.pdf", groups=groups)
        self.assertEqual(c["sender"], "张三")
        self.assertEqual(c["project"], "华东项目")
        self.assertEqual(c["confidence"], 72)
        self.assertEqual(c["source"], "alias")
        self.assertFalse(c["ambiguous"])
        kinds = [e["kind"] for e in c["evidence"]]
        self.assertIn("alias_contact", kinds)
        self.assertEqual([e for e in c["evidence"] if e["kind"] == "alias_contact"][0]["term"], "张工")

    def test_alias_matches_filename_prefix_boosts_confidence(self):
        groups = alias.normalize_groups([contact("张三", ["张工"])])
        c = alias.explain("张三-合同.pdf", "/a/张三-合同.pdf", groups=groups, prefix="张三")
        self.assertEqual(c["confidence"], 82)
        self.assertFalse(c["ambiguous"])

    def test_alias_covering_prefix_boosts_confidence(self):
        groups = alias.normalize_groups([contact("张三", ["张工"])])
        c = alias.explain("张工-合同.pdf", "/a/张工-合同.pdf", groups=groups, prefix="张工")
        self.assertEqual(c["sender"], "张三")
        self.assertEqual(c["confidence"], 82)
        self.assertFalse(c["ambiguous"])

    def test_alias_conflicts_with_prefix_is_flagged(self):
        groups = alias.normalize_groups([contact("张三", ["张工"])])
        c = alias.explain("张工-交接.pdf", "/a/张工-交接.pdf", groups=groups, prefix="李四")
        self.assertEqual(c["sender"], "张三")
        self.assertEqual(c["confidence"], 45)
        self.assertTrue(c["ambiguous"])
        self.assertIn("conflict", [e["kind"] for e in c["evidence"]])

    def test_multiple_contact_groups_do_not_guess(self):
        groups = alias.normalize_groups([contact("张三", ["张工"]), contact("李四", ["李经理"])])
        c = alias.explain("张工与李经理-会议纪要.pdf", "/a/x.pdf", groups=groups)
        self.assertEqual(c["sender"], "")
        self.assertEqual(c["confidence"], 35)
        self.assertEqual(c["source"], "conflict")
        self.assertTrue(c["ambiguous"])

    def test_project_alias_only_sets_project(self):
        groups = alias.normalize_groups([contact("华东项目", ["HD", "华东"], kind="project")])
        c = alias.explain("HD年度报价.xlsx", "/a/HD年度报价.xlsx", groups=groups)
        self.assertEqual(c["sender"], "")
        self.assertEqual(c["project"], "华东项目")
        self.assertEqual(c["confidence"], 50)
        self.assertEqual(c["source"], "project_alias")

    def test_manual_label_wins_and_keeps_project_clue(self):
        p = "/a/张工-合同.pdf"
        groups = alias.normalize_groups([contact("张三", ["张工"], project="华东项目")])
        c = alias.explain("张工-合同.pdf", p, marks={os.path.abspath(p): "财务部"},
                          groups=groups, prefix="张工")
        self.assertEqual(c["sender"], "财务部")
        self.assertEqual(c["confidence"], 100)
        self.assertEqual(c["source"], "manual")
        self.assertEqual(c["project"], "华东项目")
        self.assertEqual([e["kind"] for e in c["evidence"]][0], "manual")

    def test_ascii_alias_requires_word_boundary(self):
        groups = alias.normalize_groups([contact("张三", ["zs"])])
        self.assertEqual(alias.explain("zs-合同.pdf", groups=groups)["sender"], "张三")
        self.assertEqual(alias.explain("zzs-合同.pdf", groups=groups)["sender"], "")

    def test_directory_path_is_also_a_clue(self):
        groups = alias.normalize_groups([contact("华东项目", ["HD"], kind="project")])
        c = alias.explain("报价单.xlsx", "/archive/华东项目/报价单.xlsx", groups=groups)
        self.assertEqual(c["project"], "华东项目")

    def test_no_clue_explains_boundary(self):
        c = alias.explain("Unit1-学情.pdf", "/a/Unit1-学情.pdf", groups=[])
        self.assertEqual(c["sender"], "")
        self.assertEqual(c["confidence"], 0)
        self.assertEqual(c["source"], "unknown")
        self.assertEqual(c["evidence"], [{"kind": "unknown", "value": ""}])


class TestAliasIntegration(unittest.TestCase):
    def test_alias_persistence_and_reload(self):
        with Sandbox() as sb:
            orig = list(m.ALIASES)
            try:
                groups = alias.normalize_groups([contact("张三", ["张工"], project="华东项目")])
                self.assertTrue(m.save_aliases(groups))
                self.assertTrue(os.path.isfile(m.ALIASES_PATH))
                with open(m.ALIASES_PATH, encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["version"], 1)
                m.ALIASES = []
                m.load_aliases()
                self.assertEqual(len(m.ALIASES), 1)
                self.assertEqual(m.sender_of("/a/张工-合同.pdf", "张工-合同.pdf"), "张三")
            finally:
                m.ALIASES = orig

    def test_files_carry_clue_and_rules_benefit(self):
        with Sandbox() as sb:
            orig = list(m.ALIASES)
            try:
                sb.mkwechat("acc1", "2026-12", "张工-合同.pdf", b"DATA")
                m.ALIASES = alias.normalize_groups([contact("张三", ["张工"])])
                files = m.source_files([sb.src])
                self.assertEqual(files[0]["sender"], "张三")
                self.assertEqual(files[0]["clue"]["confidence"], 82)
                self.assertEqual(files[0]["clue"]["source"], "alias")
                r = m.rule_save({"name": "张三合同", "sender": "张三", "subdir": "张三"})
                pv = m.rule_preview(rule=r)
                self.assertEqual(len(pv["items"]), 1)
                m.rules_apply(ids=[r["id"]])
                dst = m.dest_files()
                self.assertEqual(len(dst), 1)
                self.assertEqual(dst[0]["clue"]["sender"], "张三")
            finally:
                m.ALIASES = orig

    def test_http_alias_crud_and_clue(self):
        with Sandbox() as sb:
            sb.start_server()
            p = sb.mkfile("src/张工-合同.pdf", b"DATA", base=sb.src)
            st, d = sb.api("/api/aliases")
            self.assertEqual(st, 200)
            self.assertEqual(d["groups"], [])
            st, d = sb.api("/api/aliases/save", {"groups": [
                contact("张三", ["张工"], project="华东项目")]})
            self.assertTrue(d["ok"])
            self.assertEqual(len(d["groups"]), 1)
            aid = d["groups"][0]["id"]

            st, d = sb.api("/api/aliases")
            self.assertEqual(d["groups"][0]["canonical"], "张三")
            import urllib.parse
            q = "/api/clue?path=" + urllib.parse.quote(p, safe="")
            st, d = sb.api(q)
            self.assertTrue(d["ok"])
            self.assertEqual(d["clue"]["sender"], "张三")
            self.assertEqual(d["clue"]["project"], "华东项目")
            self.assertEqual(d["clue"]["confidence"], 82)

            st, d = sb.api("/api/sender/set", {"path": p, "sender": "财务部"})
            self.assertTrue(d["ok"])
            self.assertEqual(d["clue"]["sender"], "财务部")
            self.assertEqual(d["clue"]["confidence"], 100)

            st, d = sb.api("/api/aliases/delete", {"id": aid})
            self.assertTrue(d["ok"])
            self.assertEqual(d["groups"], [])
            st, d = sb.api(q)
            self.assertEqual(d["clue"]["sender"], "财务部")

    def test_http_alias_write_requires_session_and_csrf(self):
        with Sandbox() as sb:
            sb.start_server()
            body = json.dumps({"groups": []}).encode("utf-8")
            st, _hd, _resp = sb.http("/api/aliases/save", raw=body,
                                     headers={"Cookie": "wfom_session=wrong"})
            self.assertEqual(st, 401)
            st, _hd, _resp = sb.http("/api/aliases/save", raw=body,
                                     headers={"X-CSRF-Token": "wrong"})
            self.assertEqual(st, 403)


if __name__ == "__main__":
    unittest.main()
