"""手：分层记忆自管理（AI 自己的记忆 p7_*.md —— 看、读、追加、改写、删除）。

- 读：memory.list / memory.read（任何已登录账号）
- 写：memory.append / memory.update / memory.forget（写前自动快照；管理员可改全部，普通账号仅自己的 p7_card_<账号>_*）
- p7_files.json 索引每次写后自动刷新；p7_model_*.md 按当前模型定位。
"""
import os
import time

from .. import config, guard, memory
from . import register_action
from .util import HandError, parse_args, pick_any


def _user(ctx):
    return (ctx or {}).get("user") or {}


def _is_admin(ctx):
    u = _user(ctx)
    return str(u.get("scope") or (ctx or {}).get("scope") or "self") == "all"


def _writable(ctx, name):
    if _is_admin(ctx):
        return True
    uname = memory.safe_obj(_user(ctx).get("username") or "")
    return bool(uname) and name.startswith(f"p7_card_{uname}_")


def _d(args):
    if isinstance(args, dict):
        d = {k: v for k, v in args.items() if k != "_raw"}
        if d:
            return d
    return parse_args(args)


def _name_of(d):
    name = str(pick_any(d, "name", "file", "文件", "记忆文件") or "").strip()
    if name:
        return name
    key = str(pick_any(d, "key", "type", "键", "对象") or "").strip()
    if key:
        name = memory.name_of_key(key)
        if name:
            return name
    return ""


def _run_list(ctx, args):
    idx = memory.index()
    files = idx.get("files", [])
    if not files:
        return "还没有记忆文件。"
    lines = [f"记忆文件 {len(files)} 个（目录 {memory.root()}）："]
    for e in files:
        lines.append(f"- {e['name']} [{e['type']}] {e.get('title', '')}（{e.get('bytes', 0)} B，更新 {e.get('updated', '')}）")
    return "\n".join(lines)


def _run_read(ctx, args):
    d = _d(args)
    name = _name_of(d)
    if not name:
        raise HandError('需要 name（如 "p7_map.md"）或 key（self/map/lessons/model/card:对象）')
    if name == "p7_files.json":
        return memory.index().__str__()[:4000]
    if not memory.valid_name(name):
        raise HandError(f"记忆文件不在白名单内: {name}")
    p = memory.path_of(name)
    if not os.path.isfile(p):
        raise HandError(f"记忆文件不存在: {name}")
    limit = 6000
    try:
        limit = max(800, min(60000, int(config.get("hands.files.max_read_chars") or 12000)))
    except Exception:  # noqa: BLE001
        pass
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    out = f"记忆 {name}（{len(text)} 字符）\n" + text[:limit]
    if len(text) > limit:
        out += f"\n…（已截断，仅前 {limit} 字符）"
    return out


def _run_append(ctx, args):
    d = _d(args)
    name = _name_of(d)
    text = pick_any(d, "text", "content", "内容", "文本", "append")
    if not name:
        raise HandError('需要 name（记忆文件名，如 "p7_card_admin_todo.md"）')
    if text is None or str(text).strip() == "":
        raise HandError("需要 text（要追加的内容）")
    if not _writable(ctx, name):
        raise HandError(f"当前账号只能修改自己的 p7_card_<账号>_* 记忆（{name} 需管理员）")
    r = memory.append(name, str(text), actor=_user(ctx).get("username", ""))
    if not r.get("ok"):
        raise HandError(r.get("error") or "追加失败")
    note = ""
    if r.get("deduped") or r.get("trimmed"):
        note = f"（程序已自动去重 {r.get('deduped', 0)} 条、淘汰旧条目 {r.get('trimmed', 0)} 条）"
    return f"已追加到 {name}（快照 {r.get('snapshot', '')}，可用快照回退）{note}。"


def _run_update(ctx, args):
    d = _d(args)
    name = _name_of(d)
    content = pick_any(d, "content", "text", "内容", "文本", "new")
    if not name:
        raise HandError('需要 name（记忆文件名）')
    if content is None:
        raise HandError("需要 content（完整新内容）")
    if not memory.valid_name(name) or name == "p7_files.json":
        raise HandError(f"记忆文件不在白名单内: {name}")
    if not _writable(ctx, name):
        raise HandError(f"当前账号只能修改自己的 p7_card_<账号>_* 记忆（{name} 需管理员）")
    p = memory.path_of(name)
    snapshot = ""
    if os.path.isfile(p):
        snapshot = guard.snapshot_file(p)
    text, dup, cut = memory.compact_text(name, str(content))
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    memory.refresh_index()
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    note = f"，程序自动去重 {dup} 条、淘汰旧条目 {cut} 条" if (dup or cut) else ""
    return f"已更新 {name}（{len(text)} 字符，{stamp}{note}）" + (f"，写前快照 {snapshot}" if snapshot else "（新建）")


