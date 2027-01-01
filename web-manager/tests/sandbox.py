# -*- coding: utf-8 -*-
"""测试沙箱。

原则：测试只允许在临时目录里读写，绝不触碰用户真实的
~/.wechat_file_organizer、归档目录、微信源目录与系统回收站。

做法：
1. 导入被测模块后，把所有落盘路径常量重定向到 tempfile 目录；
2. 行为桩替换 detect_sources / to_recycle_bin / _os_open_path / os.startfile，
   避免探测真实微信目录、避免真的删除文件或弹出资源管理器；
3. __exit__ 时完整还原模块状态，多个用例之间互不影响。
"""
import os
import sys
import json
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import i18n  # noqa: E402
import wechat_manager as m  # noqa: E402

PATH_ATTRS = (
    "CONFIG_PATH", "TRASH_DIR", "REPORT_DIR", "BACKUP_DIR", "BACKUP_INDEX",
    "BACKUP_TASKS_INDEX", "PORTABLE_IMPORTS_INDEX", "SHARE_FILES_INDEX",
    "RULES_PATH", "TAGS_PATH", "EVENTS_PATH", "SENDERS_PATH", "INDEX_PATH",
    "VAULT_DIR", "INVOICE_PATH", "SHARE_DIR", "SHARE_HISTORY", "TOKEN_PATH",
    "P2_VIEWS_PATH",
    "ARCHIVE_LOG_PATH", "ALIASES_PATH", "TPL_PATH", "EXC_PATH",
)

# 导入时的初始任务状态，用于每个用例前重置
SCAN_INIT = dict(m.SCAN)
INDEX_INIT = dict(m.INDEX)


