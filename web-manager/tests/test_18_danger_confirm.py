# -*- coding: utf-8 -*-
"""单元测试：v2.12.1 高危操作实现级二次确认（T09）。

浏览器 confirm() 仅作提示；永久清空回收站与保险箱条目删除必须由服务端签发
一次性、绑定操作与目标的短效令牌，否则实现层直接拒绝。
"""
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
if BASE not in sys.path:
    sys.path.insert(0, BASE)
sys.path.insert(0, HERE)
from sandbox import Sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestDangerConfirmCore(unittest.TestCase):
    def test_token_one_time_and_bound(self):
        tok = m.issue_danger_confirm("trash_purge", ["a", "b"])
        self.assertTrue(m.verify_danger_confirm(tok, "trash_purge", "a,b"))
        # 一次性消费，二次校验失败
        self.assertFalse(m.verify_danger_confirm(tok, "trash_purge", "a,b"))

    def test_wrong_action_or_key_rejected(self):
        tok = m.issue_danger_confirm("trash_purge", ["a"])
        self.assertFalse(m.verify_danger_confirm(tok, "vault_delete", "a"))
        self.assertFalse(m.verify_danger_confirm("x", "trash_purge", "a"))
        self.assertFalse(m.verify_danger_confirm(None, "trash_purge", "a"))
        tok2 = m.issue_danger_confirm("vault_delete", "fid1")
        self.assertFalse(m.verify_danger_confirm(tok2, "vault_delete", "fid2"))

    def test_expired_token_rejected(self):
        tok = m.issue_danger_confirm("trash_purge", ["a"])
        with m._danger_confirm_lock:
            act, key, _exp = m._danger_confirms[tok]
            m._danger_confirms[tok] = (act, key, time.time() - 1)
        self.assertFalse(m.verify_danger_confirm(tok, "trash_purge", "a"))

    def test_issue_caps_at_64_and_evicts_earliest(self):
        """P3 加固：洪泛签发时总量上限 64，最早到期令牌先淘汰，最新令牌仍可用。"""
        toks = [m.issue_danger_confirm("trash_purge", ["k%d" % i]) for i in range(70)]
        self.assertLessEqual(len(m._danger_confirms), 64)
        # 最早签发（最早到期）的令牌已被淘汰
        self.assertFalse(m.verify_danger_confirm(toks[0], "trash_purge", "k0"))
        # 最新令牌仍在且可用
        self.assertTrue(m.verify_danger_confirm(toks[-1], "trash_purge", "k69"))

    def test_trash_purge_requires_token_even_direct_call(self):
        with Sandbox() as sb:
            p = sb.mkfile("secret.pdf", b"DATA", base=sb.dest)
            tid = m.app_trash_add([p])["id"]
            res = m.app_trash_purge([tid])
            self.assertFalse(res["ok"])
            self.assertTrue(res.get("need_confirm"))
            self.assertTrue(os.path.isfile(os.path.join(
                m.TRASH_DIR, tid, "files", "0001_secret.pdf")))
            tok = m.issue_danger_confirm("trash_purge", [tid])
            res = m.app_trash_purge([tid], tok)
            self.assertTrue(res["ok"])
            self.assertEqual(res["n"], 1)
            self.assertFalse(os.path.exists(os.path.join(m.TRASH_DIR, tid)))

    def test_vault_delete_requires_token_even_direct_call(self):
        with Sandbox() as sb:
            v = m.vault.Vault(sb.dest, confirm_verifier=m.verify_danger_confirm,
                              authorized_roots=[sb.dest, sb.src],
                              export_roots=[sb.state])
            v.init("secret123")
            p = sb.mkfile("vault-src.txt", b"DATA")
            self.assertTrue(v.add([p])["ok"])
            fid = v.list()["items"][0]["id"]
            self.assertFalse(v.delete(fid)["ok"])
            self.assertTrue(os.path.isfile(v._blob_path(fid)))
            tok = m.issue_danger_confirm("vault_delete", fid)
            self.assertTrue(v.delete(fid, tok)["ok"])
            self.assertFalse(os.path.exists(v._blob_path(fid)))

    def test_vault_without_verifier_denies_delete(self):
        with Sandbox() as sb:
            v = m.vault.Vault(sb.dest,
                              authorized_roots=[sb.dest, sb.src],
                              export_roots=[sb.state])
            v.init("secret123")
            p = sb.mkfile("vault-src.txt", b"DATA")
            self.assertTrue(v.add([p])["ok"])
            fid = v.list()["items"][0]["id"]
            self.assertFalse(v.delete(fid, "anything")["ok"])


class TestDangerConfirmHTTP(unittest.TestCase):
    def test_issue_and_consume_for_trash_purge(self):
        with Sandbox() as sb:
            sb.start_server()
            p = sb.mkfile("a.txt", b"DATA", base=sb.dest)
            tid = sb.api("/api/trash/app", {"paths": [p]})[1]["id"]
            st, d = sb.api("/api/trash/purge", {"ids": [tid]})
            self.assertEqual(st, 200)
            self.assertFalse(d["ok"])
            self.assertTrue(d.get("need_confirm"))
            st, d = sb.api("/api/danger/confirm", {"action": "trash_purge", "key": [tid]})
            self.assertEqual(st, 200)
            self.assertTrue(d["ok"])
            tok = d["confirm_token"]
            st, d = sb.api("/api/trash/purge", {"ids": [tid], "confirm_token": tok})
            self.assertTrue(d["ok"])
            self.assertEqual(d["n"], 1)
            # 同一令牌不能再次使用
            p2 = sb.mkfile("b.txt", b"DATA2", base=sb.dest)
            tid2 = sb.api("/api/trash/app", {"paths": [p2]})[1]["id"]
            st, d = sb.api("/api/trash/purge", {"ids": [tid2], "confirm_token": tok})
            self.assertFalse(d["ok"])

    def test_issue_rejects_unknown_action_and_empty_key(self):
        with Sandbox() as sb:
            sb.start_server()
            self.assertFalse(sb.api("/api/danger/confirm",
                                    {"action": "unknown", "key": "x"})[1]["ok"])
            self.assertFalse(sb.api("/api/danger/confirm",
                                    {"action": "trash_purge", "key": []})[1]["ok"])
            self.assertFalse(sb.api("/api/danger/confirm",
                                    {"action": "vault_delete", "key": ""})[1]["ok"])

    def test_confirm_endpoint_requires_session_and_csrf(self):
        with Sandbox() as sb:
            sb.start_server()
            body = json.dumps({"action": "vault_delete", "key": "fid"}).encode("utf-8")
            st, _hd, _resp = sb.http("/api/danger/confirm", raw=body,
                                     headers={"X-Session-Token": "wrong"})
            self.assertEqual(st, 401)
            st, _hd, _resp = sb.http("/api/danger/confirm", raw=body,
                                     headers={"X-CSRF-Token": "wrong"})
            self.assertEqual(st, 403)

    def test_frontend_uses_danger_confirm_for_both_deletes(self):
        html = m.HTML
        self.assertIn("function dangerConfirm(", html)
        self.assertIn("dangerConfirm('trash_purge',ids,", html)
        self.assertIn("dangerConfirm('vault_delete',it.id,", html)
        self.assertIn("/api/danger/confirm", html)
        self.assertNotIn("post('/api/trash/purge',{ids:ids}", html)
        self.assertNotIn("post('/api/vault/delete',{id:it.id}", html)


if __name__ == "__main__":
    unittest.main()
