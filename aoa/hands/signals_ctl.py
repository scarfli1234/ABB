"""手：探针巡检配置（signals.status 查看 / signals.set 修改开关、间隔、阈值）。

真正生效点：aoa/signals.py::scan() 每次巡检实时读取 config.json 的 hands.signals；
后台线程每轮重新读 enabled / interval_sec，所以 signals.set 后无需重启。
"""
import json
import os
import time

from .. import config, guard
from . import register_action
from .util import HandError, parse_args, pick_any

_ALLOWED = {
    "enabled": "bool",
    "interval_sec": "int",
    "disk_warn_pct": "float",
    "mem_avail_warn_pct": "float",
    "load_warn_factor": "float",
}
_RANGES = {"interval_sec": (10, 3600), "disk_warn_pct": (1, 100), "mem_avail_warn_pct": (0.5, 100), "load_warn_factor": (0.1, 50)}


def _d(args):
    if isinstance(args, dict):
        d = {k: v for k, v in args.items() if k != "_raw"}
        if d:
            return d
    return parse_args(args)


def _cfg_now():
    return dict(config.get("hands.signals") or {})


def _run_status(ctx, args):
    c = _cfg_now()
    lines = ["探针配置（hands.signals，实时生效）："]
    for k in ("enabled", "interval_sec", "disk_warn_pct", "mem_avail_warn_pct", "load_warn_factor"):
        lines.append(f"- {k} = {c.get(k, '(默认)' if k != 'enabled' else True)}")
    lines.append(f"- 最近扫描状态：{'已启用' if c.get('enabled', True) is not False else '已禁用（scan 直接跳过）'}")
    return "\n".join(lines)


def _b(v):
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("1", "true", "yes", "on", "是", "开", "启用", "开启"):
        return True
    if s in ("0", "false", "no", "off", "否", "关", "停用", "禁用", "关闭"):
        return False
    raise HandError(f"enabled 需要 true/false，收到 {v!r}")


def _run_set(ctx, args):
    d = _d(args)
    unknown = [k for k in d if k not in _ALLOWED and not str(k).startswith("_")]
    if unknown:
        raise HandError(f"不支持的配置键：{', '.join(map(str, unknown))}（允许：{', '.join(_ALLOWED)}）")
    patch = {}
    for k, typ in _ALLOWED.items():
        if k in d and str(d.get(k)).strip() != "":
            v = d[k]
            try:
                if typ == "bool":
                    patch[k] = _b(v)
                elif typ == "int":
                    patch[k] = int(float(v))
                else:
                    patch[k] = float(v)
            except HandError:
                raise
            except Exception:  # noqa: BLE001
                raise HandError(f"{k} 需要数字，收到 {v!r}") from None
            if k in _RANGES:
                lo, hi = _RANGES[k]
                if not (lo <= patch[k] <= hi):
                    raise HandError(f"{k}={patch[k]} 超出允许范围 [{lo}, {hi}]")
    if not patch:
        raise HandError('需要至少一个参数：{"enabled":false} / {"interval_sec":120} / {"disk_warn_pct":90} / {"mem_avail_warn_pct":8} / {"load_warn_factor":2}')
    p = config.path()
    with open(p, "r", encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict):
        raise HandError("config.json 结构异常（不是对象），拒绝修改")
    hands = raw.setdefault("hands", {})
    sig = hands.setdefault("signals", {})
    old = {k: sig.get(k, "(默认)") for k in patch}
    sig.update(patch)
    sid = guard.snapshot_file(p)
    tmp = p + ".aoa_tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, p)
    config.load(force=True)
    changes = "，".join(f"{k}: {old[k]} → {patch[k]}" for k in patch)
    return (f"已更新探针配置：{changes}（{time.strftime('%Y-%m-%d %H:%M:%S')}，写前快照 {sid}）。"
            + ("探针后台线程下一轮会按新配置执行，scan 已实时跳过；无需重启。" if "enabled" in patch
               else "巡检间隔/阈值每轮实时读取，无需重启。"))


register_action({
    "id": "signals.status", "label": "查看探针配置", "aliases": ["探针状态", "巡检配置", "signals", "告警配置"],
    "hand": "signals_ctl", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "查看自建探针配置（是否启用、巡检间隔、磁盘/内存/负载阈值）与启用状态",
    "params": "无需参数", "run": _run_status,
})
register_action({
    "id": "signals.set", "label": "修改探针配置（开关/间隔/阈值）", "aliases": ["关探针", "停探针", "设置探针", "关告警探针", "改阈值"],
    "hand": "signals_ctl", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）修改 config.json 的 hands.signals：enabled=true/false（彻底开关探针巡检）、interval_sec、disk_warn_pct、mem_avail_warn_pct、load_warn_factor；写前快照，改完即时生效无需重启",
    "params": 'how 用 JSON：{"enabled":false} 或 {"interval_sec":120,"disk_warn_pct":90}；实际生效键由程序校验（未知键拒绝）',
    "run": _run_set,
})
