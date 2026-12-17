# -*- coding: utf-8 -*-
"""v2.9 桌面桥接 web_bridge.py 单元测试（全部用 mock，不真起服务/弹浏览器）。"""
import io
import os
import sys
import json
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WEBMGR = os.path.dirname(HERE)          # web-manager/
ROOT = os.path.dirname(WEBMGR)          # 项目根（web_bridge.py 所在）
for p in (ROOT, WEBMGR):
    if p not in sys.path:
        sys.path.insert(0, p)

import web_bridge as wb


class _Resp:
    def __init__(self, code, body):
        self.status = code
        self._body = body.encode("utf-8") if isinstance(body, str) else body
        self.closed = False

    def read(self):
        return self._body

    def getcode(self):
        return self.status

    def close(self):
        self.closed = True


class TestPaths(unittest.TestCase):
    def test_server_url(self):
        self.assertEqual(wb.server_url(), "http://127.0.0.1:8765/")

    def test_web_script_exists_source_mode(self):
        # 源码态：web_bridge.py 在根目录，web-manager/ 同级
        self.assertTrue(os.path.isfile(wb.web_script()), wb.web_script())
        self.assertTrue(wb.web_script().replace("\\", "/").endswith(
            "web-manager/wechat_manager.py"))

    def test_build_launch_cmd_source_mode(self):
        cmd = wb.build_launch_cmd()
        self.assertIn(wb.WEB_ARG, cmd)
        self.assertTrue(any(str(c).endswith("main.py") for c in cmd))

    def test_frozen_path_uses_meipass(self):
        # 模拟打包态：临时改 sys.frozen / _MEIPASS，验证定位走 _MEIPASS
        old_frozen = getattr(sys, "frozen", None)
        old_meipass = getattr(sys, "_MEIPASS", None)
        try:
            sys.frozen = True
            sys._MEIPASS = os.path.join(ROOT, "_fake_meipass")
            self.assertEqual(
                wb.web_base_dir(),
                os.path.join(ROOT, "_fake_meipass", "web-manager"))
            self.assertEqual(
                wb.build_launch_cmd(), [sys.executable, wb.WEB_ARG])
        finally:
            if old_frozen is None:
                delattr(sys, "frozen")
            else:
                sys.frozen = old_frozen
            if old_meipass is None:
                delattr(sys, "_MEIPASS")
            else:
                sys._MEIPASS = old_meipass


class TestProbe(unittest.TestCase):
    def test_probe_ok(self):
        body = json.dumps({"ok": True, "service": "wechat-file-organizer"})
        opener = lambda url, timeout=None: _Resp(200, body)
        self.assertTrue(wb.probe(opener=opener))

    def test_probe_bad_status(self):
        opener = lambda url, timeout=None: _Resp(500, "{}")
        self.assertFalse(wb.probe(opener=opener))

    def test_probe_missing_ok(self):
        opener = lambda url, timeout=None: _Resp(200, '{"files": 1}')
        self.assertFalse(wb.probe(opener=opener))

    def test_probe_invalid_json(self):
        opener = lambda url, timeout=None: _Resp(200, "not json")
        self.assertFalse(wb.probe(opener=opener))

    def test_probe_network_error(self):
        def boom(url, timeout=None):
            raise OSError("connection refused")
        self.assertFalse(wb.probe(opener=boom))

    def test_probe_closes_response(self):
        r = _Resp(200, '{"ok": true}')
        wb.probe(opener=lambda url, timeout=None: r)
        self.assertTrue(r.closed)


class TestLaunch(unittest.TestCase):
    def test_already_running_no_spawn(self):
        called = []
        opener = lambda url, timeout=None: _Resp(200, '{"ok": true}')
        def popen(cmd, **kw):
            called.append(cmd)
        ok, detail = wb.launch(opener=opener, popen=popen)
        self.assertTrue(ok)
        self.assertEqual(detail, "already")
        self.assertEqual(called, [])   # 服务在跑就不重复起进程

    def test_started_after_spawn(self):
        state = {"n": 0}
        def opener(url, timeout=None):
            state["n"] += 1
            if state["n"] == 1:
                raise OSError("not yet")
            return _Resp(200, '{"ok": true}')
        called = []
        def popen(cmd, **kw):
            called.append(cmd)
        ok, detail = wb.launch(opener=opener, popen=popen, wait=2, sleep=0.01)
        self.assertTrue(ok)
        self.assertEqual(detail, "started")
        self.assertEqual(len(called), 1)

    def test_spawn_error(self):
        def opener(url, timeout=None):
            raise OSError("down")
        def popen(cmd, **kw):
            raise RuntimeError("create process failed")
        ok, detail = wb.launch(opener=opener, popen=popen, wait=0.1, sleep=0.01)
        self.assertFalse(ok)
        self.assertIn("create process failed", detail)

    def test_timeout(self):
        def opener(url, timeout=None):
            raise OSError("never up")
        popen = lambda cmd, **kw: None
        ok, detail = wb.launch(opener=opener, popen=popen, wait=0.2, sleep=0.01)
        self.assertFalse(ok)
        self.assertEqual(detail, "timeout")


