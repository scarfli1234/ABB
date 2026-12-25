"""手：确认/审批对接（查看本人 / 当前页面范围内的确认单；发起与处理由状态机负责）。个人环境叫确认单，公司环境叫审批单。"""
from .. import store, tickets
from . import register_action


def _run_list(ctx, args):
    user = ctx.get("user") or {}
    page = ctx.get("page") or "personal"
    ts = store.ticket_list(user, page, limit=10)
    if not ts:
        return f"当前页面范围内没有{tickets.noun()}。"
    lines = [f"{tickets.noun()}（{len(ts)} 张）："]
    for t in ts:
        who = f"发起人 {t.get('requester_name') or t.get('requester')}"
        lines.append(
            f"#{t['id']} [{t['status']}] {t['title']}（动作 {t['action']}，风险 {t['risk']}，{who}，{t['ts']}）"
            + (f" 审批人 {t.get('approver_name')}" if t.get("approver_name") else "")
        )
    return "\n".join(lines)


register_action({
    "id": "approvals.list", "label": "查看确认单", "aliases": ["approvals", "审批单", "确认单", "审批"],
    "hand": "approvals", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "查看当前页面可见的确认单与状态（只读；个人环境叫确认单，公司环境叫审批单；发起/通过与拒绝走状态机）",
    "params": "无需参数", "run": _run_list,
})
