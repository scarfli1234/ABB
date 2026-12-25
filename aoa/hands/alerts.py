"""手：告警信号（自建探针写入的未关闭信号：查看 / 手动关闭）。"""
from .. import config, store
from . import register_action
from .util import HandError, parse_args, pick_any


def _run_list(ctx, args):
    sigs = store.signals_open()
    cfg = config.get("hands.signals") or {}
    on = cfg.get("enabled", True) is not False
    head = f"探针：{'运行中' if on else '已禁用（signals.set enabled=true 恢复）'}，每 {max(20, int(cfg.get('interval_sec', 90)))} 秒巡检。"
    if not sigs:
        return "当前没有未关闭的告警信号。" + head
    lines = [f"当前未关闭告警 {len(sigs)} 条：" + head]
    for s in sigs[:12]:
        lines.append(f"- [{s['severity']}] {s['title']}（{s['kind']}，命中 {s['hits']} 次，最近 {s['last_ts']}）：{(s.get('detail') or '')[:120]}")
    return "\n".join(lines)


def _d(args):
    if isinstance(args, dict):
        d = {k: v for k, v in args.items() if k != "_raw"}
        if d:
            return d
    return parse_args(args)


def _run_close(ctx, args):
    d = _d(args)
    close_all = str(pick_any(d, "all", "全部", "所有") or "").strip().lower() in ("1", "true", "yes", "是", "all", "全部", "全部关闭")
    kind = str(pick_any(d, "kind", "type", "signal", "类型", "信号") or "").strip()
    kinds = pick_any(d, "kinds", "types", "kind_list", "列表")
    if isinstance(kinds, str):
        kinds = [x.strip() for x in kinds.replace("，", ",").split(",") if x.strip()]
    opened = store.signals_open()
    if not opened:
        return "当前没有未关闭的告警信号，无需关闭。"
    if close_all:
        targets = [s["kind"] for s in opened]
    elif kind:
        targets = [kind] if any(s["kind"] == kind for s in opened) else []
        if not targets:
            raise HandError(f"没有未关闭的告警 kind={kind}；现有：{', '.join(s['kind'] for s in opened[:12])}")
    elif isinstance(kinds, list) and kinds:
        targets = [s["kind"] for s in opened if s["kind"] in kinds]
        if not targets:
            raise HandError("kinds 里没有匹配的未关闭告警")
    else:
        raise HandError('需要指定关闭哪条：{"kind":"disk:/"} 或 {"all":true}（先 alerts.list 看现有）')
    for k in targets:
        store.signal_close(k, "手动关闭（alerts.close）")
    return (f"已关闭 {len(targets)} 条告警信号：{', '.join(targets[:12])}"
            + ("…" if len(targets) > 12 else "")
            + "。注意：探针仍按阈值巡检，条件未恢复时下次扫描会再次生成；若要彻底停用探针请用 signals.set {\"enabled\":false}。")


register_action({
    "id": "alerts.list", "label": "当前告警", "aliases": ["alerts", "告警", "信号", "alerts.open"],
    "hand": "alerts", "kind": "read", "risk": "low", "min_scope": "dept",
    "desc": "查看探针产生、尚未关闭的告警信号（只读；同时显示探针是否启用/巡检间隔）",
    "params": "无需参数", "run": _run_list,
})
register_action({
    "id": "alerts.close", "label": "关闭告警信号", "aliases": ["关告警", "关闭告警", "消告警", "ack告警", "alerts.ack"],
    "hand": "alerts", "kind": "write", "risk": "medium", "min_scope": "dept",
    "desc": "手动关闭未关闭的告警信号（按 kind 或 all=true）；只是把信号标记关闭，探针条件未恢复会再次生成；彻底停探针用 signals.set",
    "params": 'how 用 JSON：{"kind":"disk:/"} 或 {"all":true}；先 alerts.list 查看现有 kind', "run": _run_close,
})
