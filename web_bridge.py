# -*- coding: utf-8 -*-
"""桌面 GUI → Web 管理器桥接（v2.9，零第三方依赖）。

设计要点
--------
1. 单 exe 双入口：主程序 main.py 带 ``--web-server`` 参数时进入 Web 服务模式；
   正常启动则进入桌面 GUI。这样只需打包一个 exe。
2. 独立子进程：桌面按钮点「打开完整管理器」时，以子进程方式再启动一个带
   ``--web-server`` 参数的自身进程。必须用独立进程——根目录与 web-manager/
   各有同名 ``i18n.py`` / ``vault.py``，同一进程里会互相污染 sys.modules。
3. 资源定位：源码态 web-manager/ 就在 main.py 同级；打包态由 PyInstaller
   ``--add-data`` 放进 sys._MEIPASS/web-manager/。
4. 可测试：所有对外 I/O（HTTP 探测、起子进程、开浏览器）都提供注入点，
   测试无需真实起服务或弹浏览器。
"""
import os
import sys
import json
import time
import threading
import subprocess

HOST = "127.0.0.1"
PORT = 8765
ENV_HOST = "WFOM_HOST"
ENV_PORT = "WFOM_PORT"
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1", "[::1]")
WEB_ARG = "--web-server"


def _format_host(host):
    """IPv6 字面量放进 URL 时加方括号。"""
    return "[%s]" % host if ":" in host and not host.startswith("[") else host


def parse_address(argv=None, environ=None):
    """解析监听地址：命令行 --host/--port 优先于 WFOM_HOST/WFOM_PORT。

    仅接受回环地址与 1..65535 端口，防止误绑对外网卡；非法值抛 ValueError。
    """
    args = list(sys.argv[1:] if argv is None else argv)
    env = os.environ if environ is None else environ
    host = (env.get(ENV_HOST) or HOST).strip() or HOST
    raw_port = (env.get(ENV_PORT) or "").strip()
    port = PORT
    if raw_port:
        if not raw_port.isdigit():
            raise ValueError("invalid port: %s" % raw_port)
        port = int(raw_port)
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--host" or a.startswith("--host="):
            host = (a[7:] if a.startswith("--host=")
                    else args[i + 1] if i + 1 < len(args) else "").strip()
            if a == "--host":
                i += 1
        elif a == "--port" or a.startswith("--port="):
            raw_port = (a[7:] if a.startswith("--port=")
                        else args[i + 1] if i + 1 < len(args) else "").strip()
            if not raw_port.isdigit():
                raise ValueError("invalid port: %s" % raw_port)
            port = int(raw_port)
            if a == "--port":
                i += 1
        i += 1
    if host not in LOCAL_HOSTS:
        raise ValueError("invalid host (loopback only): %s" % host)
    if not 1 <= port <= 65535:
        raise ValueError("invalid port (1..65535): %d" % port)
    return host, port


def effective_address():
    """供 GUI 桥接使用的当前地址；参数非法时回退默认，避免桌面启动崩溃。"""
    try:
        return parse_address()
    except ValueError:
        return HOST, PORT


def server_url(host=None, port=None):
    h, p = effective_address()
    return "http://%s:%d/" % (_format_host(host or h), port or p)


def is_frozen():
    """是否运行在 PyInstaller 打包产物里。"""
    return bool(getattr(sys, "frozen", False))


def web_base_dir():
    """返回 web-manager/ 目录绝对路径（源码态 / 打包态通吃）。"""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return os.path.join(meipass, "web-manager")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "web-manager")


def web_script():
    return os.path.join(web_base_dir(), "wechat_manager.py")


def main_script():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")


def probe(url=None, opener=None, timeout=0.8):
    """探测 Web 服务是否健康在跑。返回 True/False。

    GET /api/health 是唯一免令牌的只读健康检查端点，返回含 ``ok: true`` 的 JSON。
    """
    url = url or (server_url() + "api/health")
    import urllib.request
    fn = opener or urllib.request.urlopen
    resp = None
    try:
        resp = fn(url, timeout=timeout)
        code = getattr(resp, "status", None)
        if code is None and hasattr(resp, "getcode"):
            code = resp.getcode()
        if not code or int(code) != 200:
            return False
        raw = resp.read()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "ignore")
        data = json.loads(raw)
        if not (isinstance(data, dict) and data.get("ok") is True):
            return False
        # 若对端带服务指纹，必须是本应用，避免别的回环服务恰好返回 ok:true 被误认
        svc = data.get("service")
        return svc is None or svc == "wechat-file-organizer"
    except Exception:
        return False
    finally:
        if resp is not None and hasattr(resp, "close"):
            try:
                resp.close()
            except Exception:
                pass


def token_path():
    """Web 管理器写入的会话令牌文件（仅当前用户可读写）。"""
    return os.path.join(os.path.expanduser("~"), ".wechat_file_organizer", "web.token")


