# -*- coding: utf-8 -*-
"""静态检查：HTML/JS 结构、i18n 完整性、接口覆盖、启动脚本格式、历史缺陷回归。

不启动服务、不改动磁盘，专门兜住"运行时才发现不了"的一致性问题和项目规范。
"""
import os
import re
import sys
import json
import shutil
import subprocess
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402
import i18n  # noqa: E402
import wechat_manager as m  # noqa: E402

BASE = sandbox.BASE_DIR
HTML = m.HTML
MERGED = set(m.V2_STRINGS) | set(i18n.STRINGS)
DYNAMIC_PREFIXES = ("cat.", "v2.act_", "v2.ev_", "v2.lv_", "v2.phase_", "v2.src_")


class TestHtmlStructure(unittest.TestCase):
    def test_tabs_and_panes_match(self):
        tabs = re.findall(r'data-t="([a-z])"', HTML)
        panes = re.findall(r'class="pane[^"]*"\s+id="p([a-z])"', HTML)
        self.assertEqual(tabs, ["a", "b", "c", "d", "e", "f", "g", "h"])
        self.assertEqual(panes, tabs)
        for t in tabs:
            self.assertIn('id="p%s"' % t, HTML)

    def test_ids_are_unique_and_js_references_exist(self):
        ids = re.findall(r'id="([^"]+)"', HTML)
        self.assertEqual(len(ids), len(set(ids)), "存在重复 id")
        used = set(re.findall(r"getElementById\('([^']+)'\)", HTML))
        missing = sorted(used - set(ids))
        self.assertEqual(missing, [], "JS 引用了不存在的元素 id")

    def test_no_external_resources(self):
        ext = re.findall(r'(?:src|href)="(https?://[^"]+)"', HTML)
        self.assertEqual(ext, [], "页面不应依赖外部资源")
        self.assertNotIn("@import url(http", HTML.replace(" ", ""))

    def test_charset_and_viewport(self):
        self.assertIn('<meta charset="utf-8">', HTML)
        self.assertIn('name="viewport"', HTML)

    def test_placeholders_are_expected_set(self):
        found = set(re.findall(r"__[A-Z0-9]+__", HTML))
        self.assertEqual(found, {"__DEST__", "__DESTJS__", "__BACKUPROOTJS__",
                                 "__I18NJS__", "__LANGJS__", "__CSRFJS__",
                                 "__SESSIONJS__"})


class TestI18nKeys(unittest.TestCase):
    def test_html_and_js_keys_all_resolve(self):
        keys = set(re.findall(r'data-i18n="([^"]+)"', HTML)) | \
               set(re.findall(r"T\('([^']+)'", HTML))
        missing = sorted(k for k in keys
                         if k not in MERGED and not k.startswith(DYNAMIC_PREFIXES))
        self.assertEqual(missing, [], "存在未定义的文案 key")

    def test_every_v2_entry_has_both_languages(self):
        for key, entry in m.V2_STRINGS.items():
            self.assertTrue(key.startswith("v2."), key)
            self.assertEqual(set(entry), {"zh", "en"}, key)
            self.assertTrue(entry["zh"].strip(), key)
            self.assertTrue(entry["en"].strip(), key)

    def test_english_text_contains_no_chinese(self):
        cjk = [k for k, v in list(m.V2_STRINGS.items()) + list(i18n.STRINGS.items())
               if re.search(r"[\u4e00-\u9fff]", v["en"])]
        self.assertEqual(cjk, [], "英文字案里混入了中文")

    def test_zh_en_identical_are_only_placeholders(self):
        # 这些条目本来就不需要翻译（纯符号/纯提示符）
        allowed = {"v2.size_min_ph", "v2.size_max_ph", "v2.src_ooxml", "v2.src_pdf",
                   "v2.src_ocr", "v2.src_svg", "size.mb1", "size.mb10", "size.mb100",
                   "log.account_entry", "log.cat_entry"}
        same = {k for k, v in list(m.V2_STRINGS.items()) + list(i18n.STRINGS.items())
                if v["zh"] == v["en"]}
        self.assertEqual(same - allowed, set(), "中英文案完全相同，疑似漏翻译")

    def test_i18n_dict_shape(self):
        for key, entry in i18n.STRINGS.items():
            self.assertEqual(set(entry), {"zh", "en"}, key)
            self.assertTrue(str(entry["zh"]).strip(), key)
            self.assertTrue(str(entry["en"]).strip(), key)

    def test_injected_dictionary_covers_both_languages(self):
        payload = json.loads(m._i18n_script())
        self.assertEqual(set(payload), set(i18n.LANGS))
        for code in i18n.LANGS:
            self.assertEqual(set(payload[code]), MERGED)
            for key, text in payload[code].items():
                self.assertTrue(str(text).strip(), (code, key))
        self.assertNotIn("<", m._i18n_script())   # 防止提前闭合 script

    def test_button_texts_are_distinct(self):
        # 回归：备份弹窗确认按钮曾误用「备份该类」的 key
        self.assertIn("v2.backup_start", m.V2_STRINGS)
        self.assertNotEqual(m.V2_STRINGS["v2.backup_start"]["zh"],
                            m.V2_STRINGS["v2.backup_go"]["zh"])


