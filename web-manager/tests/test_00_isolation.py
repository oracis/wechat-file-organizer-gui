# -*- coding: utf-8 -*-
"""测试基础设施自检：确认沙箱真的隔离，不会读写用户真实数据。"""
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402
import wechat_manager as m  # noqa: E402


class TestSandboxIsolation(unittest.TestCase):
    def setUp(self):
        self.original = {name: getattr(m, name) for name in sandbox.PATH_ATTRS}
        self.original_cfg = dict(m.CFG)

    def test_paths_redirected_and_restored(self):
        sb = sandbox.Sandbox().__enter__()
        try:
            for name in sandbox.PATH_ATTRS:
                value = getattr(m, name)
                self.assertTrue(value.startswith(sb.tmp),
                                "%s 未重定向到沙箱：%s" % (name, value))
            self.assertEqual(m.CFG["dest_dir"], sb.dest)
            self.assertEqual(m.detect_sources(), [])
            ok, fails = m.to_recycle_bin([])
            self.assertEqual((ok, fails), (0, []))
        finally:
            sb.__exit__(None, None, None)
        for name, value in self.original.items():
            self.assertEqual(getattr(m, name), value, name)
        self.assertEqual(m.CFG, self.original_cfg)

    def test_no_write_into_real_state_dir(self):
        # 真实状态目录（若存在）在测试前后条目、大小与修改时间均不变
        real = os.path.join(os.path.expanduser("~"), ".wechat_file_organizer")

        def snapshot():
            if not os.path.isdir(real):
                return None
            out = {}
            for name in sorted(os.listdir(real)):
                p = os.path.join(real, name)
                if os.path.isfile(p):
                    st = os.stat(p)
                    out[name] = (st.st_mtime_ns, st.st_size)
                else:
                    out[name] = ("dir", sorted(os.listdir(p)))
            return out

        before = snapshot()
        with sandbox.Sandbox() as sb:
            p = sb.mkfile("a.pdf", b"A")
            dst = os.path.join(sb.dest, "a.pdf")
            shutil.copy2(p, dst)
            m.record_archive(p, dst, rule="iso-test", rule_name="iso")
            m.backup_create([p])
            m.write_report("test", [], [])
            m.track_event("test", n=1)
            m.set_tags(p, ["x"])
            m.save_rules()
            m.save_senders()
            m.save_aliases([])
            m.save_invoices([])
        after = snapshot()
        self.assertEqual(before, after, "测试写入了用户真实状态目录")


if __name__ == "__main__":
    unittest.main(verbosity=2)
