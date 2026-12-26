# -*- coding: utf-8 -*-
"""手：自我修复（selfheal）——把「我能看见自己坏了」和「我能修好自己」做成正式动作。

- health.self（read）：自我体检快照——进程/端口、模块加载是否失败、关键动作是否齐、
  最近一次自检结果与自愈记录；给出「我目前健不健康」的结论。
- self.heal（write）：一键自我修复——按层跑修复链：服务层拉起 / 界面层回退重载 /
  页面配置 / 自研页面停用 / 模块热重载 / 记忆重建。普通写动作会被审批，但修复本身只做
  「回退/重建/热重载/拉起」这类确定性动作，不发明业务逻辑，且有审计与快照兜底。
"""
from .. import healer, health
from . import register_action
from .util import HandError, parse_args, pick_any


def _run_self_health(ctx, args):
    s = health.snapshot()
    lines = [f"自我体检（PID {s.get('pid')}，已运行 {s.get('uptime_sec')} 秒，端口 {s.get('port')}）",
             "结论：" + ("健康" if s.get("ok") else "有问题：" + "；".join(s.get("problems") or []))]
    lines.append("模块加载失败：" + ("、".join(s.get("module_load_errors") or []) if s.get("module_load_errors") else "无"))
    lines.append("关键动作缺失：" + ("、".join(s.get("missing_actions") or []) if s.get("missing_actions") else "无"))
    sc = s.get("selfcheck") or {}
    if sc:
        lines.append(f"最近自检：{'通过' if sc.get('ok') else '未通过'}"
                     + ("" if sc.get("ok") else "：" + "；".join((sc.get("issues") or [])[:3])))
    lh = s.get("last_heal") or {}
    if lh:
        lines.append(f"最近自愈：{lh.get('ts')}（{lh.get('focus')}）→ {'成功' if lh.get('ok') else '未完全修好'}")
    return "\n".join(lines)


register_action({
    "id": "health.self", "label": "自我体检（进程/模块/动作/自检）",
    "aliases": ["self_health", "自我体检", "查我自己好不好", "我的健康状况"],
    "hand": "selfheal", "kind": "read", "risk": "low", "min_scope": "all", "admin_only": False,
    "desc": "（所有人可读）体检 ABB 自身：进程/端口、模块加载失败、关键动作缺失、最近自检与自愈记录；"
            "用来回答「你自己还好吗」「有没有东西坏了」",
    "params": "how 留空", "run": _run_self_health,
})


def _run_self_heal(ctx, args):
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    focus = pick_any(d, "focus", "层级", "层面", "what", "目标")
    r = healer.self_heal(focus)
    steps = r.get("steps") or []
    # 记入 heal_state 的 last_heal，供 health.snapshot / 页面显示
    try:
        st = healer.load_state()
        st["last_heal"] = {"ts": r.get("ts"), "focus": r.get("focus"), "ok": r.get("ok"),
                           "steps": [(s.get("layer"), s.get("ok"), str(s.get("detail"))[:100]) for s in steps]}
        healer.save_state(st)
    except Exception:  # noqa: BLE001
        pass
    lines = ["自我修复：" + ("完成" if r.get("ok") else "部分未成功")]
    for s in steps:
        mark = "✓" if s.get("ok") else "✗"
        lines.append(f"{mark} [{s.get('layer')}] {s.get('action')}：{s.get('detail') or ''}".strip())
    return "\n".join(lines)


def _preview_self_heal(ctx, args):
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    focus = pick_any(d, "focus", "层级", "层面", "what", "目标") or "all"
    return (f"按层自我修复（focus={focus}）：服务拉起 / 界面回退重载 / 页面配置 / 自研页面停用 / 模块热重载 / 记忆重建",
            "只做确定性动作（回退/重建/热重载/拉起），写审计 self.healer；可用 files.revert 退回被回退的文件")


register_action({
    "id": "self.heal", "label": "一键自我修复",
    "aliases": ["self_heal", "自我修复", "自愈", "把自己修好", "修好自己"],
    "hand": "selfheal", "kind": "write", "risk": "medium", "min_scope": "all", "admin_only": True,
    "desc": "（仅管理员）按层自我修复：服务拉起、界面回退热重载、页面配置修正、自研页面停用、模块热重载、记忆重建；"
            "修不好的如实报告",
    "params": 'how 用 JSON：{"focus":"all"|"service"|"ui"|"page"|"plugin"|"memory"|"module:文件名"}（可空=全部跑一遍）',
    "preview": _preview_self_heal, "run": _run_self_heal,
})


def _run_app_health(ctx, args):
    from ..hands import pages as _pages
    import os
    import re
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    name = str(pick_any(d, "name", "id", "名字", "名称") or "").strip()
    base = _pages._apps_dir()
    names = [name] if name else [f[:-5] for f in os.listdir(base) if f.endswith(".html")]
    rows = []
    for n in sorted(names):
        fp = os.path.join(base, n + ".html")
        if not os.path.isfile(fp):
            rows.append({"name": n, "ok": False, "issues": ["文件不存在"]})
            continue
        with open(fp, encoding="utf-8", errors="replace") as f:
            txt = f.read()
        low = txt.lower()
        issues = []
        if "<html" in low and "</html>" not in low:
            issues.append("缺少 </html>（截断）")
        if low.count("<script") > low.count("</script>"):
            issues.append("<script> 未闭合")
        js = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", txt, re.S))
        iss, hard = _pages._js_syntax_issues(js)
        if hard:
            issues.extend(iss[:3])
        rows.append({"name": n, "ok": not issues, "issues": issues, "size": len(txt)})
    bad = [r for r in rows if not r["ok"]]
    if not rows:
        return "没有自研页面（assets/grpapps/*.html）"
    lines = [f"自研页面体检：{len(rows)} 个，{len(bad)} 个有问题"]
    for r in bad[:8]:
        lines.append(f"- {r['name']}：{'；'.join(r['issues'])[:160]}")
    if not bad:
        lines.append("全部页面完整可用。")
    return "\n".join(lines)


register_action({
    "id": "page.app_health", "label": "自研页面体检",
    "aliases": ["app_health", "页面体检", "自研页面体检", "查自研页面"],
    "hand": "selfheal", "kind": "read", "risk": "low", "min_scope": "all", "admin_only": False,
    "desc": "（所有人可读）体检 assets/grpapps 下的自研整页：是否截断、<script> 是否闭合、内联 JS 语法是否通过",
    "params": 'how 用 JSON：{"name":"页面名"}（可空=全部）', "run": _run_app_health,
})
