"""手：工具（工具化资产）——属于账号的工具，可被继承。

动作：
- tool.list        看我的工具
- tool.add         新增一个工具（归属自己）
- tool.inheritable 看可认领的「离职同事的工具」（部门负责人/管理员）
- tool.inherit     认领一个工具（默认认领到自己名下，可指定给别人）
- tool.share       在职授权：把自己的工具共享给部门负责人只读查看
- tool.make        把反复要办的事沉淀成可执行工具（计算器 / 一键只读查询 / 做法说明），归自己
- tool.run         直接执行自己的工具（calc/action 0 算力；guide 返回做法）——以后同类事不再从头推理
- tool.remove      删除自己的工具
"""
from .. import mytools as M, store, tools as T
from . import register_action
from .util import HandError, parse_args, pick_any


def _user(ctx):
    return (ctx or {}).get("user") or {}


def _own(username):
    if not username:
        raise HandError("无法确定当前登录用户")


def _run_list(ctx, args):
    u = _user(ctx)
    rows = T.list_own(u.get("username"))
    if not rows:
        return "你还没有工具（重复的事用 tool.make 沉淀成可执行工具；tool.add 可新增链接/资产类工具）"
    lines = [f"我的工具（{len(rows)} 个）："]
    for t in rows:
        spec = t.get("spec") or {}
        if spec.get("agent_tool"):
            brief = f"可执行·{t.get('kind')}｜{spec.get('desc') or ''}｜用 tool.run 执行"
        else:
            brief = spec.get("url") or (spec.get("text") or "")[:60] or (spec.get("items") and f"{len(spec['items'])} 项") or ""
        lines.append(f"- #{t['id']} [{t.get('kind')}] {t.get('name')}  {brief}"
                     + (f"  🔗共享给 {t.get('shared_with')}" if t.get("shared_with") else "")
                     + (f"  ↳{t.get('source')}" if t.get("source") else ""))
    return "\n".join(lines)


def _run_add(ctx, args):
    args = parse_args(args)
    u = _user(ctx)
    u_name = u.get("username")
    _own(u_name)
    name = str(pick_any(args, "name", "title", "名称", "标题") or "").strip()
    if not name:
        raise HandError('缺少 name（工具名，例如 {"name":"运维平台","kind":"links","url":"http://..."}）')
    kind = str(pick_any(args, "kind", "type", "类型") or "links").strip().lower()
    spec = pick_any(args, "spec", "data", "内容", "数据")
    if spec is None:
        spec = {k: v for k, v in args.items() if k not in ("name", "title", "名称", "标题", "kind", "type", "类型")}
    if isinstance(spec, str):
        try:
            import json
            spec = json.loads(spec)
        except Exception:  # noqa: BLE001
            spec = {"text": spec}
    nid = store.tool_add(u_name, name, kind, spec or {}, source="")
    return f"已创建工具 #{nid}「{name}」[kind={kind}]，归属 {u_name}（账号的一部分，可被继承）。用 tool.share 可授权部门负责人查看。"


def _run_inheritable(ctx, args):
    u = _user(ctx)
    rows = T.list_inheritable(u)
    if not rows:
        return "没有可认领的工具（离职同事的我会自动出现在这里；仅部门负责人/管理员可认领本部门离职同事的工具）"
    lines = [f"可认领的工具（{len(rows)} 个，来自离职同事）："]
    for t in rows:
        lines.append(f"- #{t['id']} {t.get('name')} [{t.get('kind')}] 原主 {t.get('owner')} 状态 {t.get('status')}")
    lines.append("用 tool.inherit {\"id\":<id>} 认领到自己名下（可加 to=<接收人>）；原记录保留追溯。")
    return "\n".join(lines)


