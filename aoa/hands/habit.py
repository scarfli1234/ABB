"""手：用户习惯（habit.get / habit.set / habit.forget）——「这个用户怎么说话、怎么做事」。

三层内容（都记在 p7_kb_habit_<账号>.md，按账号分开，只给本人与 AOA 可见）：
- 语言习惯：用户怎么说（说 A 实际指 B，或常用的叫法）——系统按他的叫法理解、按他的叫法回话
- 交互习惯：用户想要什么交互（要不要确认、要不要看过程、要不要纠错）
- 做事习惯：用户怎么做事（先列清单再动手、只要结论等）——帮助方式配合他

原则：这是「用着长出来」的记录，不预置任何默认；用户说了/纠正了才写。
"""
from .. import guard, memory, prefs
from . import register_action
from .util import HandError, clip, parse_args, pick_any

HABIT_PREFIX = "p7_kb_habit_"

# 三类习惯的中文名（供返回文案用）
KINDS = {"lang": "语言习惯", "interact": "交互习惯", "work": "做事习惯"}


def _d(args):
    return parse_args(args) if not isinstance(args, dict) else dict(args)


def _user(ctx):
    return (ctx or {}).get("user") or {}


def _name(username):
    return HABIT_PREFIX + memory.safe_obj(username) + ".md"


def _get_text(username):
    if not username:
        return ""
    try:
        return prefs.get(username) and ""  # noqa: B015  (prefs 不是这份文件)
    except Exception:  # noqa: BLE001
        return ""


def get_habit(username):
    """读该账号的用户习惯文件正文（没有就空串）。"""
    if not username:
        return ""
    nm = _name(username)
    try:
        p = memory.path_of(nm)
    except ValueError:
        return ""
    import os
    if not os.path.isfile(p):
        return ""
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            raw = f.read()
    except OSError:
        return ""
    lines = raw.replace("\r\n", "\n").split("\n")
    body = []
    for ln in lines:
        if not body and (ln.startswith("#") or ln.startswith(">")):
            continue
        body.append(ln)
    return "\n".join(body).strip()


def set_habit(username, text, kind=""):
    """追加/更新一条用户习惯（整份文件 ≤ 3000 字，写前快照可回滚）。"""
    if not username:
        return {"ok": False, "error": "未识别账号"}
    t = str(text or "").replace("\r\n", "\n").strip()[:800]
    if not t:
        return {"ok": False, "error": "内容为空"}
    nm = _name(username)
    p = memory.path_of(nm)
    import os
    snap = guard.snapshot_file(p) if os.path.isfile(p) else ""
    old = get_habit(username)
    tag = f"[{KINDS.get(kind, kind)}] " if kind else ""
    new_body = (old + ("\n" if old else "") + f"- {tag}{t}")
    new_body = new_body[-3000:]
    header = f"# 我的习惯 · {memory.safe_obj(username)}\n> 这个用户怎么说话、怎么做事（按他的习惯来，不是纠正他）。\n\n"
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(header + new_body + "\n")
    try:
        memory.refresh_index()
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "name": nm, "chars": len(new_body), "snapshot": snap}


def forget_habit(username, text=""):
    """删一条用户习惯（text 是关键词；空=全清）。"""
    if not username:
        return {"ok": False, "error": "未识别账号"}
    nm = _name(username)
    import os
    p = memory.path_of(nm)
    if not os.path.isfile(p):
        return {"ok": True, "removed": 0}
    snap = guard.snapshot_file(p)
    old = get_habit(username)
    if not text:
        try:
            os.remove(p)
        except OSError:
            return {"ok": False, "error": "删除失败"}
        try:
            memory.refresh_index()
        except Exception:  # noqa: BLE001
            pass
        return {"ok": True, "removed": len([l for l in old.split("\n") if l.startswith("- ")]) or 1, "snapshot": snap}
    keep, gone = [], 0
    for ln in old.split("\n"):
        if text in ln:
            gone += 1
        else:
            keep.append(ln)
    new_body = "\n".join(keep).strip()[-3000:]
    header = f"# 我的习惯 · {memory.safe_obj(username)}\n> 这个用户怎么说话、怎么做事（按他的习惯来，不是纠正他）。\n\n"
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(header + (new_body + "\n" if new_body else ""))
    try:
        memory.refresh_index()
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "removed": gone, "snapshot": snap}


