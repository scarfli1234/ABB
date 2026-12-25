"""手：联邦（联网和其他机器的 ABB 互通）—— 问别的 ABB、看白名单。

- fed.ask：向白名单里的某个 peer 提问（出站）。只发问题文本，不发本地记忆/文件；返回对方回答摘要。
- fed.peers：看本机联邦状态与白名单（只读）。

护栏（程序层，不靠模型自觉）：
- 只能问 config.federation.peers 白名单里的名字；未登记直接拒；
- 联邦开关 config.federation.enabled 默认关；没开就拒；
- 只读：只有「问」，没有「让对方改东西」；
- 每次出站写审计。
"""
from .. import config, federation
from ..hands import register_action
from .util import HandError, parse_args, pick_any


def _run_ask(ctx, args):
    if not federation.enabled():
        raise HandError("联邦未开启：需要在 config.federation.enabled=true（并配 token/peers）")
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    peer = str(pick_any(d, "peer", "to", "对象", "问谁") or "").strip()
    q = str(pick_any(d, "question", "q", "问题", "问") or "").strip()
    ctx_txt = str(pick_any(d, "context", "背景") or "")
    if not peer:
        raise HandError('需要 peer（问哪个白名单对象），例如 {"peer":"peer1","question":"..."}')
    if not q:
        raise HandError("需要 question（要问什么问题）")
    r = federation.ask_peer(peer, q, context=ctx_txt, user=(ctx or {}).get("user"))
    if not r.get("ok"):
        raise HandError(f"问 {peer} 失败：{r.get('error') or '未知错误'}")
    return f"【{peer} 的回答】{r.get('answer') or '（空）'}"


def _run_peers(ctx, args):
    st = federation.status()
    lines = [f"联邦：{'开' if st.get('enabled') else '关'}；入站 token：{'已配' if st.get('has_token') else '未配'}",
             f"白名单对象（{st.get('count', 0)}）：" + ("、".join(f"{k}（{v}）" for k, v in st.get("peers", {}).items()) or "无")]
    return "\n".join(lines)


register_action({
    "id": "fed.ask", "label": "问其他 ABB（联邦）",
    "aliases": ["联邦", "问别的abb", "问 peer", "federation", "跨机问"],
    "hand": "federation", "kind": "read", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员·联邦开启时）向白名单里其他机器上的 ABB 提问：只发问题文本，不发本地记忆/文件；返回对方回答摘要。"
            "用于遇到本机没有的经验/知识时，问另一台环境的 ABB。",
    "params": 'how 用 JSON：{"peer":"peer1","question":"...","context":"可选背景"}',
    "run": _run_ask,
})
register_action({
    "id": "fed.peers", "label": "查看联邦状态与白名单",
    "aliases": ["联邦状态", "federation status", "队友"],
    "hand": "federation", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）查看本机联邦是否开启、入站 token 是否已配、白名单里有哪些 peer",
    "params": "无需参数", "run": _run_peers,
})

def _run_invite(ctx, args):
    """生成邀请码（本机作为被邀请方：别人拿码来配）。"""
    if not federation.enabled():
        raise HandError("联邦未开启：先 config.federation.enabled=true 并配 token")
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    note = str(pick_any(d, "note", "备注") or "")
    r = federation.make_invite(note=note)
    if not r.get("ok"):
        raise HandError(r.get("error") or "生成邀请码失败")
    return (f"邀请码（一次性，{r.get('ttl')} 秒内有效）：\n{r.get('code')}\n"
            "把这个码私下发给对方；对方在自己的 ABB 里「accept」这个码后就配对成功。")


def _run_accept(ctx, args):
    """用对方的邀请码完成配对（本机作为邀请方）。"""
    if not federation.enabled():
        raise HandError("联邦未开启：先 config.federation.enabled=true 并配 token")
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    code = str(pick_any(d, "code", "邀请码", "码") or "").strip()
    name = str(pick_any(d, "name", "名字", "peer") or "").strip()
    r = federation.accept_invite(code, peer_name=name)
    if not r.get("ok"):
        raise HandError(r.get("error") or "配对失败")
    return f"配对成功：已把 {r.get('peer')}（{r.get('url')}）加入联邦白名单，现在可以用 fed.ask 问它了。"


register_action({
    "id": "fed.invite", "label": "生成联邦邀请码",
    "aliases": ["邀请码", "联邦邀请", "federation invite", "生成邀请"],
    "hand": "federation", "kind": "read", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员·联邦开启时）生成一个一次性邀请码（含本机地址与入站 token）；私下发给对方后，对方用 fed.accept 配对即可互相问答。",
    "params": 'how 用 JSON：{"note":"给谁"} 或 空',
    "run": _run_invite,
})
register_action({
    "id": "fed.accept", "label": "用邀请码配对",
    "aliases": ["接受邀请", "配对", "federation accept", "填邀请码"],
    "hand": "federation", "kind": "read", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员·联邦开启时）输入对方生成的邀请码，解析出对方地址与 token 并写入本机白名单；配对后可用 fed.ask 问对方。",
    "params": 'how 用 JSON：{"code":"ABB1-...","name":"可选名字"}',
    "run": _run_accept,
})
