# -*- coding: utf-8 -*-
"""单元测试：v2.6 加密保险箱（ChaCha20 RFC 向量 + Vault 状态机 + HTTP API）。"""
import os
import sys
import json
import hashlib
import stat
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
if BASE not in sys.path:
    sys.path.insert(0, BASE)
sys.path.insert(0, HERE)
from sandbox import Sandbox  # noqa: E402
import vault  # noqa: E402
import wechat_manager as m  # noqa: E402

KEY = bytes(range(32))


class TestChaCha20RFC8439(unittest.TestCase):
    """RFC 8439 官方测试向量，锁定算法字节级正确性。"""

    def test_block_vector_2_3_2(self):
        nonce = bytes.fromhex("000000090000004a00000000")
        want = bytes.fromhex(
            "10f1e7e4d13b5915500fdd1fa32071c4c7d1f4c733c06803"
            "0422aa9ac3d46c4ed2826446079faa0914c2d705d98b02a2"
            "b5129cd1de164eb9cbd083e8a2503c4e")
        self.assertEqual(vault.chacha20_block(KEY, 1, nonce), want)

    def test_stream_vector_2_4_2(self):
        nonce = bytes.fromhex("000000000000004a00000000")
        plain = (b"Ladies and Gentlemen of the class of '99: If I could "
                 b"offer you only one tip for the future, sunscreen would be it.")
        want = bytes.fromhex(
            "6e2e359a2568f98041ba0728dd0d6981e97e7aec1d4360c20a27afccfd9fae0b"
            "f91b65c5524733ab8f593dabcd62b3571639d624e65152ab8f530c359f0861d8"
            "07ca0dbf500d6a6156a38e088a22b65e52bc514d16ccf806818ce91ab7793736"
            "5af90bbf74a35be6b40b8eedf2785e42874d")
        self.assertEqual(vault.chacha20_xor(KEY, 1, nonce, plain), want)

    def test_xor_involution(self):
        data = os.urandom(300)
        nonce = os.urandom(12)
        ct = vault.chacha20_xor(KEY, 7, nonce, data)
        self.assertEqual(vault.chacha20_xor(KEY, 7, nonce, ct), data)

    def test_counter_wrap(self):
        # 计数器回绕后应可正常加解密（2^32-1 边界）
        data = b"boundary" * 20
        nonce = os.urandom(12)
        ct = vault.chacha20_xor(KEY, (1 << 32) - 1, nonce, data)
        self.assertEqual(vault.chacha20_xor(KEY, (1 << 32) - 1, nonce, ct), data)


class TestKeyDerivation(unittest.TestCase):
    def test_deterministic_and_split(self):
        salt = b"0123456789abcdef"
        e1, a1 = vault.derive("password", salt)
        e2, a2 = vault.derive("password", salt)
        self.assertEqual((e1, a1), (e2, a2))
        self.assertEqual(len(e1), 32)
        self.assertEqual(len(a1), 32)
        self.assertNotEqual(e1, a2)

    def test_salt_changes_key(self):
        e1, a1 = vault.derive("pwd", b"salt-1---------")
        e2, a2 = vault.derive("pwd", b"salt-2---------")
        self.assertNotEqual(e1, e2)


