# -*- coding: utf-8 -*-
"""安全加固专项：P1/P2 修复回归（CSRF 常量时间、请求体上限、脚本 JSON 转义、Range 白名单）。"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402

SRC = ""


def setUpModule():
    global SRC
    with open(m.__file__, encoding="utf-8") as f:
        SRC = f.read()


class TestCsrfAndBodyCap(unittest.TestCase):
    def test_csrf_uses_constant_time_compare(self):
        self.assertIn('hmac.compare_digest(self.headers.get("X-CSRF-Token") '
                      'or "", CSRF_TOKEN)', SRC)
        self.assertNotIn('X-CSRF-Token") != CSRF_TOKEN', SRC)

    def test_body_has_size_cap(self):
        self.assertIn("min(n, 1 << 25)", SRC, "请求体必须有 32MB 上限")

    def test_post_fallback_hides_internal_error(self):
        self.assertIn('{"ok": False, "error": "internal error"}', SRC)
        self.assertIn("file=sys.stderr", SRC, "异常细节应留在 stderr")
        # 仅约束 do_POST 兜底块本身：路由内部针对已预期异常的定点文案不受限
        fallback = SRC.split("def do_POST", 1)[1].split("def _do_post", 1)[0]
        self.assertNotIn("str(e)", fallback)


class TestJsHtmlEscape(unittest.TestCase):
    def test_escapes_script_close_and_roundtrips(self):
        raw = 'C:/a</script><script>alert(1)</script>b'
        esc = m._js_html(raw)
        self.assertNotIn("</", esc.replace("<\\/", ""), "原始 </ 不得保留")
        self.assertEqual(json.loads(esc), raw, "转义后必须仍是合法 JSON 且可还原")

    def test_ascii_output_and_chinese_safe(self):
        esc = m._js_html("文档/归档")
        self.assertEqual(json.loads(esc), "文档/归档")

    def test_homepage_wiring(self):
        self.assertIn("_js_html(ACCESS_TOKEN), _js_html(loc)", SRC)
        for k in ("__DESTJS__", "__BACKUPROOTJS__", "__CSRFJS__", "__LANGJS__"):
            self.assertIn('("%s", ' % k, SRC, "内嵌 JSON 必须统一走 _js_html")
        self.assertNotIn('json.dumps(dest_dir(', SRC)


class TestRangeWhitelist(unittest.TestCase):
    def test_regex_accepts_only_digit_ranges(self):
        ok = ("bytes=0-99", "bytes=5-", "bytes=0-0")
        bad = ("bytes=-5", "bytes=", "bytes=abc", "bytes=1-2-3", "range=0-1", "")
        for r in ok:
            self.assertTrue(m._RANGE_RE.match(r), r)
        for r in bad:
            self.assertFalse(m._RANGE_RE.match(r), r)

    def test_preview_http_range_behaviour(self):
        with Sandbox() as sb:
            sb.start_server()
            p = sb.mkfile("a.txt", b"0123456789", base=sb.dest)
            st, hd, body = sb.http("/api/preview?path=" + p.replace("\\", "/"),
                                   headers={"Range": "bytes=2-5"})
            self.assertEqual(st, 206)
            self.assertEqual(body, b"2345")
            # 坏区间/超界一律回退 200 全量
            for rng in ("bytes=-5", "bytes=999-", "bytes=9-2"):
                st, _h, body = sb.http("/api/preview?path=" + p.replace("\\", "/"),
                                       headers={"Range": rng})
                self.assertEqual(st, 200, rng)
                self.assertEqual(body, b"0123456789")


class TestNoRegression(unittest.TestCase):
    def test_budget_and_shared_modules(self):
        self.assertLessEqual(len(SRC), 250000)


if __name__ == "__main__":
    unittest.main()
