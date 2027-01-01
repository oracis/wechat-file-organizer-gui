#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档口径核对脚本：以 package_tool.py verify 与 run_all.py 的实测值为唯一事实源。

默认流程（仅标准库）：
  1) 运行 ``python scripts/package_tool.py verify [exe]``，解析产物体积、SHA-256、
     内嵌 web-manager/*.py 个数、主脚本字节码版本，并要求输出 [OK]；
  2) 运行 ``python web-manager/tests/run_all.py``，解析用例总数、通过/失败/错误/跳过
     与耗时，失败/错误视为实测失败；跳过如实记录并提示（可选依赖缺失所致）；
  3) 统计 web-manager/tests/test_*.py 文件数与 main.py 的 APP_VERSION；
  4) 按「当前基线」规则扫描 5 份文档，逐行核对上述数字，输出 文件:行号 期望/实见 漂移清单。

退出码：0 无漂移；1 存在漂移；2 实测取值失败（verify 未过、测试未过、产物缺失等）。

用法：
    python scripts/check_doc_baseline.py                    # 实测 + 核对（全量测试约 200s）
    python scripts/check_doc_baseline.py --skip-tests       # 只跑 verify，测试项取 --tests-count
    python scripts/check_doc_baseline.py --tests-count 740  # 配合 --skip-tests 指定已知实测例数
    python scripts/check_doc_baseline.py --verify-log a.txt --tests-log b.txt  # 复用已保存日志
    python scripts/check_doc_baseline.py --snapshot-out m.json                 # 导出实测值
    python scripts/check_doc_baseline.py --snapshot-in m.json                  # 复用实测值快照
    python scripts/check_doc_baseline.py --json            # 机器可读输出

范围说明：CHANGELOG.md、历史一页说明与发版操作手册含历史版本示例数字，默认不纳入；
          SYSTEM_DESIGN.md §3.3.1/§3.3.2 的「> **状态**」行为历史表述，测试例数豁免；
          实测耗时仅作 INFO 提示（随机器波动），不作为漂移；跳过例数如实核对。
          可用 --file 追加核对文件。
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_EXE = os.path.join(ROOT, "dist", "WeChatFileOrganizer.exe")
VERIFY_SCRIPT = os.path.join(ROOT, "scripts", "package_tool.py")
RUN_ALL = os.path.join(ROOT, "web-manager", "tests", "run_all.py")

BASELINE_FILES = (
    "README.md",
    "docs/PRD.md",
    "docs/SYSTEM_DESIGN.md",
    "skill/SKILL.md",
    "skill/manifest.yaml",
)

# 当前基线口径正则（只匹配有明确基线语境的数字，避免误报历史/示例值）
RE_SIZE = re.compile(r"(?<![\d,])([\d]{1,3}(?:,\d{3})+|\d{7,})\s*B\b")
RE_SHA = re.compile(r"\b([0-9a-f]{64})\b")
RE_EMBEDDED = re.compile(r"(\d+)\s*个(?:\s*`?\.py`?|\s*）|\s*;)")
RE_TEST_FILES = re.compile(r"(\d+)\s*个\s*`test_\*\.py`")
RE_PASS_LINES = (
    re.compile(r"通过\s*(\d+)\s*/\s*失败\s*(\d+)\s*/\s*错误\s*(\d+)\s*/\s*跳过\s*(\d+)"),
    re.compile(r"(\d+)\s*例通过[，,]\s*(\d+)\s*失败\s*/\s*(\d+)\s*错误\s*/\s*(\d+)\s*跳过"),
)
RE_TEST_COUNTS = (
    re.compile(r"(?<![\d])([1-9]\d{1,4})\s*例(?:全量测试|自动化测试|测试|验收|通过)"),
    re.compile(r"随包\s*([1-9]\d{1,4})\s*例"),
    re.compile(r"测试套件（([1-9]\d{1,4})\s*例"),
    re.compile(r"共\s*([1-9]\d{1,4})\s*个\s*`unittest`\s*用例"),
)
RE_VERSION = re.compile(
    r'APP_VERSION\s*=\s*"([\d.]+)"|桌面 GUI\s*\*\*v([\d.]+)\*\*')