class TestVaultCore(unittest.TestCase):
    def setUp(self):
        self.root = os.path.join(os.environ.get("TEMP", "/tmp"),
                                 "wfm_vault_ut_" + os.urandom(4).hex())
        self.v = vault.Vault(os.path.join(self.root, "vault"),
                             confirm_verifier=lambda t, a, k: t == "test-confirm",
                             authorized_roots=[self.root], export_roots=[self.root])
        self.src = os.path.join(self.root, "src")
        os.makedirs(self.src, exist_ok=True)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def _mk(self, name, data):
        p = os.path.join(self.src, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_lifecycle(self):
        self.assertFalse(self.v.exists())
        self.assertTrue(self.v.init("secret123")["ok"])
        self.assertTrue(self.v.unlocked())
        self.assertEqual(self.v.status()["count"], 0)
        # 重复 init 拒绝覆盖
        self.assertFalse(self.v.init("another123")["ok"])
        self.assertTrue(self.v.lock()["ok"])
        self.assertFalse(self.v.unlocked())
        self.assertTrue(self.v.unlock("secret123")["ok"])
        self.assertFalse(self.v.unlock("wrongpass")["ok"])

    def test_add_export_integrity(self):
        self.v.init("secret123")
        data = b"CONFIDENTIAL " * 5000
        p = self._mk("机密.pdf", data)
        with open(p, "rb") as f:
            before = f.read()
        res = self.v.add([p, p, os.path.join(self.src, "missing.pdf")])
        self.assertEqual(res["n"], 1)          # 重复路径去重、缺失跳过
        self.assertEqual(len(res["failed"]), 1)
        items = self.v.list()["items"]
        self.assertEqual(items[0]["name"], "机密.pdf")
        self.assertEqual(items[0]["sha256"], hashlib.sha256(before).hexdigest())
        # 源文件不被改动
        with open(p, "rb") as f:
            self.assertEqual(f.read(), before)
        out = os.path.join(self.root, "out")
        os.makedirs(out, exist_ok=True)
        ex = self.v.export(items[0]["id"], out)
        self.assertTrue(ex["ok"])
        with open(ex["path"], "rb") as f:
            self.assertEqual(f.read(), before)

    def test_tamper_detected(self):
        self.v.init("secret123")
        p = self._mk("a.txt", b"hello secret world" * 100)
        self.v.add([p])
        fid = self.v.list()["items"][0]["id"]
        blob = self.v._blob_path(fid)
        with open(blob, "r+b") as f:
            f.seek(60)
            f.write(b"X")
        out = os.path.join(self.root, "out")
        os.makedirs(out, exist_ok=True)
        res = self.v.export(fid, out)
        self.assertFalse(res["ok"])
        self.assertIn("认证失败", res["error"])

    def test_no_plaintext_on_disk_when_locked(self):
        self.v.init("secret123")
        p = self._mk("超级机密合同.pdf", b"secret body")
        self.v.add([p])
        self.v.lock()
        blob = b""
        for dp, dn, fn in os.walk(self.v.root):
            for n in fn:
                with open(os.path.join(dp, n), "rb") as f:
                    blob += f.read()
        self.assertNotIn("超级机密".encode("utf-8"), blob)
        self.assertNotIn(b"secret body", blob)
        self.assertFalse(self.v.list()["ok"])

    def test_delete_removes_blob(self):
        self.v.init("secret123")
        p = self._mk("a.txt", b"data")
        self.v.add([p])
        fid = self.v.list()["items"][0]["id"]
        blob = self.v._blob_path(fid)
        self.assertTrue(os.path.isfile(blob))
        self.assertTrue(self.v.delete(fid, "test-confirm")["ok"])
        self.assertFalse(os.path.exists(blob))
        self.assertEqual(self.v.list()["items"], [])

    def test_open_temp_plaintext_cleaned_on_lock(self):
        self.v.init("secret123")
        p = self._mk("机密.txt", b"PLAINTEXT-BODY")
        self.v.add([p])
        fid = self.v.list()["items"][0]["id"]
        wd = os.path.join(self.root, "openwd")
        res = self.v.open(fid, workdir=wd)
        self.assertTrue(res["ok"], res)
        self.assertTrue(os.path.isfile(res["path"]))
        with open(res["path"], "rb") as f:
            self.assertEqual(f.read(), b"PLAINTEXT-BODY")
        r = self.v.lock()
        self.assertTrue(r["ok"])
        self.assertGreaterEqual(r["cleaned"], 1)
        self.assertFalse(os.path.exists(res["path"]), "锁定后必须删除临时明文")
        self.assertFalse(os.path.isdir(wd), "空的工作目录也应清理")

    def test_open_default_temp_is_private_and_cleaned(self):
        # v2.9.1：默认解密目录改为每次随机的私有目录（0700），不再复用共享固定目录
        self.v.init("secret123")
        p = self._mk("机密.txt", b"PRIVATE-BODY")
        self.v.add([p])
        fid = self.v.list()["items"][0]["id"]
        res = self.v.open(fid)
        self.assertTrue(res["ok"], res)
        path = res["path"]
        wd = os.path.dirname(path)
        self.assertNotEqual(os.path.basename(wd), "wfm_vault_open")
        self.assertTrue(os.path.basename(wd).startswith("wfm_vault_"))
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(os.stat(wd).st_mode), 0o700)
        self.v.lock()
        self.assertFalse(os.path.exists(path))
        self.assertFalse(os.path.exists(wd))

    def test_delete_cleans_opened_plaintext(self):
        self.v.init("secret123")
        p = self._mk("a.txt", b"secret")
        self.v.add([p])
        fid = self.v.list()["items"][0]["id"]
        res = self.v.open(fid, workdir=os.path.join(self.root, "wd2"))
        self.assertTrue(res["ok"])
        self.assertTrue(os.path.isfile(res["path"]))
        self.assertTrue(self.v.delete(fid, "test-confirm")["ok"])
        self.assertFalse(os.path.exists(res["path"]))

    def test_ui_requires_password_confirmation(self):
        self.assertIn('id="vpwd2"', m.HTML)
        self.assertIn("v2.vault_pwd2_ph", m.HTML)
        self.assertIn("v2.vault_pwd_mismatch", m.HTML)
        self.assertIn("v2.vault_init_warn", m.HTML)
        self.assertNotEqual(m.V2_STRINGS["v2.vault_pwd2_ph"]["zh"],
                            m.V2_STRINGS["v2.vault_pwd_ph"]["zh"])
        self.assertIn("密码不会保存", m.V2_STRINGS["v2.vault_init_warn"]["zh"])

    def test_locked_ops_rejected(self):
        self.v.init("secret123")
        self.v.lock()
        p = self._mk("a.txt", b"x")
        self.assertFalse(self.v.add([p])["ok"])
        self.assertFalse(self.v.list()["ok"])
        self.assertFalse(self.v.export("x", self.root)["ok"])
        self.assertFalse(self.v.delete("x")["ok"])
        self.assertFalse(self.v.open("x")["ok"])


