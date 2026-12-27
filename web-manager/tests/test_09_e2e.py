# -*- coding: utf-8 -*-
"""端到端测试：按真实使用顺序串起「扫描 → 归类 → 标注 → 导出 → 备份 → 规则 → 检索 → 回收站」。"""
import os
import sys
import json
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestFullPipeline(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().__enter__()
        self.sb.start_server()

    def tearDown(self):
        self.sb.__exit__(None, None, None)

    def test_full_user_workflow(self):
        sb = self.sb
        # 1) 两个账号、跨月份、含重复内容
        p1 = sb.mkwechat("accA", "2026-11", "张三-合同.pdf", b"CONTRACT-2026")
        p2 = sb.mkwechat("accA", "2026-12", "李四-发票.xlsx", b"INVOICE")
        p3 = sb.mkwechat("accB", "2026-10", "老版-说明.doc", b"LEGACY", legacy=True)
        sb.mkwechat("accA", "2026-12", "cache.tmp", b"x")

        st, cfg = sb.api("/api/config")
        self.assertEqual(len(cfg["source_dirs"]), 1)
        self.assertEqual(len(sb.api("/api/accounts")[1]["accounts"]), 2)

        # 2) 扫描（只找文档）
        st, res = sb.api("/api/scan/start", {"opts": {"cats": ["documents"]}})
        self.assertTrue(res["started"])
        status = sb.wait_task(lambda: sb.api("/api/scan/status")[1])
        self.assertEqual(status["phase"], "done", status)
        names = sorted(f["name"] for f in status["files"])
        self.assertEqual(names, ["张三-合同.pdf", "李四-发票.xlsx", "老版-说明.doc"])

        # 3) 归类
        paths = [f["path"] for f in status["files"]]
        st, applied = sb.api("/api/apply", {"paths": paths})
        self.assertTrue(applied["ok"], applied)
        self.assertEqual(applied["copied"], 3)
        files = sb.api("/api/files")[1]["files"]
        self.assertEqual(len(files), 3)
        rels = sorted(f["rel"] for f in files)
        self.assertEqual(rels, ["文档/张三-合同.pdf", "文档/李四-发票.xlsx",
                                "文档/老版-说明.doc"])

        # 4) 标注发送人 + 标签
        contract = next(f["path"] for f in files if f["name"] == "张三-合同.pdf")
        self.assertTrue(sb.api("/api/sender/set", {"path": contract, "sender": "财务部"})[1]["ok"])
        self.assertTrue(sb.api("/api/tag/set", {"path": contract, "tags": ["重点", "合同"]})[1]["ok"])
        self.assertEqual(m.sender_of(contract, "张三-合同.pdf"), "财务部")
        self.assertEqual(m.tags_of(contract), ["重点", "合同"])

        # 5) 导出（套模板）
        export_dir = os.path.join(sb.tmp, "导出")
        st, exported = sb.api("/api/export", {"paths": [contract], "dest": export_dir,
                                              "template": "[发送人]-[原名]"})
        self.assertTrue(exported["ok"], exported)
        self.assertEqual(exported["exported"], ["财务部-张三-合同.pdf"])

        # 6) 备份 → 删原件 → 恢复
        st, bak = sb.api("/api/backup/create", {"paths": [contract], "template": "[原名]",
                                                "keep_rel": True})
        self.assertTrue(bak["ok"], bak)
        self.assertEqual(sb.api("/api/backup/detail?id=" + bak["id"])[1]["files"][0]["rel"],
                         "文档/张三-合同.pdf")
        os.remove(contract)
        self.assertEqual(sb.api("/api/backup/restore", {"id": bak["id"]})[1]["n"], 1)
        with open(contract, "rb") as f:
            self.assertEqual(f.read(), b"CONTRACT-2026")

        # 7) 规则：新来一份发票 → 预览 → 执行（已归档的同内容文件应跳过）→ 再执行去重
        sb.mkwechat("accA", "2026-12", "王五-发票.pdf", b"INVOICE-2")
        rule = sb.api("/api/rules/save", {"name": "发票归档", "keyword": "发票",
                                          "subdir": "财务/发票", "template": "[原名]"})[1]["rule"]
        preview = sb.api("/api/rules/preview?id=" + rule["id"])[1]
        self.assertEqual(sorted(x["name"] for x in preview["items"]),
                         ["李四-发票.xlsx", "王五-发票.pdf"])
        res = sb.api("/api/rules/apply", {"ids": [rule["id"]]})[1]
        self.assertEqual((res["n"], res["skipped"]), (1, 1), res)
        self.assertEqual(sb.api("/api/rules/apply", {"ids": [rule["id"]]})[1]["skipped"], 2)
        self.assertTrue(os.path.isfile(os.path.join(sb.dest, "财务", "发票", "王五-发票.pdf")))

        # 8) 内容索引与检索（用纯文本文件验证文本层）
        note = sb.mkfile("文档/笔记.txt", "CONTRACT-2026 摘要".encode("utf-8"), base=sb.dest)
        sb.api("/api/tag/set", {"path": contract, "tags": ["重点"]})
        self.assertTrue(sb.api("/api/index/start", {"include_sources": False})[1]["started"])
        ist = sb.wait_task(lambda: sb.api("/api/index/status")[1])
        self.assertEqual(ist["phase"], "done", ist)
        hit = sb.api("/api/content/search?q=CONTRACT")[1]
        self.assertEqual(hit["count"], 1)
        self.assertEqual(hit["results"][0]["name"], "笔记.txt")
        self.assertIn("CONTRACT-2026", hit["results"][0]["snippet"])

        # 9) 大盘口径一致
        dash = sb.api("/api/dashboard")[1]
        self.assertEqual(dash["total_count"], 5)   # 3 归类 + 规则归档 1 + 笔记 1
        self.assertEqual(dash["src_total_count"], 4)   # 规则步骤新增了 1 个源文件
        self.assertEqual(dash["by_cat"]["documents"]["count"], 4)
        self.assertEqual(dash["by_cat"]["others"]["count"], 1)   # 财务/发票 归到其他

        # 10) 回收站
        st, tr = sb.api("/api/trash/app", {"paths": [contract], "reason": "single"})
        self.assertEqual(tr["n"], 1)
        self.assertEqual(len(sb.api("/api/trash/list")[1]["items"]), 1)
        sb.api("/api/trash/restore", {"ids": [tr["id"]]})
        self.assertTrue(os.path.isfile(contract))
        st, tr2 = sb.api("/api/trash/app", {"paths": [contract]})
        st, tok = sb.api("/api/danger/confirm", {"action": "trash_purge", "key": [tr2["id"]]})
        self.assertEqual(sb.api("/api/trash/purge", {"ids": [tr2["id"]],
                                                     "confirm_token": tok["confirm_token"]})[1]["n"], 1)
        self.assertFalse(os.path.exists(contract))

        # 11) 埋点与报告已记录，但不含路径/文件名
        stats = sb.api("/api/stats")[1]
        for ev in ("scan", "apply", "export", "backup", "backup_restore", "rule_apply", "index", "tag"):
            self.assertIn(ev, stats["events"], ev)
        with open(m.EVENTS_PATH, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn(sb.dest, raw)
        self.assertNotIn("合同", raw)

    def test_apply_export_and_backup_limits(self):
        sb = self.sb
        # 导出上限 200、备份上限 500
        for i in range(505):
            sb.mkfile("批量/f%03d.txt" % i, b"x", base=sb.dest)
        paths = [f["path"] for f in sb.api("/api/files")[1]["files"]]
        st, res = sb.api("/api/export", {"paths": paths, "dest": os.path.join(sb.tmp, "e"),
                                         "template": "[原名]"})
        self.assertEqual(len(res["exported"]), 200)

        # 备份上限 500
        st, res = sb.api("/api/backup/create", {"paths": paths, "template": "[原名]"},
                         timeout=180)
        self.assertEqual(res["n"], 500)

    def test_malformed_requests_do_not_break_server(self):
        sb = self.sb
        bad_payloads = [
            {"paths": "not-a-list"},
            {"paths": [1, None, {"a": 1}]},
            {"ids": "x"},
            {"id": 123},
            {"tags": {"a": 1}},
            {"event": {"x": 1}},
            {"dest": 123},
            {"path": ["x"]},
        ]
        endpoints = ["/api/apply", "/api/export", "/api/backup/create", "/api/trash/app",
                     "/api/trash/restore", "/api/trash/purge", "/api/rules/save",
                     "/api/rules/apply", "/api/rules/toggle", "/api/rules/delete",
                     "/api/sender/set", "/api/tag/set", "/api/track", "/api/config"]
        for ep in endpoints:
            for payload in bad_payloads:
                st, data = sb.api(ep, payload)
                self.assertEqual(st, 200, ep)
                self.assertIsInstance(data, (dict, list), ep)
        # 服务仍然健康
        self.assertEqual(sb.http("/")[0], 200)
        self.assertEqual(len(sb.api("/api/files")[1]["files"]), 0)

    def test_repeat_operations_are_idempotent(self):
        sb = self.sb
        p = sb.mkfile("a.txt", b"A")
        # 重复归类：第二次跳过
        self.assertEqual(sb.api("/api/apply", {"paths": [p]})[1]["copied"], 1)
        self.assertEqual(sb.api("/api/apply", {"paths": [p]})[1]["skipped"], 1)
        # 重复导出：同内容跳过
        d = os.path.join(sb.tmp, "out")
        self.assertEqual(len(sb.api("/api/export", {"paths": [p], "dest": d})[1]["exported"]), 1)
        self.assertEqual(sb.api("/api/export", {"paths": [p], "dest": d})[1]["exported"], [])
        # 重复删除同一备份：第二次报 not found
        bid = sb.api("/api/backup/create", {"paths": [p]})[1]["id"]
        self.assertTrue(sb.api("/api/backup/delete", {"id": bid})[1]["ok"])
        self.assertFalse(sb.api("/api/backup/delete", {"id": bid})[1]["ok"])

    def test_all_panes_are_served(self):
        # 深链目标必须真实存在（切页逻辑由前端测试单独覆盖）
        st, _h, body = self.sb.http("/")
        html = body.decode("utf-8")
        for tab in ("a", "b", "c", "d", "e", "f", "g"):
            self.assertIn('data-t="%s"' % tab, html)
            self.assertIn('id="p%s"' % tab, html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
