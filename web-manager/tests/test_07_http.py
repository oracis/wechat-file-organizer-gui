# -*- coding: utf-8 -*-
"""接口集成测试：在真实 HTTP 服务上覆盖全部 GET / POST 端点（含安全边界）。"""
import os
import sys
import json
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class HttpCase(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox().__enter__()
        self.sb.start_server()

    def tearDown(self):
        self.sb.__exit__(None, None, None)


class TestPageAndLang(HttpCase):
    def test_page_renders_with_injections(self):
        st, headers, body = self.sb.http("/")
        self.assertEqual(st, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        html = body.decode("utf-8")
        for ph in ("__DESTJS__", "__BACKUPROOTJS__", "__I18NJS__", "__LANGJS__", "__DEST__", "__CSRFJS__"):
            self.assertFalse(ph in html, "占位符未替换：" + ph)
        self.assertIn('data-t="g"', html)
        self.assertIn('data-t="h"', html)
        self.assertEqual(html.count('data-t="'), 8)
        self.assertTrue("var I18N=" in html, "缺少 I18N 注入")
        self.assertTrue("BACKUPROOT=" in html, "缺少 BACKUPROOT 注入")
        self.assertTrue("charset" in html.lower())

    def test_token_landing_js_is_syntactically_valid(self):
        """?token= 引导页注入 __SESSIONJS__ 后整段 JS 必须仍可解析（曾报 Unexpected token '{'）。"""
        import shutil
        import subprocess
        import tempfile

        st, _headers, body = self.sb.http("/?token=" + m.ACCESS_TOKEN)
        self.assertEqual(st, 200)
        html = body.decode("utf-8")
        self.assertIn("wfom_session", html)
        self.assertIn("var I18N=", html)
        self.assertNotIn("var I18try", html)
        if not shutil.which("node"):
            self.skipTest("未安装 node，跳过 JS 语法检查")
        js = html.split("<script>", 1)[1].split("</script>", 1)[0]
        fd, path = tempfile.mkstemp(suffix=".js")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(js)
            res = subprocess.run(["node", "--check", path], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr[:600])
        finally:
            os.remove(path)

    def test_lang_get_and_switch(self):
        st, data = self.sb.api("/api/lang")
        self.assertEqual(st, 200)
        self.assertIn("lang", data)
        self.assertIn("langs", data)

        st, data = self.sb.api("/api/lang", {"lang": "en"})
        self.assertTrue(data["ok"])
        self.assertEqual(data["lang"], "en")
        st, data = self.sb.api("/api/lang")
        self.assertEqual(data["lang"], "en")
        st, _headers, page = self.sb.http("/")
        self.assertIn("Document Manager", page.decode("utf-8"))

        st, data = self.sb.api("/api/lang", {"lang": "zh"})
        self.assertEqual(data["lang"], "zh")

    def test_lang_rejects_unknown(self):
        self.sb.api("/api/lang", {"lang": "en"})
        st, data = self.sb.api("/api/lang", {"lang": "fr"})
        self.assertFalse(data["ok"])
        self.assertEqual(m.i18n.get_lang(), "en")

    def test_lang_missing_field(self):
        st, data = self.sb.api("/api/lang", {})
        self.assertFalse(data["ok"])

    def test_unknown_api_and_malformed_body(self):
        st, data = self.sb.api("/api/nope")
        self.assertEqual(data, {"error": "not found"})
        st, _hd, body = self.sb.http("/api/tags", raw=b"{not json")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body.decode("utf-8")), {"error": "not found"})