class TestVaultHTTP(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox()
        self.sb.__enter__()
        # 归档目录里造一个副本
        self.arch = self.sb.mkfile("文档/机密.docx", b"ARCHIVE COPY DATA", base=self.sb.dest)
        self.outside = self.sb.mkfile("外部.txt", b"OUTSIDE", base=self.sb.src)
        self.sb.start_server()

    def tearDown(self):
        self.sb.__exit__(None, None, None)

    def test_status_and_full_flow(self):
        st, d = self.sb.api("/api/vault/status")
        self.assertEqual(st, 200)
        self.assertFalse(d["exists"])
        # init
        st, d = self.sb.api("/api/vault/init", {"password": "secret123"})
        self.assertTrue(d["ok"])
        st, d = self.sb.api("/api/vault/status")
        self.assertTrue(d["exists"] and d["unlocked"])
        # add（归档内文件允许）
        st, d = self.sb.api("/api/vault/add", {"paths": [self.arch]})
        self.assertTrue(d["ok"], d)
        self.assertEqual(d["n"], 1)
        # 列
        st, d = self.sb.api("/api/vault/list")
        self.assertEqual(len(d["items"]), 1)
        fid = d["items"][0]["id"]
        # 导出
        st, d = self.sb.api("/api/vault/export", {"id": fid, "dest": self.sb.dest})
        self.assertTrue(d["ok"])
        self.assertEqual(self.sb.read(d["path"]), b"ARCHIVE COPY DATA")
        # 删除：实现级二次确认（无令牌拒绝）
        st, d = self.sb.api("/api/vault/delete", {"id": fid})
        self.assertFalse(d["ok"])
        self.assertTrue(d.get("need_confirm"))
        st, d = self.sb.api("/api/danger/confirm", {"action": "vault_delete", "key": fid})
        self.assertTrue(d["ok"])
        st, d = self.sb.api("/api/vault/delete", {"id": fid,
                                                  "confirm_token": d["confirm_token"]})
        self.assertTrue(d["ok"])
        st, d = self.sb.api("/api/vault/list")
        self.assertEqual(d["items"], [])
        # lock
        st, d = self.sb.api("/api/vault/lock", {})
        self.assertTrue(d["ok"])
        st, d = self.sb.api("/api/vault/add", {"paths": [self.arch]})
        self.assertFalse(d["ok"])

    def test_reject_non_archive_source(self):
        self.sb.api("/api/vault/init", {"password": "secret123"})
        st, d = self.sb.api("/api/vault/add", {"paths": [self.outside]})
        self.assertFalse(d["ok"])
        self.assertTrue(d.get("error"))

    def test_wrong_password_via_http(self):
        self.sb.api("/api/vault/init", {"password": "secret123"})
        self.sb.api("/api/vault/lock", {})
        st, d = self.sb.api("/api/vault/unlock", {"password": "wrong"})
        self.assertFalse(d["ok"])
        st, d = self.sb.api("/api/vault/unlock", {"password": "secret123"})
        self.assertTrue(d["ok"])

    def test_open_api_cross_platform_and_lock_cleans_temp(self):
        self.sb.api("/api/vault/init", {"password": "secret123"})
        self.sb.api("/api/vault/add", {"paths": [self.arch]})
        st, d = self.sb.api("/api/vault/list")
        fid = d["items"][0]["id"]
        old = m.sys.platform
        try:
            m.sys.platform = "darwin"
            st, d = self.sb.api("/api/vault/open", {"id": fid})
            self.assertTrue(d["ok"], d)
            self.assertTrue(os.path.isfile(d["path"]))
            self.assertTrue(any(p == d["path"] and not reveal
                                for p, reveal in self.sb.system_open_calls),
                            self.sb.system_open_calls)
            temp = d["path"]
            st, lk = self.sb.api("/api/vault/lock", {})
            self.assertTrue(lk["ok"])
            self.assertGreaterEqual(lk.get("cleaned", 0), 1)
            self.assertFalse(os.path.exists(temp), "锁定后 API 解密出的临时明文应被清理")
        finally:
            m.sys.platform = old

    def test_csrf_required(self):
        # 写操作缺 CSRF 令牌应被 guard 拒绝（415/403）
        st, hd, body = self.sb.http("/api/vault/init", raw='{"password":"secret123"}',
                                    headers={"X-CSRF-Token": ""})
        self.assertIn(st, (403, 415))


if __name__ == "__main__":
    unittest.main()
