"""手：自主预算自调（self.limits 查看 / self.limits_set 调整轮次与上下文预算）。

换大上下文模型后，AOA 可以在程序硬上限（aoa/limits.py CAPS）内按任务复杂度临时提高/降低自己的预算
（轮次、每轮动作数、观察窗口、读取截断、历史条数等），写入 data/limits_override.json，重启保持；
reset 恢复 config.json 的 loop 基线。基线本身不在这里改（避免模型改坏 config）。
"""
from .. import limits
from . import register_action
from .util import HandError, parse_args


def _d(args):
    if isinstance(args, dict):
        d = {k: v for k, v in args.items() if k != "_raw"}
        if d:
            return d
    return parse_args(args)


def _user(ctx):
    return (ctx or {}).get("user") or {}


def _run_show(ctx, args):
    head = limits.describe()
    ov = limits.overrides()
    meta = limits.override_meta()
    tail = "\n当前覆盖：" + (f"{ov}（{meta.get('updated', '?')}，{meta.get('note', '') or '无备注'}）" if ov else "（无，正在用 config 基线）")
    return head + tail


def _parse_changes(v):
    if isinstance(v, str):
        import json
        try:
            v = json.loads(v)
        except Exception:  # noqa: BLE001
            raise HandError("set 需要 JSON 对象，如 {\"max_rounds\":36,\"read_clip_chars\":8000}") from None
    if not isinstance(v, dict) or not v:
        raise HandError("set 不能为空，如 {\"max_rounds\":36}")
    return v


def _preview_set(ctx, args):
    d = _d(args)
    if d.get("reset") in (True, "true", "1", 1):
        return ("恢复自主预算为 config 基线：删除 data/limits_override.json 覆盖层（不影响 config.json 与其他数据）。",
                "原覆盖值会丢失；需要时重新 self.limits_set 设置即可。")
    ch = _parse_changes(d.get("set") or d.get("limits") or d.get("changes") or {})
    return (f"临时调整 AOA 自己的自主预算（覆盖层 data/limits_override.json）：{ch}；"
            "只影响后续对话/群聊的判断循环参数，越界值会被夹到程序硬上限。",
            "可用 self.limits_set {\"reset\":true} 恢复 config 基线。")


def _run_set(ctx, args):
    d = _d(args)
    if d.get("reset") in (True, "true", "1", 1):
        out = limits.reset(by=str(_user(ctx).get("username") or "aoa"))
        eff = out["effective"]
        return ("已恢复 config 基线（删除覆盖层）。当前生效："
                + "；".join(f"{k}={eff.get(k)}" for k in limits.CAPS if k in eff))
    raw_ch = d.get("set") or d.get("limits") or d.get("changes")
    if raw_ch is None:
        # 允许扁平写法：self.limits_set {"max_rounds":36, "note":"..."}
        raw_ch = {k: v for k, v in d.items() if k in limits.CAPS}
        if not raw_ch:
            raise HandError("需要 set 对象或直接给可调键；可调键：" + "、".join(limits.CAPS.keys()))
    ch = _parse_changes(raw_ch)
    try:
        out = limits.set_limits(ch, note=d.get("note") or d.get("why") or "", by=str(_user(ctx).get("username") or "aoa"))
    except ValueError as e:
        raise HandError(str(e)) from None
    eff = out["effective"]
    lines = ["已调整自主预算（覆盖层已保存，立即对后续轮生效；重启保持）："]
    lines.append("- 本次应用：" + "；".join(f"{k}={v}" for k, v in out["applied"].items()))
    if out["clamped"]:
        lines.append("- 被夹到硬上限：" + "；".join(
            f"{k}: 要 {v['want']} → {v['got']}（上限 {v['cap']}，下限 {v['floor']}）" for k, v in out["clamped"].items()))
    lines.append("- 当前生效：" + "；".join(f"{k}={eff.get(k)}" for k in limits.CAPS if k in eff))
    lines.append("- 恢复基线：self.limits_set {\"reset\":true}")
    return "\n".join(lines)


register_action({
    "id": "self.limits", "label": "看自主预算", "aliases": ["自主预算", "我的预算", "轮次限制", "limits_show", "self_limits"],
    "hand": "limits", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "查看当前模型能力（上下文窗口/输出上限）与自己当前生效的自主预算（轮次/每轮动作/观察窗口/读取截断/历史条数）、基线、覆盖值与程序硬上限",
    "params": "无需参数", "run": _run_show,
})
register_action({
    "id": "self.limits_set", "label": "调自主预算", "aliases": ["调整预算", "放开轮次", "调轮次", "扩大上下文预算", "limits_set"],
    "hand": "limits", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "在程序硬上限内临时调整 AOA 自己的自主预算（写覆盖层 data/limits_override.json，重启保持；不动 config.json）："
            "max_rounds/conv_max_rounds/group_max_rounds/explore_rounds/resume_explore_rounds/max_stop_pushes/"
            "decision_max_tokens/obs_rounds/obs_max_chars/history_chars/history_turns/max_changes/max_reads/"
            "read_clip_chars/tool_clip_chars；任务复杂时可调高，简单任务可调低省 token；reset=true 恢复基线",
    "params": 'how 用 JSON：{"set":{"max_rounds":36,"read_clip_chars":8000},"note":"复杂改造多轮/多读"} 或 {"reset":true}',
    "preview": _preview_set, "run": _run_set,
})