class TestOpenFullManager(unittest.TestCase):
    def test_open_browser_only_when_already_running(self):
        # 服务本就在跑 → 补开浏览器一次（无令牌文件时不拼接 token）
        opened = []
        opener = lambda url, timeout=None: _Resp(200, '{"ok": true}')
        ok, detail = wb.open_full_manager(
            opener=opener, popen=lambda c, **k: None,
            browser=lambda url: opened.append(url),
            token_reader=lambda: None)
        self.assertTrue(ok)
        self.assertEqual(detail, "already")
        self.assertEqual(opened, [wb.server_url()])

    def test_open_browser_appends_saved_access_token(self):
        # 服务已运行时，从令牌文件读取令牌拼到 URL，避免浏览器拿到 401
        opened = []
        opener = lambda url, timeout=None: _Resp(200, '{"ok": true}')
        ok, detail = wb.open_full_manager(
            opener=opener, popen=lambda c, **k: None,
            browser=lambda url: opened.append(url),
            token_reader=lambda: "tok-123")
        self.assertTrue(ok)
        self.assertEqual(detail, "already")
        self.assertEqual(opened, [wb.server_url() + "?token=tok-123"])

    def test_read_token_from_file(self):
        import tempfile
        import shutil
        d = tempfile.mkdtemp(prefix="wfo_tok_")
        old = wb.token_path
        try:
            wb.token_path = lambda: os.path.join(d, "web.token")
            self.assertIsNone(wb.read_token())
            with open(wb.token_path(), "w", encoding="utf-8") as f:
                f.write("  abc123\n")
            self.assertEqual(wb.read_token(), "abc123")
        finally:
            wb.token_path = old
            shutil.rmtree(d, ignore_errors=True)

    def test_no_duplicate_browser_on_fresh_start(self):
        # 新启动 → 服务进程自己会开浏览器，这里不再重复开
        state = {"n": 0}
        def opener(url, timeout=None):
            state["n"] += 1
            if state["n"] == 1:
                raise OSError("not yet")
            return _Resp(200, '{"ok": true}')
        opened = []
        ok, detail = wb.open_full_manager(
            opener=opener, popen=lambda c, **k: None,
            browser=lambda url: opened.append(url),
            wait=2, sleep=0.01)
        self.assertTrue(ok)
        self.assertEqual(detail, "started")
        self.assertEqual(opened, [])   # 避免开两次标签页


class TestCmdlineRoute(unittest.TestCase):
    def test_main_source_has_web_server_route(self):
        # 静态确认 main.py 的 __main__ 分支含 --web-server 路由
        with open(os.path.join(ROOT, "main.py"), "r", encoding="utf-8") as f:
            src = f.read()
        self.assertIn('"--web-server" in sys.argv', src)
        self.assertIn("web_bridge.run_web_server()", src)

    def test_packaging_adds_web_manager(self):
        # 静态确认打包配置把 web-manager 作为数据打进去
        with open(os.path.join(ROOT, "build.bat"), "r", encoding="utf-8") as f:
            bat = f.read()
        self.assertIn('--add-data "web-manager;web-manager"', bat)
        # Web 管理器由 runpy 运行时加载，必须显式分析其依赖（否则打包后缺 webbrowser 等标准库）
        self.assertIn('--paths "web-manager"', bat)
        self.assertIn("--hidden-import wechat_manager", bat)
        wf = os.path.join(ROOT, ".github", "workflows", "build-and-sign.yml")
        with open(wf, "r", encoding="utf-8") as f:
            yml = f.read()
        self.assertIn('--add-data "web-manager;web-manager"', yml)   # Windows
        self.assertIn('--add-data "web-manager:web-manager"', yml)   # macOS
        self.assertEqual(yml.count("\n          --hidden-import wechat_manager"), 2)
        self.assertEqual(yml.count('--paths "web-manager"\n'), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
