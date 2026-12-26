# -*- coding: utf-8 -*-
"""手：向上用户提问（ask.user）——把「要问用户一句」变成结构化选项框，而不是聊天气泡里的一段文字。

场景：信息不全、有多个可选方案、需要用户拍板时，模型调用本动作，前端会渲染成一个独立的小框卡片：
标题 + 问题 + 2~6 个可点选项（横向/纵向按钮）+ 自由输入框；用户点一个就等于选了它并把答案发给你。

设计取舍：
- 只是「问」，不改任何东西 → kind=read、risk=low，所有账号可用（不卡审批）。
- 选项数 ≤ 6、问题文字 ≤ 120 字，避免把一整段话塞进选项里。
- 用户可**取消**（答「取消/不用问了」）；可只给一个输入框（不给 options）让用户自由答。
- 选项框是 一问 = 一条答案：选了之后本轮结束，模型下一轮拿到「用户选了 X」再动手。
"""
from . import register_action
from .util import HandError, parse_args, pick_any


def _run_ask(ctx, args):
    d = parse_args(args)
    q = str(pick_any(d, "question", "q", "prompt", "问题", "问", "内容") or "").strip()
    if not q:
        raise HandError('ask.user 需要 question（要问用户的问题），例如 {"question":"要哪种风格？","options":["简洁","花哨"]}')
    title = str(pick_any(d, "title", "标题", "name") or "").strip()
    opts_raw = pick_any(d, "options", "choices", "items", "选项", "可选", "options_list") or []
    if isinstance(opts_raw, str):
        opts_raw = [x.strip() for x in opts_raw.split("\n") if x.strip()]
    if not isinstance(opts_raw, list):
        opts_raw = []
    opts = []
    for o in opts_raw:
        if isinstance(o, dict):
            o = pick_any(o, "label", "text", "name", "value", "title", "文本", "文案") or ""
        s = str(o or "").strip()
        if s and s not in opts:
            opts.append(s[:40])
        if len(opts) >= 6:
            break
    allow_free = str(pick_any(d, "allow_free", "free", "自由输入", "自己填") or "1").strip().lower() not in ("0", "false", "off", "否", "不要")
    # 结果文本会被当作「动作返回」回传给模型（下一轮）
    parts = ["已向用户提问" + (f"「{q[:80]}」" if q else "")]
    if opts:
        parts.append("给出的选项：" + " / ".join(opts))
    parts.append("（用户在页面上会看到一个独立的小框：可点选项" + ("、也可自由输入" if allow_free else "") + "）")
    return "；".join(parts)


register_action({
    "id": "ask.user", "label": "向用户提问（弹选项小框）",
    "aliases": ["问用户", "询问用户", "问一下", "让用户选", "选项框", "ask_user", "ask.user", "clarify"],
    "hand": "ask", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "（所有人可用）信息不全/需要用户拍板时用：把问题做成独立的小框（标题+问题+2~6 个可点选项+可自由输入），"
            "用户点一个选项就把答案发回给你，下一轮你拿到「用户在选项框里选了 X」再继续。"
            "比在 answer 里写一段问句更好用：用户一眼能点。",
    "params": 'how 用 JSON：{"question":"要问什么","title":"可选标题","options":["选项1","选项2"],"allow_free":true}',
    "run": _run_ask,
})