class TestI18nModule(unittest.TestCase):
    def test_normalize_variants(self):
        cases = {"zh": "zh", "zh-CN": "zh", "zh_CN": "zh", "ZH": "zh",
                 "en": "en", "en-US": "en", "en_GB": "en", "fr": "", "": ""}
        for raw, expect in cases.items():
            self.assertEqual(i18n.normalize(raw), expect, raw)

    def test_set_lang_rejects_unknown(self):
        old = i18n.get_lang()
        try:
            i18n.set_lang("en")
            i18n.set_lang("fr")
            self.assertEqual(i18n.get_lang(), "en")
        finally:
            i18n.set_lang(old)

    def test_t_returns_key_for_missing(self):
        self.assertEqual(i18n.t("definitely.missing.key"), "definitely.missing.key")

    def test_lang_names_cover_langs(self):
        self.assertEqual(set(i18n.LANG_NAMES), set(i18n.LANGS))

    def test_detect_lang_returns_supported(self):
        self.assertIn(i18n.detect_lang(), i18n.LANGS)


class TestApiCoverage(unittest.TestCase):
    def test_frontend_calls_have_backend_routes(self):
        calls = set(re.findall(r"(?:api|post)\('(/api/[a-z/]+)", HTML))
        src = open(os.path.join(BASE, "wechat_manager.py"), encoding="utf-8").read()
        tpl_src = open(os.path.join(BASE, "reimburse_templates.py"), encoding="utf-8").read()
        mc_src = open(os.path.join(BASE, "monthly_close.py"), encoding="utf-8").read()
        routes = set(re.findall(r'path == "(/api/[a-z/]+)"', src))
        routes |= set(re.findall(r'"(/api/[a-z/]+)"', tpl_src))
        routes |= set(re.findall(r'"(/api/[a-z/]+)"', mc_src))
        self.assertEqual(sorted(calls - routes), [], "前端调用了不存在的接口")

    def test_known_routes_present(self):
        src = open(os.path.join(BASE, "wechat_manager.py"), encoding="utf-8").read()
        routes = set(re.findall(r'path == "(/api/[a-z/]+)"', src))
        for r in ("/api/files", "/api/scan/start", "/api/index/start",
                  "/api/trash/list", "/api/trash/restore", "/api/trash/purge",
                  "/api/backup/create", "/api/backup/list", "/api/backup/detail",
                  "/api/backup/restore", "/api/backup/delete",
                  "/api/rules/list", "/api/rules/preview", "/api/rules/save",
                  "/api/rules/delete", "/api/rules/toggle", "/api/rules/apply"):
            self.assertIn(r, routes)


