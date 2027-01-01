# -*- coding: utf-8 -*-
"""请求失败提示细化回归：区分服务未运行、会话过期、访问拒绝与一般失败。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402
import i18n  # noqa: E402
import wechat_manager as m  # noqa: E402

HTML = m.HTML


def _js_lines():
    js = HTML.split("<script>", 1)[1].split("</script>", 1)[0]
    return js.splitlines()


def _find_js_fn(prefix):
    for line in _js_lines():
        if line.startswith(prefix):
            return line
    return ""


class TestRequestErrorHints(unittest.TestCase):
    def test_new_i18n_keys_exist_and_are_actionable(self):
        for key in ("web.err_service_down", "web.err_session", "web.err_forbidden"):
            self.assertIn(key, i18n.STRINGS)
            zh = i18n.STRINGS[key]["zh"]
            en = i18n.STRINGS[key]["en"]
            self.assertNotEqual(zh, en)
            self.assertTrue(zh and en)
            self.assertFalse(any("\u4e00" <= c <= "\u9fff" for c in en), key)
            self.assertIn("刷新", zh)
        self.assertIn("启动", i18n.STRINGS["web.err_service_down"]["zh"])
        self.assertIn("过期", i18n.STRINGS["web.err_session"]["zh"])

    def test_frontend_branches_present(self):
        self.assertTrue(_find_js_fn("function reqErr(e){"))
        self.assertTrue(_find_js_fn("function toast(s,ms){"))
        js = HTML.split("<script>", 1)[1].split("</script>", 1)[0]
        self.assertIn("if(r.status===401||r.status===403)throw {status:r.status}", js)
        self.assertGreaterEqual(js.count("if(r.status===401||r.status===403)"), 4)
        self.assertGreaterEqual(js.count("toast(reqErr(e),4200)"), 4)

    def test_req_err_runtime_behavior(self):
        if not shutil.which("node"):
            self.skipTest("未安装 node，跳过 JS 运行时检查")
        req_err = _find_js_fn("function reqErr(e){")
        toast_fn = _find_js_fn("function toast(s,ms){")
        self.assertTrue(req_err and toast_fn)
        payload = m._i18n_script()
        code = (
            "var I18N=" + payload + ",LANG='zh';\n"
            "function T(k){return I18N[LANG][k]}\n"
            + req_err + "\n"
            + "var delays=[];var fake={textContent:'',className:''};\n"
            + "var document={getElementById:function(){return fake}};\n"
            + "var clearTimeout=function(){};\n"
            + "var setTimeout=function(fn,ms){delays.push(ms);return 0};\n"
            + toast_fn + "\n"
            + "var out={s401:reqErr({status:401}),s403:reqErr({status:403}),"
            + "down:reqErr({name:'TypeError',message:'Failed to fetch'}),"
            + "other:reqErr({status:500}),toastDefault:(toast('a'),delays[0]),"
            + "toastLong:(toast('b',4200),delays[1])};\n"
            + "console.log(JSON.stringify(out));\n"
        )
        fd, path = tempfile.mkstemp(suffix=".js")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(code)
            res = subprocess.run(["node", path], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr[:600])
            out = json.loads(res.stdout.strip())
        finally:
            os.remove(path)
        self.assertEqual(out["s401"], i18n.STRINGS["web.err_session"]["zh"])
        self.assertEqual(out["s403"], i18n.STRINGS["web.err_forbidden"]["zh"])
        self.assertEqual(out["down"], i18n.STRINGS["web.err_service_down"]["zh"])
        self.assertEqual(out["other"], i18n.STRINGS["web.err_request"]["zh"])
        self.assertEqual(out["toastDefault"], 2200)
        self.assertEqual(out["toastLong"], 4200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
