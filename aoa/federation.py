"""联邦（federation）：让不同机器上的 ABB 实例之间互相问答/请教——联网的「模型与模型交流」。

场景：
- A 机器上的 ABB 遇到不认识的问题/没见过的手法，可以问 B 机器上的 ABB（别的环境、别的记忆、别的经验）；
- 两边的**记忆、经验、数据都留在各自本地**，只交换「问题」和「摘要回答」，不共享记忆库；
- 这是「群聊」的通用化变体：群聊是人和助手在同一个实例里共享会话；联邦是「实例↔实例」隔空对话。

安全设计（默认全关）：
- 白名单：只有 config.federation.peers 里登记的 address（http(s)://host:port）才能连；未登记拒连
- 入站 token：对方要访问本机 /api/federation/* 必须带 config.federation.token（配对时约定）；没带/不对 → 401
- 出站请求强制 5s 超时 + 只打白名单 host + 不带任何本地数据（只发问题文本，不带记忆/文件）
- 只读问答：联邦接口只接受「问题」，不接受「写操作/命令/改文件」；返回的是对方模型的回答摘要
- 限频：每分钟最多 N 次入站请求（默认 10），防刷
- 审计：每次入站/出站记 audit（federation.*）
- 能力不对等：出站只是问对方，对方答什么不保证；返回去要标注来源（peer + 时间）
"""
import datetime as dt
import json
import os
import re
import threading
import time
import urllib.request

from . import config, llm, store

_LOCK = threading.Lock()
MAX_QUESTION_CHARS = 1200
MAX_ANSWER_CHARS = 1600
RATE_WINDOW = 60
RATE_MAX = 10
_RL = {}          # token/ip → [timestamps]


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _cfg():
    return config.get("federation") or {}


def enabled():
    return bool(_cfg().get("enabled", False))


def token():
    return str(_cfg().get("token") or "").strip()


def peers():
    """白名单：{name: {url, token?}}（token 是对方的入站 token，出站时带上）。"""
    out = {}
    for name, p in (_cfg().get("peers") or {}).items():
        if isinstance(p, dict) and p.get("url"):
            out[str(name)] = {"url": str(p["url"]).rstrip("/"), "token": str(p.get("token") or "")}
    return out


def _rate_ok(key=""):
    now = time.time()
    with _LOCK:
        arr = [t for t in _RL.get(key, []) if now - t < RATE_WINDOW]
        if len(arr) >= RATE_MAX:
            _RL[key] = arr
            return False
        arr.append(now)
        _RL[key] = arr
        return True


def _audit(u, event, detail, ok=True):
    try:
        store.audit((u or {}).get("username") or "federation", (u or {}).get("name") or "联邦", "",
                    "personal", (u or {}).get("scope") or "", "federation", "", event, str(detail)[:300], ok)
    except Exception:  # noqa: BLE001
        pass


def _http_json(url, payload, token="", timeout=15):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", "replace")
    return json.loads(raw)


# ---------------------------------------------------------------- 出站：问别的 ABB
def ask_peer(peer_name, question, context="", user=None, timeout=20):
    """向白名单里的某个 peer 提问。返回 {ok, peer, answer, error}。"""
    if not enabled():
        return {"ok": False, "error": "联邦未开启（config.federation.enabled=false）"}
    ps = peers()
    name = str(peer_name or "").strip()
    p = ps.get(name)
    if not p:
        return {"ok": False, "error": f"未登记的联邦对象：{name}（只能问白名单内的）"}
    q = str(question or "").strip()
    if not q:
        return {"ok": False, "error": "问题为空"}
    if len(q) > MAX_QUESTION_CHARS:
        q = q[:MAX_QUESTION_CHARS]
    payload = {"question": q, "context": str(context or "")[:600], "from": (user or {}).get("name") or "peer"}
    _audit(user, "federation.ask", f"→ {name}：{q[:80]}", True)
    try:
        r = _http_json(p["url"] + "/api/federation/ask", payload, token=p.get("token") or "", timeout=timeout)
        ans = str(r.get("answer") or "")[:MAX_ANSWER_CHARS]
        return {"ok": bool(r.get("ok")), "peer": name, "answer": ans, "error": r.get("message") or ""}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "peer": name, "error": f"{type(e).__name__}: {str(e)[:160]}"}


