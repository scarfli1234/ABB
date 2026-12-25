"""手：技能槽（可变化的基础技能）——改名与查看。

- skill.rename：把某个技能槽的显示名改成任意叫法（confirm→会签、chat_group→讨论室、audit→复盘…）。
  改的是显示名（features.skill_names），机制不变；可在环境确定后按场景重新命名。
- skill.list：看当前所有技能槽的名字与机制。
"""
from .. import config, store
from . import register_action
from .util import HandError, parse_args, pick_any

DEFAULT_SLOTS = {
    "confirm": {"label": "确认单", "mech": "提案→确认→执行（状态机）", "can": "审批/会签/公示/投票/通知"},
    "audit": {"label": "记录", "mech": "操作记录", "can": "审计/回溯/复盘/账单"},
    "memory": {"label": "记忆", "mech": "分层记忆文件", "can": "知识库/成长档案/客户档案"},
    "chat_group": {"label": "群聊", "mech": "多方会话", "can": "讨论室/会诊/家校群/跨团队协作"},
    "share_page": {"label": "共享页", "mech": "页面/看板/自研小工具", "can": "部门看板/值班台/公开主页"},
    "notify": {"label": "通知", "mech": "站内/外发提醒", "can": "公告/催办/推送"},
    "federation": {"label": "联邦", "mech": "跨机问答配对(邀请码)", "can": "团队互帮/专家咨询"},
}


def _names():
    return dict((config.get("features") or {}).get("skill_names") or {})


def _run_rename(ctx, args):
    u = (ctx or {}).get("user") or {}
    if str(u.get("scope") or (ctx or {}).get("scope") or "") != "all":
        raise HandError("仅管理员/所有者可改技能名")
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    key = str(pick_any(d, "key", "slot", "id", "技能", "键") or "").strip()
    new = str(pick_any(d, "name", "label", "new_name", "title", "名字", "新名字", "显示名") or "").strip()[:20]
    if not key:
        raise HandError('需要 key（技能键，如 confirm/audit/memory/chat_group/share_page/notify/federation），例如 {"key":"confirm","name":"会签"}')
    if key not in DEFAULT_SLOTS:
        raise HandError(f"未知技能键：{key}（可用：{', '.join(DEFAULT_SLOTS)}）")
    cur = _names()
    if new:
        cur[key] = new
    else:
        cur.pop(key, None)
    cp = config.path()
    import json as _json
    with open(cp, "r", encoding="utf-8") as f:
        raw = _json.load(f)
    raw.setdefault("features", {})["skill_names"] = cur
    with open(cp, "w", encoding="utf-8") as f:
        _json.dump(raw, f, ensure_ascii=False, indent=1)
    config.load(force=True)
    slot = DEFAULT_SLOTS[key]
    head = (f"技能「{slot['label']}」的显示名已改为「{new}」。" if new else f"技能「{slot['label']}」已恢复默认显示名。")
    return head + f"机制不变：{slot['mech']}（可变成：{slot['can']}）。改的是叫法，不是能力。"


def _preview_rename(ctx, args):
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    key = str(pick_any(d, "key", "slot", "id", "技能", "键") or "")
    new = str(pick_any(d, "name", "label", "new_name", "title", "名字", "新名字", "显示名") or "")
    slot = DEFAULT_SLOTS.get(key, {})
    return (f"把技能「{slot.get('label', key)}」的显示名改成「{new or '（恢复默认）'}」",
            "只改 config.features.skill_names 的显示名；机制不变；改回默认用空 name 即可")


register_action({
    "id": "skill.rename", "label": "技能改名（技能槽显示名）",
    "aliases": ["改名技能", "技能改名", "skill_rename", "把确认单改叫", "改技能名"],
    "hand": "skills", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "把某个技能槽的显示名改成任意叫法（如 confirm→会签、chat_group→讨论室、audit→复盘、memory→档案）。"
            "机制不变只换叫法；环境确定了（公司/医院/学校/家庭）可以按场景重新命名。",
    "params": 'how 用 JSON：{"key":"confirm","name":"会签"}；恢复默认用 {"key":"confirm","name":""}',
    "preview": _preview_rename, "run": _run_rename,
})
register_action({
    "id": "skill.list", "label": "查看技能槽",
    "aliases": ["技能列表", "技能槽", "skill_list"],
    "hand": "skills", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "查看全部技能槽（记议/留痕/记忆/共议/共享页/通知/联邦）的当前显示名、机制与可变成什么",
    "params": "无需参数",
    "run": lambda ctx, args: "\n".join(
        f"- {k}：{_names().get(k, v['label'])}（默认 {v['label']}）｜机制：{v['mech']}｜可变成：{v['can']}"
        for k, v in DEFAULT_SLOTS.items()),
})
