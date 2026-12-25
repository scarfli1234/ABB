"""手机 ↔ 同账号 PC 联动（Presence + 远程任务队列）。

- presence：浏览器（PC/手机）定期 ping，服务端记录同一账号下在线设备（PC 在线检测）。
- PC Agent 配对：PC 网页登录后取配对码 → 本机 AOA PC 助手用配对码换取长期 agent token（不接触用户密码）。
- 远程任务：手机端（AOA 对话 pc.remote 或 API）提交动作（列目录/读文件/写文件/替换文本/新建文件），
  PC 助手轮询领取并执行，结果回传。
- 权限归属：授权（允许哪些动作、哪些工作目录）由**员工本人**决定（那是他负责的办公电脑）——
  配对后默认只开放只读（list_dir/read_file）且只带 PC 本机 config 里声明的初始目录；
  员工在 AOA 的「我的电脑」面板（或对话里让 AOA 调用 pc.grant）勾选/添加目录即生效，可随时收回；
  PC 助手每次轮询拿到最新授权并在本机强制校验。
"""
import datetime as dt
import json
import os
import secrets
import threading
import time

from . import config

_LOCK = threading.Lock()
_PRESENCE = {}      # username -> {device_id: {kind, ua, ip, last}}
_PAIR = {}          # code -> {username, exp}
_TASKS = {}         # task_id -> {...}
_AGENTS = {}        # token -> {username, name, created, last_seen, agent_id}
_LOADED = False

ONLINE_SEC = 50
PAIR_TTL = 300
TASK_TTL = 900
READ_ACTIONS = ("list_dir", "read_file")
WRITE_ACTIONS = ("write_file", "replace_text", "create_file")
ALLOWED_ACTIONS = READ_ACTIONS + WRITE_ACTIONS
DEFAULT_ACTIONS = list(READ_ACTIONS)     # 配对后默认只给只读动作；写动作由员工自己勾选
MAX_ROOTS = 12


def _dir():
    d = os.path.join(config.pdir("data_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"),
                     "pclink")
    os.makedirs(d, exist_ok=True)
    return d


def _agents_path():
    return os.path.join(_dir(), "agents.json")


