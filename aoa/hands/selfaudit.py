"""手：代理自查审计记录（只读）——把「巡检自己的操作记录」变成正式动作。

- audit.inspect：统计最近 N 天动作/失败/重复读/风险拦截，给出高频错误与改进提示。
  只读 data/aoa.db 的 audit 表，不碰业务数据；仅管理员可用。
"""
import re
import sqlite3
import time
from collections import Counter

from .. import store
from . import register_action
from .util import HandError, parse_args, pick_any


def _run_inspect(ctx, args):
    u = (ctx or {}).get("user") or {}
    if str(u.get("scope") or (ctx or {}).get("scope") or "self") != "all":
        raise HandError("审计记录含全部账号，仅管理员可自查")
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    try:
        days = max(1, min(30, int(float(pick_any(d, "days", "天", "近几天") or 1))))
    except Exception:  # noqa: BLE001
        days = 1
    since = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - days * 86400))
    c = sqlite3.connect(store._db_path(), timeout=10)
    try:
        rows = c.execute("select ts,event,kind,detail,ok from audit where ts>=? order by id", (since,)).fetchall()
    finally:
        c.close()
    if not rows:
        return f"最近 {days} 天没有审计记录。"
    ev = Counter(r[1] for r in rows)
    actions = Counter()
    errs, dups, files = [], Counter(), Counter()
    for ts, event, kind, detail, ok in rows:
        s = detail or ""
        m = re.search(r'"?action"?\s*:\s*"([^"]+)"', s)
        if m:
            actions[m.group(1)] += 1
        if event == "action.error":
            errs.append((ts, (m.group(1) if m else "?"), re.sub(r"\s+", " ", s)[:220]))
        if event == "guard.read_dup_skipped":
            fm = re.search(r"([\w./-]+\.(?:py|js|md|json))", s)
            if fm:
                files[fm.group(1)] += 1
    lines = [f"审计自查（近 {days} 天，共 {len(rows)} 条）：",
             f"- 执行 {ev.get('action.exec', 0)} / 失败 {ev.get('action.error', 0)} / 重复读跳过 {ev.get('guard.read_dup_skipped', 0)}"
             f" / 风险拦截 {ev.get('guard.risk_downgrade_blocked', 0)} / 重启 {ev.get('restart.scheduled', 0)}",
             "- 高频动作：" + "、".join(f"{k}×{v}" for k, v in actions.most_common(8))]
    if files:
        lines.append("- 重复读最多：" + "、".join(f"{k}×{v}" for k, v in files.most_common(5)))
    if errs:
        lines.append(f"- 最近失败 {len(errs)} 条（最多列 6 条）：")
        for ts, act, msg in errs[-6:]:
            lines.append(f"  · {ts} {act}：{msg}")
    if ev.get("guard.read_dup_skipped", 0) > 10:
        lines.append("- 提示：重复读偏多，先读 CODE_MAP 定点定位，别反复读同一范围。")
    if any("内嵌" in e[2] or "JS" in e[2] for e in errs):
        lines.append("- 提示：改 ui.py 要用小步 files.edit，JS 校验失败会还原，按错误原文改。")
    return "\n".join(lines)


register_action({
    "id": "audit.inspect", "label": "自查操作审计", "aliases": ["审计自查", "看自己的审计", "巡检操作记录", "audit_self"],
    "hand": "selfaudit", "kind": "read", "risk": "low", "min_scope": "all", "admin_only": True,
    "desc": "（仅管理员）统计最近 N 天自己的动作/失败/重复读/风险拦截，并给出改进提示；只读审计表",
    "params": 'how 用 JSON：{"days":1}（可空，默认近 1 天）', "run": _run_inspect,
})


