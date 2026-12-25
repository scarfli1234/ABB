"""手：系统状态快照（只读，本机）。"""
import datetime as dt
import os
import platform
import shutil
import socket
import subprocess

from .. import config
from . import register_action
from .util import HandError


def _run(argv, timeout=5):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _uptime():
    try:
        with open("/proc/uptime", "r", encoding="utf-8") as f:
            secs = float(f.read().split()[0])
        d = int(secs // 86400)
        h = int(secs % 86400 // 3600)
        m = int(secs % 3600 // 60)
        return f"{d}天{h}小时{m}分"
    except Exception:  # noqa: BLE001
        return "未知"


def _mem():
    try:
        kv = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                k, v = line.split(":", 1)
                kv[k] = int(v.strip().split()[0])  # kB
        total = kv.get("MemTotal", 0) / 1024 / 1024
        avail = kv.get("MemAvailable", 0) / 1024 / 1024
        used = total - avail
        pct = (used / total * 100) if total else 0
        return f"内存：总 {total:.1f} GiB，已用 {used:.1f} GiB（{pct:.1f}%），可用 {avail:.1f} GiB"
    except Exception:  # noqa: BLE001
        return "内存：无法读取 /proc/meminfo"


def _disk():
    lines = []
    seen = set()
    for p in ("/", "/opt", "/var/log"):
        if not os.path.exists(p):
            continue
        try:
            u = shutil.disk_usage(p)
            dev = os.stat(p).st_dev
            if dev in seen:
                continue
            seen.add(dev)
            pct = u.used / u.total * 100 if u.total else 0
            lines.append(f"磁盘 {p}：总 {u.total/1024**3:.1f} GiB，已用 {u.used/1024**3:.1f} GiB（{pct:.1f}%），剩余 {u.free/1024**3:.1f} GiB")
        except Exception:  # noqa: BLE001
            continue
    return "\n".join(lines) or "磁盘：无法读取"


def snapshot_text(ctx=None, args=None):
    host = socket.gethostname()
    cores = os.cpu_count() or 0
    try:
        l1, l5, l15 = os.getloadavg()
    except Exception:  # noqa: BLE001
        l1 = l5 = l15 = 0.0
    lines = [
        f"时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}　主机：{host}（{platform.system()} {platform.release()}）",
        f"负载：{l1:.2f} / {l5:.2f} / {l15:.2f}（{cores} 核），运行 {_uptime()}",
        _mem(),
        _disk(),
    ]
    units = config.get("hands.procs.watch_units") or []
    states = []
    for u in units:
        st = _run(["systemctl", "is-active", str(u)], 4) or "n/a"
        states.append(f"{u}={st}")
    if states:
        lines.append("关键服务：" + "，".join(states))
    failed = _run(["systemctl", "--failed", "--no-legend", "--no-pager"], 5)
    lines.append("失败单元：" + ("无" if not failed else failed.replace("\n", "；")[:400]))
    top = _run(["ps", "-eo", "pid,comm,%cpu,%mem,rss", "--sort=-rss"], 5)
    if top:
        rows = top.splitlines()[1:8]
        lines.append("内存占用 Top：" + "；".join(" ".join(r.split()) for r in rows))
    return "\n".join(lines)


def _run_status(ctx, args):
    return snapshot_text(ctx, args)


def _preview(ctx, args):
    return snapshot_text(ctx, args), "只读快照，无需回滚"


register_action({
    "id": "status.snapshot", "label": "系统状态快照", "aliases": ["status", "状态快照", "系统状态", "snapshot", "看状态"],
    "hand": "status", "kind": "read", "risk": "low", "min_scope": "dept",
    "desc": "本机 CPU / 内存 / 磁盘 / 负载 / 关键服务 / Top 进程快照（只读）",
    "params": "无需参数", "run": _run_status, "preview": _preview,
})