class TestFilesAndConfig(HttpCase):
    def test_files_endpoint(self):
        self.sb.mkfile("文档/a.pdf", b"AAAA", base=self.sb.dest)
        self.sb.mkfile("图片/b.jpg", b"BB", base=self.sb.dest)
        st, data = self.sb.api("/api/files")
        self.assertEqual(len(data["files"]), 2)
        self.assertEqual(data["total_bytes"], 6)

    def test_config_endpoint(self):
        self.sb.mkwechat("acc1", "2026-11", "a.pdf", b"A")
        st, data = self.sb.api("/api/config")
        self.assertEqual(data["dest"], self.sb.dest)
        self.assertIn(os.path.abspath(self.sb.src), [os.path.abspath(x) for x in data["source_dirs"]])
        self.assertEqual(data["detected_sources"], [])  # 沙箱里屏蔽真实探测

    def test_config_preview_and_invalid(self):
        self.sb.mkfile("a.pdf", b"A", base=self.sb.dest)
        target = os.path.join(self.sb.tmp, "newdest")
        st, data = self.sb.api("/api/config", {"dest": target, "preview": True})
        self.assertTrue(data["ok"])
        self.assertTrue(data["preview"])
        self.assertFalse(data["target_exists"])
        self.assertEqual(data["files"], 1)

        st, bad = self.sb.api("/api/config", {"dest": os.path.join(self.sb.dest, "child")})
        self.assertFalse(bad["ok"])
        self.assertTrue(bad["error"])

    def test_config_migrate(self):
        self.sb.mkfile("文档/a.pdf", b"AAA", base=self.sb.dest)
        target = os.path.join(self.sb.tmp, "moved")
        st, data = self.sb.api("/api/config", {"dest": target})
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["moved"], 1)
        st, files = self.sb.api("/api/files")
        self.assertEqual(files["files"][0]["rel"], "文档/a.pdf")

    def test_sources_add_remove(self):
        extra = os.path.join(self.sb.tmp, "extra")
        os.makedirs(extra)
        # 外部显式声明可信微信数据根；仍在可信根内的非接收结构目录须被拒绝
        with mock.patch.dict(os.environ, {"WECHAT_FILES_DIR": extra}):
            st, bad = self.sb.api("/api/sources/add", {"path": extra})
            self.assertFalse(bad["ok"])
            os.makedirs(os.path.join(extra, "wxid_acc1", "msg", "file"))
            st, data = self.sb.api("/api/sources/add", {"path": extra})
            self.assertTrue(data["ok"])
            self.assertIn(os.path.abspath(extra), data["source_dirs"])

            st, data = self.sb.api("/api/sources/add", {"path": os.path.join(self.sb.tmp, "nope")})
            self.assertFalse(data["ok"])

            st, data = self.sb.api("/api/sources/remove", {"path": extra})
            self.assertTrue(data["ok"])
            self.assertNotIn(os.path.abspath(extra), data["source_dirs"])

    def test_accounts_endpoint(self):
        self.sb.mkwechat("acc1", "2026-11", "a.pdf", b"A")
        st, data = self.sb.api("/api/accounts")
        self.assertEqual(data["accounts"], ["acc1"])

    def test_open_and_reveal(self):
        p = self.sb.mkfile("a.pdf", b"A", base=self.sb.dest)
        st, data = self.sb.api("/api/open", {"paths": [p]})
        self.assertTrue(data["ok"])
        self.assertEqual(self.sb.opened, [p])

        st, data = self.sb.api("/api/open", {"paths": [os.path.join(self.sb.tmp, "gone")]})
        self.assertFalse(data["ok"])

        st, data = self.sb.api("/api/reveal", {"path": p})
        self.assertTrue(data["ok"])
        self.assertEqual(self.sb.system_open_calls, [(p, False), (p, True)])

        st, data = self.sb.api("/api/reveal", {"path": os.path.join(self.sb.tmp, "gone")})
        self.assertFalse(data["ok"])

    def test_track_endpoint_strips_non_numeric(self):
        self.sb.api("/api/track", {"event": "ui", "n": 2, "title": "秘密", "ok": False})
        self.sb.api("/api/track", {"event": ""})
        with open(m.EVENTS_PATH, encoding="utf-8") as f:
            lines = [json.loads(x) for x in f if x.strip()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["event"], "ui")
        self.assertEqual(lines[0]["n"], 2)
        self.assertNotIn("title", lines[0])