class Sandbox:
    def __enter__(self):
        self.tmp = tempfile.mkdtemp(prefix="wdm_test_")
        self.state = os.path.join(self.tmp, "state")
        self.home = os.path.join(self.tmp, "home")
        # 沙箱源根本身就是精确的用户接收目录 <账号>/msg/file，
        # 与 v2.12.6 起「仅授权真实接收子目录」的边界模型一致
        self.src = os.path.join(self.tmp, "wechat", "wxid_sandbox", "msg", "file")
        self.dest = os.path.join(self.tmp, "dest")
        self.recycle = os.path.join(self.tmp, "recycle")
        for d in (self.state, self.home, self.src, self.dest, self.recycle):
            os.makedirs(d, exist_ok=True)

        self.opened = []
        self.system_open_calls = []
        self.server = None
        self._attr_backup = {}
        self._lang_backup = i18n.get_lang()
        self._cfg_backup = dict(m.CFG)
        self._tags_backup = dict(m.TAGS)
        self._senders_backup = dict(m.SENDERS)
        self._aliases_backup = list(m.ALIASES)
        self._rules_backup = list(m.RULES)

        mapping = {
            "CONFIG_PATH": os.path.join(self.state, "config.json"),
            "TRASH_DIR": os.path.join(self.state, "trash"),
            "REPORT_DIR": os.path.join(self.state, "reports"),
            "BACKUP_DIR": os.path.join(self.state, "backups"),
            "BACKUP_INDEX": os.path.join(self.state, "backup_dirs.json"),
            "BACKUP_TASKS_INDEX": os.path.join(self.state, "backup_tasks.json"),
            "PORTABLE_IMPORTS_INDEX": os.path.join(self.state, "portable_imports.json"),
            "SHARE_FILES_INDEX": os.path.join(self.state, "share_files.json"),
            "RULES_PATH": os.path.join(self.state, "rules.json"),
            "TAGS_PATH": os.path.join(self.state, "tags.json"),
            "EVENTS_PATH": os.path.join(self.state, "events.jsonl"),
            "SENDERS_PATH": os.path.join(self.state, "senders.json"),
            "INDEX_PATH": os.path.join(self.state, "index.json"),
            "VAULT_DIR": os.path.join(self.state, "vault"),
            "INVOICE_PATH": os.path.join(self.state, "invoices.json"),
            "SHARE_DIR": os.path.join(self.state, "shares"),
            "SHARE_HISTORY": os.path.join(self.state, "share_history.json"),
            "TOKEN_PATH": os.path.join(self.state, "web.token"),
            "P2_VIEWS_PATH": os.path.join(self.state, "p2_views.json"),
            "ARCHIVE_LOG_PATH": os.path.join(self.state, "archive_log.jsonl"),
            "ALIASES_PATH": os.path.join(self.state, "aliases.json"),
            "TPL_PATH": os.path.join(self.state, "reimburse_templates.json"),
            "EXC_PATH": os.path.join(self.state, "reimburse_exceptions.json"),
        }
        for name, value in mapping.items():
            self._attr_backup[name] = getattr(m, name)
            setattr(m, name, value)

        m.CFG.clear()
        m.CFG.update({"dest_dir": self.dest, "scheme": "type",
                      "source_dirs": [self.src], "lang": "zh"})
        m.TAGS.clear()
        m.SENDERS.clear()
        m.ALIASES.clear()
        m.RULES.clear()

        # 可信微信数据根由外部显式声明（独立于 CFG['source_dirs']），
        # 仅覆盖 self.tmp/wechat，沙箱内的普通目录不会被误当作微信来源。
        self._env_backup = os.environ.get("WECHAT_FILES_DIR")
        os.environ["WECHAT_FILES_DIR"] = os.path.join(self.tmp, "wechat")

        self._detect_backup = m.detect_sources
        m.detect_sources = lambda: []
        self._recycle_backup = m.to_recycle_bin
        m.to_recycle_bin = self._fake_recycle
        self._os_open_backup = m._os_open_path
        m._os_open_path = self._fake_os_open
        self._startfile_backup = getattr(os, "startfile", None)
        os.startfile = self._fake_startfile

        i18n.set_lang("zh")
        # v2.6：清空保险箱会话缓存，确保解锁密钥不跨用例残留
        m._VAULT_SESSION["root"] = None
        m._VAULT_SESSION["obj"] = None
        self.reset_tasks()
        return self

    # ---------- 行为桩 ----------
    def _fake_startfile(self, path):
        self.opened.append(path)

    def _fake_os_open(self, path, reveal=False):
        self.system_open_calls.append((path, reveal))
        if not reveal:
            os.startfile(path)
        return True

    def _fake_recycle(self, paths):
        ok, fails = 0, []
        for p in paths or []:
            if not p or not os.path.exists(p):
                continue
            try:
                base = os.path.basename(str(p).rstrip("\\/")) or "item"
                stem, ext = os.path.splitext(base)
                dst = os.path.join(self.recycle, base)
                i = 1
                while os.path.exists(dst):
                    dst = os.path.join(self.recycle, "%s (%d)%s" % (stem, i, ext))
                    i += 1
                shutil.move(p, dst)
                ok += 1
            except Exception as e:  # pragma: no cover - 仅记录
                fails.append((p, str(e)))
        return ok, fails

    # ---------- 任务状态 ----------
    def reset_tasks(self):
        with m.SCAN_LOCK:
            m.SCAN.update(dict(SCAN_INIT))
        with m.INDEX_LOCK:
            m.INDEX.update(dict(INDEX_INIT))
        m.SCAN_PAUSE_EV.set()
        m.INDEX_PAUSE_EV.set()

    def wait_task(self, status_fn, timeout=20):
        """轮询后台任务直到 running=False，返回最后一次状态。"""
        end = time_now() + timeout
        while time_now() < end:
            st = status_fn()
            if not st.get("running"):
                return st
            time.sleep(0.05)
        raise AssertionError("后台任务超时未结束")

    # ---------- 文件构造 ----------
    def mkfile(self, rel, data=b"", base=None):
        base = base or self.src
        p = os.path.join(base, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data if isinstance(data, bytes) else str(data).encode("utf-8"))
        return p

    def mkwechat(self, account, month, name, data=b"", legacy=False, sub=""):
        """按微信真实结构造文件：新版 <账号>/msg/file/<月>/<名>，旧版 FileStorage/File。"""
        if legacy:
            rel = os.path.join(account, "FileStorage", "File", month, sub, name)
        else:
            rel = os.path.join(account, "msg", "file", month, sub, name)
        return self.mkfile(rel, data)

    def read(self, path):
        with open(path, "rb") as f:
            return f.read()

    def text(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def exists(self, path):
        return os.path.exists(path)

    # ---------- HTTP ----------
    def start_server(self):
        from http.server import ThreadingHTTPServer
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), m.Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self.base_url

    @property
    def base_url(self):
        return "http://127.0.0.1:%d" % self.port

    def http(self, path, data=None, raw=None, method=None, headers=None, timeout=60):
        url = self.base_url + urllib.parse.quote(path, safe="/?=&:+%,")
        body = None
        if raw is not None:
            body = raw if isinstance(raw, bytes) else str(raw).encode("utf-8")
        elif data is not None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        for attempt in range(2):
            req = urllib.request.Request(
                url, data=body,
                method=method or ("POST" if body is not None else "GET"))
            # v2.9.1：回环服务要求会话令牌；测试默认携带有效 X-Session-Token 请求头
            req.add_header("X-Session-Token", m.ACCESS_TOKEN)
            if body is not None:
                req.add_header("Content-Type", "application/json")
                req.add_header("X-CSRF-Token", m.CSRF_TOKEN)
            for k, v in (headers or {}).items():
                req.add_header(k, v)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return r.status, dict(r.headers), r.read()
            except urllib.error.HTTPError as e:
                return e.code, dict(e.headers), e.read()
            except (ConnectionAbortedError, ConnectionResetError):
                # Windows 回环高并发下偶发 WinError 10053，重试一次消除测试抖动
                if attempt:
                    raise

    def api(self, path, data=None, **kw):
        """请求并解析 JSON，返回 (status, dict)。"""
        st, _hd, body = self.http(path, data=data, **kw)
        try:
            return st, json.loads(body.decode("utf-8"))
        except Exception:
            raise AssertionError("响应不是 JSON：%r" % body[:120])

    # ---------- 清理 ----------
    def __exit__(self, exc_type, exc, tb):
        try:
            if self.server is not None:
                self.server.shutdown()
                self.server.server_close()
            with m.SCAN_LOCK:
                m.SCAN["cancelled"] = True
            with m.INDEX_LOCK:
                m.INDEX["cancelled"] = True
            m.SCAN_PAUSE_EV.set()
            m.INDEX_PAUSE_EV.set()
            end = time_now() + 5
            while time_now() < end:
                with m.SCAN_LOCK:
                    scan_running = m.SCAN["running"]
                with m.INDEX_LOCK:
                    index_running = m.INDEX["running"]
                if not scan_running and not index_running:
                    break
                time.sleep(0.05)
        finally:
            if self._env_backup is None:
                os.environ.pop("WECHAT_FILES_DIR", None)
            else:
                os.environ["WECHAT_FILES_DIR"] = self._env_backup
            m.detect_sources = self._detect_backup
            m.to_recycle_bin = self._recycle_backup
            m._os_open_path = self._os_open_backup
            if self._startfile_backup is None:
                try:
                    del os.startfile
                except Exception:
                    pass
            else:
                os.startfile = self._startfile_backup
            for name, value in self._attr_backup.items():
                setattr(m, name, value)
            m.CFG.clear()
            m.CFG.update(self._cfg_backup)
            m.TAGS.clear()
            m.TAGS.update(self._tags_backup)
            m.SENDERS.clear()
            m.SENDERS.update(self._senders_backup)
            m.ALIASES = list(self._aliases_backup)
            m.RULES[:] = self._rules_backup
            m._VAULT_SESSION["root"] = None
            m._VAULT_SESSION["obj"] = None
            self.reset_tasks()
            i18n.set_lang(self._lang_backup)
            shutil.rmtree(self.tmp, ignore_errors=True)
        return False


def time_now():
    return time.time()
