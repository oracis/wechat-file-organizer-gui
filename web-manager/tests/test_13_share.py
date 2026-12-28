# -*- coding: utf-8 -*-
"""单元测试：v2.8 打包分享（ZIP 核心、后端安全门、HTTP 接口）。"""
import os
import sys
import re
import json
import zipfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sandbox import Sandbox  # noqa: E402
import share as sh  # noqa: E402
import wechat_manager as m  # noqa: E402


class _FakeAESZip:
    """包装标准 ZipFile，仅记录密码调用，避免依赖 pyzipper。"""

    def __init__(self, path, mode, owner):
        self.owner = owner
        self.zf = zipfile.ZipFile(path, mode, compression=zipfile.ZIP_DEFLATED)

    def setpassword(self, pwd):
        self.owner.passwords.append(pwd)

    def write(self, path, arcname):
        self.zf.write(path, arcname)

    def close(self):
        self.zf.close()


class _FakeZipper:
    """pyzipper 兼容替身：验证 AES 分支确实被调用。"""

    WZ_AES = 99
    ZIP_DEFLATED = zipfile.ZIP_DEFLATED

    def __init__(self):
        self.calls = []
        self.passwords = []

    def AESZipFile(self, path, mode, **kwargs):
        self.calls.append(kwargs)
        return _FakeAESZip(path, mode, self)


