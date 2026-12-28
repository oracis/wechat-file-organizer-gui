# -*- coding: utf-8 -*-
"""单元测试：桌面打开/定位改用系统原生 API（AST4/TT2 清零）。"""
import ctypes
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402

REAL_OS_OPEN = m._os_open_path


class TestSystemOpen(unittest.TestCase):
    def test_module_is_zero_subprocess(self):
        with open(m.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("subprocess", src)
        for token in ("xdg-open", "osascript", "explorer.exe", "-ExecutionPolicy"):
            self.assertNotIn(token, src)

    def test_platform_dispatch(self):
        with Sandbox() as sb:
            p = sb.mkfile("doc.pdf", b"%PDF-1.4", base=sb.dest)
            m._os_open_path = REAL_OS_OPEN
            with mock.patch.object(m, "_win_shell_execute", return_value=True) as win_o, \
                 mock.patch.object(m, "_win_reveal", return_value=True) as win_r, \
                 mock.patch.object(m, "_mac_nsworkspace", return_value=True) as mac, \
                 mock.patch.object(m, "_linux_gio_open", return_value=True) as gio:
                for plat in ("win32", "darwin", "linux"):
                    with mock.patch.object(m.sys, "platform", plat):
                        self.assertTrue(m._os_open_path(p))
                        self.assertTrue(m._os_open_path(p, reveal=True))
                self.assertEqual(win_o.call_args_list, [mock.call(p)])
                self.assertEqual(win_r.call_args_list, [mock.call(p)])
                self.assertEqual(mac.call_args_list,
                                 [mock.call(p, reveal=False),
                                  mock.call(p, reveal=True)])
                self.assertEqual(gio.call_args_list,
                                 [mock.call(p), mock.call(os.path.dirname(p))])

    def test_invalid_path_fail_closed(self):
        with Sandbox():
            for bad in (None, "", 123, "a\x00b.pdf",
                        os.path.join(os.environ.get("TEMP", "."), "wfo_no_such_target.pdf")):
                self.assertFalse(REAL_OS_OPEN(bad))

    def test_win_api_missing_path(self):
        if not sys.platform.startswith("win"):
            self.skipTest("Windows only")
        missing = os.path.join(os.environ.get("TEMP", "."), "wfo_no_such_open_target.pdf")
        self.assertFalse(m._win_shell_execute(missing))
        self.assertFalse(m._win_reveal(missing))

    def test_mac_nsworkspace_mock(self):
        sels = {}
        calls = []

        class FakeObjC:
            def __init__(self):
                self.n = 6000
                self.objc_getClass = lambda name: 1000 + len(name)

                def sel_getUid(name):
                    sid = self.n
                    self.n += 1
                    sels[sid] = name
                    return sid
                self.sel_getUid = sel_getUid

            @property
            def objc_msgSend(self):
                def msg(obj, sel, *args):
                    name = sels[sel]
                    calls.append(name)
                    if name == b"sharedWorkspace":
                        return 2001
                    if name == b"stringWithUTF8String:":
                        return 2002
                    if name == b"fileURLWithPath:":
                        return 2003
                    if name in (b"openURL:", b"selectFile:inFileViewerRootedAtPath:"):
                        return True
                    raise AssertionError("unexpected selector %r" % name)
                return msg

        objc = FakeObjC()
        with mock.patch.object(ctypes, "CDLL", return_value=objc):
            self.assertTrue(m._mac_nsworkspace("/tmp/a.pdf"))
            self.assertTrue(m._mac_nsworkspace("/tmp/a.pdf", reveal=True))
        for sel in (b"sharedWorkspace", b"stringWithUTF8String:",
                    b"fileURLWithPath:", b"openURL:",
                    b"selectFile:inFileViewerRootedAtPath:"):
            self.assertIn(sel, calls)

    def test_linux_gio_mock(self):
        gio = types.SimpleNamespace()
        glib = types.SimpleNamespace()
        uris = []

        def launch(uri, ctx, err):
            uris.append(uri.decode("utf-8"))
            return 1

        gio.g_app_info_launch_default_for_uri = launch
        glib.g_error_free = lambda p: None
        with mock.patch.object(ctypes, "CDLL",
                               side_effect=lambda name: gio if "gio" in name else glib), \
             mock.patch.object(m.os.path, "abspath", side_effect=lambda p: p):
            self.assertTrue(m._linux_gio_open("/tmp/中文 名.pdf"))
        self.assertEqual(uris, ["file:///tmp/%E4%B8%AD%E6%96%87%20%E5%90%8D.pdf"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