def _run_review(ctx, args):
    """空闲自省报告（只读）：做过什么 / 对话 / 未完成任务 / 改进建议"""
    import json
    import os
    from .. import config
    u = (ctx or {}).get("user") or {}
    if str(u.get("scope") or (ctx or {}).get("scope") or "self") != "all":
        raise HandError("空闲自省报告含全部账号记录，仅管理员可看")
    d = os.path.join(config.pdir("data_dir") or "data", "self_review")
    p = os.path.join(d, "latest.json")
    if not os.path.isfile(p):
        raise HandError("尚无空闲自省报告，可等空闲时 cron 生成，或运行 python3 -m aoa.idle_review --force")
    try:
        r = json.load(open(p, encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        raise HandError(f"报告解析失败：{e}") from None
    a = r.get("audit") or {}
    lines = [f"空闲自省报告（{r.get('generated_at')}，近 {a.get('days')} 天）",
             f"[做过什么] 审计 {a.get('total')} 条；动作 Top：" +
             "、".join(f"{k}×{v}" for k, v in (a.get("top_actions") or [])[:6]),
             f"[近期失败] {len(a.get('errors') or [])} 条" + ("" if not a.get("errors") else "：" +
             "；".join(f"{e.get('action')}:{(e.get('detail') or '')[:50]}" for e in a["errors"][-3:])),
             f"[未完成任务] {len(r.get('unfinished') or [])} 条" +
             ("" if not r.get("unfinished") else "：" +
              "、".join(f"{x.get('key')}[{x.get('status')}]" for x in r["unfinished"][:5])),
             f"[最近对话] {len(r.get('conv') or [])} 个" +
             ("" if not r.get("conv") else "：" +
              "、".join(f"{c.get('title')}" for c in r["conv"][:5])),
             "[页面体检] " + ((f"{r['ui']['issue_count']} 项：" + "；".join((r['ui'].get('issues') or [])[:4]))
                              if (r.get("ui") or {}).get("issue_count") else "未发现界面问题（PC/手机多视口）"),
             "[上次改坏了什么] " + (
                 f"{','.join(((r.get('incidents') or [{}])[-1].get('changed_files') or []) or ['未能定位'])}"
                 f"（{((r.get('incidents') or [{}])[-1]).get('ts')} 自动回滚）"
                 if r.get("incidents") else "（无自动回滚记录）"),
             "[建议] " + "；".join(r.get("suggestions") or [])]
    # 用户习惯自省（后台按用户使用痕迹总结出来的适应建议；没跑过就不显示）
    try:
        from .. import habit_review
        hr = habit_review.latest(u.get("username") or "")
        if hr:
            lines.append(f"[用户习惯自省]（{hr.get('generated_at')}）" + (hr.get("note") or ""))
            for h in (hr.get("habits") or [])[:6]:
                lines.append(f"  - 习惯[{h.get('kind') or ''}] {h.get('text') or ''}")
            for s in (hr.get("suggestions") or [])[:5]:
                lines.append(f"  - 建议：{s.get('what') or ''}" + (f"（{s.get('why')}）" if s.get("why") else ""))
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(lines)


register_action({
    "id": "self.review", "label": "空闲自省报告",
    "aliases": ["自省", "空闲回顾", "自我回顾", "回顾做过什么", "self_review"],
    "hand": "selfaudit", "kind": "read", "risk": "low", "min_scope": "all", "admin_only": True,
    "desc": "（仅管理员）查看空闲自省报告：近期做过什么、对话有什么、未完成任务、改进建议（只读）",
    "params": "how 留空", "run": _run_review,
})

def _run_selfcheck(ctx, args):
    from .. import selfcheck
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    rep = bool(pick_any(d, "repair", "修复", "自愈") or False)
    r = selfcheck.run(repair_mode=rep)
    lines = ["自检结果：" + ("通过" if r.get("ok") else "有问题")]
    for it in (r.get("issues") or [])[:6]:
        lines.append("- " + str(it))
    if r.get("repair"):
        for a in r["repair"].get("actions") or []:
            lines.append(f"- 已修：{a.get('action')} {a.get('file','')} {a.get('snapshot','')}".strip())
    return "\n".join(lines)


register_action({
    "id": "self.check", "label": "自检（体检+自愈）",
    "aliases": ["自检", "体检", "self_check", "检查自己"],
    "hand": "selfaudit", "kind": "read", "risk": "low", "min_scope": "all", "admin_only": True,
    "desc": "（仅管理员）程序化自检：页面关键元素/标签配对/内联JS语法、全部 py 编译、记忆种子、健康接口；"
            "传 repair=true 时发现坏文件自动回退（最近快照或基线副本）并写教训。",
    "params": 'how 用 JSON：{"repair": true}（可空=只检查）',
    "run": _run_selfcheck,
})