RE_DURATION = re.compile(r"\b(\d+(?:\.\d+)?)s\b")


def _run(cmd, cwd=ROOT):
    """运行子进程并返回 (rc, stdout+stderr 文本)。"""
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)
    except OSError as e:
        return 2, "无法执行 %s: %s" % (cmd[0], e)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def _must(pattern, text, label, flags=0):
    m = re.search(pattern, text, flags)
    if not m:
        raise ValueError("无法从 %s 解析「%s」" % (label, pattern))
    return m


def measure_from_verify_log(text):
    """解析 package_tool.py verify 输出。"""
    if "[OK] 打包核验全部通过" not in text:
        raise ValueError("verify 输出中没有 [OK] 通过标记")
    size = int(_must(r"^size:\s*(\d+)\s*B\b", text, "verify", re.M).group(1))
    sha = _must(r"^sha256:\s*([0-9a-f]{64})", text, "verify", re.M).group(1).lower()
    emb = _must(r"^embedded web-manager:\s*(\d+)\s*个 \.py，逐字节不一致 (\d+) 个",
                text, "verify", re.M)
    if int(emb.group(2)) != 0:
        raise ValueError("verify 报告内嵌文件逐字节不一致 %s 个" % emb.group(2))
    bytecode_ver = _must(r"^main bytecode:\s*含\s*([\d.]+)", text, "verify", re.M).group(1)
    return {"exe_size": size, "exe_sha256": sha,
            "embedded_py": int(emb.group(1)), "bytecode_version": bytecode_ver}


def measure_from_tests_log(text):
    """解析 run_all.py 输出。"""
    if "全部测试通过" not in text:
        raise ValueError("run_all 输出中没有「全部测试通过」")
    total = int(_must(r"用例总数：(\d+)", text, "run_all").group(1))
    run = _must(r"运行 (\d+) 个用例，耗时 ([\d.]+)s", text, "run_all")
    counts = _must(r"通过 (\d+)，失败 (\d+)，错误 (\d+)，跳过 (\d+)", text, "run_all")
    passed, failed, errors, skipped = (int(counts.group(i)) for i in range(1, 5))
    if failed or errors or int(run.group(1)) != total:
        raise ValueError("run_all 结果存在失败/错误：%s" % counts.group(0))
    return {"test_total": total, "test_passed": passed, "test_failed": failed,
            "test_errors": errors, "test_skipped": skipped,
            "elapsed": float(run.group(2))}