def _load_agents():
    global _LOADED
    with _LOCK:
        if _LOADED:
            return
        try:
            with open(_agents_path(), encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                _AGENTS.update(d)
        except Exception:  # noqa: BLE001
            pass
        _LOADED = True


def _save_agents():
    try:
        with open(_agents_path(), "w", encoding="utf-8") as f:
            json.dump(_AGENTS, f, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        pass


def _now():
    return time.time()


def _ts(t=None):
    return dt.datetime.fromtimestamp(t or time.time()).strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------- presence
def presence_ping(username, device_id, kind, ua="", ip=""):
    now = _now()
    did = str(device_id or "unknown")[:64]
    k = "mobile" if str(kind).lower() in ("mobile", "phone", "h5") else ("pc_agent" if str(kind).lower() == "pc_agent" else "pc")
    with _LOCK:
        u = _PRESENCE.setdefault(username, {})
        u[did] = {"device_id": did, "kind": k, "ua": str(ua or "")[:160], "ip": str(ip or "")[:64], "last": now}
    return presence_list(username)


def presence_list(username):
    now = _now()
    with _LOCK:
        devs = list((_PRESENCE.get(username) or {}).values())
    out = []
    for d in devs:
        online = (now - d.get("last", 0)) <= ONLINE_SEC
        out.append({"device_id": d["device_id"], "kind": d["kind"], "online": online,
                    "last_seen": _ts(d.get("last")), "last_ts": d.get("last", 0),
                    "ua": d.get("ua", "")})
    out.sort(key=lambda x: -x["last_ts"])
    pc_browser = any(x["online"] and x["kind"] == "pc" for x in out)
    pc_agent = any(x["online"] and x["kind"] == "pc_agent" for x in out)
    return {"devices": out, "pc_online": bool(pc_browser or pc_agent),
            "pc_browser_online": bool(pc_browser), "pc_agent_online": bool(pc_agent)}


def _agent_online(username):
    now = _now()
    with _LOCK:
        return [a for t, a in _AGENTS.items() if a.get("username") == username and (now - a.get("last_seen", 0)) <= ONLINE_SEC]


# ---------------------------------------------------------------- pairing / agent
def pair_create(username):
    code = "%06d" % secrets.randbelow(1000000)
    with _LOCK:
        _PAIR[code] = {"username": username, "exp": _now() + PAIR_TTL}
        # 清理过期
        for c, v in list(_PAIR.items()):
            if v.get("exp", 0) < _now():
                _PAIR.pop(c, None)
    return {"code": code, "expires_in": PAIR_TTL}


def _norm_path(p):
    """仅用于服务端粗校验（PC 端会用 realpath 再校验一次）：统一正斜杠、小写、去尾部斜杠。"""
    x = str(p or "").strip().strip('"').strip("'").replace("\\", "/")
    while "//" in x:
        x = x.replace("//", "/")
    x = x.rstrip("/")
    return x.lower()


def _path_in_roots(path, roots):
    """相对路径按第一个授权目录解析；绝对路径须落在某个授权目录下（前缀+边界匹配）。"""
    roots = [_norm_path(r) for r in (roots or []) if str(r or "").strip()]
    if not roots:
        return False
    x = _norm_path(path)
    if not x:
        return False
    is_abs = x.startswith("/") or (len(x) > 1 and x[1] == ":")
    if not is_abs:
        x = roots[0] + "/" + x.lstrip("/")
    for r in roots:
        if x == r or x.startswith(r + "/"):
            return True
    return False


def _clean_roots(roots):
    out = []
    for r in (roots or []):
        if isinstance(r, dict):
            r = r.get("path") or r.get("dir") or r.get("目录") or ""
        x = str(r or "").strip().strip('"').strip("'").replace("\\", "/")
        if not x:
            continue
        x = x[:240]
        if x not in out:
            out.append(x)
        if len(out) >= MAX_ROOTS:
            break
    return out


def _clean_actions(actions):
    out = []
    for a in (actions or []):
        x = str(a or "").strip()
        if x in ALLOWED_ACTIONS and x not in out:
            out.append(x)
    return [a for a in ALLOWED_ACTIONS if a in out]


def agent_register(code, name="", roots=None):
    _load_agents()
    now = _now()
    with _LOCK:
        p = _PAIR.get(str(code or "").strip())
        if not p or p.get("exp", 0) < now:
            return {"ok": False, "error": "配对码无效或已过期（在已登录的 PC 网页重新生成配对码）"}
        username = p["username"]
        _PAIR.pop(str(code).strip(), None)
        token = secrets.token_hex(24)
        aid = "pc_" + secrets.token_hex(4)
        # 初始授权：只读动作 + PC 本机 config 里声明的初始目录（员工本机配置）；写动作/新目录需员工本人再授权
        _AGENTS[token] = {"username": username, "name": str(name or "我的PC")[:40], "agent_id": aid,
                          "created": _ts(now), "last_seen": now, "paired_by": username,
                          "perm": {"actions": list(DEFAULT_ACTIONS), "roots": _clean_roots(roots),
                                   "updated": _ts(now)}}
        _save_agents()
    return {"ok": True, "username": username, "agent_id": aid, "token": token}


def _agent_by_token(token):
    _load_agents()
    tok = str(token or "").strip()
    if not tok:
        return None
    with _LOCK:
        a = _AGENTS.get(tok)
    return a


def _agent_perm(a):
    pm = (a or {}).get("perm") or {}
    acts = _clean_actions(pm.get("actions"))
    roots = _clean_roots(pm.get("roots") or [])
    return {"actions": acts, "roots": roots, "updated": pm.get("updated") or ""}


def agents_list(username):
    """该账号下已配对的 PC 助手及其当前授权（不暴露 token）。"""
    _load_agents()
    now = _now()
    out = []
    with _LOCK:
        for tok, a in _AGENTS.items():
            if a.get("username") != username:
                continue
            out.append({"agent_id": a.get("agent_id"), "name": a.get("name") or "我的PC",
                        "online": (now - a.get("last_seen", 0)) <= ONLINE_SEC,
                        "last_seen": _ts(a.get("last_seen")) if a.get("last_seen") else "",
                        "created": a.get("created") or "", "perm": _agent_perm(a)})
    out.sort(key=lambda x: (not x["online"], x["name"]))
    return out


def set_permissions(username, agent_id, actions=None, roots=None, grant_actions=None,
                    grant_roots=None, revoke_actions=None, revoke_roots=None):
    """员工本人给自己的 PC 助手设置授权（该账号只能改自己名下的 PC 助手）。

    - actions/roots 传了就是整体替换（set）；grant_*/revoke_* 是在原有基础上增减。
    """
    _load_agents()
    with _LOCK:
        hit = None
        for tok, a in _AGENTS.items():
            if a.get("username") == username and a.get("agent_id") == str(agent_id or "").strip():
                hit = a
                break
        if hit is None:
            return {"ok": False, "error": "未找到你的这台 PC 助手（或在别人账号名下）"}
        cur = _agent_perm(hit)
        acts = list(cur["actions"])
        rts = list(cur["roots"])
        if actions is not None:
            acts = [x for x in _clean_actions(actions) if x in ALLOWED_ACTIONS]
        if roots is not None:
            rts = _clean_roots(roots)
        for x in _clean_actions(grant_actions or []):
            if x not in acts:
                acts.append(x)
        for x in (revoke_actions or []):
            x = str(x or "").strip()
            if x in acts:
                acts.remove(x)
        for r in _clean_roots(grant_roots or []):
            if r not in rts and len(rts) < MAX_ROOTS:
                rts.append(r)
        for r in (revoke_roots or []):
            x = _norm_path(r)
            rts = [y for y in rts if _norm_path(y) != x]
        hit["perm"] = {"actions": _clean_actions(acts), "roots": _clean_roots(rts), "updated": _ts()}
        _save_agents()
        perm = _agent_perm(hit)
        name = hit.get("name")
    return {"ok": True, "agent_id": agent_id, "name": name, "perm": perm}


def _pick_agent(username, action, path=""):
    """选一个在线、且员工已授权该动作（及目录）的 PC 助手；返回 (agent, 错误信息)。"""
    now = _now()
    with _LOCK:
        cands = [a for a in _AGENTS.values() if a.get("username") == username]
    online = [a for a in cands if (now - a.get("last_seen", 0)) <= ONLINE_SEC]
    if not online:
        return None, "你账号的 PC 助手当前未在线：需在 PC 上运行 AOA PC 助手（已配对），并保持联网"
    for a in online:
        pm = _agent_perm(a)
        if action in pm["actions"] and (not path or _path_in_roots(path, pm["roots"])):
            return a, ""
    a = online[0]
    pm = _agent_perm(a)
    if action not in pm["actions"]:
        return None, (f"你的电脑「{a.get('name') or '我的PC'}」还没授权这个操作（{action}）。"
                      f"这是你负责的电脑，授权由你自己决定：在电脑上打开 AOA 的「我的电脑」面板勾选，"
                      f"或直接跟我说「给我的电脑开启{action}」。当前已授权：{'、'.join(pm['actions']) or '无'}")
    if path and not pm["roots"]:
        return None, (f"你的电脑「{a.get('name') or '我的PC'}」还没有授权任何工作目录。"
                      f"请在 AOA「我的电脑」面板里把要操作的文件夹加进授权范围（例如 D:/工作日志），"
                      f"或直接跟我说「给我的电脑授权目录 D:/工作日志」。")
    return None, (f"目录不在授权范围：{path}。当前已授权目录：{'、'.join(pm['roots']) or '无'}。"
                  f"需要的话在 AOA「我的电脑」面板里添加该目录。")


def agent_poll(token):
    a = _agent_by_token(token)
    if not a:
        return {"ok": False, "error": "agent token 无效"}
    now = _now()
    a["last_seen"] = now
    username = a["username"]
    # 让 presence 里也体现 agent 在线（合成设备）
    presence_ping(username, "agent:" + a["agent_id"], "pc_agent", "aoa-pc-agent")
    out = []
    with _LOCK:
        for tid, t in list(_TASKS.items()):
            if t.get("username") == username and t.get("status") == "queued" and t.get("agent") in (None, a["agent_id"]):
                t["status"] = "delivered"
                t["agent"] = a["agent_id"]
                t["delivered_at"] = _ts(now)
                out.append({"task_id": tid, "action": t["action"], "params": t["params"]})
        # 过期清理
        for tid, t in list(_TASKS.items()):
            if now - t.get("created_ts", now) > TASK_TTL and t.get("status") in ("queued", "delivered"):
                t["status"] = "expired"
        perm = _agent_perm(a)
    return {"ok": True, "agent_id": a["agent_id"], "tasks": out, "perm": perm}


def agent_result(token, task_id, ok, output, error=""):
    a = _agent_by_token(token)
    if not a:
        return {"ok": False, "error": "agent token 无效"}
    a["last_seen"] = _now()
    with _LOCK:
        t = _TASKS.get(str(task_id or ""))
        if not t:
            return {"ok": False, "error": "任务不存在"}
        if t.get("username") != a["username"]:
            return {"ok": False, "error": "任务不属于该账号"}
        t["status"] = "done" if ok else "failed"
        t["ok"] = bool(ok)
        t["output"] = str(output or "")[:6000]
        t["error"] = str(error or "")[:1000]
        t["done_at"] = _ts()
    return {"ok": True}


# ---------------------------------------------------------------- tasks
def task_create(username, action, params, timeout=15):
    act = str(action or "").strip()
    if act not in ALLOWED_ACTIONS:
        return {"ok": False, "error": f"不支持的远程动作：{act}（支持：{'、'.join(ALLOWED_ACTIONS)}）"}
    if not isinstance(params, dict):
        params = {}
    path = str(params.get("path") or "")
    agent, err = _pick_agent(username, act, path)
    if agent is None:
        return {"ok": False, "error": err}
    tid = "t_" + secrets.token_hex(6)
    with _LOCK:
        _TASKS[tid] = {"task_id": tid, "username": username, "agent": agent.get("agent_id"),
                       "agent_name": agent.get("name") or "我的PC", "action": act, "params": params,
                       "status": "queued", "created": _ts(), "created_ts": _now(),
                       "output": "", "error": "", "ok": None}
    return {"ok": True, "task_id": tid, "agent": agent.get("agent_id"), "agent_name": agent.get("name") or "我的PC"}


def task_get(username, task_id):
    with _LOCK:
        t = _TASKS.get(str(task_id or ""))
        if not t or t.get("username") != username:
            return None
        return dict(t)


def tasks_list(username, limit=20):
    with _LOCK:
        rows = [dict(t) for t in _TASKS.values() if t.get("username") == username]
    rows.sort(key=lambda x: -x.get("created_ts", 0))
    return rows[:limit]


def wait_task(username, task_id, timeout=15):
    end = _now() + max(0.5, float(timeout))
    while _now() < end:
        t = task_get(username, task_id)
        if t and t.get("status") in ("done", "failed", "expired"):
            return t
        time.sleep(0.4)
    return task_get(username, task_id)