# ---------------------------------------------------------------- 动作

def _run_get(ctx, args):
    t = get_habit(_user(ctx).get("username") or "")
    return ("这个用户的习惯（当前记录）：\n" + clip(t, 3000)) if t else "这个用户还没有习惯记录。"


def _run_review(ctx, args):
    """看后台自省产出的习惯/适配建议（不自动改任何东西）。"""
    uname = _user(ctx).get("username") or ""
    try:
        from .. import habit_review
        hr = habit_review.latest(uname)
    except Exception:  # noqa: BLE001
        hr = None
    if not hr:
        return "还没有习惯自省记录（后台空闲时会自动跑）。"
    lines = [f"习惯自省（{hr.get('generated_at')}）：{hr.get('note') or ''}"]
    for h in (hr.get("habits") or [])[:8]:
        lines.append(f"- 习惯[{h.get('kind') or ''}] {h.get('text') or ''}")
    for s in (hr.get("suggestions") or [])[:8]:
        lines.append(f"- 建议：{s.get('what') or ''}" + (f"（{s.get('why')}）" if s.get("why") else ""))
    return clip("\n".join(lines), 3000)


def _run_set(ctx, args):
    uname = _user(ctx).get("username") or ""
    if not uname:
        raise HandError("未识别当前账号")
    d = _d(args)
    text = pick_any(d, "text", "content", "习惯", "内容", "habit")
    if not text or not str(text).strip():
        raise HandError('需要 text（要记的用户习惯），例如 {"text":"他说「标签页」时指群聊共享页签","kind":"lang"}')
    kind = str(pick_any(d, "kind", "type", "类别") or "").strip().lower()
    if kind in ("语言", "language"): kind = "lang"
    if kind in ("交互", "interaction", "interact"): kind = "interact"
    if kind in ("做事", "work", "way"): kind = "work"
    if kind not in KINDS:
        kind = ""
    r = set_habit(uname, str(text), kind)
    if not r.get("ok"):
        raise HandError(r.get("error") or "保存失败")
    return f"已记下这条习惯（{r.get('chars')} 字）：{str(text).strip()[:80]}"


def _run_forget(ctx, args):
    uname = _user(ctx).get("username") or ""
    d = _d(args)
    text = str(pick_any(d, "text", "content", "关键词", "habit") or "").strip()
    r = forget_habit(uname, text)
    if not r.get("ok"):
        raise HandError(r.get("error") or "删除失败")
    if r.get("removed", 0) == 0:
        return "没有找到要删的习惯记录。"
    return f"已删除 {r.get('removed')} 条习惯记录。"


register_action({
    "id": "habit.get", "label": "查看这个用户的习惯", "aliases": ["用户习惯", "他的习惯", "看看习惯"],
    "hand": "habit", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "查看当前账号自己的语言/交互/做事习惯记录（他说一个词实际指什么、他喜欢怎么交互、他做事的方式）",
    "params": "无需参数", "run": _run_get,
})

register_action({
    "id": "habit.set", "label": "记下一条用户习惯", "aliases": ["记住他的习惯", "记录用户习惯", "记个习惯"],
    "hand": "habit", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "记下当前账号的一条用户习惯（只写本人）。用户纠正你的一次理解（如「我说的标签页是群聊那个」）、"
            "或说出他的做事/交互方式时调用。kind 可用 lang（语言习惯：怎么说）、interact（交互习惯：要不要确认/纠错）、"
            "work（做事习惯：怎么做事）。",
    "params": 'how 用 JSON：{"text":"他说「标签页」时指群聊共享页签","kind":"lang"}',
    "run": _run_set,
})

register_action({
    "id": "habit.forget", "label": "删除一条用户习惯", "aliases": ["删掉习惯", "忘掉这个习惯"],
    "hand": "habit", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "删除当前账号的习惯记录（给 text 关键词删那条；不传给就全清）",
    "params": 'how 用 JSON：{"text":"标签页"} 或 {} 全清', "run": _run_forget,
})

register_action({
    "id": "habit.review", "label": "看习惯自省建议", "aliases": ["习惯建议", "习惯自省", "适配建议"],
    "hand": "habit", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "看后台按这个用户的使用痕迹总结出的习惯与适配建议（只读；采纳后再用 habit.set / page.* 去改）",
    "params": "无需参数", "run": _run_review,
})