class TestPreview(HttpCase):
    def test_preview_inside_dest(self):
        p = self.sb.mkfile("文档/预览.txt", "预览内容".encode("utf-8"), base=self.sb.dest)
        st, headers, body = self.sb.http("/api/preview?path=" + p.replace("\\", "/"))
        self.assertEqual(st, 200)
        self.assertEqual(body.decode("utf-8"), "预览内容")
        self.assertIn("text/plain", headers.get("Content-Type", ""))

    def test_preview_range_request(self):
        p = self.sb.mkfile("a.txt", b"0123456789", base=self.sb.dest)
        st, headers, body = self.sb.http(
            "/api/preview?path=" + p.replace("\\", "/"),
            headers={"Range": "bytes=2-5"})
        self.assertEqual(st, 206)
        self.assertEqual(body, b"2345")
        self.assertEqual(headers.get("Content-Range"), "bytes 2-5/10")
        self.assertEqual(headers.get("Accept-Ranges"), "bytes")

    def test_preview_invalid_range_falls_back(self):
        p = self.sb.mkfile("a.txt", b"0123456789", base=self.sb.dest)
        st, _h, body = self.sb.http("/api/preview?path=" + p.replace("\\", "/"),
                                    headers={"Range": "bytes=abc"})
        self.assertEqual(st, 200)
        self.assertEqual(body, b"0123456789")

    def test_preview_negative_and_suffix_range_rejected(self):
        """bytes=-5 这类负数/后缀范围一律回退 200 全量，绝不错误截取。"""
        p = self.sb.mkfile("a.txt", b"0123456789", base=self.sb.dest)
        st, _h, body = self.sb.http("/api/preview?path=" + p.replace("\\", "/"),
                                    headers={"Range": "bytes=-5"})
        self.assertEqual(st, 200)
        self.assertEqual(body, b"0123456789")

    def test_preview_range_beyond_and_reversed_falls_back(self):
        p = self.sb.mkfile("a.txt", b"0123456789", base=self.sb.dest)
        for rng in ("bytes=999-", "bytes=9-2", "bytes=20-30"):
            st, _h, body = self.sb.http("/api/preview?path=" + p.replace("\\", "/"),
                                        headers={"Range": rng})
            self.assertEqual(st, 200, rng + " 超界/倒序应回退 200 全量")
            self.assertEqual(body, b"0123456789")

    def test_preview_forbidden_outside_dest_and_sources(self):
        outside = self.sb.mkfile("secret.txt", b"SECRET", base=self.sb.tmp)
        st, data = self.sb.api("/api/preview?path=" + outside.replace("\\", "/"))
        self.assertIn("error", data)
        self.assertNotIn("SECRET", json.dumps(data))

    def test_preview_missing_file(self):
        st, data = self.sb.api("/api/preview?path=" + os.path.join(self.sb.dest, "gone.txt"))
        self.assertIn("error", data)

    def test_preview_is_sandboxed(self):
        """收到的 HTML/SVG 不得在本服务源下执行脚本。"""
        p = self.sb.mkfile("文档/恶意.html", b"<script>fetch('/api/files')</script>", base=self.sb.dest)
        st, headers, _body = self.sb.http("/api/preview?path=" + p.replace("\\", "/"))
        self.assertEqual(st, 200)
        csp = headers.get("Content-Security-Policy", "")
        self.assertIn("sandbox", csp, "预览缺少 CSP sandbox")
        self.assertIn("default-src 'none'", csp)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertNotIn("allow-scripts", csp)

    def test_home_page_hardened(self):
        st, headers, _b = self.sb.http("/")
        self.assertEqual(st, 200)
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        csp = headers.get("Content-Security-Policy", "")
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("connect-src 'self'", csp)


class TestExportAndApply(HttpCase):
    def test_export_with_template_and_dedup(self):
        p = self.sb.mkfile("文档/张三-合同.pdf", b"CONTENT", base=self.sb.dest)
        target = os.path.join(self.sb.tmp, "exports")
        st, data = self.sb.api("/api/export", {"paths": [p], "dest": target,
                                               "template": "[日期]-[原名]"})
        self.assertTrue(data["ok"], data)
        self.assertEqual(len(data["exported"]), 1)
        self.assertRegex(data["exported"][0], r"^\d{8}-张三-合同\.pdf$")
        self.assertTrue(os.path.isfile(os.path.join(target, data["exported"][0])))

        # 同内容再导出 → 跳过，不产生副本
        st, data2 = self.sb.api("/api/export", {"paths": [p], "dest": target,
                                                "template": "[日期]-[原名]"})
        self.assertTrue(data2["ok"])
        self.assertEqual(data2["exported"], [])

    def test_export_no_valid_files(self):
        st, data = self.sb.api("/api/export", {"paths": [os.path.join(self.sb.tmp, "gone")]})
        self.assertFalse(data["ok"])

    def test_apply_copies_by_category_and_dedupes(self):
        a = self.sb.mkfile("src/a.pdf", b"AAA")
        b = self.sb.mkfile("src/b.jpg", b"BBB")
        st, data = self.sb.api("/api/apply", {"paths": [a, b]})
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["copied"], 2)
        self.assertTrue(os.path.isfile(os.path.join(self.sb.dest, "文档", "a.pdf")))
        self.assertTrue(os.path.isfile(os.path.join(self.sb.dest, "图片", "b.jpg")))

        st, data = self.sb.api("/api/apply", {"paths": [a]})
        self.assertEqual(data["skipped"], 1)
        self.assertEqual(data["copied"], 0)

        # 同名不同内容（同属授权微信接收目录的子目录）→ 加序号，不覆盖
        c = self.sb.mkfile("src/sub/a.pdf", b"DIFFERENT")
        st, data = self.sb.api("/api/apply", {"paths": [c]})
        self.assertEqual(data["copied"], 1)
        self.assertTrue(os.path.isfile(os.path.join(self.sb.dest, "文档", "a (1).pdf")))

    def test_system_trash_endpoint(self):
        p = self.sb.mkfile("a.pdf", b"A", base=self.sb.dest)
        st, data = self.sb.api("/api/trash", {"paths": [p]})
        self.assertTrue(data["ok"])
        self.assertEqual(data["n"], 1)
        self.assertFalse(os.path.exists(p))
        self.assertTrue(os.path.exists(os.path.join(self.sb.recycle, "a.pdf")))


