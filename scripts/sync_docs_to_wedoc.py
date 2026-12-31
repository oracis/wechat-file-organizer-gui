#!/usr/bin/env python3
"""docs/ → D:/wedoc 单向同步：仓库 docs/ 为准，把同名文件回写本地目录。

背景：发版文档已入库 docs/（提交 c5d818a 起以仓库为准），D:/wedoc 里的副本
改为下游镜像。改完 docs/ 后跑一次本脚本即可同步回去，无需手动复制。

行为：
  - docs/ 与目标目录同名文件：按字节比较，一致跳过，有差异覆盖写入；
  - 镜像白名单 MIRROR（README.md、docs/PRD.md）：无论目标是否存在都同步，
    目标名按映射生成——README 在仓库根不在 docs/，PRD 首次也要能创建；
  - 除白名单外不往目标塞新文件（那里的 inspect.err、skill_i18n_2121.py
    等本地文件一律不动）；
  - 覆盖前先列出待覆盖文件及大小（docs/ 当前 → 目标当前），确认后才写入；
  - --dry-run 只列不写、不问；--yes 跳过确认（供脚本化调用）。

用法：
  python scripts/sync_docs_to_wedoc.py             # 列清单 → 确认 → 写入
  python scripts/sync_docs_to_wedoc.py --dry-run   # 只看会改什么，不写不问
  python scripts/sync_docs_to_wedoc.py --yes       # 跳过确认直接写
  python scripts/sync_docs_to_wedoc.py --target X  # 目标目录改别的（默认 D:/wedoc）
"""
import argparse
import filecmp
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS = REPO_ROOT / "docs"
DEFAULT_TARGET = Path(r"D:/wedoc")

# 镜像白名单：{仓库根相对路径: 目标文件名}。无论目标是否存在都同步。
MIRROR = {
    "README.md": "README.md",
    "docs/PRD.md": "PRD.md",
}
# 白名单已覆盖的源文件名，docs/ 同名循环里跳过（避免重复列出）。
_MIRROR_NAMES = {Path(k).name for k in MIRROR}


def human(n: int) -> str:
    for unit in ("B", "KB", "MB"):
        if n < 1024 or unit == "MB":
            return "%.1f %s" % (n, unit) if unit != "B" else "%d B" % n
        n /= 1024.0


def main() -> int:
    ap = argparse.ArgumentParser(description="docs/ 同名文件回写本地目录（仓库为准）")
    ap.add_argument("--dry-run", action="store_true", help="只报告差异，不写入不确认")
    ap.add_argument("--yes", "-y", action="store_true",
                    help="跳过确认直接写入（供脚本化调用）")
    ap.add_argument("--target", type=Path, default=Path(
        os.environ.get("WEDOC_DIR") or DEFAULT_TARGET),
        help="目标目录（默认 D:/wedoc，可用环境变量 WEDOC_DIR 覆盖）")
    args = ap.parse_args()

    if not DOCS.is_dir():
        print("ERROR: docs/ 不存在: %s" % DOCS)
        return 1
    if not args.target.is_dir():
        print("ERROR: 目标目录不存在: %s" % args.target)
        return 1

    pending, same = [], []  # pending: (name, src_path, src_size, dst_size 或 None=缺失)
    for src in sorted(DOCS.iterdir()):
        if not src.is_file() or src.name in _MIRROR_NAMES:
            continue  # 白名单文件由 MIRROR 循环统一处理，避免重复列出
        dst = args.target / src.name
        if not dst.exists():
            continue  # 目标没有同名文件，不新增（保持目标目录现状）
        if filecmp.cmp(src, dst, shallow=False):
            same.append(src.name)
        else:
            pending.append((src.name, src, src.stat().st_size, dst.stat().st_size))

    for rel, tname in MIRROR.items():
        src = REPO_ROOT / rel
        if not src.is_file():
            print("WARN: 白名单源文件不存在，跳过: %s" % rel)
            continue
        dst = args.target / tname
        if dst.exists() and filecmp.cmp(src, dst, shallow=False):
            same.append(tname)
        else:
            pending.append((tname, src, src.stat().st_size,
                            dst.stat().st_size if dst.exists() else None))

    print("目标: %s" % args.target)
    if pending:
        print("待覆盖 %d 个文件（仓库版 → 目标当前）：" % len(pending))
        for n, _src, s1, s0 in pending:
            print("  - %-52s %9s → %9s" % (n, human(s1),
                  human(s0) if s0 is not None else "缺失(新增)"))
    for n in same:
        print("一致跳过: %s" % n)
    if not pending and not same:
        print("docs/ 与目标目录无同名文件")

    if not pending:
        print("合计: 待覆盖 0 / 一致 %d，无事可做" % len(same))
        return 0

    if args.dry_run:
        print("合计: 待覆盖 %d / 一致 %d（dry-run 未写入）" % (len(pending), len(same)))
        return 0

    # 覆盖前确认：交互终端问 y/n；非交互（管道/脚本）必须显式 --yes
    if not args.yes:
        if not sys.stdin.isatty():
            print("非交互环境跳过确认被拒绝，请加 --yes 显式放行")
            return 1
        ans = input("确认覆盖以上 %d 个文件？[y/N] " % len(pending)).strip().lower()
        if ans != "y":
            print("已取消，未写入")
            return 0

    for n, src, _s1, _s0 in pending:
        shutil.copy2(src, args.target / n)
        print("已同步: %s" % n)
    print("合计: 覆盖 %d / 一致 %d" % (len(pending), len(same)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
