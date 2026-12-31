#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""行尾守卫：拦截 / 修复仓库文本文件的 CRLF 漂移（仅标准库，需在仓库内运行）。

背景：.gitattributes 规定 `* text=auto eol=lf`，git 索引里永远是 LF；但工作区
文件一旦被带 CRLF 的编辑器或脚本写入，git status 仍显示干净（add 时 git 会
静默把 CRLF 归一成 LF，只留一句 warning），于是工作区与 blob、技能包副本之间
发生字节漂移，直到打包核验或双端一致性检查才暴露。本脚本直接按工作区字节判
定，把漂移拦在提交之前。

用法：
    python scripts/check_eol.py                 检查工作区，无漂移退出码 0，有则 1
    python scripts/check_eol.py --fix           把漂移文件 CRLF -> LF 归一后再检查
    python scripts/check_eol.py --install-hook  安装 .git/hooks/pre-commit 行尾闸门
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

HOOK_BODY = """#!/bin/sh
# 行尾闸门（由 scripts/check_eol.py --install-hook 生成）：工作区文本文件出现
# CRLF 漂移即拦截提交，先跑 python scripts/check_eol.py --fix 归一后再提交。
PYTHON=$(command -v python || command -v python3)
if ! "$PYTHON" scripts/check_eol.py; then
    echo "[pre-commit] 提交被拦截：工作区存在 CRLF 漂移文件。"
    echo "[pre-commit] 请先执行 python scripts/check_eol.py --fix 归一，再重新 git add 提交。"
    exit 1
fi
"""


def _git(args, data=None):
    return subprocess.run(
        ["git"] + args, cwd=ROOT, input=data,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


def _tracked_files():
    out = _git(["ls-files", "-z"]).stdout
    return [p.decode("utf-8") for p in out.split(b"\0") if p]


def _lf_attr_files(paths):
    """筛出属性要求按文本 LF 管理的文件（跳过 -text 的 .bat 等）。"""
    if not paths:
        return []
    data = b"\0".join(p.encode("utf-8") for p in paths) + b"\0"
    parts = _git(["check-attr", "-z", "--stdin", "text", "eol"], data).stdout.split(b"\0")
    attrs = {}
    for i in range(0, len(parts) - 2, 3):
        rel = parts[i].decode("utf-8")
        key = parts[i + 1].decode("utf-8", "replace")
        val = parts[i + 2].decode("utf-8", "replace")
        attrs.setdefault(rel, {})[key] = val
    keep = []
    for rel, a in attrs.items():
        if a.get("eol") == "lf" and a.get("text") in ("auto", "set"):
            keep.append(rel)
    return keep


def _scan(paths):
    """返回工作区字节里含 CR 的文本文件（含 NUL 的二进制文件跳过）。"""
    drift = []
    for rel in paths:
        full = os.path.join(ROOT, rel)
        if not os.path.isfile(full):
            continue
        with open(full, "rb") as f:
            b = f.read()
        if not b or b"\0" in b[:8000]:
            continue
        if b"\r" in b:
            drift.append(rel)
    return drift


def _fix(drift):
    for rel in drift:
        full = os.path.join(ROOT, rel)
        with open(full, "rb") as f:
            b = f.read()
        nb = b.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        with open(full, "wb") as f:
            f.write(nb)


def _install_hook():
    r = _git(["rev-parse", "--git-path", "hooks"])
    hooks = r.stdout.decode("utf-8").strip()
    if not hooks:
        print("[FAIL] 无法定位 .git/hooks 目录")
        return 1
    if not os.path.isabs(hooks):
        hooks = os.path.join(ROOT, hooks)
    path = os.path.join(hooks, "pre-commit")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            old = f.read()
        if "check_eol.py" not in old:
            print("[FAIL] 已存在其他 pre-commit 钩子，未覆盖：%s" % path)
            return 1
    os.makedirs(hooks, exist_ok=True)
    # 必须显式 newline="\\n"：Windows 文本模式会把钩子写成 CRLF，sh 读不了 shebang
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(HOOK_BODY)
    try:
        os.chmod(path, 0o755)
    except OSError:
        pass
    print("[OK] 已安装 pre-commit 行尾闸门：%s" % path)
    return 0


def main(argv):
    if "--install-hook" in argv:
        return _install_hook()
    do_fix = "--fix" in argv
    paths = _lf_attr_files(_tracked_files())
    drift = _scan(paths)
    if not drift:
        print("[OK] 行尾检查通过：%d 个受管文本文件均为 LF" % len(paths))
        return 0
    if do_fix:
        _fix(drift)
        for rel in drift:
            print("  [FIX] %s -> LF" % rel)
        left = _scan(paths)
        if not left:
            print("[OK] 已归一 %d 个文件，全部受管文本文件均为 LF" % len(drift))
            return 0
        drift = left
    print("[FAIL] 发现 %d 个文本文件工作区含 CR（.gitattributes 要求 LF）：" % len(drift))
    for rel in drift:
        print("  " + rel)
    print("处理：python scripts/check_eol.py --fix  （归一工作区行尾后重新 add/commit）")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