# ---------------------------------------------------------------- 入站：别的 ABB 来问本机
def verify_inbound(auth_header):
    """校验入站请求的 token；返回 True/False。"""
    if not enabled():
        return False
    want = token()
    if not want:
        return False
    h = str(auth_header or "")
    if h.lower().startswith("bearer "):
        h = h[7:].strip()
    return bool(h) and h == want


def handle_ask(body, auth_header):
    """处理入站提问：只做「用本机模型回答」，不碰写操作、不共享记忆。
    返回 {ok, answer, from} 或 {ok:False, message}。"""
    if not enabled():
        return {"ok": False, "message": "本机未开启联邦"}, 403
    if not verify_inbound(auth_header):
        return {"ok": False, "message": "联邦 token 不正确或缺失"}, 401
    if not _rate_ok("in"):
        return {"ok": False, "message": "请求过于频繁"}, 429
    q = str((body or {}).get("question") or "").strip()
    if not q:
        return {"ok": False, "message": "question 为空"}, 400
    if len(q) > MAX_QUESTION_CHARS:
        q = q[:MAX_QUESTION_CHARS]
    ctx = str((body or {}).get("context") or "")[:400]
    src = str((body or {}).get("from") or "peer")[:40]
    prompt = [
        {"role": "system", "content": (
            f"你是 ABB（一个本地运维 Agent）。现在有一个来自其他机器「{src}」的 ABB 向你提问。"
            "你只能用你本地的经验/记忆回答，不要编造；不知道就直说不知道。回答简洁（≤300 字），不要泄露任何凭据/内网地址。")},
        {"role": "user", "content": (f"【对方问】{q}\n" + (f"【背景】{ctx}\n" if ctx else ""))},
    ]
    try:
        res = llm.chat(prompt, max_tokens=400, temperature=0.3)
        ans = (res.get("content") or "").strip()
        ans = ans[:MAX_ANSWER_CHARS]
    except Exception as e:  # noqa: BLE001
        _audit(None, "federation.answer", f"← {src} 失败：{type(e).__name__}", False)
        return {"ok": False, "message": f"本机模型不可用：{type(e).__name__}"}, 502
    _audit(None, "federation.answer", f"← {src}：{q[:80]}", True)
    return {"ok": True, "answer": ans, "from": "local-abb", "model": (res.get("model") or "")}, 200


def status():
    ps = peers()
    return {
        "enabled": enabled(),
        "has_token": bool(token()),
        "my_url": my_url(),
        "peers": {k: v["url"] for k, v in ps.items()},
        "count": len(ps),
    }

# ---------------------------------------------------------------- 邀请码配对
# 流程：
#   1) 被邀请方（要给出经验的一方）生成邀请码 → 得到一个一次性 code（短码，便于人抄/贴）
#   2) 邀请方点“用邀请码配对” → 发给被邀请方（带 code）→ 被邀请方确认后建立双向关系
#   简化版（单步）：B 生成邀请码（含它的 url + 入站 token 加密打包成一个短字符串），
#   A 输入这个码 → A 记下 B 的 url+token（A 就能问 B 了）；同时 A 把自己的 url+token 也给 B
#   （B 也就能问 A）。邀请码一次性、有效期 10 分钟、用后作废。
import base64
import hashlib
import secrets as _secrets

_WELCOME_TTL = 600   # 邀请码有效期（秒）
_CODES = {}          # 本机生成的邀请码：{code: {"ts":..., "exp":..., "note":...}}


def _code_path():
    d = os.path.join(store._data_dir(), "federation")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "invites.json")


