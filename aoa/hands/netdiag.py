"""手：网络诊断（只读诊断优先；目标与端口都受白名单约束，避免变成端口扫描器）。"""
import socket
import subprocess
import time

from .. import config
from . import register_action
from .util import HandError, blob, clip, pick, rx


def _host(args):
    text = blob(args)
    h = pick(args, "host", "ip", "目标", "主机", "地址")
    if not h:
        h = rx(r"((?:\d{1,3}\.){3}\d{1,3})", text)
    return (h or "").strip()


def _allowed_hosts():
    return [str(x) for x in (config.get("hands.netdiag.allowed_hosts") or [])]


def _check_host(h):
    if not h or h not in _allowed_hosts():
        raise HandError(f"目标不在白名单内: {h or '(空)'}；允许: {', '.join(_allowed_hosts())}")


def _ping(ctx, args):
    h = _host(args)
    _check_host(h)
    if subprocess.os.name == "nt":
        argv = ["ping", "-n", "2", "-w", "2000", h]
    else:
        argv = ["ping", "-c", "2", "-W", "2", h]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=10)
    except FileNotFoundError:
        raise HandError("本机无 ping 命令") from None
    except subprocess.TimeoutExpired:
        return f"ping {h}：超时（>10s）"
    out = (r.stdout or "") + (r.stderr or "")
    keep = [ln.strip() for ln in out.splitlines() if any(k in ln for k in ("packet", "rtt", "time=", "丢包", "平均", "丢失", "TTL", "ms"))]
    return f"ping {h}（exit={r.returncode}）：\n" + "\n".join(keep[:6])


def _dns(ctx, args):
    text = blob(args)
    name = pick(args, "name", "domain", "域名", "host")
    if not name:
        name = rx(r"([A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,})", text)
    name = (name or "").strip().lower()
    allowed = [str(d).lower() for d in (config.get("hands.netdiag.allowed_domains") or [])]
    if not name or not any(name == d or name.endswith("." + d) for d in allowed):
        raise HandError(f"域名不在解析白名单内: {name or '(空)'}；允许后缀: {', '.join(allowed)}")
    try:
        infos = socket.getaddrinfo(name, None)
    except Exception as e:  # noqa: BLE001
        return f"DNS 解析 {name} 失败：{type(e).__name__}: {e}"
    ips = sorted({i[4][0] for i in infos})
    return f"DNS 解析 {name} → {', '.join(ips)}"


def _tcp(ctx, args):
    text = blob(args)
    h = pick(args, "host", "ip", "目标")
    p = pick(args, "port", "端口")
    if not h:
        h = rx(r"((?:\d{1,3}\.){3}\d{1,3})", text)
    if not p:
        p = rx(r"(?:port|端口|:)\s*[:=：]?\s*(\d{2,5})", text)
    _check_host(h)
    try:
        port = int(str(p).strip())
    except ValueError:
        raise HandError(f"端口无效: {p or '(空)'}") from None
    allowed_ports = [int(x) for x in (config.get("hands.netdiag.allowed_ports") or [])]
    if port not in allowed_ports:
        raise HandError(f"端口不在白名单内: {port}；允许: {allowed_ports}")
    t0 = time.time()
    try:
        with socket.create_connection((h, port), timeout=3):
            ms = (time.time() - t0) * 1000
        return f"TCP {h}:{port} 可达，连接耗时 {ms:.1f} ms"
    except Exception as e:  # noqa: BLE001
        return f"TCP {h}:{port} 不可达：{type(e).__name__}（{(time.time()-t0)*1000:.0f} ms）"


register_action({
    "id": "netdiag.ping", "label": "Ping 连通性", "aliases": ["ping", "连通性", "netdiag"],
    "hand": "netdiag", "kind": "read", "risk": "low", "min_scope": "dept",
    "desc": "对白名单主机做 2 次 ICMP ping 连通性与时延（只读诊断）",
    "params": "how 里写 host=<IP>，目标必须在 hands.netdiag.allowed_hosts 白名单内",
    "run": _ping,
})
register_action({
    "id": "netdiag.dns", "label": "DNS 解析检查", "aliases": ["dns", "解析"],
    "hand": "netdiag", "kind": "read", "risk": "low", "min_scope": "dept",
    "desc": "用本机解析器解析白名单后缀域名（只读）",
    "params": "how 里写 name=<域名>，后缀必须在 allowed_domains 内",
    "run": _dns,
})
register_action({
    "id": "netdiag.tcp", "label": "TCP 端口探测", "aliases": ["tcp", "端口", "port"],
    "hand": "netdiag", "kind": "read", "risk": "low", "min_scope": "dept",
    "desc": "对白名单主机的白名单端口做一次 TCP 连接测试（只读，非扫描）",
    "params": "how 里写 host=<IP> port=<端口>，二者都必须命中白名单",
    "run": _tcp,
})
