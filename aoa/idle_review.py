"""空闲自省（idle review）：空闲时汇总「自己做过什么 / 对话有什么 / 未完成任务 / 可优化点」，
由 cron 每小时触发（空闲才跑），产出 data/self_review/latest.json 与 latest.md。
- 只读：audit 表 / conv 对话 / task_state / memory 文件；不写业务数据、不改代码。
- 空闲判定：与 code_scanner 同源（无近期对话且 load<1）。
用法：python3 -m aoa.idle_review  [--force]
"""
import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import time
from collections import Counter

from . import config, conv, store, taskstate


def _out_dir():
    d = os.path.join(config.pdir("data_dir") or "data", "self_review")
    os.makedirs(d, exist_ok=True)
    return d


def is_idle():
    try:
        chat = os.path.join(config.pdir("data_dir") or "data", "chat_history.json")
        if os.path.exists(chat) and (time.time() - os.path.getmtime(chat)) < 600:
            return False, f"chat activity {int(time.time() - os.path.getmtime(chat))}s ago"
        load1 = os.getloadavg()[0]
        if load1 >= 1.0:
            return False, f"load {load1:.2f}"
    except Exception:  # noqa: BLE001
        pass
    return True, "idle"


def _audit_since(days=1):
    since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - days * 86400))
    try:
        c = sqlite3.connect(store._db_path(), timeout=10)
        try:
            return c.execute("select ts,event,kind,detail,ok,page,actor from audit where ts>=? order by id",
                             (since,)).fetchall()
        finally:
            c.close()
    except Exception:  # noqa: BLE001
        return []


def _summarize_audit(days=1):
    rows = _audit_since(days)
    ev = Counter(r[1] for r in rows)
    actions, errs, dup, blocked = Counter(), [], Counter(), []
    for ts, event, kind, detail, ok, page, actor in rows:
        s = detail or ""
        m = re.search(r'"?action"?\s*:\s*"([^"]+)"', s)
        if m:
            actions[m.group(1)] += 1
        if event == "action.error":
            errs.append({"ts": ts, "action": (m.group(1) if m else "?"),
                         "detail": re.sub(r"\s+", " ", s)[:180]})
        if event == "guard.read_dup_skipped":
            fm = re.search(r"([\w./-]+\.(?:py|js|md|json))", s)
            if fm:
                dup[fm.group(1)] += 1
        if event in ("guard.risk_downgrade_blocked", "guard.external_write_denied", "guard.admin_denied"):
            blocked.append({"ts": ts, "event": event, "detail": re.sub(r"\s+", " ", s)[:160]})
    return {
        "days": days, "total": len(rows),
        "events": dict(ev),
        "top_actions": actions.most_common(8),
        "errors": errs[-8:],
        "dup_read_files": dup.most_common(5),
        "blocked": blocked[-5:],
    }


def _summarize_conv(limit=10):
    """看最近对话有什么（只读 conv 数据库）"""
    out = []
    admins = config.get("access.admins") or []
    for uname in admins:
        try:
            for cid_row in conv.list_for(uname)[:limit]:
                out.append({"id": cid_row.get("id"), "title": str(cid_row.get("title") or "")[:40],
                            "last": str(cid_row.get("last_preview") or "")[:80],
                            "last_at": cid_row.get("last_at") or "",
                            "n_members": cid_row.get("member_count") or 0})
        except Exception:  # noqa: BLE001
            pass
    # 去重（同 cid）
    seen, res = set(), []
    for x in out:
        if x["id"] in seen:
            continue
        seen.add(x["id"])
        res.append(x)
    return res[:limit]


def _summarize_unfinished():
    """未完成任务（task_state）"""
    try:
        d = taskstate._load_all()
    except Exception:  # noqa: BLE001
        d = {}
    out = []
    for k, v in (d or {}).items():
        if not isinstance(v, dict):
            continue
        st = str(v.get("status") or "")
        if st in ("unfinished", "restarting"):
            out.append({"key": k, "status": st, "ts": v.get("ts"), "task": str(v.get("task") or "")[:120],
                        "plan": str(v.get("plan") or "")[:200]})
    return out


