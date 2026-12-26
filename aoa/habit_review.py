"""用户习惯自省（habit_review）：后台按用户的使用痕迹，总结他的习惯与适配建议。

做什么：
- 读该用户的近期审计（他调过哪些动作、有没有失败/被拦）、对话摘要、已有的习惯记忆；
- 让模型总结出：
    · 语言/交互/做事习惯（可以加进 p7_kb_habit_<账号>.md 的）
    · 适配建议（可以改的页面/可以加的功能/可以调的偏好）
- 产出写入 data/habit_review/<账号>.json（**只是建议，不自动改任何东西**）。

它跟 idle_review 的分工：idle_review 看「系统健康」（自检/审计/未完成任务）；
habit_review 看「这个用户怎么被用得顺不顺」——为「自适应」提供素材。
"""
import argparse
import datetime as dt
import json
import os

from . import config


def _data_dir():
    d = os.environ.get("AAO_DATA_DIR") or config.pdir("data_dir") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    os.makedirs(d, exist_ok=True)
    return d


def _out_path(username):
    return os.path.join(_data_dir(), "habit_review", (username or "anon") + ".json")


# 这些是系统/后台事件，不代表「用户怎么用」——不喂给习惯自省（否则会把系统状态说成用户习惯）
_SYSTEM_EVENTS = ("selfcheck.", "habit_review.", "selfcheck", "background.", "idle_review.",
                  "login.", "logout.", "signals.")


def _recent_audit(username, limit=80):
    """该用户最近「用户动作」的审计记录（排除自检/登录/后台等系统事件）。"""
    try:
        from . import store
        rows = store.audit_list({"username": username, "scope": "all"}, "personal", limit=200)
        out = []
        for r in rows:
            ev = str(r.get("event") or "")
            if not ev:
                continue
            if any(ev.startswith(p) for p in _SYSTEM_EVENTS):
                continue
            out.append(r)
        return out[:limit]
    except Exception:  # noqa: BLE001
        return []


def _recent_conv(username, limit=8):
    """该用户最近的对话摘要（取每条会话最后一条助手回复的片段，避免太长）。"""
    try:
        from . import chats
        out = []
        for c in (chats.list_chats(username, "personal", limit=limit) or []):
            cid = c.get("id")
            msgs = chats.messages(username, cid, limit=2) or []
            last = ""
            for m in reversed(msgs):
                if (m.get("role") or "") == "assistant":
                    last = (m.get("content") or "").strip()
                    break
            out.append({"title": c.get("title") or "", "last": last[:200]})
        return out
    except Exception:  # noqa: BLE001
        return []


def _habit_text(username):
    try:
        from .hands import habit
        return habit.get_habit(username)
    except Exception:  # noqa: BLE001
        return ""


def _tally(rows):
    """把审计记录压成「动作 -> 次数」「失败/被拦」的摘要。"""
    from collections import Counter
    acts = Counter()
    fails = []
    for r in rows or []:
        ev = r.get("event") or r.get("action") or ""
        if not ev:
            continue
        if r.get("ok") is False or "fail" in ev.lower() or "denied" in ev.lower() or "blocked" in ev.lower():
            fails.append({"ts": r.get("ts"), "event": ev, "detail": (r.get("detail") or "")[:120]})
        else:
            acts[ev] += 1
    return {"top": acts.most_common(10), "fails": fails[:10], "total": len(rows or [])}


def _build_prompt(username, audit_sum, conv, habit_txt):
    lines = [
        "你是「ABB」的习惯自省。下面是一个用户近期用你的痕迹，请总结出他的习惯与适配建议。",
        f"用户：{username}",
        "",
        "【近期动作（用户调用的）】",
        "、".join(f"{k}×{v}" for k, v in audit_sum["top"]) or "（无记录）",
        "",
        "【近期失败/被拦】",
        "\n".join(f"- {x['ts']} {x['event']} {x['detail']}" for x in audit_sum["fails"]) or "（无）",
        "",
        "【已有习惯记录】",
        habit_txt or "（还没有）",
        "",
        "【近期对话】（只取片段）",
    ]
    for c in conv[:8]:
        lines.append(f"- {c.get('title') or ''}: {(c.get('last') or '')[:160]}")
    lines += [
        "",
        "请只输出一个 JSON 对象（不要代码块、不要解释），字段：",
        '{ "habits": [ {"kind":"lang|interact|work","text":"这个用户的一个习惯"} ], '
        '"suggestions": [ {"what":"可以怎么适配（改页面/加功能/调偏好）","why":"依据"} ], '
        '"note": "一句话总结" }',
        "",
        "原则：**只说有证据的**（没有证据就返回空数组，别编造）；"
        "**只看「用户怎么用」**——他的说法、他要的东西、他的习惯；"
        "系统的状态（自检/编译失败/后台）不是用户习惯，不要写进 habits。"
        "习惯要具体（如「他说标签页时指群聊共享页签」「他只想看结果不想被反复确认」）；"
        "建议只写「建议」，不直接改任何东西。",
    ]
    return "\n".join(lines)


def run(username, force=False):
    """跑一次习惯自省。返回 {ok, generated_at, habits, suggestions, note} 或 {skipped}。"""
    t0 = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    audit = _recent_audit(username)
    summary = _tally(audit)
    conv = _recent_conv(username)
    habit_txt = _habit_text(username)
    if not force and not audit and not conv and not habit_txt:
        return {"skipped": True, "reason": "还没有该用户的使用痕迹"}
    try:
        from . import llm
        res = llm.chat([{"role": "user", "content": _build_prompt(username, summary, conv, habit_txt)}],
                       max_tokens=1200, temperature=0.2)
        raw = (res.get("content") or "").strip()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"模型不可用：{e}", "generated_at": t0}
    # 解析 JSON（程序兜底：去代码块、取第一个 {...}、raw_decode 容错）
    parsed = {}
    try:
        s = raw
        if "```" in s:
            seg = s.split("```")[1]
            if seg[:4].lower() == "json":
                seg = seg[4:]
            s = seg.strip()
        a = s.find("{")
        if a >= 0:
            try:
                parsed = json.loads(s[a:s.rfind("}") + 1])
            except Exception:  # noqa: BLE001
                # 取到截断位置的最后一个能解析的对象
                dec = json.JSONDecoder()
                parsed, _ = dec.raw_decode(s[a:])
    except Exception:  # noqa: BLE001
        parsed = {}
    if not isinstance(parsed, dict):
        parsed = {}
    if not parsed:
        parsed = {"note": raw[:300]}
    out = {"ok": True, "generated_at": t0, "habits": parsed.get("habits") or [],
           "suggestions": parsed.get("suggestions") or [], "note": parsed.get("note") or "",
           "evidence": {"audit": summary["total"], "top": summary["top"]}}
    p = _out_path(username)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


def latest(username):
    try:
        p = _out_path(username)
        if os.path.isfile(p):
            from .common import read_json
            return read_json(p)
    except Exception:  # noqa: BLE001
        pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("username", nargs="?", default="")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    r = run(a.username or "admin", force=a.force)
    print(json.dumps(r, ensure_ascii=False, indent=1)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
