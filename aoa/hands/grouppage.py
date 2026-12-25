"""手：群聊共享页签（群工作区）——让 AOA 在群聊里给这个群建/改共享页签。

- 每个群（conv cid）一组共享页签，所有群成员都能看到（/api/conv/page?cid=）；
- grp.* 动作只在群聊会话里可用（ctx 里有 conv_id 且调用人是该群成员）；
- 写入是低危内容编辑（有 rev 版本，可 grp.rollback 回滚），guard 里对 grp.* 直改不卡审批；
- 典型用法：群里讨论后 @助手「整理成纪要」→ grp.tab_add(kind=doc)；「做个费用估算小工具」→
  grp.tab_add(kind=board) + grp.widget_add(type=form)；「把每天标准改成 350」→ grp.widget_update。
"""
from .. import grouppage, conv
from . import register_action
from .util import HandError, parse_args, pick_any


def _d(args):
    return parse_args(args) if not isinstance(args, dict) else dict(args)


def _cid(ctx):
    cid = str((ctx or {}).get("conv_id") or "").strip()
    if not cid:
        raise HandError("grp.* 只能在群聊里用：请在本群对话里 @助手 提这件事（当前不是群聊会话）")
    user = (ctx or {}).get("user") or {}
    try:
        if not conv.is_member(cid, user.get("username")):
            raise HandError("你不是这个群聊的成员，不能查看或修改这个群的共享页签")
    except HandError:
        raise
    except Exception as e:  # noqa: BLE001
        raise HandError(f"校验群成员失败：{e}") from None
    return cid


def _actor(ctx):
    u = (ctx or {}).get("user") or {}
    return str(u.get("username") or ""), str(u.get("name") or "")


def _run_page(ctx, args):
    cid = _cid(ctx)
    txt = grouppage.describe(cid)
    return (txt + "\n可用动作：grp.tab_add / grp.tab_update / grp.tab_remove；"
            "grp.widget_add / grp.widget_update / grp.widget_remove（仅 board 页签）；grp.revs / grp.rollback；grp.history（读群里最近的讨论）")