class TestTrashApi(HttpCase):
    def test_app_trash_restore_purge(self):
        p = self.sb.mkfile("文档/a.pdf", b"AAA", base=self.sb.dest)
        st, res = self.sb.api("/api/trash/app", {"paths": [p], "reason": "single"})
        self.assertTrue(res["ok"])
        tid = res["id"]

        st, data = self.sb.api("/api/trash/list")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["id"], tid)
        self.assertIn("reports", data)

        st, data = self.sb.api("/api/trash/restore", {"ids": [tid]})
        self.assertEqual(data["n"], 1)
        self.assertTrue(os.path.isfile(p))

        st, res = self.sb.api("/api/trash/app", {"paths": [p]})
        st, data = self.sb.api("/api/trash/purge", {"ids": [res["id"]]})
        self.assertFalse(data["ok"])
        st, tok = self.sb.api("/api/danger/confirm",
                              {"action": "trash_purge", "key": [res["id"]]})
        self.assertTrue(tok["ok"])
        st, data = self.sb.api("/api/trash/purge", {"ids": [res["id"]],
                                                    "confirm_token": tok["confirm_token"]})
        self.assertEqual(data["n"], 1)
        self.assertEqual(self.sb.api("/api/trash/list")[1]["items"], [])

    def test_trash_rejects_empty(self):
        st, res = self.sb.api("/api/trash/app", {"paths": []})
        self.assertTrue(res["ok"])
        self.assertEqual(res["n"], 0)


class TestSenderTagApi(HttpCase):
    def test_sender_set_and_auto_infer(self):
        p = self.sb.mkfile("张三-合同.pdf", b"A", base=self.sb.dest)
        st, data = self.sb.api("/api/sender/set", {"path": p, "sender": "财务部"})
        self.assertTrue(data["ok"])
        self.assertEqual(data["sender"], "财务部")
        self.assertEqual(m.sender_of(p, os.path.basename(p)), "财务部")

        st, data = self.sb.api("/api/sender/set", {"path": p, "sender": ""})
        self.assertTrue(data["ok"])
        self.assertEqual(data["auto"], "张三")

        st, data = self.sb.api("/api/sender/set", {"path": os.path.join(self.sb.tmp, "gone")})
        self.assertFalse(data["ok"])

    def test_senders_endpoint_merges_inferred(self):
        self.sb.mkwechat("acc1", "2026-11", "李四-报告.docx", b"A")
        st, data = self.sb.api("/api/senders")
        self.assertIn("李四", data["values"])
        self.assertIn("marks", data)

    def test_tags_set_list_and_clear(self):
        p = self.sb.mkfile("a.pdf", b"A", base=self.sb.dest)
        st, data = self.sb.api("/api/tag/set", {"path": p, "tags": ["重要", "待办"]})
        self.assertTrue(data["ok"])
        self.assertEqual(data["tags"], ["重要", "待办"])

        st, data = self.sb.api("/api/tag/set", {"path": p, "tags": "甲，乙;丙"})
        self.assertEqual(data["tags"], ["甲", "乙", "丙"])

        st, data = self.sb.api("/api/tags")
        self.assertEqual(data["values"], ["丙", "乙", "甲"])
        self.assertEqual(len(data["marks"]), 1)

        self.sb.api("/api/tag/set", {"path": p, "tags": []})
        self.assertEqual(self.sb.api("/api/tags")[1]["marks"], {})

        st, data = self.sb.api("/api/tag/set", {"path": os.path.join(self.sb.tmp, "gone"),
                                                "tags": ["x"]})
        self.assertFalse(data["ok"])