def measure(args):
    """汇总实测值；返回 (measured dict, 测量失败信息列表)。"""
    m = {}
    errs = []
    if args.snapshot_in:
        try:
            with open(args.snapshot_in, encoding="utf-8") as f:
                m.update(json.load(f))
        except (OSError, ValueError) as e:
            return {}, ["读取快照 %s 失败: %s" % (args.snapshot_in, e)]
    else:
        try:
            if args.verify_log:
                with open(args.verify_log, encoding="utf-8") as f:
                    m.update(measure_from_verify_log(f.read()))
            else:
                ver = (args.version or
                       _must(r'^APP_VERSION\s*=\s*"([^"]+)"',
                             open(os.path.join(ROOT, "main.py"), encoding="utf-8").read(),
                             "main.py", re.M).group(1))
                rc, out = _run([sys.executable, VERIFY_SCRIPT, "verify", args.exe, ver])
                if rc != 0:
                    raise ValueError("verify 退出码 %d\n%s" % (rc, out.strip()))
                m.update(measure_from_verify_log(out))
        except (OSError, ValueError) as e:
            errs.append("verify 实测失败: %s" % e)

        try:
            if args.tests_log:
                with open(args.tests_log, encoding="utf-8") as f:
                    m.update(measure_from_tests_log(f.read()))
            elif not args.skip_tests:
                rc, out = _run([sys.executable, RUN_ALL])
                if rc != 0:
                    raise ValueError("run_all 退出码 %d\n%s" % (rc, out.strip()[-1200:]))
                m.update(measure_from_tests_log(out))
            elif args.tests_count is not None:
                m["test_total"] = args.tests_count
                m["test_passed"] = args.tests_count
                m["test_failed"] = m["test_errors"] = m["test_skipped"] = 0
        except (OSError, ValueError) as e:
            errs.append("run_all 实测失败: %s" % e)

    # 与 subprocess 无关的仓库实测项
    m["app_version"] = _version_of_main()
    m["test_file_count"] = len(glob.glob(os.path.join(ROOT, "web-manager", "tests",
                                                     "test_*.py")))
    if args.snapshot_out:
        with open(args.snapshot_out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(m, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
    return m, errs


def _version_of_main():
    src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
    return _must(r'^APP_VERSION\s*=\s*"([^"]+)"', src, "main.py", re.M).group(1)


def check_documents(measured, files=None):
    """扫描基线文档，返回 (漂移列表, INFO 提示列表, 扫描文件数)。"""
    drift, info = [], []
    m = measured
    exe_size_str = "{:,}".format(m["exe_size"]) if "exe_size" in m else None
    sha = m.get("exe_sha256")
    version = m.get("app_version")
    total = m.get("test_total")
    nfiles = m.get("test_file_count")
    emb = m.get("embedded_py")
    counts = tuple(m.get(k) for k in ("test_passed", "test_failed",
                                     "test_errors", "test_skipped"))
    files = list(dict.fromkeys(files or list(BASELINE_FILES)))

    for rel in files:
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            drift.append((rel, 0, "文件缺失", "基线文档不存在", ""))
            continue
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
        for lineno, line in enumerate(lines, 1):
            stripped = line.lstrip()
            # 历史表述豁免：README 更新历史条目、SD §3.3.1/§3.3.2 的状态行
            historical = (stripped.startswith("- **v2.") or
                          stripped.startswith("> **状态**："))

            def add(kind, expect, seen):
                drift.append((rel, lineno, kind, expect, seen))

            # ① exe 体积（仅含 exe 文件名的行）
            if exe_size_str and "WeChatFileOrganizer.exe" in line:
                for hit in RE_SIZE.finditer(line):
                    seen = hit.group(1)
                    if int(seen.replace(",", "")) != m["exe_size"]:
                        add("exe 体积", exe_size_str + " B", line[hit.start():hit.end()])

            # ② exe SHA-256
            if sha and ("SHA-256" in line or "sha256" in line.lower()
                        or "WeChatFileOrganizer.exe" in line):
                for hit in RE_SHA.finditer(line):
                    if hit.group(1).lower() != sha:
                        add("exe SHA-256", sha, hit.group(1))

            # ③ 内嵌 web-manager/*.py 个数
            if emb is not None and ("内嵌" in line or "CArchive" in line) and ".py" in line:
                for hit in RE_EMBEDDED.finditer(line):
                    if int(hit.group(1)) != emb:
                        add("内嵌 .py 数", "%d 个" % emb, line[hit.start():hit.end()])

            # ④ 测试例数与通过/失败/错误/跳过
            if total is not None and not historical:
                for pat in RE_TEST_COUNTS:
                    for hit in pat.finditer(line):
                        if int(hit.group(1)) != total:
                            add("测试例数", "%d 例" % total,
                                line[hit.start():hit.end()])
                for pass_pat in RE_PASS_LINES:
                    pm = pass_pat.search(line)
                    if pm and tuple(int(pm.group(i)) for i in range(1, 5)) != counts:
                        add("通过/失败/错误/跳过", "%d/%d/%d/%d" % counts, pm.group(0))

            # ⑤ test_*.py 文件数
            if nfiles is not None:
                for hit in RE_TEST_FILES.finditer(line):
                    if int(hit.group(1)) != nfiles:
                        add("test 文件数", "%d 个" % nfiles,
                            line[hit.start():hit.end()])

            # ⑥ 版本号（仅当前基线语境行）
            if version:
                for hit in RE_VERSION.finditer(line):
                    seen = hit.group(1) or hit.group(2)
                    if seen != version and "..." not in seen:
                        add("GUI 版本", version, seen)

            # ⑦ 全量测试耗时仅作 INFO（不含局部功能耗时）
            if ("实测" in line and
                    (any(p.search(line) for p in RE_PASS_LINES) or any(
                        k in line for k in ("全量", "测试套件", "run_all")))):
                for hit in RE_DURATION.finditer(line):
                    if "elapsed" in m and abs(float(hit.group(1)) - m["elapsed"]) > 1.0:
                        info.append((rel, lineno, "实测耗时",
                                     "%.1fs（本次实测）" % m["elapsed"], hit.group(0)))
    return drift, info, len(files)


def main(argv=None):
    global ARGS
    ap = argparse.ArgumentParser(description="以 verify 与 run_all 实测值核对文档口径")
    ap.add_argument("--exe", default=DEFAULT_EXE, help="待核验的 exe 路径")
    ap.add_argument("--version", help="verify 使用的版本号（默认读 main.py）")
    ap.add_argument("--skip-tests", action="store_true",
                    help="跳过 200s 全量测试，仅跑 verify（需配合 --tests-count 或 --snapshot-in）")
    ap.add_argument("--tests-count", type=int, help="--skip-tests 时给定已知实测例数")
    ap.add_argument("--verify-log", help="复用已保存的 verify 输出日志")
    ap.add_argument("--tests-log", help="复用已保存的 run_all 输出日志")
    ap.add_argument("--snapshot-out", help="把实测值写入 JSON 快照")
    ap.add_argument("--snapshot-in", help="从 JSON 快照读取实测值（不重跑）")
    ap.add_argument("--file", action="append", help="追加/覆盖核对文件（相对仓库根）")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出核对结果")
    ARGS = ap.parse_args(argv)

    measured, errs = measure(ARGS)
    if errs:
        for e in errs:
            print("[FAIL] " + e)
        return 2

    drift, info, nfiles = check_documents(measured, ARGS.file)
    if ARGS.json:
        print(json.dumps({"measured": measured, "files": nfiles,
                          "drift": [dict(zip(("file", "line", "kind", "expect", "seen"), d))
                                    for d in drift],
                          "info": [dict(zip(("file", "line", "kind", "expect", "seen"), i))
                                   for i in info]},
                         ensure_ascii=False, indent=2))
        return 1 if drift else 0

    print("实测值：版本 %s | exe %s B | SHA %s | 内嵌 %s 个 .py | 测试 %s 例（通过 %s / 跳过 %s）/ %s 个文件"
          % (measured.get("app_version"), measured.get("exe_size"),
             (measured.get("exe_sha256") or "")[:12] + "…", measured.get("embedded_py"),
             measured.get("test_total"), measured.get("test_passed"),
             measured.get("test_skipped"), measured.get("test_file_count")))
    if measured.get("test_skipped"):
        print("[WARN] 有 %d 例跳过（多为可选依赖未装齐，如 PDF 渲染器 fitz/pypdfium2、"
              "可嵌入中文字体或 pyzipper；详细原因见 run_all -v 的 skipped 行）"
              % measured["test_skipped"])
    print("核对 %d 份基线文档：漂移 %d 处，提示 %d 处" % (nfiles, len(drift), len(info)))
    for rel, lineno, kind, expect, seen in drift:
        print("  [DRIFT] %s:%d  %s  期望 %s，实见 %s" % (rel, lineno, kind, expect, seen))
    for rel, lineno, kind, expect, seen in info:
        print("  [INFO]  %s:%d  %s  本次 %s，文档 %s" % (rel, lineno, kind, expect, seen))
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main())