class TestFrontendRegression(unittest.TestCase):
    def test_tab_switch_triggers_lazy_loading(self):
        # 回归：进入回收站/空间分析标签必须自动加载，不能要求再点一次按钮
        m_tab = re.search(r"document\.querySelectorAll\('\.tab'\)\.forEach\(function\(t\)\{t\.onclick=function\(\)\{(.+?)\}\);?\}", HTML, re.S)
        self.assertIsNotNone(m_tab)
        body = m_tab.group(1)
        self.assertIn("loadTrash()", body)
        self.assertIn("loadDash()", body)

    def test_backup_button_enabled_by_selection(self):
        self.assertIn("getElementById('abak').disabled=!SEL.size", HTML)

    def test_refresh_button_renamed(self):
        # 回归：工具栏按钮与标签页重名，已改为「刷新列表」
        self.assertIn("v2.trash_reload", m.V2_STRINGS)
        self.assertEqual(m.V2_STRINGS["v2.trash_reload"]["zh"], "刷新列表")

    def test_backup_default_template_avoids_duplicate_sender(self):
        # 回归：默认模板曾把文件名里已有的发送人重复拼接
        self.assertIn("document.getElementById('baktpl').value='[日期]-[原名]'", HTML)

    def test_rule_row_is_escaped(self):
        # 规则名/ID 来自用户输入，渲染进 HTML 时必须转义
        self.assertIn("esc(r.name)", HTML)
        self.assertIn("esc(r.id)", HTML)

    def test_share_pwd_tip_never_promises_plaintext_fallback(self):
        # 回归：静态兜底文案曾写「未安装时自动生成无密码 ZIP」，与后端拒绝降级不符
        self.assertNotIn("自动生成无密码", HTML)
        self.assertNotIn("无密码 ZIP 并提示", HTML)
        self.assertEqual(
            m.V2_STRINGS["v2.share_pwd_tip"]["zh"],
            "AES 加密包；密码不会保存，请务必牢记，收件人需用 7-Zip / WinRAR 等支持 AES 的工具解压。"
            "加密组件缺失时会直接报错，不会生成无密码包。")
        self.assertIn(m.V2_STRINGS["v2.share_pwd_tip"]["zh"], HTML)

    def test_share_modal_hardening_hooks_present(self):
        # v2.8 加固：确认密码、弱密码校验、截断提示、打包中状态、失败恢复按钮、打开分享目录
        self.assertIn('id="sharepwd2"', HTML)
        self.assertIn("v2.share_pwd2", m.V2_STRINGS)
        self.assertIn("v2.share_pwd_mismatch", m.V2_STRINGS)
        self.assertIn("v2.share_pwd_weak", m.V2_STRINGS)
        self.assertIn("v2.share_truncated", HTML)
        self.assertIn("v2.share_working", HTML)
        self.assertIn("function post(u,data,cb,fail)", HTML)
        self.assertIn("},done);", HTML)
        self.assertIn('id="shareopendir"', HTML)
        self.assertIn("v2.share_open_dir", m.V2_STRINGS)


class TestStartupBat(unittest.TestCase):
    """项目规范：所有 .bat 必须 UTF-8 编码 + 纯 CRLF + chcp 65001 + py -3 + %~dp0。"""

    def bats(self):
        import glob
        paths = sorted(glob.glob(os.path.join(BASE, "*.bat")))
        self.assertTrue(paths, "项目里应有启动脚本")
        return paths

    def test_all_bats_follow_project_spec(self):
        for path in self.bats():
            with self.subTest(bat=os.path.basename(path)):
                with open(path, "rb") as f:
                    raw = f.read()
                self.assertGreater(len(raw), 100)
                text = raw.decode("utf-8")        # 解不开即编码不合规
                self.assertIn("@echo off", text)
                self.assertIn("chcp 65001", text)
                self.assertIn("py -3", text)
                self.assertIn("%~dp0", text)
                self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"),
                                 "存在裸 LF，cmd 会把命令截断")
                self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "不能带 UTF-8 BOM")
                self.assertTrue(raw.endswith(b"\r\n"), "文件应以 CRLF 结尾")

    def test_main_launcher_mentions_app(self):
        path = os.path.join(BASE, "启动微信文档管理器.bat")
        self.assertTrue(os.path.isfile(path))
        with open(path, "rb") as f:
            text = f.read().decode("utf-8")
        self.assertIn("wechat_manager.py", text.replace("/", os.sep).replace("\\", "\\"))


class TestCodeHealth(unittest.TestCase):
    def test_python_sources_compile(self):
        for name in ("wechat_manager.py", "i18n.py"):
            path = os.path.join(BASE, name)
            with open(path, "rb") as f:
                compile(f.read(), path, "exec")

    def test_embedded_js_syntax(self):
        if not shutil.which("node"):
            self.skipTest("未安装 node，跳过 JS 语法检查")
        js = HTML.split("<script>", 1)[1].split("</script>", 1)[0]
        fd, path = tempfile.mkstemp(suffix=".js")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(js)
            res = subprocess.run(["node", "--check", path], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr[:600])
        finally:
            os.remove(path)

    def test_single_inline_script_only(self):
        self.assertEqual(HTML.count("<script>"), 1)
        self.assertEqual(HTML.count("</script>"), 1)

    def test_no_debug_leftovers(self):
        for token in ("console.log(", "debugger;", "TODO-REMOVE"):
            self.assertNotIn(token, HTML, token)


if __name__ == "__main__":
    unittest.main(verbosity=2)