def _run_tab_add(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    u, n = _actor(ctx)
    title = pick_any(d, "title", "name", "标题", "名称") or ""
    kind = pick_any(d, "kind", "类型") or "doc"
    md = pick_any(d, "md", "content", "内容", "text") or ""
    widgets = pick_any(d, "widgets", "组件")
    try:
        r = grouppage.add_tab(cid, title, kind=kind, md=md, widgets=widgets if isinstance(widgets, list) else None, actor=u, actor_name=n)
    except ValueError as e:
        raise HandError(str(e)) from None
    t = r["tab"]
    if t["kind"] == "doc":
        out = f"已为本群新建共享页签 {t['id']}「{t['title']}」（文档型，{len(t.get('md') or '')} 字，rev={r['rev']}，全群成员可见）。"
    else:
        ws = t.get("widgets") or []
        out = f"已为本群新建共享页签 {t['id']}「{t['title']}」（工具看板型，{len(ws)} 个组件，rev={r['rev']}，全群成员可见）。"
        for w in ws:
            out += f"\n- {w['id']} {w['type']}「{w['title']}」"
    return out + "\n请告诉群里：已建好什么页签、里面有什么，可点群聊顶部页签查看；要改哪里直接说。"


def _run_tab_update(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    u, n = _actor(ctx)
    ref = pick_any(d, "tab", "tab_id", "页签", "id", "title") or ""
    try:
        r = grouppage.update_tab(cid, ref, title=pick_any(d, "new_title", "title", "新标题", "改名"),
                                 md=pick_any(d, "md", "content", "内容", "text"),
                                 append=pick_any(d, "append", "追加"),
                                 actor=u, actor_name=n)
    except ValueError as e:
        raise HandError(str(e)) from None
    t = r["tab"]
    return (f"已更新本群共享页签 {t['id']}「{t['title']}」（rev={r['rev']}，全群可见；现 {len(t.get('md') or '')} 字）。"
            "请简短告诉群里改了什么。")


def _run_tab_remove(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    u, n = _actor(ctx)
    ref = pick_any(d, "tab", "tab_id", "页签", "id", "title") or ""
    try:
        r = grouppage.remove_tab(cid, ref, actor=u, actor_name=n)
    except ValueError as e:
        raise HandError(str(e)) from None
    return f"已删除本群共享页签 {r['removed']}「{r['title']}」（rev={r['rev']}）。"


def _run_widget_add(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    u, n = _actor(ctx)
    ref = pick_any(d, "tab", "tab_id", "页签", "id") or ""
    spec = pick_any(d, "widget", "spec", "组件")
    if isinstance(spec, dict):
        spec = dict(spec)
    else:
        spec = {k: v for k, v in d.items() if k not in ("tab", "tab_id", "页签", "id")}
    try:
        r = grouppage.add_widget(cid, ref, spec, actor=u, actor_name=n)
    except ValueError as e:
        raise HandError(str(e)) from None
    w = r["widget"]
    extra = ""
    if w["type"] == "form":
        extra = "；输入=" + ",".join(f"{f['key']}({f['label']})" for f in w.get("fields") or []) + f"；公式={w.get('formula')}"
    elif w["type"] == "table":
        extra = f"；{len(w.get('cols') or [])} 列 × {len(w.get('rows') or [])} 行"
    return (f"已在页签 {r['tab_id']} 新增组件 {w['id']} {w['type']}「{w['title']}」{extra}（rev={r['rev']}，全群可见）。"
            "请简短告诉群里加了什么、怎么用。")


def _run_widget_update(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    u, n = _actor(ctx)
    ref = pick_any(d, "tab", "tab_id", "页签") or ""
    wref = pick_any(d, "widget", "widget_id", "组件", "wid") or ""
    patch = pick_any(d, "patch", "spec", "changes", "改")
    if not isinstance(patch, dict):
        skip = {"tab", "tab_id", "页签", "widget", "widget_id", "组件", "wid"}
        patch = {k: v for k, v in d.items() if k not in skip}
    try:
        r = grouppage.update_widget(cid, ref, wref, patch, actor=u, actor_name=n)
    except ValueError as e:
        raise HandError(str(e)) from None
    w = r["widget"]
    return (f"已更新页签 {r['tab_id']} 的组件 {w['id']} {w['type']}「{w['title']}」（rev={r['rev']}，全群可见）。"
            "请简短告诉群里改了什么。")


def _run_widget_remove(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    u, n = _actor(ctx)
    ref = pick_any(d, "tab", "tab_id", "页签") or ""
    wref = pick_any(d, "widget", "widget_id", "组件", "wid") or ""
    try:
        r = grouppage.remove_widget(cid, ref, wref, actor=u, actor_name=n)
    except ValueError as e:
        raise HandError(str(e)) from None
    return f"已从页签 {r['tab_id']} 删除组件 {r['removed']}（rev={r['rev']}）。"


def _run_revs(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    lim = int(pick_any(d, "limit", "条数") or 15)
    rows = grouppage.history(cid, max(1, min(50, lim)))
    if not rows:
        return "本群共享页签还没有版本记录。"
    lines = ["本群共享页签版本（最新在前）："]
    for r in rows:
        lines.append(f"- v{r['rev']} {r['ts']} {r.get('actor_name') or r.get('actor') or '—'}：{r.get('summary') or ''}")
    lines.append("回滚：grp.rollback {\"rev\": 版本号}")
    return "\n".join(lines)


def _run_rollback(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    u, n = _actor(ctx)
    rev = pick_any(d, "rev", "version", "版本", "到")
    try:
        r = grouppage.rollback(cid, rev, actor=u, actor_name=n)
    except Exception as e:  # noqa: BLE001
        raise HandError(str(e)) from None
    return f"已把本群共享页签回滚到 v{r['from_rev']}（生成新版本 rev={r['rev']}，全群可见）。"


def _run_discussion(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    lim = int(pick_any(d, "limit", "条数", "n") or 60)
    lim = max(5, min(150, lim))
    try:
        lines, total = conv.discussion_for_summary(cid, ((ctx or {}).get("user") or {}).get("username"))
    except Exception as e:  # noqa: BLE001
        raise HandError(f"读取群讨论失败：{e}") from None
    if not lines:
        return "本群还没有可读的讨论消息。"
    tail = lines[-lim:]
    head = f"本群最近讨论（共 {total} 条公开发言，展示最近 {len(tail)} 条）："
    return head + "\n" + "\n".join(x[:500] for x in tail)


register_action({
    "id": "grp.page", "label": "查看本群共享页签", "aliases": ["群页签", "群共享页", "群工作区", "看群页签"],
    "hand": "grouppage", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）查看本群共享页签现状：有哪些页签、每页内容/组件摘要。建/改页签前先看一眼。",
    "params": "how 用 JSON：{}", "run": _run_page,
})
register_action({
    "id": "grp.tab_add", "label": "群聊新建共享页签", "aliases": ["加群页签", "建讨论纪要", "建群页面", "整理成页签"],
    "hand": "grouppage", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）给本群新建一个共享页签（全群成员可见）。kind=doc 文档型：md 写 Markdown（纪要/方案/清单）；"
            "kind=board 工具看板型：可带 widgets 初始组件（note/kpi/table/list/links/form），做群内共用小工具。",
    "params": 'how 用 JSON：{"title":"讨论纪要","kind":"doc","md":"## 背景\\n..."} 或 {"title":"费用估算","kind":"board","widgets":[{"type":"form",...}]}',
    "run": _run_tab_add,
})
register_action({
    "id": "grp.tab_update", "label": "群聊更新共享页签", "aliases": ["改群页签", "更新纪要", "改页签内容"],
    "hand": "grouppage", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）改本群共享页签：改标题（title/new_title）、整篇替换文档内容（md）、或在文档末尾追加（append）；"
            "只传要改的字段。文档型页签（doc）用这个改正文。",
    "params": 'how 用 JSON：{"tab":"t1","title":"新标题","md":"## 更新后的全文"} 或 {"tab":"t1","append":"## 新进展\\n- ..."}',
    "run": _run_tab_update,
})
register_action({
    "id": "grp.tab_remove", "label": "群聊删除共享页签", "aliases": ["删群页签"],
    "hand": "grouppage", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）删除本群某个共享页签（可 grp.rollback 找回）。",
    "params": 'how 用 JSON：{"tab":"t1"}', "run": _run_tab_remove,
})
register_action({
    "id": "grp.widget_add", "label": "群看板新增组件/小工具", "aliases": ["加群组件", "群工具", "加计算器", "加表格"],
    "hand": "grouppage", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）往本群的 board 类页签（工具看板）里加一个组件。type：note 说明文本 / kpi 指标卡(items) / "
            "table 表格(cols,rows) / list 清单(items[{label,value,done}]) / links 链接(items[{label,url}]) / "
            "iframe 内嵌网页(url, height 可选) / app 自研工具页(src 形如 /grpapp/<name>，AOA 托管的整页工具，占满页签、不是内嵌外部系统；页面文件在 assets/grpapps/<name>.html，数据接口用 AOA 自己的) / "
            "form 小工具(fields[{key,label,default,unit}], formula 如 'people*days*rate'（只用 + - * / ( ) 与字段 key）, result_label, result_unit, desc)。"
            "建 form 前先用 grp.tab_add 建 kind=board 的页签，或看现有 board 页签。"
            "🔴 用户说「工具化/标签页要有承载能力/以后不用原网页」= 用 app 自研工具页（先写 assets/grpapps/<name>.html + AOA 数据接口），不要用 iframe 指原系统、链接或截图；只有用户明确说「内嵌原页面」时才用 iframe。",
    "params": 'how 用 JSON：{"tab":"t2","type":"form","title":"差旅费用估算","fields":[{"key":"people","label":"人数","default":"3"},{"key":"days","label":"天数","default":"2"},{"key":"rate","label":"每天标准","default":"350","unit":"元"}],"formula":"people*days*rate","result_label":"合计","result_unit":"元"}',
    "run": _run_widget_add,
})
register_action({
    "id": "grp.widget_update", "label": "群看板改组件/小工具", "aliases": ["改群工具", "改群组件", "调公式"],
    "hand": "grouppage", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）修改某 board 页签里的组件：只传要改的字段（title/text/items/items_add/cols/rows/rows_add/fields/formula/result_label/desc 等）；"
            "改动小步做，不要把整个组件删了重建。",
    "params": 'how 用 JSON：{"tab":"t2","widget":"w1","patch":{"formula":"people*days*rate*0.8"}} 或 {"tab":"t2","widget":"w1","fields":[...新增字段列表...]}',
    "run": _run_widget_update,
})
register_action({
    "id": "grp.widget_remove", "label": "群看板删组件", "aliases": ["删群组件"],
    "hand": "grouppage", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）从某个 board 页签删掉一个组件。",
    "params": 'how 用 JSON：{"tab":"t2","widget":"w1"}', "run": _run_widget_remove,
})
register_action({
    "id": "grp.revs", "label": "群页签版本历史", "aliases": ["群页签历史", "群页签版本"],
    "hand": "grouppage", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）查看本群共享页签的修改历史（rev/时间/谁改的/摘要），配合 grp.rollback 用。",
    "params": 'how 用 JSON：{"limit":15}', "run": _run_revs,
})
register_action({
    "id": "grp.rollback", "label": "群页签回滚版本", "aliases": ["回滚群页签", "恢复群页签"],
    "hand": "grouppage", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）把本群共享页签回滚到某个历史版本（生成新版本，不丢历史）。",
    "params": 'how 用 JSON：{"rev":3}', "run": _run_rollback,
})
register_action({
    "id": "grp.history", "label": "读取本群最近讨论", "aliases": ["群聊天记录", "本群讨论", "最近群消息"],
    "hand": "grouppage", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）读取本群最近的公开讨论消息（姓名：内容），用于整理纪要/汇总方案/做工具前核对讨论内容。",
    "params": 'how 用 JSON：{"limit":60}', "run": _run_discussion,
})


def _run_goal_set(ctx, args):
    d = _d(args)
    cid = _cid(ctx)
    u, n = _actor(ctx)
    try:
        r = grouppage.set_goal(cid,
                               who=pick_any(d, "who", "给谁用", "audience", "user") or "",
                               what=pick_any(d, "what", "goal", "目的", "目标", "做什么") or "",
                               rules=pick_any(d, "rules", "口径", "约束", "要求", "口径与约束") or "",
                               actor=u, actor_name=n)
    except ValueError as e:
        raise HandError(str(e)) from None
    return ("已写入/更新本群目标（rev=%s）：%s\n以后这个群里做事都按这个目标来；目标变了再 grp.goal_set 更新。"
            % (r["rev"], grouppage.goal_text(cid)))


register_action({
    "id": "grp.goal_set", "label": "设定本群目标", "aliases": ["写群目标", "群目标", "定目标"],
    "hand": "grouppage", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "（群聊内）写入/更新本群的目标卡：who 给谁用 / what 这个群或页面要解决什么 / rules 口径与约束。"
            "群聊里做看板/工具/长期任务前必须先有群目标（程序实时注入上下文，长期有效）",
    "params": 'how 用 JSON：{"who":"业务部门同事","what":"长期查看每月业务明细并跟进处理","rules":"按月份查看；口径写清在群目标里"}',
    "run": _run_goal_set,
})