def _run_forget(ctx, args):
    d = _d(args)
    name = _name_of(d)
    if not name:
        raise HandError('需要 name（要删除的记忆文件名）')
    if not _writable(ctx, name):
        raise HandError(f"当前账号只能删除自己的 p7_card_<账号>_* 记忆（{name} 需管理员）")
    if name in ("p7_self.md", "p7_map.md", "p7_global_lessons.md", "p7_card_33_card.md"):
        raise HandError(f"{name} 是基础记忆，不允许删除（可用 memory.update 修改内容）")
    if not memory.valid_name(name) or name == "p7_files.json":
        raise HandError(f"记忆文件不在白名单内: {name}")
    p = memory.path_of(name)
    if not os.path.isfile(p):
        raise HandError(f"记忆文件不存在: {name}")
    sid = guard.snapshot_file(p)
    os.remove(p)
    memory.refresh_index()
    return f"已删除 {name}（删除前快照 {sid}，如需恢复可换成文本再 memory.update 写回）。"


def _run_health(ctx, args):
    h = memory.health()
    lines = [memory.health_text(limit=20)]
    over = [f for f in h["files"] if f["issues"]]
    if over:
        lines.append("有提示的卡片：" + "、".join(f"{f['name']}({f['chars']}字/{f['entries']}条)" for f in over[:12]))
    lines.append("最大 5 张卡：" + "、".join(f"{f['name']} {f['chars']}字" for f in h["files"][:5]))
    return "\n".join(lines)


def _preview_mem(ctx, args):
    d = _d(args)
    name = _name_of(d) or "(未指定)"
    return (f"修改分层记忆文件：{name}\n影响面：仅 AI 自己的 p7 记忆与索引 p7_files.json；写前快照可回退。",
            "写前快照保留原内容；可在对话里用 memory.update 写回。")


register_action({
    "id": "memory.health", "label": "记忆体检", "aliases": ["记忆体检", "记忆自查", "检查记忆", "memory_health"],
    "hand": "selfmem", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "（只读，程序只提示不改内容）检查自己的 p7 记忆卡片：体积/条目数是否接近或超过上限、是否有过长条目、是否缺日期来源；提示后由你自己决定怎么合并精简（memory.update）",
    "params": "无需参数", "run": _run_health,
})
register_action({
    "id": "memory.list", "label": "列记忆文件", "aliases": ["列记忆", "记忆清单", "我的记忆", "memory_files"],
    "hand": "selfmem", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "列出 AI 自己的分层记忆文件（p7_*.md：self/map/lessons/model/card）及标题、大小、更新时间",
    "params": "无需参数", "run": _run_list,
})
register_action({
    "id": "memory.read", "label": "读记忆文件", "aliases": ["读记忆", "看记忆", "查记忆", "recall_self"],
    "hand": "selfmem", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "读取一条分层记忆（自己的 p7_*.md；可按 name 或 key=self/map/lessons/model/card:<对象>）",
    "params": 'how 用 JSON：{"name":"p7_map.md"} 或 {"key":"self"}', "run": _run_read,
})
register_action({
    "id": "memory.append", "label": "追加记忆", "aliases": ["记一条", "追加记忆", "写记忆", "记到记忆里"],
    "hand": "selfmem", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "向分层记忆追加一条（写前快照）；管理员可写全部 p7_*.md，普通账号仅自己的 p7_card_<账号>_*；只记已验证的事实/可复用经验",
    "params": 'how 用 JSON：{"name":"p7_card_alice_todo.md","text":"下次检查备份"}', "preview": _preview_mem, "run": _run_append,
})
register_action({
    "id": "memory.update", "label": "改写记忆文件", "aliases": ["更新记忆", "改记忆", "重写记忆"],
    "hand": "selfmem", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "整文件改写一条分层记忆（写前快照；管理员可改全部，普通账号仅自己的 p7_card_<账号>_*）",
    "params": 'how 用 JSON：{"name":"p7_card_alice_card.md","content":"# 对象...\n..."}', "preview": _preview_mem, "run": _run_update,
})
register_action({
    "id": "memory.forget", "label": "删除记忆文件", "aliases": ["忘掉", "删除记忆", "清掉记忆"],
    "hand": "selfmem", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "删除一条分层记忆文件（删除前快照；基础文件 self/map/global_lessons/33card 不允许删，可 update）",
    "params": 'how 用 JSON：{"name":"p7_card_old_todo.md"}', "preview": _preview_mem, "run": _run_forget,
})