class TestBuildZip(unittest.TestCase):
    def test_basic_pack_and_names(self):
        with Sandbox() as sb:
            a = sb.mkfile("a/a.pdf", b"AAA", base=sb.tmp)
            b = sb.mkfile("b/b.txt", b"BBB", base=sb.tmp)
            out = os.path.join(sb.tmp, "out.zip")
            r = sh.build_zip([a, b], out, names=["合同.pdf", "说明.txt"])
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["n"], 2)
            self.assertEqual(r["bytes"], 6)
            self.assertTrue(os.path.isfile(out))
            with zipfile.ZipFile(out) as z:
                self.assertEqual(sorted(z.namelist()), ["合同.pdf", "说明.txt"])
                self.assertEqual(z.read("合同.pdf"), b"AAA")
                self.assertEqual(z.read("说明.txt"), b"BBB")

    def test_duplicate_names_get_number_suffix(self):
        with Sandbox() as sb:
            a = sb.mkfile("x/a.pdf", b"AAA", base=sb.tmp)
            b = sb.mkfile("y/a.pdf", b"BBB", base=sb.tmp)
            out = os.path.join(sb.tmp, "dup.zip")
            r = sh.build_zip([a, b], out, names=["a.pdf", "a.pdf"])
            with zipfile.ZipFile(out) as z:
                self.assertEqual(sorted(z.namelist()), ["a (1).pdf", "a.pdf"])

    def test_invalid_paths_fail_atomically(self):
        with Sandbox() as sb:
            good = sb.mkfile("good.pdf", b"OK", base=sb.tmp)
            out = os.path.join(sb.tmp, "skip.zip")
            r = sh.build_zip([None, 123, os.path.join(sb.tmp, "gone.pdf"), good], out)
            self.assertFalse(r["ok"], "存在无效路径时应整体失败")
            self.assertEqual(r["n"], 1)
            self.assertEqual(len(r["failed"]), 3)
            self.assertTrue(r["error"])
            self.assertFalse(os.path.exists(out), "失败时不得留下半成品包")
            self.assertEqual([x for x in os.listdir(sb.tmp) if x.startswith("skip.zip")], [])

    def test_all_invalid_returns_not_ok(self):
        with Sandbox() as sb:
            out = os.path.join(sb.tmp, "empty.zip")
            r = sh.build_zip([], out)
            self.assertFalse(r["ok"])
            self.assertEqual(r["n"], 0)
            self.assertTrue(r["error"], "失败必须带明确错误原因")
            self.assertFalse(os.path.exists(out), "失败时不得留下空包")

    def test_keep_rel_structure(self):
        with Sandbox() as sb:
            a = sb.mkfile("文档/2026-11/a.pdf", b"A", base=sb.tmp)
            b = sb.mkfile("b.txt", b"B", base=sb.tmp)
            out = os.path.join(sb.tmp, "rel.zip")
            r = sh.build_zip([a, b], out, rels=["文档/2026-11", ""])
            with zipfile.ZipFile(out) as z:
                self.assertEqual(sorted(z.namelist()), ["b.txt", "文档/2026-11/a.pdf"])

    def test_zip_slip_is_sanitized(self):
        with Sandbox() as sb:
            a = sb.mkfile("a.pdf", b"A", base=sb.tmp)
            out = os.path.join(sb.tmp, "safe.zip")
            sh.build_zip([a], out, names=["../evil.pdf"],
                         rels=["../../etc/..\\win"])
            with zipfile.ZipFile(out) as z:
                names = z.namelist()
            self.assertEqual(len(names), 1)
            arc = names[0]
            self.assertNotIn("..", arc)
            self.assertNotIn("\\", arc)
            self.assertFalse(arc.startswith("/"))
            self.assertNotIn(":", arc)

    def test_deflate_compression(self):
        with Sandbox() as sb:
            a = sb.mkfile("a.txt", b"A" * 4096, base=sb.tmp)
            out = os.path.join(sb.tmp, "deflate.zip")
            sh.build_zip([a], out)
            with zipfile.ZipFile(out) as z:
                self.assertEqual(z.infolist()[0].compress_type, zipfile.ZIP_DEFLATED)

    def test_password_with_pyzipper_uses_aes(self):
        with Sandbox() as sb:
            a = sb.mkfile("a.pdf", b"A", base=sb.tmp)
            fake = _FakeZipper()
            out = os.path.join(sb.tmp, "aes.zip")
            r = sh.build_zip([a], out, password="secret", zipper=fake)
            self.assertTrue(r["encrypted"])
            self.assertEqual(r["warning_code"], "")
            self.assertEqual(fake.calls[0]["encryption"], 99)
            self.assertEqual(fake.passwords, [b"secret"])
            self.assertTrue(os.path.isfile(out))

    def test_password_without_pyzipper_fails_without_writing_file(self):
        with Sandbox() as sb:
            a = sb.mkfile("a.pdf", b"CONFIDENTIAL", base=sb.tmp)
            out_dir = os.path.join(sb.tmp, "newdir")
            out = os.path.join(out_dir, "plain.zip")
            r = sh.build_zip([a], out, password="secret", zipper=False)
            self.assertFalse(r["ok"])
            self.assertFalse(r["encrypted"])
            self.assertEqual(r["warning_code"], "need_pyzipper")
            self.assertIn("pyzipper", r["error"])
            self.assertFalse(os.path.exists(out), "缺依赖时绝不能留下明文包")
            self.assertFalse(os.path.exists(out_dir), "缺依赖时不应创建目标目录")

    def test_no_password_without_pyzipper_still_works(self):
        with Sandbox() as sb:
            a = sb.mkfile("a.pdf", b"PLAIN-OK", base=sb.tmp)
            out = os.path.join(sb.tmp, "plain.zip")
            r = sh.build_zip([a], out, zipper=False)
            self.assertTrue(r["ok"], r)
            self.assertFalse(r["encrypted"])
            self.assertEqual(r["warning_code"], "")
            with zipfile.ZipFile(out) as z:
                self.assertEqual(z.read("a.pdf"), b"PLAIN-OK")


