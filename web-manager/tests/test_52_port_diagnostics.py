# -*- coding: utf-8 -*-
"""P0 端口占用误判与子进程启动失败诊断回归测试。"""
import io
import os
import sys
import time
import socket
import subprocess
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
WEBMGR = os.path.dirname(HERE)
ROOT = os.path.dirname(WEBMGR)
for p in (ROOT, WEBMGR, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

import web_bridge as wb  # noqa: E402
import wechat_manager as m  # noqa: E402
from sandbox import Sandbox  # noqa: E402


class _Resp:
    def __init__(self, code, body):
        self.status = code
        self._body = body.encode("utf-8") if isinstance(body, str) else body

    def read(self):
        return self._body

    def getcode(self):
        return self.status

    def close(self):
        pass


class _FakeProc:
    """模拟提前退出的子进程：带可读 stdout 与 poll()。"""

    def __init__(self, output, rc):
        self.stdout = io.BytesIO(output)
        self._rc = rc

    def poll(self):
        return self._rc


class TestBridgeDiagnostics(unittest.TestCase):
    def test_popen_kwargs_keep_stdout_stderr(self):
        kw = wb._popen_kwargs()
        self.assertEqual(kw["stdout"], subprocess.PIPE)
        self.assertEqual(kw["stderr"], subprocess.STDOUT)
        self.assertEqual(kw["stdin"], subprocess.DEVNULL)

    def test_launch_reports_child_exit_diagnostic_immediately(self):
        diag = "Web 服务启动失败：127.0.0.1:8765 已被其他程序占用。\n"
        def opener(url, timeout=None):
            raise OSError("down")

        t0 = time.monotonic()
        ok, detail = wb.launch(
            opener=opener,
            popen=lambda cmd, **kw: _FakeProc(diag.encode("utf-8"), 2),
            wait=10, sleep=0.01)
        elapsed = time.monotonic() - t0
        self.assertFalse(ok)
        self.assertIn("exited rc=2", detail)
        self.assertIn("已被其他程序占用", detail)
        self.assertLess(elapsed, 2.0)   # 提前退出不应干等到 wait

    def test_launch_timeout_attaches_output(self):
        def opener(url, timeout=None):
            raise OSError("never up")
        proc = _FakeProc(b"partial startup log\n", None)
        ok, detail = wb.launch(
            opener=opener, popen=lambda cmd, **kw: proc,
            wait=0.15, sleep=0.01)
        self.assertFalse(ok)
        self.assertTrue(detail.startswith("timeout: "), detail)
        self.assertIn("partial startup log", detail)

    def test_launch_timeout_without_output_keeps_legacy_detail(self):
        def opener(url, timeout=None):
            raise OSError("never up")
        ok, detail = wb.launch(
            opener=opener, popen=lambda cmd, **kw: None,
            wait=0.1, sleep=0.01)
        self.assertFalse(ok)
        self.assertEqual(detail, "timeout")

    def test_probe_checks_service_fingerprint(self):
        own = '{"ok": true, "service": "wechat-file-organizer"}'
        self.assertTrue(wb.probe(opener=lambda u, timeout=None: _Resp(200, own)))
        self.assertTrue(wb.probe(opener=lambda u, timeout=None: _Resp(200, '{"ok": true}')))
        self.assertFalse(wb.probe(
            opener=lambda u, timeout=None: _Resp(200, '{"ok": true, "service": "other-app"}')))


class TestServicePortDiagnostics(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox()
        self.sb.__enter__()
        self._host, self._port = m.HOST, m.PORT

    def tearDown(self):
        m.HOST, m.PORT = self._host, self._port
        self.sb.__exit__(None, None, None)

    def test_fingerprint_distinguishes_foreign_service(self):
        # 端口被别的程序占用并返回 200 + ok:true，也不能认定本服务在跑
        foreign = lambda u, timeout=None: _Resp(200, '{"ok": true, "service": "other-app"}')
        self.assertFalse(m._service_already_running(opener=foreign))
        not_found = lambda u, timeout=None: _Resp(404, "not found")
        self.assertFalse(m._service_already_running(opener=not_found))
        own = lambda u, timeout=None: _Resp(200, '{"ok": true, "service": "wechat-file-organizer"}')
        self.assertTrue(m._service_already_running(opener=own))

    def test_main_on_occupied_port_prints_diagnosis_without_token_write(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
            blocker.bind(("127.0.0.1", 0))
            blocker.listen(1)
            port = blocker.getsockname()[1]
            m.HOST, m.PORT = "127.0.0.1", port
            buf = io.StringIO()
            with mock.patch.object(m, "save_access_token") as save_tok, \
                 mock.patch("sys.stderr", buf):
                with self.assertRaises(SystemExit) as cm:
                    m.main()
            self.assertEqual(cm.exception.code, 2)
            err = buf.getvalue()
            self.assertIn("127.0.0.1:%d" % port, err)
            self.assertIn("已被其他程序占用", err)
            self.assertIn("--port", err)
            self.assertIn("WFOM_PORT", err)
            save_tok.assert_not_called()
            self.assertFalse(os.path.exists(m.TOKEN_PATH))

    def test_main_existing_instance_only_opens_browser(self):
        srv = m._ThreadingServer(("127.0.0.1", 0), m.Handler)
        port = srv.server_address[1]
        m.HOST, m.PORT = "127.0.0.1", port
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            opened = []
            with mock.patch.object(m, "_open_local_url",
                                   side_effect=lambda u: opened.append(u)), \
                 mock.patch.object(m, "save_access_token") as save_tok:
                m.main()
            self.assertEqual(opened, ["http://127.0.0.1:%d/" % port])
            save_tok.assert_not_called()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
