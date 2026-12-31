# -*- coding: utf-8 -*-
"""docs/ → D:/wedoc 同步脚本专项：--dry-run 清单输出、覆盖不写入与非交互拒绝。

被测对象是仓库根 scripts/sync_docs_to_wedoc.py（开发工具，非 web-manager 模块），
用 importlib 按路径加载；目标目录一律用临时目录，绝不碰真实 D:/wedoc。
"""
import contextlib
import importlib.util
import io
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "sync_docs_to_wedoc.py"
DOCS = REPO / "docs"

_spec = importlib.util.spec_from_file_location("sync_docs_to_wedoc", SCRIPT)
sd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sd)


def run_sync(argv, stdin_tty=False):
    """以给定参数跑 main()，返回 (exit_code, stdout)。argv 不含程序名。"""
    out = io.StringIO()
    old_argv, old_stdin = sys.argv, sys.stdin
    sys.argv = ["sync_docs_to_wedoc.py"] + argv
    fake_stdin = io.StringIO()
    fake_stdin.isatty = lambda: stdin_tty
    sys.stdin = fake_stdin
    try:
        with contextlib.redirect_stdout(out):
            rc = sd.main()
    finally:
        sys.argv, sys.stdin = old_argv, old_stdin
    return rc, out.getvalue()


def fresh_target(tmp, copy_all=True):
    """建临时目标目录；copy_all 时把 docs/ 全部文件与镜像白名单文件原样复制进去。"""
    t = Path(tmp)
    if copy_all:
        for f in DOCS.iterdir():
            if f.is_file() and f.name not in sd._MIRROR_NAMES:
                shutil.copy2(f, t / f.name)
        for rel, tname in sd.MIRROR.items():
            shutil.copy2(REPO / rel, t / tname)
    return t


class TestDryRun(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.target = fresh_target(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_identical_reports_zero_and_exit0(self):
        """全部一致：待覆盖 0、无事可做、exit 0。"""
        rc, out = run_sync(["--dry-run", "--target", str(self.target)])
        self.assertEqual(rc, 0)
        self.assertIn("待覆盖 0", out)
        self.assertIn("无事可做", out)
        self.assertIn("一致跳过", out)

    def test_dry_run_lists_pending_with_sizes_and_no_write(self):
        """差异文件进清单、带大小对比（→ 两侧都是人读大小），且绝不写入。"""
        name = "wechat-file-organizer-版本发布自动化操作手册.md"
        dst = self.target / name
        dst.write_text(dst.read_text(encoding="utf-8") + "<!-- dirty -->",
                       encoding="utf-8")
        dirty_bytes = dst.read_bytes()

        rc, out = run_sync(["--dry-run", "--target", str(self.target)])
        self.assertEqual(rc, 0)
        self.assertIn("待覆盖 1 个文件", out)
        self.assertIn(name, out)
        m = re.search(r"[\d.]+ (?:B|KB|MB)\s*→\s+[\d.]+ (?:B|KB|MB)", out)
        self.assertIsNotNone(m, "清单行必须带「仓库版大小 → 目标大小」对比: %r" % out)
        self.assertIn("一致跳过", out, "同名未变的文件应列为一跳过")
        # dry-run 绝不写入
        self.assertEqual(dst.read_bytes(), dirty_bytes)

    def test_dry_run_ignores_extra_local_files(self):
        """目标目录的本地私有文件不同名、不进清单、不被触碰。"""
        extra = self.target / "inspect.err"
        extra.write_text("local only", encoding="utf-8")
        rc, out = run_sync(["--dry-run", "--target", str(self.target)])
        self.assertEqual(rc, 0)
        self.assertNotIn("inspect.err", out)
        self.assertEqual(extra.read_text(encoding="utf-8"), "local only")

    def test_noninteractive_refused_and_no_write(self):
        """有差异但非交互且无 --yes：拒绝 exit 1，文件保持原样。"""
        dst = self.target / "wechat-file-organizer-大版本发版流程图.svg"
        dst.write_bytes(dst.read_bytes() + b"<!-- dirty -->")
        dirty_bytes = dst.read_bytes()
        rc, out = run_sync(["--target", str(self.target)], stdin_tty=False)
        self.assertEqual(rc, 1)
        self.assertIn("非交互", out)
        self.assertIn("--yes", out)
        self.assertEqual(dst.read_bytes(), dirty_bytes)

    def test_mirror_whitelist_syncs_even_if_missing(self):
        """白名单文件目标缺失也进清单（标注缺失/新增）：dry-run 不写，--yes 创建且逐字节一致。"""
        with tempfile.TemporaryDirectory() as tmp:  # 独立空目标目录，与 setUp 的隔离
            t = fresh_target(tmp, copy_all=False)
            rc, out = run_sync(["--dry-run", "--target", str(t)])
            self.assertEqual(rc, 0)
            self.assertIn("待覆盖 %d 个文件" % len(sd.MIRROR), out)
            for tname in sd.MIRROR.values():
                self.assertIn(tname, out)
            self.assertIn("缺失(新增)", out)
            self.assertEqual(list(t.iterdir()), [], "dry-run 绝不写入")
            # --yes 放行后创建，且与仓库源逐字节一致
            rc, out = run_sync(["--yes", "--target", str(t)])
            self.assertEqual(rc, 0)
            for rel, tname in sd.MIRROR.items():
                self.assertEqual((t / tname).read_bytes(), (REPO / rel).read_bytes())
            self.assertIn("缺失", out)


if __name__ == "__main__":
    unittest.main()
