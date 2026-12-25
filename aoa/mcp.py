"""最小 MCP 客户端：把登记的 MCP 服务器当外部工具接入 AOA。

配置 datasources.mcp.servers = [
  {"name": "demo", "command": ["python3", "/path/server.py"], "env": {}, "cwd": "", "timeout": 20},
  {"name": "remote", "url": "https://host/mcp", "headers": {"Authorization": "Bearer ..."}, "timeout": 20}
]
协议：JSON-RPC 2.0；initialize → notifications/initialized → tools/list | tools/call。
- stdio 传输：子进程 stdin/stdout 按行 JSON，每次调用起一次子进程、用完即关；
- Streamable HTTP 传输：POST JSON 到 url，响应兼容 application/json 与 text/event-stream(SSE)，
  自动记住 Mcp-Session-Id 头并在结束时 DELETE（失败忽略）；
单次超时默认 20s。仅管理员可用（mcp.call 走审批单），登记在 config 里才生效。
"""
import json
import os
import queue
import re
import shlex
import subprocess
import threading
import time
import urllib.error
import urllib.request

from . import config

DEFAULT_TIMEOUT = 20
PROTOCOL_VERSION = "2025-06-18"


def servers():
    try:
        s = config.get("datasources.mcp.servers") or []
    except Exception:  # noqa: BLE001
        s = []
    return [x for x in s if isinstance(x, dict) and x.get("name")]


def find(name):
    for s in servers():
        if str(s.get("name")) == str(name):
            return s
    return None


def _rpc_error(obj):
    err = obj.get("error") or {}
    raise RuntimeError(f"MCP 错误：{err.get('message') if isinstance(err, dict) else err}")


def _reader(proc, q):
    try:
        for line in proc.stdout:
            q.put(line)
    except Exception:  # noqa: BLE001
        pass
    finally:
        q.put("")


class _StdioTransport:
    def __init__(self, server, timeout):
        cmd = server.get("command")
        if isinstance(cmd, str):
            cmd = shlex.split(cmd)
        if not cmd:
            raise ValueError(f"MCP 服务器 {server.get('name')} 缺少 command 或 url")
        env = os.environ.copy()
        for k, v in (server.get("env") or {}).items():
            env[str(k)] = str(v)
        self.timeout = timeout
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                     errors="replace", env=env, cwd=server.get("cwd") or None, bufsize=1)
        self.q = queue.Queue()
        threading.Thread(target=_reader, args=(self.proc, self.q), daemon=True).start()

    def rpc(self, msg, timeout=None):
        timeout = float(timeout or self.timeout)
        self.proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        deadline = time.time() + timeout
        while True:
            left = deadline - time.time()
            if left <= 0:
                raise TimeoutError(f"MCP 响应超时（>{timeout}s）")
            try:
                line = self.q.get(timeout=left)
            except queue.Empty:
                raise TimeoutError(f"MCP 响应超时（>{timeout}s）") from None
            if line == "":
                raise RuntimeError("MCP 服务器提前退出（stdout 关闭）")
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if obj.get("id") != msg.get("id"):
                continue
            if "error" in obj:
                _rpc_error(obj)
            return obj.get("result") or {}

    def notify(self, msg):
        try:
            self.proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
        except Exception:  # noqa: BLE001
            pass

    def close(self):
        try:
            self.proc.stdin.close()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=3)
        except Exception:  # noqa: BLE001
            try:
                self.proc.kill()
            except Exception:  # noqa: BLE001
                pass


