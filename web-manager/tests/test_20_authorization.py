# -*- coding: utf-8 -*-
"""v2.12.2 统一路径授权回归测试（ClawHub TP4 / SDI-1 / SDI-4 / LP1 整改）。"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import pathguard  # noqa: E402
import wechat_manager as m  # noqa: E402
import i18n  # noqa: E402


class TestPathGuardPolicy(unittest.TestCase):
    def test_delete_and_output_guards(self):
        with Sandbox() as sb:
            src = sb.mkfile("a.pdf", b"SRC")
            copy = sb.mkfile("a.pdf", b"COPY", base=sb.dest)
            outside = sb.mkfile("x.pdf", b"X", base=sb.tmp)
            allowed = m._delete_roots()
            denied = m._source_roots_guard()
            self.assertEqual(pathguard.guard_delete_target(src, allowed, denied)[1],
                             "source_file_protected")
            self.assertEqual(pathguard.guard_delete_target(copy, allowed, denied)[0], True)
            self.assertEqual(pathguard.guard_delete_target(outside, allowed, denied)[1],
                             "outside_authorized_root")
            self.assertEqual(pathguard.guard_delete_target(sb.dest, allowed, denied)[1],
                             "root_itself_protected")
            self.assertEqual(pathguard.guard_output_dir(
                os.path.join(sb.tmp, "exports"), m._output_roots(), denied)[1],
                "outside_authorized_root")
            self.assertEqual(pathguard.guard_output_dir(
                os.path.join(sb.src, "out"), m._output_roots(), denied)[1],
                "source_file_protected")
            self.assertEqual(pathguard.guard_output_dir(
                sb.dest, m._output_roots(), denied)[0], True)
            self.assertTrue(pathguard.is_network_path(r"\\server\share\x"))
            self.assertFalse(pathguard.is_network_path(sb.dest))

    def test_guard_manifest_rel_rejects_escape(self):
        with Sandbox() as sb:
            root = os.path.join(sb.state, "task")
            os.makedirs(root, exist_ok=True)
            inner = os.path.join(root, "sub", "a.pdf")
            os.makedirs(os.path.dirname(inner), exist_ok=True)
            with open(inner, "wb") as f:
                f.write(b"A")
            ok, p = pathguard.guard_manifest_rel("sub/a.pdf", root)
            self.assertTrue(ok)
            self.assertEqual(p, os.path.realpath(inner))
            for bad in ("../outside.pdf", "/etc/passwd", "C:\\Windows\\x.pdf",
                        "sub/../../outside", "", "."):
                self.assertFalse(pathguard.guard_manifest_rel(bad, root)[0], bad)


class TestLegacyTrashEndpoint(unittest.TestCase):
    def test_legacy_api_trash_refuses_wechat_source_and_outside(self):
        with Sandbox() as sb:
            sb.start_server()
            src = sb.mkfile("原件.pdf", b"SRC")
            outside = sb.mkfile("x.pdf", b"X", base=sb.tmp)
            st, data = sb.api("/api/trash", {"paths": [src, outside]})
            self.assertTrue(st == 200)
            self.assertEqual(data["n"], 0)
            self.assertEqual(len(data["fails"]), 2)
            self.assertTrue(os.path.isfile(src))
            self.assertTrue(os.path.isfile(outside))
            self.assertTrue({x["error"] for x in data["fails"]} >=
                            {"source_file_protected", "outside_authorized_root"})

    def test_to_recycle_bin_direct_call_enforces_guard(self):
        with Sandbox() as sb:
            src = sb.mkfile("原件.pdf", b"SRC")
            copy = sb.mkfile("副本.pdf", b"COPY", base=sb.dest)
            calls = []

            class _ShellStub:
                def SHFileOperationW(self, op):
                    calls.append(op)
                    return 0

            with mock.patch.object(m.ctypes.windll, "shell32", _ShellStub(), create=True):
                n, fails = sb._recycle_backup([src, copy])
            self.assertEqual(n, 1)
            self.assertEqual(len(fails), 1)
            self.assertEqual(fails[0][1], "source_file_protected")
            self.assertTrue(os.path.isfile(src))
            self.assertEqual(len(calls), 1)


class TestExportBackupAuthorization(unittest.TestCase):
    def test_export_rejects_unauthorized_input_and_system_dest(self):
        with Sandbox() as sb:
            sb.start_server()
            outside = sb.mkfile("secret.pdf", b"SECRET", base=sb.tmp)
            copy = sb.mkfile("a.pdf", b"COPY", base=sb.dest)
            st, d = sb.api("/api/export", {"paths": [outside]})
            self.assertFalse(d["ok"])
            st, d2 = sb.api("/api/export", {"paths": [copy], "dest": "C:\\Windows\\Temp"})
            self.assertFalse(d2["ok"])
            self.assertEqual(d2["error"], "outside_authorized_root")
            target = os.path.join(sb.tmp, "exports")
            st, d3 = sb.api("/api/export", {"paths": [copy], "dest": target})
            self.assertTrue(d3["ok"], d3)
            self.assertEqual(len(d3["exported"]), 1)

    def test_backup_create_rejects_unauthorized_input(self):
        with Sandbox() as sb:
            outside = sb.mkfile("secret.pdf", b"SECRET", base=sb.tmp)
            res = m.backup_create([outside])
            self.assertFalse(res["ok"])
            self.assertEqual(res["n"], 0)

    def test_backup_restore_rejects_tampered_manifest(self):
        with Sandbox() as sb:
            copy = sb.mkfile("a.pdf", b"COPY", base=sb.dest)
            bid = m.backup_create([copy])["id"]
            meta_path = os.path.join(m.BACKUP_DIR, "bk-" + bid, "manifest.json")
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            victim = sb.mkfile("victim.pdf", b"KEEP", base=sb.tmp)
            meta["files"].append({"rel": "../evil.txt", "orig": victim,
                                  "name": "evil.txt", "size": 1})
            meta["files"].append({"rel": meta["files"][0]["rel"],
                                  "orig": os.path.join(sb.tmp, "evil_out.pdf"),
                                  "name": "evil_out.pdf", "size": 1})
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f)
            m.backup_restore(bid)
            self.assertTrue(os.path.isfile(victim))
            self.assertFalse(os.path.exists(os.path.join(sb.tmp, "evil_out.pdf")))

    def test_open_rejects_executable_and_outside(self):
        with Sandbox() as sb:
            exe = sb.mkfile("runme.exe", b"MZ", base=sb.dest)
            outside = sb.mkfile("doc.pdf", b"PDF", base=sb.tmp)
            self.assertFalse(m.open_in_os(exe))
            self.assertFalse(m.open_in_os(outside))
            self.assertEqual(len(self.sb_open_calls(sb)), 0)

    @staticmethod
    def sb_open_calls(sb):
        return sb.system_open_calls


class TestVaultAndI18n(unittest.TestCase):
    def test_cleanup_temp_keeps_tracking_on_failure(self):
        with Sandbox() as sb:
            v = m.vault.Vault(sb.dest, confirm_verifier=lambda a, k, t: False,
                              authorized_roots=[sb.dest, sb.src],
                              export_roots=[sb.state])
            v.init("secret123")
            p = sb.mkfile("a.txt", b"DATA", base=sb.dest)
            v.add([p])
            fid = v.list()["items"][0]["id"]
            res = v.open(fid, workdir=sb.state)
            self.assertTrue(res["ok"], res)
            with mock.patch("os.remove", side_effect=PermissionError("locked")):
                cleaned = v.cleanup_temp()
            self.assertEqual(cleaned, 0)
            self.assertEqual(len(v._opened), 1)
            self.assertTrue(v._cleanup_failed)
            lk = v.lock()
            self.assertTrue(lk["ok"])
            self.assertIn("cleanup_failed", lk)

    def test_i18n_has_no_network_capability_token(self):
        i18n.set_lang("en")
        self.assertEqual(i18n.t("web.err_recycle_unavailable"), "Recycle Bin unavailable")
        with open(i18n.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("API", src)


if __name__ == "__main__":
    unittest.main()