class TestBackupApi(HttpCase):
    def test_full_backup_flow(self):
        p = self.sb.mkfile("文档/a.pdf", b"AAA", base=self.sb.dest)
        st, data = self.sb.api("/api/backup/create", {"paths": [p], "template": "[原名]"})
        self.assertTrue(data["ok"], data)
        bid = data["id"]

        st, data = self.sb.api("/api/backup/list")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["id"], bid)

        st, data = self.sb.api("/api/backup/detail?id=" + bid)
        self.assertEqual(data["files"][0]["name"], "a.pdf")
        self.assertTrue(data["files"][0]["exists"])

        os.remove(p)
        st, data = self.sb.api("/api/backup/restore", {"id": bid})
        self.assertEqual(data["n"], 1)
        self.assertTrue(os.path.isfile(p))

        st, data = self.sb.api("/api/backup/delete", {"id": bid})
        self.assertTrue(data["ok"])
        self.assertEqual(self.sb.api("/api/backup/list")[1]["items"], [])

    def test_backup_create_no_valid_files(self):
        st, data = self.sb.api("/api/backup/create", {"paths": []})
        self.assertFalse(data["ok"])

    def test_backup_detail_missing(self):
        st, data = self.sb.api("/api/backup/detail?id=nope")
        self.assertEqual(data, {})


class TestRulesApi(HttpCase):
    def test_save_preview_toggle_apply_delete(self):
        src = self.sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")

        st, data = self.sb.api("/api/rules/save", {"name": "张三", "sender": "张三",
                                                   "subdir": "张三", "template": "[原名]"})
        self.assertTrue(data["ok"])
        rid = data["rule"]["id"]

        st, data = self.sb.api("/api/rules/list")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["dest"], self.sb.dest)

        st, data = self.sb.api("/api/rules/preview", {"sender": "张三", "subdir": "../../x"})
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["subdir"], "x")

        st, data = self.sb.api("/api/rules/preview?id=" + rid)
        self.assertEqual(len(data["items"]), 1)

        st, data = self.sb.api("/api/rules/apply", {"ids": [rid]})
        self.assertEqual(data["n"], 1)
        self.assertTrue(os.path.isfile(os.path.join(self.sb.dest, "张三", "张三-合同.pdf")))
        self.assertTrue(os.path.isfile(src))

        st, data = self.sb.api("/api/rules/toggle", {"id": rid, "enabled": False})
        self.assertTrue(data["ok"])
        self.assertFalse(self.sb.api("/api/rules/list")[1]["items"][0]["enabled"])

        st, data = self.sb.api("/api/rules/delete", {"id": rid})
        self.assertTrue(data["ok"])
        self.assertEqual(self.sb.api("/api/rules/list")[1]["items"], [])

    def test_toggle_and_delete_missing(self):
        self.assertFalse(self.sb.api("/api/rules/toggle", {"id": "nope"})[1]["ok"])
        self.assertFalse(self.sb.api("/api/rules/delete", {"id": "nope"})[1]["ok"])