class _HttpTransport:
    """Streamable HTTP：单次 POST 请求-响应；兼容 JSON 与 SSE 两种返回。"""

    def __init__(self, server, timeout):
        self.url = str(server.get("url") or "").strip()
        if not re.match(r"^https?://", self.url, re.I):
            raise ValueError(f"MCP 服务器 {server.get('name')} 的 url 必须以 http:// 或 https:// 开头")
        self.timeout = timeout
        self.headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        for k, v in (server.get("headers") or {}).items():
            self.headers[str(k)] = str(v)
        self.session_id = ""

    def _post(self, msg, expect_reply=True):
        data = json.dumps(msg, ensure_ascii=False).encode("utf-8")
        hdrs = dict(self.headers)
        if self.session_id:
            hdrs["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=data, headers=hdrs, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
                if sid:
                    self.session_id = sid
                ctype = (resp.headers.get("Content-Type") or "").lower()
                raw = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")[:300]
            except Exception:  # noqa: BLE001
                pass
            raise RuntimeError(f"MCP HTTP 错误 HTTP {e.code}：{body or e.reason}") from None
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"MCP HTTP 请求失败：{type(e).__name__}: {str(e)[:120]}") from None
        if not expect_reply:
            return {}
        if "text/event-stream" in ctype:
            return self._parse_sse(raw, msg.get("id"))
        if not raw.strip():
            return {}
        try:
            obj = json.loads(raw)
        except Exception:  # noqa: BLE001
            return self._parse_sse(raw, msg.get("id"))
        if isinstance(obj, list):
            hit = None
            for it in obj:
                if isinstance(it, dict) and it.get("id") == msg.get("id"):
                    hit = it
                    break
            if hit is None:
                return {}
            obj = hit
        if isinstance(obj, dict) and "error" in obj:
            _rpc_error(obj)
        return (obj.get("result") or {}) if isinstance(obj, dict) else {}

    def _parse_sse(self, raw, want_id):
        for line in raw.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if not payload or payload == "[DONE]":
                continue
            try:
                obj = json.loads(payload)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(obj, dict) and obj.get("id") == want_id:
                if "error" in obj:
                    _rpc_error(obj)
                return obj.get("result") or {}
        raise RuntimeError("MCP HTTP 响应（SSE）里没有找到对应 id 的结果")

    def rpc(self, msg, timeout=None):
        return self._post(msg, expect_reply=True)

    def notify(self, msg):
        try:
            self._post(msg, expect_reply=False)
        except Exception:  # noqa: BLE001
            pass

    def close(self):
        if not self.session_id:
            return
        try:
            hdrs = dict(self.headers)
            hdrs["Mcp-Session-Id"] = self.session_id
            req = urllib.request.Request(self.url, headers=hdrs, method="DELETE")
            urllib.request.urlopen(req, timeout=3).read()
        except Exception:  # noqa: BLE001
            pass


def _session(server, fn, timeout=None):
    to = float(timeout or server.get("timeout") or DEFAULT_TIMEOUT)
    tr = _HttpTransport(server, to) if str(server.get("url") or "").strip() else _StdioTransport(server, to)
    try:
        tr.rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                           "clientInfo": {"name": "aoa", "version": "1.0"}}}, to)
        tr.notify({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        return fn(tr, to)
    finally:
        tr.close()


def list_tools(server_name, timeout=None):
    s = find(server_name)
    if not s:
        raise ValueError(f"未登记的 MCP 服务器：{server_name}")
    return _session(s, lambda tr, to: (tr.rpc(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, to).get("tools") or []), timeout)


def call_tool(server_name, tool, arguments=None, timeout=None):
    s = find(server_name)
    if not s:
        raise ValueError(f"未登记的 MCP 服务器：{server_name}")
    return _session(s, lambda tr, to: tr.rpc(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": str(tool), "arguments": arguments if isinstance(arguments, dict) else {}}}, to),
        timeout)


def content_text(result):
    """把 tools/call 结果里的 content 列表拼成文本（text 类型直接取，其他标注类型）。"""
    out = []
    for it in ((result or {}).get("content") or []):
        if not isinstance(it, dict):
            out.append(str(it))
            continue
        if it.get("type") == "text":
            out.append(str(it.get("text") or ""))
        else:
            out.append(f"[{it.get('type') or 'content'} {len(str(it.get('data') or ''))} 字节]")
    if not out and result:
        out.append(json.dumps(result, ensure_ascii=False)[:2000])
    return "\n".join(out).strip()
