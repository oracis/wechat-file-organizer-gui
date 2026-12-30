# -*- coding: utf-8 -*-
"""P1-3：可携带归档与 SHA-256 完整性校验（含跨机导入、缺失/损坏与授权边界）。"""
import json
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402
import pathguard  # noqa: E402


def _load_meta(arc):
    with open(os.path.join(arc, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def _make_archive(sb, with_export=True):
    """在沙箱里造一个备份并导出为可携带归档，返回 (bid, task_dir, archive_dir)。"""
    p = sb.mkfile("文档/合同.pdf", b"CONTRACT-BODY", base=sb.dest)
    q = sb.mkfile("单据/发票.pdf", b"INVOICE-BODY", base=sb.dest)
    bid = m.backup_create([p, q], template="[原名]")["id"]
    task_dir = os.path.join(m.BACKUP_DIR, "bk-" + bid)
    if not with_export:
        return bid, task_dir, task_dir
    res = m.portable_export(bid, dest=os.path.join(sb.tmp, "external"))
    assert res["ok"], res
    return bid, task_dir, res["path"]


class TestPortableManifest(unittest.TestCase):
    def test_backup_manifest_is_portable_v2(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"AAA", base=sb.dest)
            bid = m.backup_create([p], template="[原名]")["id"]
            meta = m._backup_meta(bid)[0]
            self.assertEqual(meta["format"], m.PORTABLE_FORMAT)
            self.assertEqual(meta["version"], m.PORTABLE_VERSION)
            self.assertEqual(meta["algorithm"], "sha256")
            self.assertEqual(len(meta["files"][0]["sha256"]), 64)
            v = m.portable_verify(os.path.join(m.BACKUP_DIR, "bk-" + bid))
            self.assertTrue(v["ok"], v)
            self.assertEqual(v["verified"], 1)
            self.assertEqual(v["summary"], {"missing": 0, "mismatch": 0,
                                            "extra": 0, "invalid": 0})

    def test_export_creates_self_contained_verified_archive(self):
        with Sandbox() as sb:
            bid, task_dir, archive_dir = _make_archive(sb)
            self.assertTrue(archive_dir.startswith(os.path.join(sb.tmp, "external")))
            self.assertNotEqual(archive_dir, task_dir)
            meta = _load_meta(archive_dir)
            self.assertEqual(meta["format"], m.PORTABLE_FORMAT)
            self.assertEqual(meta["source_id"], bid)
            self.assertEqual(meta["count"], 2)
            # 摘掉原备份后，导出归档仍完整可用
            shutil.rmtree(task_dir)
            v = m.portable_verify(archive_dir)
            self.assertTrue(v["ok"], v)
            self.assertEqual(v["verified"], 2)
            self.assertEqual(v["bytes"], len(b"CONTRACT-BODY") + len(b"INVOICE-BODY"))

    def test_export_rejects_unknown_id(self):
        with Sandbox():
            res = m.portable_export("nonexistent")
            self.assertFalse(res["ok"])
            self.assertIn("not found", res["error"])


class TestPortableVerify(unittest.TestCase):
    def test_missing_file_is_reported(self):
        with Sandbox() as sb:
            _, _, arc = _make_archive(sb)
            meta = _load_meta(arc)
            os.remove(os.path.join(arc, meta["files"][0]["rel"]))
            v = m.portable_verify(arc)
            self.assertFalse(v["ok"])
            self.assertEqual(v["summary"]["missing"], 1)
            self.assertEqual(v["verified"], 1)

    def test_tampered_content_is_detected_by_sha256(self):
        with Sandbox() as sb:
            _, _, arc = _make_archive(sb)
            meta = _load_meta(arc)
            target = os.path.join(arc, meta["files"][0]["rel"])
            # 同长度篡改：绕过 size 校验，必须被 sha256 拦下
            with open(target, "wb") as f:
                f.write(b"TAMPERED-BODY")
            v = m.portable_verify(arc)
            self.assertFalse(v["ok"])
            self.assertEqual(v["summary"]["mismatch"], 1)
            self.assertEqual(v["mismatch"][0]["reason"], "sha256")

    def test_extra_and_symlink_entries_are_reported(self):
        with Sandbox() as sb:
            _, _, arc = _make_archive(sb)
            with open(os.path.join(arc, "unregistered.txt"), "wb") as f:
                f.write(b"EXTRA")
            try:
                os.symlink(os.path.join(arc, "unregistered.txt"),
                           os.path.join(arc, "linked.txt"))
            except OSError:
                pass  # Windows 非管理员无符号链接特权，跳过该子断言
            v = m.portable_verify(arc)
            self.assertFalse(v["ok"])
            self.assertEqual(v["summary"]["extra"], 1)

    def test_manifest_path_traversal_is_rejected(self):
        with Sandbox() as sb:
            _, _, arc = _make_archive(sb)
            meta_path = os.path.join(arc, "manifest.json")
            meta = _load_meta(arc)
            meta["files"][0]["rel"] = "../outside.txt"
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f)
            v = m.portable_verify(arc)
            self.assertFalse(v["ok"])
            self.assertEqual(v["summary"]["invalid"], 1)
            self.assertTrue(any(x.get("error") == "unsafe_rel" for x in v["invalid"]))

    def test_broken_and_foreign_manifest_are_rejected(self):
        with Sandbox() as sb:
            _, _, arc = _make_archive(sb)
            meta_path = os.path.join(arc, "manifest.json")
            with open(meta_path, "w", encoding="utf-8") as f:
                f.write("{broken")
            self.assertIn("unreadable", m.portable_verify(arc)["error"])
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump({"format": "other-tool", "files": []}, f)
            self.assertIn("not portable archive", m.portable_verify(arc)["error"])
            self.assertIn("error", m.portable_verify(os.path.join(sb.tmp, "missing")))
            self.assertIn("error", m.portable_verify(""))


class TestPortableImportRestore(unittest.TestCase):
    def test_import_is_readonly_and_does_not_widen_global_roots(self):
        with Sandbox() as sb:
            bid, task_dir, arc = _make_archive(sb)
            before = {f: sb.read(os.path.join(arc, f)) for f in os.listdir(arc)}
            roots_before = (list(m._registered_backup_roots()),
                            list(m._app_roots()))
            res = m.portable_import(arc, register=True)
            self.assertTrue(res["ok"], res)
            self.assertTrue(res["registered"])
            self.assertEqual({f: sb.read(os.path.join(arc, f))
                              for f in os.listdir(arc)}, before)
            self.assertEqual((m._registered_backup_roots(), m._app_roots()), roots_before)
            self.assertNotIn(pathguard.canonical(arc), m._registered_backup_roots())
            items = m.portable_import_list()["items"]
            self.assertEqual(len(items), 1)
            self.assertTrue(items[0]["ok"])
            self.assertEqual(items[0]["id"], res["id"])

    def test_import_rejects_broken_archive_and_policy_paths(self):
        with Sandbox() as sb:
            _, _, arc = _make_archive(sb)
            meta = _load_meta(arc)
            os.remove(os.path.join(arc, meta["files"][0]["rel"]))
            bad = m.portable_import(arc, register=True)
            self.assertFalse(bad["ok"])
            self.assertFalse(bad["registered"])
            self.assertEqual(m.portable_import_list()["items"], [])
            # 校验通过但位于家目录/源目录祖先时拒绝登记（政策守卫）
            with open(os.path.join(arc, meta["files"][0]["rel"]), "wb") as f:
                f.write(b"CONTRACT-BODY")
            with open(os.path.join(arc, "manifest.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f)
            with mock.patch.object(m, "_policy_dest_ok", return_value=False):
                refused = m.portable_import(arc, register=True)
            self.assertFalse(refused["ok"])
            self.assertEqual(refused["error"], "outside_import_policy")
            self.assertFalse(refused["registered"])
            self.assertEqual(m.portable_import_list()["items"], [])

    def test_restore_from_imported_archive(self):
        with Sandbox() as sb:
            _, _, arc = _make_archive(sb)
            meta = _load_meta(arc)
            orig = meta["files"][0]["orig"]
            os.remove(orig)
            res = m.portable_import(arc, register=True)
            self.assertTrue(res["ok"])
            out = m.portable_restore(res["id"])
            self.assertTrue(out["ok"], out)
            self.assertEqual(out["n"], 2)
            self.assertEqual(sb.read(orig), b"CONTRACT-BODY")

    def test_restore_refuses_damaged_archive(self):
        with Sandbox() as sb:
            _, _, arc = _make_archive(sb)
            res = m.portable_import(arc, register=True)
            meta = _load_meta(arc)
            os.remove(os.path.join(arc, meta["files"][0]["rel"]))
            out = m.portable_restore(res["id"])
            self.assertFalse(out["ok"])
            self.assertIn("integrity", out["error"])


class TestPortableHttp(unittest.TestCase):
    def test_api_roundtrip(self):
        with Sandbox() as sb:
            sb.start_server()
            p = sb.mkfile("a.pdf", b"HTTP-DATA", base=sb.dest)
            bid = m.backup_create([p], template="[原名]")["id"]
            st, d = sb.api("/api/backup/verify?id=" + bid)
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            st, d = sb.api("/api/backup/export", {"id": bid,
                                                  "dest": os.path.join(sb.tmp, "ext")})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            arc = d["path"]
            st, d = sb.api("/api/backup/verify", {"path": arc})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            st, d = sb.api("/api/backup/import", {"path": arc, "register": True})
            self.assertEqual(st, 200)
            self.assertTrue(d["registered"])
            st, d = sb.api("/api/backup/imports")
            self.assertEqual(st, 200)
            self.assertEqual(len(d["items"]), 1)
            os.remove(p)
            st, d = sb.api("/api/backup/import/restore", {"id": d["items"][0]["id"]})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"], d)
            self.assertEqual(sb.read(p), b"HTTP-DATA")


if __name__ == "__main__":
    unittest.main(verbosity=2)
