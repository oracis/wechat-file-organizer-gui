#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""纯标准库 wheel 构建器：把应用打成可 pip 安装的纯 Python wheel。

两种产物：
  1. 一体版（默认）：dist/wechat_file_organizer-<APP_VERSION>-py3-none-any.whl
     布局（launcher 方案，不改产品代码；web_bridge 的 __file__ 定位原样可用）：
         wechat_file_organizer/__init__.py           __version__
         wechat_file_organizer/__main__.py           入口：app/ 置顶 sys.path 后 runpy 执行 app/main.py
         wechat_file_organizer/app/{main,manager_ui,i18n,source_dir,web_bridge}.py
         wechat_file_organizer/app/web-manager/*.py  随包 Web 管理器（不含 tests/scripts/bat）
         wechat_file_organizer-<ver>.dist-info/{METADATA,WHEEL,entry_points.txt,RECORD}
     入口点：
         wechat-file-organizer      桌面 GUI（gui_scripts）
         wechat-file-organizer-web  Web 管理器（console_scripts，等价 --web-server）

  2. Web-only 版：dist/wechat_file_organizer_web-<APP_VERSION>-py3-none-any.whl
     只含 web-manager/*.py 与纯标准库 web_bridge.py，不含 GUI/Tkinter 模块；
     包目录与一体版分离，可独立安装（与一体版的 wechat-file-organizer-web
     控制台脚本同名，两种分发二选一；python -m 入口互不冲突）。
     入口点：
         wechat-file-organizer-web  Web 管理器（console_scripts）

用法：
    python scripts/build_wheel.py                     构建一体版 + 内置核验
    python scripts/build_wheel.py web-only            构建 Web-only 版 + 内置核验
    python scripts/build_wheel.py all                 构建两版（一体版 + Web-only）+ 内置核验
    python scripts/build_wheel.py verify <whl>        只核验一体版已有产物
    python scripts/build_wheel.py verify-web <whl>    只核验 Web-only 版已有产物
仅标准库；zip 条目时间戳固定，重复构建的 SHA-256 一致。
APP_VERSION 变更提交时由 post-commit 钩子自动调用 `all` 目标，与 exe 一并产出。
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
WEB_PKG = "wechat_file_organizer_web"
ROOT_MODULES = ("i18n.py", "source_dir.py", "web_bridge.py", "manager_ui.py", "main.py")
WEB_ROOT_MODULES = ("web_bridge.py",)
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

WEB_INIT_PY = '''# -*- coding: utf-8 -*-
"""微信文件整理 Web 管理器（仅 Web、无 GUI 的 wheel 分发版）。"""

__version__ = "%s"
'''

WEB_MAIN_PY = '''# -*- coding: utf-8 -*-
"""Web-only wheel 入口：仅启动本地 Web 管理器，不加载桌面 GUI/Tkinter。

解析 --host/--port 与 WFOM_HOST/WFOM_PORT（与 GUI 版同口径）写入环境，
再把 app/web-manager/ 置顶 sys.path 后 runpy 执行 wechat_manager.py，
确保同名 i18n.py / vault.py 命中 web-manager 自家副本。
"""
import os
import runpy
import sys

APP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app")


def main(argv=None):
    if argv is not None:
        sys.argv[1:] = list(argv)
    if APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)
    import web_bridge
    host, port = web_bridge.parse_address()
    os.environ[web_bridge.ENV_HOST] = host
    os.environ[web_bridge.ENV_PORT] = str(port)
    web_dir = os.path.join(APP_DIR, "web-manager")
    if web_dir in sys.path:
        sys.path.remove(web_dir)
    sys.path.insert(0, web_dir)
    script = os.path.join(web_dir, "wechat_manager.py")
    sys.argv[0] = script
    runpy.run_path(script, run_name="__main__")


if __name__ == "__main__":
    main()
'''

WEB_ENTRY_POINTS = """[console_scripts]
wechat-file-organizer-web = wechat_file_organizer_web.__main__:main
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


def _web_manager_map():
    """web-manager/ 下运行必需的 .py（不含 tests/scripts/bat）。"""
    src = {}
    wm = os.path.join(ROOT, "web-manager")
    for name in sorted(os.listdir(wm)):
        if name.endswith(".py") and os.path.isfile(os.path.join(wm, name)):
            src["app/web-manager/" + name] = os.path.join(wm, name)
    return src


def _source_map():
    """返回 {包内相对路径: 仓库绝对路径}，只收运行必需文件。"""
    src = {}
    for name in ROOT_MODULES:
        src["app/" + name] = os.path.join(ROOT, name)
    src.update(_web_manager_map())
    return src


def _web_source_map():
    """Web-only 版：只收纯标准库 web_bridge.py 与 web-manager/*.py。"""
    src = {}
    for name in WEB_ROOT_MODULES:
        src["app/" + name] = os.path.join(ROOT, name)
    src.update(_web_manager_map())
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


def _web_metadata(version):
    readme = _read(os.path.join(ROOT, "README.md")).decode("utf-8", "replace")
    head = (
        "Metadata-Version: 2.1\n"
        "Name: wechat-file-organizer-web\n"
        "Version: %s\n"
        "Summary: 微信文件整理：本地 Web 管理器独立分发（不含 GUI/Tkinter，仅标准库）\n"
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
        "> 本包为 Web-only 分发：仅启动本地回环 Web 管理器（默认 127.0.0.1:8765），"
        "不含桌面 GUI 与 Tkinter 依赖；支持 `--host/--port` 与 `WFOM_HOST/WFOM_PORT`。\n\n"
    ) % version
    return (head + readme).encode("utf-8")


def _zip_write(zf, arcname, data):
    info = zipfile.ZipInfo(arcname, date_time=ZIP_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, data)


def _assemble(pkg, version, init_text, main_text, source_map, meta, entry_points):
    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, "%s-%s-py3-none-any.whl" % (pkg, version))
    di = "%s-%s.dist-info" % (pkg, version)
    files = {
        pkg + "/__init__.py": init_text.encode("utf-8"),
        pkg + "/__main__.py": main_text.encode("utf-8"),
    }
    for rel, full in source_map.items():
        files[pkg + "/" + rel] = _read(full)
    files[di + "/METADATA"] = meta
    files[di + "/WHEEL"] = WHEEL_META.encode("utf-8")
    files[di + "/entry_points.txt"] = entry_points.encode("utf-8")

    rows = []
    for arcname in sorted(files):
        rows.append("%s,%s,%d" % (arcname, _record_hash(files[arcname]), len(files[arcname])))
    rows.append("%s/RECORD,," % di)
    files[di + "/RECORD"] = ("\n".join(rows) + "\n").encode("utf-8")

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for arcname in sorted(files):
            _zip_write(zf, arcname, files[arcname])
    return out


def build(version):
    return _assemble(PKG, version, INIT_PY % version, MAIN_PY,
                     _source_map(), _metadata(version), ENTRY_POINTS)


def build_web(version):
    return _assemble(WEB_PKG, version, WEB_INIT_PY % version, WEB_MAIN_PY,
                     _web_source_map(), _web_metadata(version), WEB_ENTRY_POINTS)


def verify_whl(path, version, web=False):
    """内置核验：RECORD 哈希、版本一致、随包源与仓库逐字节一致、无 CRLF。"""
    pkg = WEB_PKG if web else PKG
    problems = []
    if not os.path.isfile(path):
        print("[FAIL] 产物不存在: %s" % path)
        return 1
    di = "%s-%s.dist-info" % (pkg, version)
    expect_src = {"%s/%s" % (pkg, rel): full
                  for rel, full in (_web_source_map() if web else _source_map()).items()}
    with zipfile.ZipFile(path) as zf:
        bad = zf.testzip()
        if bad:
            problems.append("CRC 校验失败: %s" % bad)
        names = set(zf.namelist())
        need_logo = [pkg + "/__init__.py", pkg + "/__main__.py",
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
        # 版本与包名
        if di + "/METADATA" in names:
            meta = zf.read(di + "/METADATA").decode("utf-8")
            if ("\nVersion: %s\n" % version) not in ("\n" + meta):
                problems.append("METADATA Version 不是 %s" % version)
            m_name = re.search(r"^Name:\s*(\S+)\s*$", meta, re.M)
            if not m_name or m_name.group(1).replace("-", "_").lower() != pkg.replace("-", "_").lower():
                problems.append("METADATA Name 不是 %s" % pkg)
        if pkg + "/__init__.py" in names:
            init = zf.read(pkg + "/__init__.py").decode("utf-8")
            if ('__version__ = "%s"' % version) not in init:
                problems.append("__init__.py 版本不是 %s" % version)
        if di + "/entry_points.txt" in names:
            ep = zf.read(di + "/entry_points.txt").decode("utf-8")
            if "wechat-file-organizer-web =" not in ep:
                problems.append("entry_points.txt 缺 Web 入口")
            if web and "wechat-file-organizer =" in ep:
                problems.append("Web-only 版不应含 GUI 入口")
            if not web and "wechat-file-organizer =" not in ep:
                problems.append("entry_points.txt 缺 GUI 入口")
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
        if web:
            banned = [pkg + "/app/" + n for n in ("main.py", "manager_ui.py", "i18n.py", "source_dir.py")]
            for b in banned:
                if b in names:
                    problems.append("Web-only 版不应含 GUI 模块: %s" % b)

    info = "%d 个条目 / %s 字节 / sha256 %s" % (
        len(names), format(os.path.getsize(path), ","),
        hashlib.sha256(_read(path)).hexdigest())
    if problems:
        for p in problems:
            print("[FAIL] " + p)
        return 1
    label = "Web-only wheel" if web else "wheel"
    print("[OK] %s 核验通过（RECORD 哈希 / 版本 %s / 随包源与仓库逐字节一致 / 全 LF）" % (label, version))
    print("     产物: %s" % path)
    print("     %s" % info)
    return 0


def main(argv):
    version = app_version()
    cmd = argv[0] if argv else ""
    if cmd == "verify":
        if len(argv) < 2:
            sys.exit("用法: python scripts/build_wheel.py verify <whl>")
        return verify_whl(argv[1], version, web=False)
    if cmd == "verify-web":
        if len(argv) < 2:
            sys.exit("用法: python scripts/build_wheel.py verify-web <whl>")
        return verify_whl(argv[1], version, web=True)
    if cmd == "web-only":
        whl = build_web(version)
        return verify_whl(whl, version, web=True)
    if cmd == "all":
        rc_full = verify_whl(build(version), version, web=False)
        rc_web = verify_whl(build_web(version), version, web=True)
        return rc_full or rc_web
    whl = build(version)
    return verify_whl(whl, version, web=False)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
