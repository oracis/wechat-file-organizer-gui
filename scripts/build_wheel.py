#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""纯标准库 wheel 构建器：把整个应用打成可 pip 安装的纯 Python wheel。

产物：dist/wechat_file_organizer-<APP_VERSION>-py3-none-any.whl

布局（launcher 方案，不改产品代码；web_bridge 的 __file__ 定位原样可用）：
    wechat_file_organizer/__init__.py           __version__
    wechat_file_organizer/__main__.py           入口：app/ 置顶 sys.path 后 runpy 执行 app/main.py
    wechat_file_organizer/app/{main,manager_ui,i18n,source_dir,web_bridge}.py
    wechat_file_organizer/app/web-manager/*.py  随包 Web 管理器（不含 tests/scripts/bat）
    wechat_file_organizer-<ver>.dist-info/{METADATA,WHEEL,entry_points.txt,RECORD}

入口点：
    wechat-file-organizer      桌面 GUI（gui_scripts）
    wechat-file-organizer-web  Web 管理器（console_scripts，等价 --web-server）

用法：
    python scripts/build_wheel.py                构建 + 内置核验
    python scripts/build_wheel.py verify <whl>   只核验已有产物
仅标准库；zip 条目时间戳固定，重复构建的 SHA-256 一致。
"""
import base64
import hashlib
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
PKG = "wechat_file_organizer"
ROOT_MODULES = ("i18n.py", "source_dir.py", "web_bridge.py", "manager_ui.py", "main.py")
ZIP_DATE = (2026, 1, 1, 0, 0, 0)

INIT_PY = '''# -*- coding: utf-8 -*-
"""微信文件整理（wheel 分发版）。"""

__version__ = "%s"
'''

MAIN_PY = '''# -*- coding: utf-8 -*-
"""wheel 入口：定位随包 app/ 并执行 app/main.py（桌面 GUI 或 --web-server）。

wechat-file-organizer 与 python -m wechat_file_organizer 等价；
wechat-file-organizer-web 等价于 --web-server。app/ 置于 sys.path 最前，
保证 main.py 的 import i18n / source_dir / web_bridge 命中随包副本。
"""
import os
import runpy
import sys

APP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app")


def main(argv=None):
    if argv is not None:
        sys.argv[1:] = list(argv)
    main_py = os.path.join(APP_DIR, "main.py")
    if APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)
    sys.argv[0] = main_py
    runpy.run_path(main_py, run_name="__main__")


def web(argv=None):
    main(["--web-server"] if argv is None else list(argv))


if __name__ == "__main__":
    main()
'''

ENTRY_POINTS = """[gui_scripts]
wechat-file-organizer = wechat_file_organizer.__main__:main
[console_scripts]
wechat-file-organizer-web = wechat_file_organizer.__main__:web
"""

WHEEL_META = """Wheel-Version: 1.0
Generator: wechat-file-organizer build_wheel.py
Root-Is-Purelib: true
Tag: py3-none-any
"""


def app_version():
    """从 main.py 读 APP_VERSION；读不到直接非零退出，绝不猜。"""
    with open(os.path.join(ROOT, "main.py"), "r", encoding="utf-8") as f:
        src = f.read()
    m = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', src, re.M)
    if not m:
        sys.exit("[FAIL] main.py 未找到 APP_VERSION")
    return m.group(1)


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _record_hash(data):
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _source_map():
    """返回 {包内相对路径: 仓库绝对路径}，只收运行必需文件。"""
    src = {}
    for name in ROOT_MODULES:
        src["app/" + name] = os.path.join(ROOT, name)
    wm = os.path.join(ROOT, "web-manager")
    for name in sorted(os.listdir(wm)):
        if name.endswith(".py") and os.path.isfile(os.path.join(wm, name)):
            src["app/web-manager/" + name] = os.path.join(wm, name)
    return src


def _metadata(version):
    readme = _read(os.path.join(ROOT, "README.md")).decode("utf-8", "replace")
    head = (
        "Metadata-Version: 2.1\n"
        "Name: wechat-file-organizer\n"
        "Version: %s\n"
        "Summary: 微信文件整理：桌面 GUI + 本地 Web 管理器（零运行时依赖，仅标准库）\n"
        "Home-page: https://github.com/oracis/wechat-file-organizer-gui\n"
        "License: MIT\n"
        "Requires-Python: >=3.8\n"
        "Provides-Extra: crypto\n"
        "Requires-Dist: pyzipper; extra == \"crypto\"\n"
        "Provides-Extra: image\n"
        "Requires-Dist: pillow; extra == \"image\"\n"
        "Provides-Extra: ocr\n"
        "Requires-Dist: pypdfium2; extra == \"ocr\"\n"
        "Description-Content-Type: text/markdown\n"
        "\n"
    ) % version
    return (head + readme).encode("utf-8")


def _zip_write(zf, arcname, data):
    info = zipfile.ZipInfo(arcname, date_time=ZIP_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, data)


def build(version):
    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, "%s-%s-py3-none-any.whl" % (PKG, version))
    di = "%s-%s.dist-info" % (PKG, version)
    files = {
        PKG + "/__init__.py": (INIT_PY % version).encode("utf-8"),
        PKG + "/__main__.py": MAIN_PY.encode("utf-8"),
    }
    for rel, full in _source_map().items():
        files[PKG + "/" + rel] = _read(full)
    files[di + "/METADATA"] = _metadata(version)
    files[di + "/WHEEL"] = WHEEL_META.encode("utf-8")
    files[di + "/entry_points.txt"] = ENTRY_POINTS.encode("utf-8")

    rows = []
    for arcname in sorted(files):
        rows.append("%s,%s,%d" % (arcname, _record_hash(files[arcname]), len(files[arcname])))
    rows.append("%s/RECORD,," % di)
    files[di + "/RECORD"] = ("\n".join(rows) + "\n").encode("utf-8")

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for arcname in sorted(files):
            _zip_write(zf, arcname, files[arcname])
    return out


def verify_whl(path, version):
    """内置核验：RECORD 哈希、版本一致、随包源与仓库逐字节一致、无 CRLF。"""
    problems = []
    if not os.path.isfile(path):
        print("[FAIL] 产物不存在: %s" % path)
        return 1
    di = "%s-%s.dist-info" % (PKG, version)
    expect_src = {PKG + "/" + rel: full for rel, full in _source_map().items()}
    with zipfile.ZipFile(path) as zf:
        bad = zf.testzip()
        if bad:
            problems.append("CRC 校验失败: %s" % bad)
        names = set(zf.namelist())
        need_logo = [PKG + "/__init__.py", PKG + "/__main__.py",
                     di + "/METADATA", di + "/WHEEL", di + "/entry_points.txt",
                     di + "/RECORD"]
        for n in need_logo:
            if n not in names:
                problems.append("缺少文件: %s" % n)
        # RECORD 逐行重算
        if di + "/RECORD" in names:
            rec = zf.read(di + "/RECORD").decode("utf-8").splitlines()
            seen = set()
            for line in rec:
                parts = line.rsplit(",", 2)
                if len(parts) != 3:
                    problems.append("RECORD 行格式异常: %r" % line)
                    continue
                arc, h, size = parts
                seen.add(arc)
                if arc == di + "/RECORD":
                    continue
                if arc not in names:
                    problems.append("RECORD 列出的文件不在包内: %s" % arc)
                    continue
                data = zf.read(arc)
                if h and h != _record_hash(data):
                    problems.append("RECORD 哈希不符: %s" % arc)
                if size and int(size) != len(data):
                    problems.append("RECORD 大小不符: %s" % arc)
            extra = names - seen
            if extra:
                problems.append("包内文件未登记 RECORD: %s" % sorted(extra))
        # 版本
        if di + "/METADATA" in names:
            meta = zf.read(di + "/METADATA").decode("utf-8")
            if ("\nVersion: %s\n" % version) not in ("\n" + meta):
                problems.append("METADATA Version 不是 %s" % version)
        if PKG + "/__init__.py" in names:
            init = zf.read(PKG + "/__init__.py").decode("utf-8")
            if ('__version__ = "%s"' % version) not in init:
                problems.append("__init__.py 版本不是 %s" % version)
        if di + "/entry_points.txt" in names:
            ep = zf.read(di + "/entry_points.txt").decode("utf-8")
            if "wechat-file-organizer =" not in ep or "wechat-file-organizer-web =" not in ep:
                problems.append("entry_points.txt 缺入口")
        # 随包源与仓库逐字节一致 + 无 CRLF
        for arc, full in sorted(expect_src.items()):
            if arc not in names:
                problems.append("缺少源文件: %s" % arc)
                continue
            data = zf.read(arc)
            if data != _read(full):
                problems.append("与仓库不一致: %s" % arc)
            if b"\r" in data:
                problems.append("含 CR（应为 LF）: %s" % arc)

    info = "%d 个条目 / %s 字节 / sha256 %s" % (
        len(names), format(os.path.getsize(path), ","),
        hashlib.sha256(_read(path)).hexdigest())
    if problems:
        for p in problems:
            print("[FAIL] " + p)
        return 1
    print("[OK] wheel 核验通过（RECORD 哈希 / 版本 %s / 随包源与仓库逐字节一致 / 全 LF）" % version)
    print("     产物: %s" % path)
    print("     %s" % info)
    return 0


def main(argv):
    version = app_version()
    if argv and argv[0] == "verify":
        if len(argv) < 2:
            sys.exit("用法: python scripts/build_wheel.py verify <whl>")
        return verify_whl(argv[1], version)
    whl = build(version)
    return verify_whl(whl, version)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
