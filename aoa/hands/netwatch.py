"""手：网络链路监控（netwatch）最新一轮数据（只读）。"""
import datetime as dt
import glob
import json
import os

from .. import config
from . import register_action
from .util import HandError, clip


def _run_latest(ctx, args):
    d = config.get("datasources.netwatch.dir")
    if not d or not os.path.isdir(d):
        raise HandError(f"netwatch 数据目录不存在: {d}")
    files = sorted(glob.glob(os.path.join(d, "netwatch_*.jsonl")))
    if not files:
        raise HandError("未找到 netwatch_*.jsonl 数据文件")
    latest = files[-1]
    last = ""
    with open(latest, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if line:
                last = line
    if not last:
        return f"{os.path.basename(latest)} 为空"
    try:
        obj = json.loads(last)
    except Exception:  # noqa: BLE001
        return clip(f"{os.path.basename(latest)} 最后一行不是合法 JSON：{last}", 600)
    lines = [f"来源：{os.path.basename(latest)}（{dt.datetime.fromtimestamp(os.path.getmtime(latest)).strftime('%Y-%m-%d %H:%M:%S')} 更新）"]
    ts = obj.get("ts") or ""
    lines.append(f"采样时间(UTC)：{ts}")
    for site, v in obj.items():
        if site == "ts" or not isinstance(v, dict):
            continue
        if site == "qh":
            lines.append(f"qh：会话 {v.get('sessions')}，bt {v.get('bt')}，ipsecFail {v.get('ipsecFail')}")
            continue
        parts = []
        for k in ("health", "down", "rttAvg", "rttMax", "sessions"):
            if k in v:
                parts.append(f"{k}={v[k]}")
        extra = {k: val for k, val in v.items() if k not in ("health", "down", "rttAvg", "rttMax", "sessions")}
        if extra:
            parts.append("其他=" + json.dumps(extra, ensure_ascii=False)[:120])
        lines.append(f"{site}：" + "，".join(parts))
    return clip("\n".join(lines), 1600)


register_action({
    "id": "netwatch.latest", "label": "链路监控最新数据", "aliases": ["netwatch", "链路", "网络监控"],
    "hand": "netwatch", "kind": "read", "risk": "low", "min_scope": "all",
    "desc": "读取 netwatch 采集器最新一轮站点链路健康（健康状态/丢包/时延/会话数，只读）",
    "params": "无需参数", "run": _run_latest,
})
