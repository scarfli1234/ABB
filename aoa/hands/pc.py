"""手：同账号 PC 联动（仅本人；员工/管理员都可用自己的 PC 助手）。

- pc.status：看同账号 PC 是否在线（PC 浏览器在线 / PC 助手在线），以及各台 PC 当前被员工授权的动作与目录
- pc.remote：让在线的 PC 助手执行动作（list_dir/read_file/write_file/replace_text/create_file），
  只能做员工本人已在其电脑上授权的动作、在已授权的工作目录内；未授权会如实提示去授权。
- pc.grant：员工本人给自己的电脑授权/收回动作与目录（那是员工负责的办公电脑，授权由员工决定）。
"""
import json

from .. import pclink
from . import register_action
from .util import HandError, clip, parse_args, pick_any

_ACTION_ALIAS = {
    "列目录": "list_dir", "看目录": "list_dir", "ls": "list_dir",
    "读文件": "read_file", "看文件": "read_file",
    "写文件": "write_file", "改文件": "write_file",
    "替换": "replace_text", "替换文本": "replace_text",
    "新建": "create_file", "新建文件": "create_file",
}


def _d(args):
    return parse_args(args) if not isinstance(args, dict) else dict(args)


def _user(ctx):
    return (ctx or {}).get("user") or {}


def _status_run(ctx, args):
    uname = _user(ctx).get("username") or ""
    if not uname:
        raise HandError("未识别当前账号")
    r = pclink.presence_list(uname)
    lines = [f"同账号设备状态：PC 在线={'是' if r['pc_online'] else '否'}"
             f"（PC浏览器在线={'是' if r['pc_browser_online'] else '否'}；PC助手在线={'是' if r['pc_agent_online'] else '否'}）"]
    for d in r.get("devices") or []:
        lines.append(f"- {d['kind']}｜{'在线' if d['online'] else '离线'}｜最后活动 {d['last_seen']}")
    agents = pclink.agents_list(uname)
    if agents:
        lines.append("已配对的 PC 助手（授权由员工本人决定，可在 AOA「我的电脑」面板修改）：")
        for a in agents:
            pm = a.get("perm") or {}
            lines.append(f"- {a.get('name')}（{a.get('agent_id')}，{'在线' if a.get('online') else '离线'}，"
                         f"最后在线 {a.get('last_seen') or '—'}）｜已授权动作：{'、'.join(pm.get('actions') or []) or '无'}"
                         f"｜已授权目录：{'、'.join(pm.get('roots') or []) or '无'}")
    else:
        lines.append("该账号还没有配对的 PC 助手：需在 PC 上运行 AOA PC 助手并配对。")
    if not r.get("pc_agent_online"):
        lines.append("PC 助手未在线：在 PC 上运行 AOA PC 助手并配对后可用（手机网页顶部也能看到 PC 在线标记）。")
    return "\n".join(lines)


def _remote_run(ctx, args):
    uname = _user(ctx).get("username") or ""
    if not uname:
        raise HandError("未识别当前账号")
    d = _d(args)
    act = str(pick_any(d, "action", "op", "动作", "操作") or "").strip()
    act = _ACTION_ALIAS.get(act, act)
    if not act:
        raise HandError("需要 action（list_dir/read_file/write_file/replace_text/create_file）")
    params = pick_any(d, "params", "参数", "data")
    if isinstance(params, str) and params.strip().startswith("{"):
        try:
            params = json.loads(params)
        except Exception:  # noqa: BLE001
            params = {}
    if not isinstance(params, dict):
        params = {}
    for k, v in d.items():
        if k in ("action", "op", "动作", "操作", "params", "参数", "data", "_raw"):
            continue
        params.setdefault(k, v)
    if "path" in params:
        params["path"] = str(params["path"])[:500]
    try:
        timeout = float(pick_any(d, "timeout", "超时") or 15)
    except Exception:  # noqa: BLE001
        timeout = 15
    r = pclink.task_create(uname, act, params, timeout=timeout)
    if not r.get("ok"):
        raise HandError(r.get("error") or "创建远程任务失败")
    tid = r["task_id"]
    t = pclink.wait_task(uname, tid, timeout=max(2, min(60, timeout)))
    if not t:
        raise HandError("任务不存在")
    if t.get("status") in ("queued", "delivered"):
        return (f"已把任务发给 PC（任务 {tid}，动作 {act}），但 {int(timeout)} 秒内 PC 还没回结果——"
                f"可能 PC 助手刚休眠/离线；稍后用 pc.status 看在线状态，或重试。")
    if t.get("status") == "expired":
        return f"任务已过期（{tid}）：PC 助手长时间未领取。"
    if t.get("ok"):
        return clip(f"PC 已执行（{act}，任务 {tid}）：\n{t.get('output') or '（无输出）'}", 8000)
    return clip(f"PC 执行失败（{act}，任务 {tid}）：{t.get('error') or '未知错误'}\n{t.get('output') or ''}", 4000)