class TestTasksApi(HttpCase):
    def test_scan_start_status_pause_cancel(self):
        self.sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"A")
        st, data = self.sb.api("/api/scan/start", {"opts": {"cats": ["documents"]}})
        self.assertTrue(data["started"])
        st = self.sb.wait_task(lambda: self.sb.api("/api/scan/status")[1])
        self.assertEqual(st["phase"], "done", st)
        self.assertEqual(len(st["files"]), 1)

        # 任务已结束：暂停应返回 ok=False，取消幂等
        self.assertFalse(self.sb.api("/api/scan/pause", {"paused": True})[1]["ok"])
        self.assertTrue(self.sb.api("/api/scan/cancel", {})[1]["ok"])

    def test_legacy_scan_endpoint(self):
        self.sb.mkwechat("acc1", "2026-11", "a.pdf", b"A")
        st, data = self.sb.api("/api/scan", {"opts": {}})
        self.assertTrue(data["started"])
        self.sb.wait_task(lambda: self.sb.api("/api/scan/status")[1])

    def test_index_start_status_search(self):
        self.sb.mkfile("文档/发票.txt", "发票 金额 9999".encode("utf-8"), base=self.sb.dest)
        st, data = self.sb.api("/api/index/start", {"include_sources": False})
        self.assertTrue(data["started"])
        st = self.sb.wait_task(lambda: self.sb.api("/api/index/status")[1])
        self.assertEqual(st["phase"], "done", st)
        self.assertEqual(st["indexed"], 1)

        st, data = self.sb.api("/api/content/search?q=发票")
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["name"], "发票.txt")
        self.assertEqual(self.sb.api("/api/content/search?q=")[1]["count"], 0)
        self.assertFalse(self.sb.api("/api/index/pause", {"paused": True})[1]["ok"])
        self.assertTrue(self.sb.api("/api/index/cancel", {})[1]["ok"])


class TestStatsApi(HttpCase):
    def test_stats_dashboard_and_lists(self):
        self.sb.mkfile("文档/a.pdf", b"A" * 2048, base=self.sb.dest)
        self.sb.mkwechat("acc1", "2026-11", "张三-合同.pdf", b"B")

        st, data = self.sb.api("/api/stats")
        self.assertIn("events", data)
        self.assertIn("reports", data)

        st, data = self.sb.api("/api/dashboard")
        self.assertEqual(data["total_count"], 1)
        self.assertEqual(data["src_total_count"], 1)
        self.assertEqual(data["by_cat"]["documents"]["count"], 1)

        st, data = self.sb.api("/api/trash/list")
        self.assertEqual(data["items"], [])

        st, data = self.sb.api("/api/backup/list")
        self.assertEqual(data["items"], [])

        st, data = self.sb.api("/api/rules/list")
        self.assertEqual(data["items"], [])


