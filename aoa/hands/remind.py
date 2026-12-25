"""手：个人定时提醒（remind.add / remind.list / remind.cancel）。

到点由 aoa.reminders 后台线程写一条站内通知（顶栏铃铛）；只能操作自己的提醒。
"""
from .. import reminders
from . import register_action
from .util import HandError, clip, parse_args, pick_any


def _d(args):
    return parse_args(args) if not isinstance(args, dict) else dict(args)


def _user(ctx):
    return (ctx or {}).get("user") or {}


def _run_add(ctx, args):
    uname = _user(ctx).get("username") or ""
    if not uname:
        raise HandError("未识别当前账号")
    d = _d(args)
    text = str(pick_any(d, "text", "content", "内容", "提醒", "事") or "").strip()
    when = str(pick_any(d, "when", "time", "at", "时间", "何时") or "").strip()
    if not text:
        raise HandError('需要 text（提醒内容），例如 {"text":"交周报","when":"今天17:30"}')
    if not when:
        raise HandError('需要 when（提醒时间），例如 "30分钟后" / "今天17:30" / "明天9点"')
    repeat = str(pick_any(d, "repeat", "重复") or "").strip()
    if repeat in ("每天", "每日", "daily", "day"):
        repeat = "daily"
    try:
        r = reminders.add(uname, text, when, repeat=repeat)
    except ValueError as e:
        raise HandError(str(e)) from None
    tail = "（每天重复）" if r.get("repeat") == "daily" else ""
    return f"已设好提醒 #{r['id']}：{r['due']} {tail}提醒你「{r['text']}」。到点会在顶栏「通知」里提醒你；取消说一声即可。"


def _run_list(ctx, args):
    uname = _user(ctx).get("username") or ""
    rows = reminders.list_for(uname, include_done=False)
    if not rows:
        return "现在没有待触发的提醒。"
    lines = [f"你还有 {len(rows)} 条待触发提醒："]
    for r in rows:
        lines.append(f"- #{r['id']} {r['due']}（{'每天' if r['repeat'] == 'daily' else '一次'}） {r['text']}")
    return clip("\n".join(lines), 3000)


def _run_cancel(ctx, args):
    uname = _user(ctx).get("username") or ""
    d = _d(args)
    rid = pick_any(d, "id", "编号", "序号")
    if rid is None:
        raise HandError("需要 id（要取消的提醒编号，可先 remind.list 看一下）")
    try:
        rid = int(float(rid))
    except (TypeError, ValueError):
        raise HandError("id 需要是数字") from None
    r = reminders.cancel(uname, rid)
    if not r.get("ok"):
        raise HandError(f"没有找到你的待触发提醒 #{rid}（可能已触发或已取消）")
    return f"已取消提醒 #{rid}。"


register_action({
    "id": "remind.add", "label": "给自己设一个定时提醒", "aliases": ["提醒我", "设提醒", "定时提醒", "到点提醒", "remind"],
    "hand": "remind", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "给当前账号设一个到点提醒（站内通知）：员工说「下午5点提醒我交周报」「30分钟后提醒我回电话」「每天9点提醒我看看审批单」时调用。"
            "when 可直接填员工原话（支持：N分钟后 / N小时后 / 今天17:30 / 下午5点 / 明天9点 / 12月26日 09:00；带「每天」为每日重复）；"
            "只能设自己的提醒。",
    "params": 'how 用 JSON：{"text":"交周报","when":"今天17:30"} 或 {"text":"看看审批单","when":"每天9点","repeat":"daily"}',
    "run": _run_add,
})

register_action({
    "id": "remind.list", "label": "查看我的待触发提醒", "aliases": ["我的提醒", "提醒列表", "有哪些提醒"],
    "hand": "remind", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "列出当前账号还没触发的定时提醒（编号、时间、内容）", "params": "无需参数", "run": _run_list,
})

register_action({
    "id": "remind.cancel", "label": "取消我的一个提醒", "aliases": ["取消提醒", "删掉提醒", "不要提醒了"],
    "hand": "remind", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "取消当前账号的一条待触发提醒（需要先 remind.list 拿编号）", "params": 'how 用 JSON：{"id":3}',
    "run": _run_cancel,
})