def _grant_run(ctx, args):
    uname = _user(ctx).get("username") or ""
    if not uname:
        raise HandError("未识别当前账号")
    d = _d(args)
    aid = str(pick_any(d, "agent", "agent_id", "设备", "电脑") or "").strip()
    agents = pclink.agents_list(uname)
    if not agents:
        raise HandError("当前账号还没有配对的 PC 助手（在 PC 上运行 AOA PC 助手并配对后才能授权）")
    if not aid:
        if len(agents) == 1:
            aid = agents[0]["agent_id"]
        else:
            raise HandError("你名下有多台 PC 助手，请指明设备：" + "、".join(
                f"{a['name']}({a['agent_id']})" for a in agents))
    def _lst(*keys):
        for k in keys:
            v = d.get(k)
            if v is None:
                continue
            if isinstance(v, str):
                v = [x.strip() for x in json.loads(v) if str(x).strip()] if v.strip().startswith("[") else [v]
            if isinstance(v, list):
                return [str(x) for x in v if str(x).strip()]
        return None
    acts = _lst("actions", "动作")
    roots = _lst("roots", "dirs", "目录")
    g_acts = _lst("grant_actions", "开启动作", "允许动作")
    r_acts = _lst("revoke_actions", "收回动作", "禁用动作")
    g_roots = _lst("grant_roots", "添加目录", "授权目录")
    r_roots = _lst("revoke_roots", "收回目录", "移除目录")
    if all(x is None for x in (acts, roots, g_acts, r_acts, g_roots, r_roots)):
        raise HandError('需要说明授权什么：例如 {"actions":["list_dir","read_file","replace_text"],"roots":["D:/工作日志"]}'
                        '，或用 grant_actions / grant_roots / revoke_actions / revoke_roots 增减')
    r = pclink.set_permissions(uname, aid, actions=acts, roots=roots, grant_actions=g_acts,
                               grant_roots=g_roots, revoke_actions=r_acts, revoke_roots=r_roots)
    if not r.get("ok"):
        raise HandError(r.get("error") or "设置授权失败")
    pm = r.get("perm") or {}
    return (f"已更新你的电脑「{r.get('name') or aid}」的授权（由你本人决定，随时可改）：\n"
            f"- 动作：{'、'.join(pm.get('actions') or []) or '无'}\n"
            f"- 目录：{'、'.join(pm.get('roots') or []) or '无'}\n"
            f"PC 助手下一次轮询（约 2 秒）就会按新授权执行；未授权的动作/目录在本机会被拒绝。")


register_action({
    "id": "pc.status", "label": "查看同账号 PC 是否在线", "aliases": ["PC在线吗", "电脑在线", "我的PC", "PC状态", "我的电脑"],
    "hand": "pc", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "查看当前账号下有哪些设备在线（PC 浏览器 / PC 助手 / 手机），以及各台 PC 已授权的动作和目录（授权由员工本人决定）",
    "params": "无需参数",
    "run": _status_run,
})

register_action({
    "id": "pc.grant", "label": "给我的电脑授权/收回动作与目录", "aliases": ["给电脑授权", "授权我的电脑", "开启远程改文件", "电脑授权目录", "收回电脑授权"],
    "hand": "pc", "kind": "write", "risk": "medium", "min_scope": "self",
    "desc": "【仅在员工本人明确要求时调用】员工是办公电脑的主人：用这个动作给自己的 PC 助手授权允许的动作"
            "（list_dir/read_file/write_file/replace_text/create_file）与工作目录（roots），或收回；"
            "只能改自己账号名下的 PC 助手，别人的动不了。授权变化后 PC 助手轮询即生效，本机强制校验。",
    "params": 'how 用 JSON：整体设置 {"actions":["list_dir","read_file","replace_text"],"roots":["D:/工作日志"]}；'
              '增减 {"grant_actions":["write_file"]} / {"grant_roots":["D:/资料"]} / {"revoke_actions":["write_file"]}；'
              '多台 PC 时加 "agent":"pc_xxxxxxxx"',
    "run": _grant_run,
})

register_action({
    "id": "pc.remote", "label": "让我的PC执行文件操作（远程协助）", "aliases": ["让PC改文件", "远程改文件", "PC上执行", "电脑上改", "远程协助"],
    "hand": "pc", "kind": "write", "risk": "medium", "min_scope": "self",
    "desc": "让同账号在线的 PC 助手执行文件操作（只能做员工本人已在这台电脑上授权的动作、在已授权目录内）：list_dir 列目录 / "
            "read_file 读文件 / replace_text 替换文本 / write_file 写文件 / create_file 新建文件（改/写前自动备份）；"
            "仅本人可用；若返回未授权，把提示原样告诉员工，由员工决定是否授权（pc.grant 或 AOA「我的电脑」面板）",
    "params": 'how 用 JSON：{"action":"replace_text","path":"D:/工作日志/_wtest.txt","old":"旧","new":"新"}；'
              '{"action":"list_dir","path":"D:/工作日志"}；{"action":"read_file","path":"..."}',
    "run": _remote_run,
})