class TestSameOriginGuard(HttpCase):
    """同源防护：跨站请求、DNS rebinding、无令牌写操作都必须被拒。"""

    def raw(self, method, path, headers, body=b"", auth=True):
        import http.client
        # Windows 回环偶发 WinError 10053（连接被本机软件中止），重试以排除环境噪声
        for attempt in range(3):
            c = http.client.HTTPConnection("127.0.0.1", self.sb.port, timeout=30)
            try:
                c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
                if auth and not any(k.lower() == "x-session-token" for k in headers):
                    c.putheader("X-Session-Token", m.ACCESS_TOKEN)
                for k, v in headers.items():
                    c.putheader(k, v)
                c.endheaders(body)
                r = c.getresponse()
                return r.status, r.read()
            except (ConnectionAbortedError, ConnectionResetError):
                if attempt == 2:
                    raise
            finally:
                c.close()

    def test_page_carries_csrf_and_frontend_sends_it(self):
        st, _hd, body = self.sb.http("/")
        html = body.decode("utf-8")
        self.assertIn("CSRF=", html)
        self.assertIn(m.CSRF_TOKEN, html)
        self.assertIn("'X-CSRF-Token':CSRF", html)
        # esc 必须转义引号，否则文件名可逃逸 HTML 属性注入事件处理器
        self.assertIn("&quot;", html)
        self.assertIn("&#39;", html)
        self.assertNotIn("d.textContent=s", html)

    def test_post_without_token_rejected(self):
        st, body = self.raw("POST", "/api/track", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "Content-Type": "application/json",
            "Content-Length": "2",
        }, b"{}")
        self.assertEqual(st, 403)
        self.assertIn(b"csrf", body)

    def test_post_with_wrong_token_rejected(self):
        st, body = self.raw("POST", "/api/track", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "Content-Type": "application/json",
            "X-CSRF-Token": "forged-token",
            "Content-Length": "2",
        }, b"{}")
        self.assertEqual(st, 403)

    def test_post_requires_json_content_type(self):
        st, body = self.raw("POST", "/api/track", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "Content-Type": "text/plain",
            "X-CSRF-Token": m.CSRF_TOKEN,
            "Content-Length": "2",
        }, b"{}")
        self.assertEqual(st, 415)

    def test_cross_origin_rejected_on_get_and_post(self):
        st, body = self.raw("GET", "/api/files", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "Origin": "https://evil.example.com",
        })
        self.assertEqual(st, 403)
        st, body = self.raw("POST", "/api/track", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "Origin": "http://evil.example.com",
            "Content-Type": "application/json",
            "X-CSRF-Token": m.CSRF_TOKEN,
            "Content-Length": "2",
        }, b"{}")
        self.assertEqual(st, 403)

    def test_null_origin_rejected(self):
        st, _b = self.raw("GET", "/api/files", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "Origin": "null",
        })
        self.assertEqual(st, 403)

    def test_dns_rebinding_host_rejected(self):
        st, _b = self.raw("GET", "/api/files", {
            "Host": "attacker.example.com:%d" % self.sb.port,
        })
        self.assertEqual(st, 403)

    def test_same_origin_allowed(self):
        origin = "http://127.0.0.1:%d" % self.sb.port
        st, body = self.raw("GET", "/api/files", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "Origin": origin,
        })
        self.assertEqual(st, 200)
        st, data = self.sb.api("/api/trash", {"paths": []})
        self.assertTrue(data["ok"])

    # ---- v2.9.1 访问令牌：同机其他账号也不能直接访问回环端口 ----
    def test_health_endpoint_is_public_and_minimal(self):
        import json as _json
        st, body = self.raw("GET", "/api/health", {
            "Host": "127.0.0.1:%d" % self.sb.port,
        }, auth=False)
        self.assertEqual(st, 200)
        data = _json.loads(body.decode("utf-8"))
        self.assertEqual(data.get("ok"), True)
        self.assertNotIn("dest", data)
        self.assertNotIn("source_dirs", data)

    def test_get_without_token_rejected(self):
        st, body = self.raw("GET", "/api/files", {
            "Host": "127.0.0.1:%d" % self.sb.port,
        }, auth=False)
        self.assertEqual(st, 401)
        self.assertIn(b"session authorization", body.lower())
        st, _b = self.raw("GET", "/", {
            "Host": "127.0.0.1:%d" % self.sb.port,
        }, auth=False)
        self.assertEqual(st, 401)

    def test_post_without_access_token_rejected(self):
        st, body = self.raw("POST", "/api/trash", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "Content-Type": "application/json",
            "X-CSRF-Token": m.CSRF_TOKEN,
            "Content-Length": "13",
        }, b'{"paths":[]}', auth=False)
        self.assertEqual(st, 401)

    def test_wrong_token_rejected(self):
        st, _b = self.raw("GET", "/api/files", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "X-Session-Token": "forged",
        }, auth=False)
        self.assertEqual(st, 401)
        st, _b = self.raw("GET", "/api/files?token=forged", {
            "Host": "127.0.0.1:%d" % self.sb.port,
        }, auth=False)
        self.assertEqual(st, 401)

    def test_bootstrap_token_uses_sessionstorage_without_cookie(self):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.sb.port, timeout=30)
        c.putrequest("GET", "/?token=" + m.ACCESS_TOKEN,
                     skip_host=True, skip_accept_encoding=True)
        c.putheader("Host", "127.0.0.1:%d" % self.sb.port)
        c.endheaders()
        r = c.getresponse()
        body = r.read().decode("utf-8")
        hd = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        self.assertEqual(r.status, 200)
        self.assertNotIn("set-cookie", hd)
        self.assertIn("sessionStorage.setItem('wfom_session',", body)
        self.assertIn("history.replaceState(null,'',", body)
        self.assertIn("'X-Session-Token':TOKEN", body)
        # 跨端口共享的 Cookie 不再被认证逻辑接受
        st_cookie, _ = self.raw("GET", "/api/files", {
            "Host": "127.0.0.1:%d" % self.sb.port,
            "Cookie": "wfom_session=" + m.ACCESS_TOKEN,
        }, auth=False)
        self.assertEqual(st_cookie, 401)

    def test_token_file_saved_private_and_cleared(self):
        import stat
        m.save_access_token("tok-abc")
        with open(m.TOKEN_PATH, encoding="utf-8") as f:
            self.assertEqual(f.read(), "tok-abc")
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(os.stat(m.TOKEN_PATH).st_mode), 0o600)
        m.save_access_token("tok-other")
        m.clear_access_token("tok-abc")          # 不匹配的令牌不删
        self.assertTrue(os.path.exists(m.TOKEN_PATH))
        m.clear_access_token("tok-other")
        self.assertFalse(os.path.exists(m.TOKEN_PATH))


if __name__ == "__main__":
    unittest.main(verbosity=2)