class TestRealPyzipper(unittest.TestCase):
    """装了 pyzipper 时验证真实 AES 包；零依赖环境下自动跳过。"""

    @unittest.skipUnless(sh.pyzipper_module() is not None, "pyzipper 未安装")
    def test_real_aes_zip_requires_correct_password(self):
        import pyzipper
        with Sandbox() as sb:
            p = sb.mkfile("secret.pdf", b"TOP-SECRET", base=sb.tmp)
            out = os.path.join(sb.tmp, "real-aes.zip")
            r = sh.build_zip([p], out, password="123456")
            self.assertTrue(r["encrypted"], r)
            self.assertEqual(r["warning_code"], "")

            with pyzipper.AESZipFile(out) as z:
                z.setpassword(b"123456")
                self.assertEqual(z.read("secret.pdf"), b"TOP-SECRET")

            with pyzipper.AESZipFile(out) as z:
                z.setpassword(b"wrong-password")
                with self.assertRaises(RuntimeError):
                    z.read("secret.pdf")

            with self.assertRaises(RuntimeError):
                with zipfile.ZipFile(out) as z:
                    z.read("secret.pdf")

    @unittest.skipUnless(sh.pyzipper_module() is not None, "pyzipper 未安装")
    def test_real_aes_is_aes256_and_supports_unicode(self):
        import pyzipper
        with Sandbox() as sb:
            p = sb.mkfile("保密 合同.pdf", b"TOP-SECRET-UNICODE", base=sb.tmp)
            out = os.path.join(sb.tmp, "unicode-aes.zip")
            r = sh.build_zip([p], out, names=["保密 合同.pdf"], password="密码AES123")
            self.assertTrue(r["ok"] and r["encrypted"], r)
            with open(out, "rb") as f:
                raw = f.read()
            self.assertNotIn(b"TOP-SECRET-UNICODE", raw, "包内不得出现明文内容")
            idx = raw.find(b"\x01\x99")
            self.assertGreaterEqual(idx, 0, "应包含 AES extra field (0x9901)")
            self.assertEqual(raw[idx + 8], 3, "AES 强度应为 AES-256")
            with zipfile.ZipFile(out) as z:
                self.assertEqual(z.infolist()[0].compress_type, 99)
            with pyzipper.AESZipFile(out) as z:
                z.setpassword("密码AES123".encode("utf-8"))
                self.assertEqual(z.read("保密 合同.pdf"), b"TOP-SECRET-UNICODE")