def _suggestions(audit):
    """基于审计的改进建议（只给建议，不擅自改东西）"""
    tips = []
    # 最近自检状态（data/selfcheck/last.json）+ 最新自动回滚（incident.json）
    try:
        _root = os.environ.get("AAO_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        _p = os.path.join(_root, "data", "selfcheck", "last.json")
        if os.path.isfile(_p):
            from .common import read_json
            _r = read_json(_p)
            if not _r.get("ok"):
                tips.append("最近自检不通过：" + "；".join(str(x) for x in (_r.get("issues") or [])[:3])
                            + "（跑 self.check repair=true 可自动回退）")
            else:
                tips.append(f"自检最近通过（{_r.get('ts','?')}）")
    except Exception:  # noqa: BLE001
        pass
    try:
        _root2 = os.environ.get("AAO_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        _inc = os.path.join(_root2, "docs", "code_map", "incident.json")
        if os.path.isfile(_inc):
            from .common import read_json
            _d = read_json(_inc)
            _lat = _d.get("latest") or {}
            if _lat.get("ts"):
                tips.append(f"最近一次自动回滚 {_lat.get('ts')}：{','.join(_lat.get('changed_files') or [])}"
                            f"（{','.join(str(a.get('action')) for a in (_lat.get('actions') or []))}）")
    except Exception:  # noqa: BLE001
        pass
    if audit.get("errors"):
        acts = Counter(e["action"] for e in audit["errors"])
        tips.append("近期失败最多的动作：" + "、".join(f"{a}×{n}" for a, n in acts.most_common(3)))
    if audit.get("dup_read_files"):
        tips.append("重复读最多的文件：" + "、".join(f"{f}×{n}" for f, n in audit["dup_read_files"][:3])
                    + "（可考虑先读 CODE_MAP 或一次性读全）")
    if audit.get("blocked"):
        tips.append("近期被护栏拦截的动作：" + "、".join(sorted(set(b["event"] for b in audit["blocked"]))))
    if not tips:
        tips.append("近期无异常，保持。")
    return tips


def _ui_report(max_age_h=24, run_if_stale=True):
    """页面体检：读最新报告，过期或缺失才跑一次（跑一次约 30~60s）。

    注意：idle_review 的 --force 不强制重跑浏览器（避免 selftest 强制起浏览器拖慢），
    仅在报告缺失/过期时才真跑；单独运行 `python3 -m aoa.ui_check` 可立即重跑。
    """
    d = os.path.join(config.pdir("data_dir") or "data", "ui_check")
    p = os.path.join(d, "latest.json")
    try:
        if os.path.isfile(p) and (time.time() - os.path.getmtime(p)) < max_age_h * 3600:
            from .common import read_json
            return read_json(p)
    except Exception:  # noqa: BLE001
        pass
    if not run_if_stale:
        return {"ok": False, "error": "no ui_check report", "issue_count": 0, "issues": []}
    try:
        from . import ui_check
        return ui_check.run(force=True, save=True)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:200], "issue_count": 0, "issues": []}


def _incidents():
    """最近自动回滚记录（watchdog 写的 incident.json）——「上次改坏了什么」。"""
    try:
        p = os.path.join(os.environ.get("AAO_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "docs", "code_map", "incident.json")
        if os.path.isfile(p):
            from .common import read_json
            arr = read_json(p, default=[])
            if isinstance(arr, list):
                return arr[-10:]
    except Exception:  # noqa: BLE001
        pass
    return []


def run(force=False, days=1):
    idle, reason = is_idle()
    if not force and not idle:
        return {"skipped": True, "reason": reason}
    now = dt.datetime.now()
    audit = _summarize_audit(days)
    ui = _ui_report()
    incidents = _incidents()
    tips = _suggestions(audit)
    if incidents:
        last = incidents[-1]
        tips.append("上次自动回滚被改坏的文件：" + ("、".join(last.get("changed_files") or []) or "（未能定位）")
                    + "（改它们前先 files.read；改完立即校验）")
    if ui.get("issue_count"):
        tips.append(f"页面体检发现 {ui['issue_count']} 项：" + "；".join((ui.get("issues") or [])[:4]))
    report = {
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "idle_reason": reason,
        "audit": audit,
        "conv": _summarize_conv(),
        "unfinished": _summarize_unfinished(),
        "ui": {"ok": ui.get("ok"), "issue_count": ui.get("issue_count", 0),
               "issues": (ui.get("issues") or [])[:12], "generated_at": ui.get("generated_at")},
        "incidents": incidents,
        "suggestions": tips,
    }
    d = _out_dir()
    with open(os.path.join(d, "latest.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    with open(os.path.join(d, "history_" + now.strftime("%Y%m%d_%H%M%S") + ".json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    # 人类可读 md
    lines = [f"# 空闲自省 · {report['generated_at']}",
             f"近 {days} 天审计 {audit['total']} 条｜事件 {audit['events']}",
             "## 高频动作", "、".join(f"{k}×{v}" for k, v in audit["top_actions"]) or "（无）",
             "## 近期失败", "\n".join(f"- {e['ts']} {e['action']} {e['detail']}" for e in audit["errors"]) or "（无）",
             "## 重复读", "、".join(f"{f}×{n}" for f, n in audit["dup_read_files"]) or "（无）",
             "## 未完成任务", "\n".join(f"- {u['key']} [{u['status']}] {u['task']}" for u in report["unfinished"]) or "（无）",
             "## 最近对话", "\n".join(f"- ({c['last_at']}) {c['title']} — {c['last']}" for c in report["conv"]) or "（无）",
             "## 页面体检", (f"{report['ui']['issue_count']} 项问题：" + "；".join(report['ui']['issues'][:5])
                             if report['ui']['issue_count'] else "未发现界面问题")
                             if report['ui'].get('ok') is not False else "体检不可用：" + str(report['ui'].get('issues') or ''),
             "## 上次自动回滚（改坏了什么）",
             ("\n".join(f"- {x.get('ts')} 回滚到 {x.get('rollback_to')}：改坏 {', '.join(x.get('changed_files') or []) or '（未能定位）'}"
                        for x in incidents) or "（无自动回滚记录）"),
             "## 建议", "\n".join(f"- {t}" for t in report["suggestions"])]
    with open(os.path.join(d, "latest.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--days", type=int, default=1)
    a = ap.parse_args()
    try:
        r = run(force=a.force, days=a.days)
    except Exception as e:  # noqa: BLE001
        print("自省失败:", repr(e))
        return 1
    if r.get("skipped"):
        print("SKIP:", r.get("reason"))
    else:
        print("DONE:", r.get("generated_at"), "audit", r["audit"]["total"], "unfinished", len(r["unfinished"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
