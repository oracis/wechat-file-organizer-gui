#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""skill 包一键同步：把仓库主线同步到本机已安装的技能包（仅标准库）。

受管清单（16 个文件）：
    web-manager/{14 个共享模块}.py -> <skill>/scripts/
    skill/SKILL.md                -> <skill>/SKILL.md
    skill/manifest.yaml           -> <skill>/manifest.yaml

不触碰技能包独有文件：organize.py、make_launcher.py、i18n.py、web_ui.py、
rules.example.json、wechat-file-organizer.png、.gitignore、__pycache__/。

用法：
    python scripts/sync_skill.py                  同步（幂等，仅复制有差异的文件）
    python scripts/sync_skill.py --check          只检查，有漂移退出码 1
    python scripts/sync_skill.py --dry-run        只列将要更新的文件，不写入
    python scripts/sync_skill.py --target DIR     指定技能包目录（默认 ~/.workbuddy/skills/wechat-file-organizer）
    python scripts/sync_skill.py --list           列出受管文件与目标路径
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WM = os.path.join(ROOT, "web-manager")
SKILL_SRC = os.path.join(ROOT, "skill")
DEFAULT_TARGET = os.path.join(
    os.path.expanduser("~"), ".workbuddy", "skills", "wechat-file-organizer"
)

SHARED_MODULES = (
    "alias.py",
    "invoice.py",
    "monthly_close.py",
    "pathguard.py",
    "pdfocr.py",
    "pdfout.py",
    "reimburse_templates.py",
    "share.py",
    "v2strings.py",
    "vault.py",
    "web_app.py",
    "web_app_v2.py",
    "web_style.py",
    "wechat_manager.py",
    # P2 四件套（腾空间向导 / 别名 CSV / PDF 状态 / 到期提醒与项目视图）
    "space_wizard.py",
    "alias_import.py",
    "pdf_status.py",
    "due_reminder.py",
    "p2_api.py",
    "web_app_v3.py",
)
SKILL_DOCS = ("SKILL.md", "manifest.yaml")


def _pairs(target):
    for name in SHARED_MODULES:
        yield os.path.join(WM, name), os.path.join(target, "scripts", name)
    for name in SKILL_DOCS:
        yield os.path.join(SKILL_SRC, name), os.path.join(target, name)


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def _classify(src, dst):
    sb = _read(src)
    if sb is None:
        return "MISSING_SRC", None
    if b"\r" in sb:
        return "CRLF_SRC", None
    db = _read(dst)
    if db is None:
        return "ADD", sb
    if db == sb:
        return "OK", sb
    return "UPDATE", sb


def _write_atomic(path, data):
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    tmp = path + ".sync_tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _check_target(target):
    problems = []
    if not os.path.isdir(target):
        problems.append("目录不存在")
    else:
        if not os.path.isdir(os.path.join(target, "scripts")):
            problems.append("缺少 scripts/ 目录")
        if not os.path.isfile(os.path.join(target, "SKILL.md")):
            problems.append("缺少 SKILL.md")
    if problems:
        print("[FAIL] 目标不像已安装的 skill 包：%s" % target)
        for p in problems:
            print("  - " + p)
        print("提示：先安装 skill 包，或用 --target 指向正确的技能包目录。")
        return False
    return True


def _list(target):
    src, dst = zip(*list(_pairs(target)))
    print("受管文件共 %d 个（源 -> 目标）：" % len(src))
    for s, d in zip(src, dst):
        print("  %s" % os.path.relpath(s, ROOT))
        print("    -> %s" % d)
    return 0


def main(argv):
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    target = DEFAULT_TARGET
    if "--target" in argv:
        i = argv.index("--target")
        if i + 1 >= len(argv):
            print("[FAIL] --target 缺少目录参数")
            return 2
        target = os.path.abspath(argv[i + 1])
    check = "--check" in argv
    dry = "--dry-run" in argv
    if "--list" in argv:
        return _list(target)
    if not _check_target(target):
        return 2

    total = 0
    ok = 0
    pending = []
    errors = []
    for src, dst in _pairs(target):
        total += 1
        state, data = _classify(src, dst)
        if state == "MISSING_SRC":
            errors.append("源文件缺失：%s" % src)
        elif state == "CRLF_SRC":
            errors.append("源文件含 CR（行尾漂移）：%s（先跑 python scripts/check_eol.py --fix）" % src)
        elif state == "OK":
            ok += 1
        else:
            pending.append((state, src, dst, data))

    if errors:
        for e in errors:
            print("[FAIL] " + e)
        return 2

    if check:
        if not pending:
            print("[OK] 技能包已同步：%d/%d 个受管文件全部一致" % (ok, total))
            return 0
        print("[FAIL] 技能包与仓库漂移 %d 个文件：" % len(pending))
        for state, src, dst, _ in pending:
            print("  [%s] %s" % (state, dst))
        print("处理：python scripts/sync_skill.py（或先 --dry-run 预览）")
        return 1

    if dry:
        if not pending:
            print("[OK] 无需更新：%d/%d 个受管文件已一致" % (ok, total))
            return 0
        print("[DRY-RUN] 待同步 %d 个文件：" % len(pending))
        for state, src, dst, _ in pending:
            print("  [%s] %s" % (state, dst))
        return 0

    for state, src, dst, data in pending:
        try:
            _write_atomic(dst, data)
        except OSError as e:
            print("[FAIL] 写入失败 %s：%s" % (dst, e))
            return 2
        if _read(dst) != data:
            print("[FAIL] 同步后校验不一致：%s" % dst)
            return 2
        print("  [%s] %s" % (state, dst))

    if pending:
        print("[OK] 已同步 %d 个文件，其余 %d 个一致（共 %d 个受管文件）" % (len(pending), ok, total))
    else:
        print("[OK] 技能包已是最新：%d/%d 个受管文件全部一致" % (total, total))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