def read_token():
    """读取正在运行的 Web 管理器令牌；不存在或不可读时返回 None。"""
    try:
        with open(token_path(), "r", encoding="utf-8") as f:
            tok = f.read().strip()
        return tok or None
    except OSError:
        return None


def build_launch_cmd(host=None, port=None):
    """构造启动 Web 服务子进程的 argv；自定义地址显式透传给子进程。"""
    eh, ep = effective_address()
    h, p = host or eh, port or ep
    args = [WEB_ARG]
    if (h, p) != (HOST, PORT):
        args += ["--host", h, "--port", str(p)]
    if is_frozen():
        # 打包态：sys.executable 就是本 exe 自身
        return [sys.executable] + args
    return [sys.executable, main_script()] + args


def _popen_kwargs():
    # stdout/stderr 走 PIPE 供 launch() 收集启动诊断，不再 DEVNULL 静默丢弃
    kw = {"stdin": subprocess.DEVNULL,
          "stdout": subprocess.PIPE,
          "stderr": subprocess.STDOUT}
    if sys.platform == "win32":
        flag = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if flag:
            kw["creationflags"] = flag
    else:
        kw["start_new_session"] = True
    return kw


def _drain_stream(stream, chunks, cap=12000):
    """后台读取子进程输出，只保留末尾 cap 字符，避免管道写满或内存膨胀。"""
    try:
        for line in iter(stream.readline, b""):
            if isinstance(line, bytes):
                line = line.decode("utf-8", "replace")
            chunks.append(line)
            if sum(len(x) for x in chunks) > cap:
                chunks[:] = ["".join(chunks)[-cap:]]
    except Exception:
        pass
    finally:
        try:
            stream.close()
        except Exception:
            pass


def _diag(chunks, limit=1200):
    text = "".join(chunks).strip()
    return text[-limit:] if text else ""


def launch(opener=None, popen=None, wait=8.0, sleep=0.25, url=None):
    """确保 Web 服务在跑。返回 (ok, detail)。

    detail ∈ {"already", "started", "timeout", "exited rc=…: <诊断>",
              "timeout: <诊断>", <spawn error>}。子进程提前退出立即返回，
    并把捕获到的 stdout/stderr 附在 detail 里，供 GUI 弹窗直接呈现。
    """
    if probe(opener=opener, url=url):
        return True, "already"

    cmd = build_launch_cmd()
    spawn = popen or subprocess.Popen
    try:
        proc = spawn(cmd, **_popen_kwargs())
    except Exception as e:
        return False, str(e)

    chunks = []
    stream = getattr(proc, "stdout", None)
    reader = None
    if stream is not None:
        reader = threading.Thread(target=_drain_stream, args=(stream, chunks),
                                  daemon=True)
        reader.start()
    poll = getattr(proc, "poll", None)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        time.sleep(sleep)
        if probe(opener=opener, url=url):
            return True, "started"
        if callable(poll):
            try:
                rc = poll()
            except Exception:
                rc = None
            if rc is not None:
                if reader is not None:
                    reader.join(0.05)
                diag = _diag(chunks)
                return False, "exited rc=%s%s" % (
                    rc, (": " + diag) if diag else "")
    if reader is not None:
        reader.join(0.05)
    diag = _diag(chunks)
    return False, "timeout%s" % (": " + diag if diag else "")


def open_full_manager(opener=None, popen=None, browser=None, url=None,
                      wait=8.0, sleep=0.0, token_reader=None):
    """GUI 按钮入口：确保服务运行并打开浏览器。返回 (ok, detail)。

    Web 服务自身启动时会开一次浏览器；只有探测到"服务本就在跑"时才由这里
    补开，避免重复开标签页。服务已运行时从令牌文件读取会话令牌拼到 URL。
    ``sleep`` 供测试加速。
    """
    ok, detail = launch(opener=opener, popen=popen, wait=wait,
                        sleep=sleep, url=url)
    if ok and detail == "already":
        target = url or server_url()
        if url is None:
            tok = (token_reader or read_token)()
            if tok:
                target += "?token=" + tok
        (browser or __import__("webbrowser").open)(target)
    return ok, detail


def run_web_server():
    """``--web-server`` 分支调用：加载 web-manager 并启动其 HTTP 服务。

    在独立子进程里执行，先把 web-manager/ 置顶 sys.path，并清掉主程序已
    import 的同名模块，确保加载到 web-manager 自家的 i18n.py / vault.py。
    """
    host, port = parse_address()
    os.environ[ENV_HOST] = host
    os.environ[ENV_PORT] = str(port)
    import runpy
    wd = web_base_dir()
    if wd not in sys.path:
        sys.path.insert(0, wd)
    for name in ("i18n", "vault", "invoice", "share", "alias", "pathguard",
                 "web_style", "web_app", "web_app_v2", "web_ui",
                 "wechat_manager", "content_index"):
        sys.modules.pop(name, None)
    script = web_script()
    if not os.path.isfile(script):
        raise FileNotFoundError(script)
    runpy.run_path(script, run_name="__main__")