def _run_inherit(ctx, args):
    args = parse_args(args)
    u = _user(ctx)
    tid = pick_any(args, "id", "tool_id", "编号", "工具")
    if tid is None:
        raise HandError('缺少 id（要认领的工具 id，例如 {"id":3}）')
    to_user = pick_any(args, "to", "to_user", "接收人", "给谁")
    try:
        nid = T.inherit(u, int(tid), to_user=to_user)
    except PermissionError as e:
        raise HandError(str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise HandError(str(e)) from None
    target = (to_user or u.get("username") or "").strip().lower()
    return f"已认领工具 #{tid} → 新建 #{nid} 归属 {target}（原记录保留，来源已记在 source 字段，可用 tool.list 查看）。"


def _run_share(ctx, args):
    args = parse_args(args)
    u = _user(ctx)
    tid = pick_any(args, "id", "tool_id", "编号", "工具")
    if tid is None:
        raise HandError('缺少 id（例如 {"id":2,"to":"zhangsan"}）')
    to = pick_any(args, "to", "to_user", "shared_with", "共享给", "给谁") or ""
    try:
        sw = T.share(u, int(tid), to)
    except PermissionError as e:
        raise HandError(str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise HandError(str(e)) from None
    return f"已设置工具 #{tid} 共享给：{sw or '（清空）'}（只读可见）。"


register_action({
    "id": "tool.list", "label": "我的工具", "aliases": ["工具列表", "我的工具", "tool.list"],
    "hand": "tools", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "查看自己名下的工具（归属于账号，可继承）", "params": "无需参数", "run": _run_list,
})
register_action({
    "id": "tool.add", "label": "新增工具", "aliases": ["添加工具", "新建工具", "tool.add"],
    "hand": "tools", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "新增一个归属于我的工具（工具化资产，可被继承）；参数 name/kind/spec（url 或 items 等）",
    "params": 'how 用 JSON：{"name":"运维平台","kind":"links","url":"http://..."}', "run": _run_add,
})
register_action({
    "id": "tool.inheritable", "label": "可认领的工具", "aliases": ["能否继承工具", "可继承工具", "tool.inheritable"],
    "hand": "tools", "kind": "read", "risk": "low", "min_scope": "dept", "admin_only": False,
    "desc": "查看离职同事的工具（可认领）——部门负责人可看本部门离职者的，管理员可看全部",
    "params": "无需参数", "run": _run_inheritable,
})
register_action({
    "id": "tool.inherit", "label": "认领工具（继承）", "aliases": ["继承工具", "认领工具", "tool.inherit"],
    "hand": "tools", "kind": "write", "risk": "low", "min_scope": "dept",
    "desc": "认领离职同事的工具（复制到我或指定人名下，原记录保留追溯）",
    "params": 'how 用 JSON：{"id":3} 或 {"id":3,"to":"zhangsan"}', "run": _run_inherit,
})
register_action({
    "id": "tool.share", "label": "授权共享工具", "aliases": ["共享工具", "工具授权", "tool.share"],
    "hand": "tools", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "在职授权：把自己的工具共享给部门负责人只读可见",
    "params": 'how 用 JSON：{"id":2,"to":"zhangsan"}', "run": _run_share,
})


def _run_make(ctx, args):
    args = parse_args(args)
    u = _user(ctx)
    name = pick_any(args, "name", "title", "名称", "标题", "工具名") or ""
    desc = pick_any(args, "desc", "description", "说明", "描述", "用途") or ""
    run = pick_any(args, "run", "spec", "定义", "执行", "how", "内容")
    tags = pick_any(args, "tags", "标签", "分类") or ""
    if run is None:
        # 也允许把 mode/fields/formula 之类的键直接平铺在 how 里
        flat = {k: v for k, v in args.items()
                if k not in ("name", "title", "名称", "标题", "工具名", "desc", "description", "说明", "描述", "用途",
                             "tags", "标签", "分类")}
        if flat.get("mode") or flat.get("type"):
            run = flat
    try:
        x, created = M.make(u, name, desc=desc, run=run, tags=tags)
    except (ValueError, PermissionError) as e:
        raise HandError(str(e)) from None
    r = x["run"]
    if r["mode"] == "calc":
        ins = "、".join(f"{f['key']}({f['label']}{('/' + f['unit']) if f.get('unit') else ''})" for f in r["fields"])
        extra = (f"输入：{ins}；公式：{r['formula']}；结果：{r.get('result_label') or '结果'}"
                 f"{('（' + r['result_unit'] + '）') if r.get('result_unit') else ''}")
    elif r["mode"] == "action":
        ins = "、".join(f"{f['key']}({f['label']})" for f in r.get("fields") or []) or "无"
        extra = f"绑定只读动作 {r['action']}；输入：{ins}"
    else:
        extra = "做法说明" + (f"；示例问法：{r['example']}" if r.get("example") else "")
    head = "已创建" if created else "已更新（同名覆盖）"
    return (f"{head}我的工具 #{x['id']}「{x['name']}」[{r['mode']}]：{extra}。\n"
            f"请用一句话告诉员工：以后这件事直接点「工具」里的「{x['name']}」或对我说「用{x['name']}」就行，不用再从头讲一遍。"
            "不要长篇解释工具怎么配的。")


def _run_run(ctx, args):
    args = parse_args(args)
    u = _user(ctx)
    ref = pick_any(args, "id", "name", "title", "工具", "名称", "标题", "工具名")
    if ref is None or str(ref).strip() == "":
        raise HandError('缺少工具 id 或名称（先用 tool.list 看你的工具，例如 {"id":3,"inputs":{"days":2}}）')
    inputs = pick_any(args, "inputs", "input", "params", "参数", "输入")
    if inputs is None:
        inputs = {k: v for k, v in args.items()
                  if k not in ("id", "name", "title", "工具", "名称", "标题", "工具名")}
    elif isinstance(inputs, str):
        try:
            import json as _json
            inputs = _json.loads(inputs)
        except Exception:  # noqa: BLE001
            raise HandError('inputs 必须是对象，如 {"days":2,"hours":7.5}') from None
    try:
        r = M.run_for_user(u, ref, inputs)
    except LookupError as e:
        raise HandError(str(e)) from None
    if not r.get("ok"):
        raise HandError(r.get("error") or "工具执行失败")
    return f"【工具「{r.get('tool')}」结果】\n{r.get('text') or ''}".strip()


def _run_remove(ctx, args):
    args = parse_args(args)
    u = _user(ctx)
    ref = pick_any(args, "id", "name", "title", "工具", "名称", "标题")
    if ref is None:
        raise HandError('缺少 id 或名称（例如 {"id":3} 或 {"name":"请假天数估算"}）')
    try:
        x = M.remove(u, ref)
    except LookupError as e:
        raise HandError(str(e)) from None
    return f"已删除我的工具 #{x['id']}「{x['name']}」（历史调用记录保留）。"


register_action({
    "id": "tool.make", "label": "沉淀我的工具", "aliases": ["做成工具", "沉淀工具", "新建小工具", "tool.make"],
    "hand": "tools", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "把反复要办的事沉淀成我自己的可执行工具（mode=calc 计算器 / action 一键只读查询 / guide 做法说明）；同名会更新",
    "params": ('how 用 JSON：{"name":"请假天数估算","desc":"按天数和每天工时折算天数",'
               '"run":{"mode":"calc","fields":[{"key":"days","label":"天数"},{"key":"hours","label":"每天工时","default":"8"}],'
               '"formula":"days*hours/8","result_label":"折合天数","result_unit":"天"}}；'
               'action 型：{"name":"我的待审批","run":{"mode":"action","action":"approvals.list","params":{"status":"pending"}}}；'
               'guide 型：{"name":"报销单怎么填","run":{"mode":"guide","steps":"…","example":"报销单要准备什么材料？"}}'),
    "run": _run_make,
})
register_action({
    "id": "tool.run", "label": "执行我的工具", "aliases": ["用我的工具", "调用工具", "执行工具", "tool.run"],
    "hand": "tools", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "直接执行我名下的工具（0 算力：calc 算结果、action 调只读动作、guide 返回做法）。员工提到某件重复事项且我的工具里有对应的，直接调它，不要重新推流程",
    "params": 'how 用 JSON：{"id":3,"inputs":{"days":2,"hours":7.5}}（也可用 "name":"工具名"）',
    "run": _run_run,
})
register_action({
    "id": "tool.remove", "label": "删除我的工具", "aliases": ["删掉工具", "移除工具", "tool.remove"],
    "hand": "tools", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "删除我名下的某个工具（只能删自己的）",
    "params": 'how 用 JSON：{"id":3} 或 {"name":"工具名"}', "run": _run_remove,
})
