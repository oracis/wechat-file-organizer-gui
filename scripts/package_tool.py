#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打包辅助工具：版本自动识别（version）与打包后自动核验（verify）。

version  打印 main.py 的 APP_VERSION，供 build.bat 命名产物与校验目标，
         升版本号后无需再改打包脚本。
verify   按 v1.23.0 起固化的验收口径核验 onefile exe：
         ① CArchive 内嵌 web-manager/*.py 与仓库逐字节一致；
         ② 主脚本字节码含当前版本号；
         ③ build/work/WeChatFileOrganizer/PYZ-00.toc 含动态导入与新增共享模块；
         并输出体积与 SHA-256。任一项不过即退出码 1。
仅标准库，用法：
    python scripts/package_tool.py version
    python scripts/package_tool.py verify dist/WeChatFileOrganizer.exe [版本号]
"""
import hashlib
import os
import re
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAGIC = b"MEI\014\013\012\013\016"
# cookie 总长 8(magic)+4(pkglen)+4(tocoff)+4(toclen)+4(pyver)+64(pylibname)=88
COOKIE_SIZE = 88
REQUIRED_PYZ = ("http.server", "webbrowser", "wechat_manager", "pyzipper",
                "source_dir", "monthly_close", "reimburse_templates")


def app_version():
    """从 main.py 读 APP_VERSION；读不到直接非零退出，绝不猜。"""
    src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
    m = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', src, re.M)
    if not m:
        sys.exit("[FAIL] main.py 未找到 APP_VERSION")
    return m.group(1)


def read_archive(path):
    """解析 PyInstaller onefile CArchive，返回 (原始字节, {名称: (偏移,大小,压缩,类型)})。"""
    data = open(path, "rb").read()
    pos = data.rfind(MAGIC)
    if pos < 0:
        sys.exit("[FAIL] 未找到 CArchive 标记（不是 onefile 产物？）")
    _magic, pkglen, tocoff, toclen, _pyver = struct.unpack("!8sIIII", data[pos:pos + 24])
    base = pos + COOKIE_SIZE - pkglen
    toc = data[base + tocoff: base + tocoff + toclen]
    entries, i = {}, 0
    while i < len(toc):
        (esize,) = struct.unpack("!I", toc[i:i + 4])
        epos, csz, _usz = struct.unpack("!III", toc[i + 4:i + 16])
        flag, typ = toc[i + 16], chr(toc[i + 17])
        name = toc[i + 18:i + esize].rstrip(b"\x00").decode("utf-8", "replace")
        entries[name] = (base + epos, csz, flag, typ)
        i += esize
    return data, entries


def blob(data, entry):
    off, csz, flag, _typ = entry
    b = data[off:off + csz]
    return zlib.decompress(b) if flag else b


def cmd_verify(exe, version):
    data = open(exe, "rb").read()
    print("exe: %s" % exe)
    print("size: %d B" % len(data))
    print("sha256: %s" % hashlib.sha256(data).hexdigest())
    _data, entries = read_archive(exe)

    # ① 内嵌 web-manager/*.py 与仓库逐字节一致
    wm = [n for n in entries
          if n.replace("\\", "/").startswith("web-manager/") and n.endswith(".py")]
    if not wm:
        print("  [FAIL] 未找到内嵌 web-manager 源文件")
        return 1
    bad = [n for n in wm
           if blob(data, entries[n]) != open(os.path.join(ROOT, n.replace("\\", "/")), "rb").read()]
    print("embedded web-manager: %d 个 .py，逐字节不一致 %d 个" % (len(wm), len(bad)))
    for n in bad[:10]:
        print("  [FAIL] 不一致: %s" % n)
    if bad:
        return 1

    # ② 主脚本字节码含当前版本号
    mainb = blob(data, entries["main"]) if "main" in entries else b""
    if version.encode() not in mainb:
        print("  [FAIL] 主脚本字节码不含版本 %s" % version)
        return 1
    print("main bytecode: 含 %s" % version)

    # ③ PYZ-00.toc 模块覆盖（动态导入与双端共享模块）
    toc_path = os.path.join(ROOT, "build", "work", "WeChatFileOrganizer", "PYZ-00.toc")
    if not os.path.isfile(toc_path):
        print("  [FAIL] 未找到 %s" % toc_path)
        return 1
    pyz = open(toc_path, encoding="utf-8", errors="replace").read()
    missing = [m for m in REQUIRED_PYZ if ("'%s'" % m) not in pyz]
    print("PYZ modules: %d/%d 在列%s" % (len(REQUIRED_PYZ) - len(missing), len(REQUIRED_PYZ),
                                        "" if not missing else "，缺: " + ", ".join(missing)))
    if missing:
        return 1

    print("[OK] 打包核验全部通过")
    return 0


def main(argv):
    if len(argv) >= 2 and argv[1] == "version":
        print(app_version())
        return 0
    if len(argv) >= 3 and argv[1] == "verify":
        return cmd_verify(argv[2], argv[3] if len(argv) > 3 else app_version())
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
