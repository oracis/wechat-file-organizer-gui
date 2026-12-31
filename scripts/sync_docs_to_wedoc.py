#!/usr/bin/env python3
"""docs/ → D:/wedoc 单向同步：仓库 docs/ 为准，把同名文件回写本地目录。

背景：发版文档已入库 docs/（提交 c5d818a 起以仓库为准），D:/wedoc 里的副本
改为下游镜像。改完 docs/ 后跑一次本脚本即可同步回去，无需手动复制。

行为：
  - 只同步「docs/ 与目标目录同名」的文件（不往 D:/wedoc 塞新文件，
    那里的 inspect.err、skill_i18n_2121.py 等本地文件一律不动）；
  - 按字节比较，一致就跳过，有差异才覆盖写入；
  - 默认实际写入；--dry-run 只报告不写。

用法：
  python scripts/sync_docs_to_wedoc.py             # 同步（实际写入）
  python scripts/sync_docs_to_wedoc.py --dry-run   # 只看会改什么
  python scripts/sync_docs_to_wedoc.py --target X  # 目标目录改别的（默认 D:/wedoc）
"""
import argparse
import filecmp
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS = REPO_ROOT / "docs"
DEFAULT_TARGET = Path(r"D:/wedoc")


def main() -> int:
    ap = argparse.ArgumentParser(description="docs/ 同名文件回写本地目录（仓库为准）")
    ap.add_argument("--dry-run", action="store_true", help="只报告差异，不写入")
    ap.add_argument("--target", type=Path, default=Path(
        __import__("os").environ.get("WEDOC_DIR") or DEFAULT_TARGET),
        help="目标目录（默认 D:/wedoc，可用环境变量 WEDOC_DIR 覆盖）")
    args = ap.parse_args()

    if not DOCS.is_dir():
        print("ERROR: docs/ 不存在: %s" % DOCS)
        return 1
    if not args.target.is_dir():
        print("ERROR: 目标目录不存在: %s" % args.target)
        return 1

    updated, same = [], []
    for src in sorted(DOCS.iterdir()):
        if not src.is_file():
            continue
        dst = args.target / src.name
        if not dst.exists():
            continue  # 目标没有同名文件，不新增（保持目标目录现状）
        if filecmp.cmp(src, dst, shallow=False):
            same.append(src.name)
        else:
            updated.append(src.name)
            if not args.dry_run:
                shutil.copy2(src, dst)

    print("目标: %s" % args.target)
    for n in updated:
        print("已同步: %s" % n)
    for n in same:
        print("一致跳过: %s" % n)
    if not updated and not same:
        print("docs/ 与目标目录无同名文件")
    print("合计: 同步 %d / 一致 %d%s" % (len(updated), len(same),
          "（dry-run 未写入）" if args.dry_run else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