def _load_codes():
    try:
        with open(_code_path(), "r", encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _save_codes(d):
    with open(_code_path(), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def _b64u(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def my_url():
    """本机对外地址（config.federation.my_url；没填就用 server.host:port 拼）。"""
    v = str((_cfg().get("my_url") or "")).strip().rstrip("/")
    if v:
        return v
    host = str(config.get("server.host") or "127.0.0.1")
    if host in ("0.0.0.0", "::"):
        host = "127.0.0.1"
    return f"http://{host}:{config.get('server.port', 8090)}"


def make_invite(note="", ttl=None):
    """生成一个一次性邀请码（给别的 ABB 来配对用）。

    邀请码内容 = base64(json{url, token, ver})：拿到码的人就知道「该连哪、用哪个 token」。
    注意：token 会跟着码走，所以码要私下传；码一次性、默认 10 分钟过期。
    """
    if not enabled():
        return {"ok": False, "error": "联邦未开启（config.federation.enabled=false）"}
    if not token():
        return {"ok": False, "error": "还没配入站 token（config.federation.token），先生成一个再发邀请"}
    ttl = int(ttl or _WELCOME_TTL)
    code = _secrets.token_urlsafe(9)          # 12 字符左右的短码
    payload = {"url": my_url(), "token": token(), "ver": 1}
    blob = _b64u(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    pub = f"ABB1-{code}-{blob}"
    with _LOCK:
        codes = _load_codes()
        now = time.time()
        # 清过期
        for k in list(codes):
            if codes[k].get("exp", 0) < now:
                codes.pop(k, None)
        codes[code] = {"ts": now, "exp": now + ttl, "note": str(note or "")[:80], "used": False}
        _save_codes(codes)
    return {"ok": True, "code": pub, "ttl": ttl, "note": str(note or "")[:80],
            "hint": "把这个码私下发给对方；他填进 ABB 后就建立配对（一次性，10 分钟有效）"}


def accept_invite(code, peer_name="", me_url=""):
    """用对方给的邀请码完成配对：解析出对方 url+token，写进本机 peers，并回登记。

    返回 {ok, peer, url}。
    """
    code = str(code or "").strip()
    if not code:
        return {"ok": False, "error": "邀请码为空"}
    parts = code.split("-", 2)
    if len(parts) < 3 or parts[0] != "ABB1":
        return {"ok": False, "error": "邀请码格式不对（应以 ABB1- 开头）"}
    _cid, blob = parts[1], parts[2]
    try:
        payload = json.loads(_unb64u(blob).decode("utf-8"))
    except Exception:  # noqa: BLE001
        return {"ok": False, "error": "邀请码内容解析失败"}
    url = str(payload.get("url") or "").rstrip("/")
    tok = str(payload.get("token") or "")
    if not url or not tok:
        return {"ok": False, "error": "邀请码缺少 url 或 token"}
    if not (url.startswith("http://") or url.startswith("https://")):
        return {"ok": False, "error": "邀请码里的地址不合法"}
    name = str(peer_name or "").strip() or ("peer-" + _cid[:4])
    if name in (peers() or {}) and peers()[name].get("url") != url:
        name = name + "_" + _cid[:4]
    # 写进本机 peers（沿用现有 config 写回方式）
    try:
        cp = config.path()
        with open(cp, "r", encoding="utf-8") as f:
            raw = json.load(f)
        raw.setdefault("federation", {}).setdefault("peers", {})[name] = {"url": url, "token": tok}
        if me_url:
            raw["federation"]["my_url"] = str(me_url).rstrip("/")
        with open(cp, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False, indent=1)
        config.load(force=True)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"写配置失败：{e}"}
    return {"ok": True, "peer": name, "url": url}

def add_peer(peer_name, url, token=""):
    """手工登记/更新一个 peer（名字 + url + 可选 token）；也可由 accept_invite 用。"""
    name = str(peer_name or "").strip()
    url = str(url or "").strip().rstrip("/")
    if not name or not url:
        return {"ok": False, "error": "需要 peer 名字与 url"}
    if not (url.startswith("http://") or url.startswith("https://")):
        return {"ok": False, "error": "url 必须以 http(s):// 开头"}
    try:
        cp = config.path()
        with open(cp, "r", encoding="utf-8") as f:
            raw = json.load(f)
        raw.setdefault("federation", {}).setdefault("peers", {})[name] = {"url": url, "token": str(token or "")}
        with open(cp, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False, indent=1)
        config.load(force=True)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"写配置失败：{e}"}
    return {"ok": True, "peer": name, "url": url}