class TestShareZipBackend(unittest.TestCase):
    def test_default_dir_and_auto_name(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/合同.pdf", b"CONTRACT", base=sb.dest)
            r = m.share_zip([p], template="[原名]")
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["n"], 1)
            self.assertEqual(os.path.dirname(r["path"]), os.path.abspath(m.SHARE_DIR))
            self.assertRegex(os.path.basename(r["path"]), r"^分享-\d{8}-\d{6}-[0-9a-f]{6}\.zip$")
            with zipfile.ZipFile(r["path"]) as z:
                self.assertEqual(z.namelist(), ["合同.pdf"])

    def test_custom_dest_and_name(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            dest = os.path.join(sb.tmp, "my shares")
            r = m.share_zip([p], dest=dest, name="报价单 V2.zip", template="[原名]")
            self.assertTrue(r["ok"], r)
            self.assertEqual(os.path.basename(r["path"]), "报价单 V2.zip")
            self.assertEqual(os.path.dirname(r["path"]), os.path.abspath(dest))

    def test_existing_zip_not_overwritten(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            first = m.share_zip([p], dest=os.path.join(sb.tmp, "s"), name="pack")
            # 手工占用同名文件后再打一次，应自动加 (1)
            with open(os.path.join(sb.tmp, "s", "pack.zip"), "wb") as f:
                f.write(b"OLD")
            second = m.share_zip([p], dest=os.path.join(sb.tmp, "s"), name="pack")
            self.assertEqual(os.path.basename(first["path"]), "pack.zip")
            self.assertEqual(os.path.basename(second["path"]), "pack (1).zip")

    def test_source_file_rejected(self):
        with Sandbox() as sb:
            p = sb.mkfile("聊天/合同.pdf", b"SECRET", base=sb.src)
            r = m.share_zip([p])
            self.assertFalse(r["ok"])
            self.assertEqual(r["error"], m._v2t("v2.share_no_valid"))
            self.assertTrue(os.path.isfile(p), "源文件绝不能被改动")
            self.assertEqual(sb.read(p), b"SECRET")

    def test_weak_password_rejected_without_side_effects(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            dest = os.path.join(sb.tmp, "weak-dest")
            r = m.share_zip([p], dest=dest, password="abc")
            self.assertFalse(r["ok"])
            self.assertIn("6", r["error"])
            self.assertFalse(os.path.exists(dest), "失败时不应创建目标目录")

    def test_symlink_to_source_rejected(self):
        with Sandbox() as sb:
            secret = sb.mkfile("secret.txt", b"SRC", base=sb.src)
            link = os.path.join(sb.dest, "link.txt")
            try:
                os.symlink(secret, link)
            except (OSError, NotImplementedError):
                # Windows 非管理员且未开开发者模式时无权创建符号链接（WinError 1314）。
                # 目录联接（junction）同样是指向归档目录外的重解析点，且无需特权，
                # 用它覆盖同一条 realpath 逃逸路径，避免整条用例被跳过。
                if not sys.platform.startswith("win"):
                    self.skipTest("当前环境不允许创建符号链接")
                try:
                    import _winapi
                    junction = os.path.join(sb.dest, "link")
                    _winapi.CreateJunction(sb.src, junction)
                    link = os.path.join(junction, "secret.txt")
                except Exception as e:
                    self.skipTest("当前环境无法创建符号链接或目录联接: %s" % e)
            self.assertTrue(os.path.isfile(link))
            # 路径字面上仍在归档目录内，必须靠 realpath 识破
            self.assertTrue(os.path.abspath(link).lower().startswith(
                os.path.abspath(sb.dest).lower() + os.sep))
            self.assertFalse(m._in_archive(link), "指向归档目录外的符号链接/联接必须被拒绝")
            r = m.share_zip([link])
            self.assertFalse(r["ok"])
            self.assertEqual(sb.read(secret), b"SRC", "源文件绝不能被改动")

    def test_keep_rel_structure(self):
        with Sandbox() as sb:
            p = sb.mkfile("财务/发票/2026-12/a.pdf", b"A", base=sb.dest)
            r = m.share_zip([p], template="[原名]", keep_rel=True)
            with zipfile.ZipFile(r["path"]) as z:
                self.assertEqual(z.namelist(), ["财务/发票/2026-12/a.pdf"])

    def test_template_applied(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            r = m.share_zip([p], template="[日期]-[原名]")
            with zipfile.ZipFile(r["path"]) as z:
                self.assertRegex(z.namelist()[0], r"^\d{8}-a\.pdf$")


class TestShareHistory(unittest.TestCase):
    def test_share_records_history_and_list(self):
        with Sandbox() as sb:
            p = sb.mkfile("文档/合同.pdf", b"CONTRACT", base=sb.dest)
            r = m.share_zip([p], template="[原名]")
            self.assertTrue(r["ok"], r)
            d = m.share_list()
            self.assertTrue(d["ok"])
            self.assertEqual(len(d["items"]), 1)
            it = d["items"][0]
            self.assertEqual(it["path"], os.path.abspath(r["path"]))
            self.assertEqual(it["n"], 1)
            self.assertEqual(it["bytes"], os.path.getsize(r["path"]))
            self.assertFalse(it["encrypted"])
            self.assertTrue(it["recorded"])
            self.assertTrue(it["time"])

    def test_manual_zip_in_share_dir_is_listed_and_inspected(self):
        with Sandbox() as sb:
            os.makedirs(m.SHARE_DIR, exist_ok=True)
            zp = os.path.join(m.SHARE_DIR, "manual.zip")
            with zipfile.ZipFile(zp, "w") as z:
                z.writestr("a.txt", "A")
                z.writestr("b.txt", "B")
            d = m.share_list()
            self.assertEqual(len(d["items"]), 1)
            it = d["items"][0]
            self.assertEqual(it["name"], "manual.zip")
            self.assertEqual(it["n"], 2)
            self.assertFalse(it["encrypted"])
            self.assertFalse(it["recorded"])

    def test_custom_dest_listed_via_history(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            dest = os.path.join(sb.tmp, "custom shares")
            r = m.share_zip([p], dest=dest)
            self.assertTrue(r["ok"], r)
            d = m.share_list()
            self.assertEqual([x["path"] for x in d["items"]],
                             [os.path.abspath(r["path"])])

    @unittest.skipUnless(sh.pyzipper_module() is not None, "pyzipper 未安装")
    def test_encrypted_zip_listed_as_encrypted(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            r = m.share_zip([p], password="123456")
            self.assertTrue(r["ok"], r)
            it = m.share_list()["items"][0]
            self.assertTrue(it["encrypted"])

    def test_delete_moves_to_recycle_and_removes_history(self):
        with Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A", base=sb.dest)
            r = m.share_zip([p])
            res = m.share_delete(r["path"])
            self.assertTrue(res["ok"], res)
            self.assertFalse(os.path.exists(r["path"]))
            self.assertTrue(os.path.exists(
                os.path.join(sb.recycle, os.path.basename(r["path"]))))
            self.assertEqual(m.share_list()["items"], [])
            self.assertEqual(m._share_history_load(), [])

    def test_delete_rejects_unrelated_zip(self):
        with Sandbox() as sb:
            z = sb.mkfile("unrelated.zip", b"PK\x05\x06" + b"\x00" * 18, base=sb.tmp)
            res = m.share_delete(z)
            self.assertFalse(res["ok"])
            self.assertTrue(os.path.isfile(z), "不能删除分享目录/历史之外的 ZIP")

    def test_delete_rejects_non_zip_and_traversal(self):
        with Sandbox() as sb:
            os.makedirs(m.SHARE_DIR, exist_ok=True)
            txt = sb.mkfile("note.txt", b"x", base=m.SHARE_DIR)
            self.assertFalse(m.share_delete(txt)["ok"])
            self.assertTrue(os.path.isfile(txt))
            outside = os.path.join(os.path.dirname(m.SHARE_DIR), "escape.zip")
            with zipfile.ZipFile(outside, "w") as z:
                z.writestr("x", "1")
            sneaky = os.path.join(m.SHARE_DIR, "..", "escape.zip")
            self.assertFalse(m.share_delete(sneaky)["ok"])
            self.assertTrue(os.path.isfile(outside), "路径穿越逃逸必须被拒绝")
            self.assertFalse(m.share_delete("")["ok"])
            self.assertFalse(m.share_delete(None)["ok"])


class TestShareApi(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox()
        self.sb.__enter__()
        self.addCleanup(self.sb.__exit__, None, None, None)
        self.file = self.sb.mkfile("文档/合同.pdf", b"CONTRACT", base=self.sb.dest)
        self.source = self.sb.mkfile("聊天/原始.pdf", b"SOURCE", base=self.sb.src)
        self.sb.start_server()

    def test_api_zip_success(self):
        st, d = self.sb.api("/api/share/zip",
                            {"paths": [self.file], "template": "[原名]"})
        self.assertEqual(st, 200)
        self.assertTrue(d["ok"], d)
        self.assertEqual(d["n"], 1)
        self.assertTrue(os.path.isfile(d["path"]))
        with zipfile.ZipFile(d["path"]) as z:
            self.assertEqual(z.namelist(), ["合同.pdf"])

    def test_api_rejects_source_paths(self):
        st, d = self.sb.api("/api/share/zip", {"paths": [self.source]})
        self.assertEqual(st, 200)
        self.assertFalse(d["ok"])

    def test_api_no_files(self):
        st, d = self.sb.api("/api/share/zip", {"paths": []})
        self.assertEqual(st, 200)
        self.assertFalse(d["ok"])

    def test_api_csrf_required(self):
        import http.client
        body = json.dumps({"paths": [self.file]}).encode("utf-8")
        c = http.client.HTTPConnection("127.0.0.1", self.sb.port, timeout=30)
        c.putrequest("POST", "/api/share/zip", skip_host=True, skip_accept_encoding=True)
        c.putheader("Host", "127.0.0.1:%d" % self.sb.port)
        c.putheader("Cookie", "wfom_session=" + m.ACCESS_TOKEN)
        c.putheader("Content-Type", "application/json")
        c.putheader("Content-Length", str(len(body)))
        c.putheader("X-CSRF-Token", "forged")
        c.endheaders(body)
        r = c.getresponse()
        r.read()
        status = r.status
        c.close()
        self.assertEqual(status, 403)

    @unittest.skipUnless(sh.pyzipper_module() is not None, "pyzipper 未安装")
    def test_api_encrypted_response_flags(self):
        st, d = self.sb.api("/api/share/zip", {"paths": [self.file],
                                               "password": "123456"})
        self.assertEqual(st, 200)
        self.assertTrue(d["ok"])
        self.assertTrue(d["encrypted"])
        self.assertEqual(d["warning_code"], "")

    def test_api_weak_password_rejected(self):
        st, d = self.sb.api("/api/share/zip", {"paths": [self.file],
                                               "password": "abc"})
        self.assertEqual(st, 200)
        self.assertFalse(d["ok"])
        self.assertIn("6", d["error"])
        self.assertFalse(os.path.exists(m.SHARE_DIR), "失败时不应创建分享目录")

    def test_api_password_without_pyzipper_fails(self):
        old = sh._pyzipper
        dest = os.path.join(self.sb.tmp, "no-create-me")
        try:
            sh._pyzipper = None
            st, d = self.sb.api("/api/share/zip", {"paths": [self.file],
                                                   "password": "123456",
                                                   "dest": dest})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])
            self.assertEqual(d["warning_code"], "need_pyzipper")
            self.assertFalse(d.get("path") and os.path.exists(d["path"]),
                             "失败时不得留下明文包")
            self.assertFalse(os.path.exists(dest), "缺依赖失败时不应创建目标目录")
        finally:
            sh._pyzipper = old

    def test_api_internal_error_returns_json_and_keeps_server_alive(self):
        from unittest import mock
        with mock.patch.object(m, "share_zip", side_effect=RuntimeError("boom")):
            st, d = self.sb.api("/api/share/zip", {"paths": [self.file]})
        self.assertEqual(st, 200)
        self.assertFalse(d["ok"])
        self.assertIn("boom", d["error"])
        st, d = self.sb.api("/api/share/zip", {"paths": [self.file],
                                               "template": "[原名]"})
        self.assertTrue(d["ok"], "异常兜底后服务应仍可用")

    def test_api_open_share_dir(self):
        st, d = self.sb.api("/api/share/opendir", {})
        self.assertEqual(st, 200)
        self.assertTrue(d["ok"], d)
        self.assertTrue(os.path.isdir(m.SHARE_DIR), "应创建分享目录")
        self.assertTrue(self.sb.opened or self.sb.system_open_calls)

    def test_api_share_list_and_delete(self):
        st, d = self.sb.api("/api/share/zip",
                            {"paths": [self.file], "template": "[原名]"})
        self.assertTrue(d["ok"], d)
        st, lst = self.sb.api("/api/share/list")
        self.assertEqual(st, 200)
        self.assertEqual(len(lst["items"]), 1)
        path = lst["items"][0]["path"]
        st, res = self.sb.api("/api/share/delete", {"path": path})
        self.assertEqual(st, 200)
        self.assertTrue(res["ok"], res)
        self.assertFalse(os.path.exists(path))
        st, lst = self.sb.api("/api/share/list")
        self.assertEqual(lst["items"], [])

    def test_api_share_delete_requires_csrf(self):
        import http.client
        st, d = self.sb.api("/api/share/zip", {"paths": [self.file]})
        path = d["path"]
        body = json.dumps({"path": path}).encode("utf-8")
        c = http.client.HTTPConnection("127.0.0.1", self.sb.port, timeout=30)
        c.putrequest("POST", "/api/share/delete", skip_host=True,
                     skip_accept_encoding=True)
        c.putheader("Host", "127.0.0.1:%d" % self.sb.port)
        c.putheader("Cookie", "wfom_session=" + m.ACCESS_TOKEN)
        c.putheader("Content-Type", "application/json")
        c.putheader("Content-Length", str(len(body)))
        c.putheader("X-CSRF-Token", "forged")
        c.endheaders(body)
        r = c.getresponse()
        r.read()
        status = r.status
        c.close()
        self.assertEqual(status, 403)
        self.assertTrue(os.path.exists(path), "伪造令牌不得删除文件")


if __name__ == "__main__":
    unittest.main(verbosity=2)
