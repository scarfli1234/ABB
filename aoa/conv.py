"""多人共享会话（群聊）—— 从 AIHub 移植，适配 AOA 的非流式 llm 与本地账号。

设计原则（沿用 AIHub，2026-11-11 实战验证过的）：
1. 对话内容共享，数据权限各管各的：每个人用自己的 token 提问，run_round(user=提问人)
   保证查到的数据按提问人的 scope 收窄。回答本身全群可见，所以每条消息有 private_to。
2. 只有成员能读能写，非成员连标题都拉不到。
3. 增量拉取：前端按 last_id 长轮询，服务端挂起直到有新消息。

与 AIHub 的差异（AOA 特有）：
- llm 是非流式的 chat()，没有 stream()：草稿逐字用不上，改为"落库后一次性推送"，
  typing 只做"正在想…"占位（不逐字）。
- 没有 run_agent()：群聊发言与 @助手 统一走 AOA 的 core.run_round（有界自主循环）。
- 群聊即 agent：自动接话走 run_round(group_chat=True)——同一套自适应内核，能查真实数据、
  能读写记忆自优化；内核层只放行只读+记忆动作、收紧轮次。纯对话 chime_chat 仅作模型不可用时的降级。
"""
import datetime as dt
import os
import re
import sqlite3
import threading
import time
import uuid

from . import config, llm, store

DB_PATH = os.path.join(store._data_dir(), "aoa_conv.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS conv (
  id       TEXT PRIMARY KEY,
  title    TEXT NOT NULL,
  owner    TEXT NOT NULL,
  created  INTEGER NOT NULL,
  updated  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS conv_member (
  cid      TEXT NOT NULL,
  username TEXT NOT NULL,
  name     TEXT,
  dept     TEXT,
  role     TEXT,
  joined   INTEGER,
  PRIMARY KEY (cid, username)
);
CREATE TABLE IF NOT EXISTS conv_msg (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  cid         TEXT NOT NULL,
  author      TEXT NOT NULL,
  author_name TEXT,
  role        TEXT NOT NULL,
  content     TEXT,
  private_to  TEXT,
  msg_type    TEXT DEFAULT 'chat',
  created     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_conv_msg_cid ON conv_msg(cid, id);
CREATE INDEX IF NOT EXISTS ix_conv_member_user ON conv_member(username);
"""

_LOCK = threading.Lock()          # 保护写操作（与 store 分开，避免死锁）
_COND_LOCK = threading.Lock()
_CONDS = {}                        # cid -> threading.Condition（长轮询通知）

# 在线状态：内存，长轮询即心跳
_PRESENCE = {}
_PRES_LOCK = threading.Lock()
ONLINE_WINDOW = 50

# 助手"正在想"：内存，落库时清除，避免前端卡住占位
_TYPING = {}
_TYPING_LOCK = threading.Lock()
TYPING_TTL = 90

# 正在生成的草稿：AOA 非流式，没有逐字；这里只保留"占位"语义不用，
# 保留函数签名是为了让 server/ui 的 wait_for_msgs 逻辑一致（draft_seq 触发唤醒）。
_DRAFT = {}
_DRAFT_LOCK = threading.Lock()


def init():
    with _LOCK:
        c = _conn()
        try:
            c.executescript(_SCHEMA)
            c.commit()
        finally:
            c.close()


def _conn():
    d = os.path.dirname(DB_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


def _cond(cid):
    with _COND_LOCK:
        c = _CONDS.get(cid)
        if c is None:
            c = threading.Condition()
            _CONDS[cid] = c
        return c


# ------------------------------------------------------------------ 在线 / typing / 草稿
def touch(cid, username):
    if not cid or not username:
        return
    with _PRES_LOCK:
        _PRESENCE[(cid, username.lower())] = time.time()


def online_set(cid):
    now = time.time()
    with _PRES_LOCK:
        return {u for (c, u), ts in _PRESENCE.items() if c == cid and now - ts < ONLINE_WINDOW}


def set_typing(cid, on=True):
    with _TYPING_LOCK:
        if on:
            _TYPING[cid] = time.time()
        else:
            _TYPING.pop(cid, None)


def is_typing(cid):
    with _TYPING_LOCK:
        t = _TYPING.get(cid)
        if not t:
            return False
        if time.time() - t > TYPING_TTL:
            _TYPING.pop(cid, None)
            return False
        return True


def set_draft(cid, text, who=""):
    """非流式模型不做逐字，但保留 seq 唤醒：落库前一次性把整段放进草稿。"""
    with _DRAFT_LOCK:
        d = _DRAFT.get(cid) or {"seq": 0}
        d["text"] = text or ""
        d["who"] = who or ""
        d["seq"] = int(d.get("seq") or 0) + 1
        d["at"] = time.time()
        _DRAFT[cid] = d
    with _cond(cid):
        _cond(cid).notify_all()


def get_draft(cid):
    with _DRAFT_LOCK:
        d = _DRAFT.get(cid)
        if not d or not (d.get("text") or "").strip():
            return None
        return {"text": d["text"], "seq": d["seq"], "who": d.get("who") or ""}


def clear_draft(cid):
    with _DRAFT_LOCK:
        had = _DRAFT.pop(cid, None)
    if had:
        with _cond(cid):
            _cond(cid).notify_all()


# ------------------------------------------------------------------ 会话
def create(title, owner, owner_name="", members=None):
    cid = "c" + uuid.uuid4().hex[:12]
    now = int(time.time())
    t = (title or "").strip() or "未命名对话"
    with _LOCK:
        c = _conn()
        try:
            c.execute("INSERT INTO conv(id,title,owner,created,updated) VALUES(?,?,?,?,?)",
                      (cid, t[:60], owner, now, now))
            rows = [(cid, owner, owner_name or owner, "", "owner", now)]
            for m in (members or []):
                u = (m.get("username") or "").strip().lower()
                if not u or u == owner:
                    continue
                rows.append((cid, u, m.get("name") or u, m.get("dept") or "", "member", now))
            c.executemany("INSERT OR IGNORE INTO conv_member(cid,username,name,dept,role,joined) VALUES(?,?,?,?,?,?)", rows)
            c.commit()
            return cid
        finally:
            c.close()


def add_members(cid, members):
    now = int(time.time())
    with _LOCK:
        c = _conn()
        try:
            exist = {r["username"] for r in c.execute("SELECT username FROM conv_member WHERE cid=?", (cid,))}
            add = []
            for m in (members or []):
                u = (m.get("username") or "").strip().lower()
                if not u or u in exist:
                    continue
                c.execute("INSERT OR IGNORE INTO conv_member(cid,username,name,dept,role,joined) VALUES(?,?,?,?,?,?)",
                          (cid, u, m.get("name") or u, m.get("dept") or "", "member", now))
                add.append(u)
            if add:
                c.execute("UPDATE conv SET updated=? WHERE id=?", (now, cid))
            c.commit()
            return add
        finally:
            c.close()


def is_owner(cid, username):
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT owner FROM conv WHERE id=?", (cid,)).fetchone()
            return bool(r) and (r["owner"] or "").lower() == (username or "").lower()
        finally:
            c.close()


def get_conv(cid):
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT id,title,owner,created,updated FROM conv WHERE id=?", (cid,)).fetchone()
            return dict(r) if r else None
        finally:
            c.close()


def is_member(cid, username):
    if not cid or not username:
        return False
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT 1 FROM conv_member WHERE cid=? AND username=?",
                          (cid, (username or "").lower())).fetchone()
            return bool(r)
        finally:
            c.close()


def members(cid):
    on = online_set(cid)
    with _LOCK:
        c = _conn()
        try:
            rows = [dict(r) for r in c.execute(
                "SELECT username,name,dept,role,joined FROM conv_member WHERE cid=? "
                "ORDER BY role='owner' DESC, joined", (cid,))]
        finally:
            c.close()
    for r in rows:
        r["online"] = (r.get("username") or "").lower() in on
    return rows


def leave(cid, username):
    with _LOCK:
        c = _conn()
        try:
            row = c.execute("SELECT owner FROM conv WHERE id=?", (cid,)).fetchone()
            if not row:
                return False, "会话不存在"
            if (row["owner"] or "").lower() == (username or "").lower():
                return False, "群主不能退出，可以直接删除该对话"
            c.execute("DELETE FROM conv_member WHERE cid=? AND username=?", (cid, username.lower()))
            c.commit()
            return True, ""
        finally:
            c.close()


def kick(cid, usernames, by=""):
    with _LOCK:
        c = _conn()
        try:
            row = c.execute("SELECT owner FROM conv WHERE id=?", (cid,)).fetchone()
            if not row:
                return []
            owner = (row["owner"] or "").lower()
            if (by or "").lower() != owner:
                return []
            want = {(u or "").lower() for u in usernames if u}
            want.discard(owner)
            got = []
            for u in want:
                cur = c.execute("DELETE FROM conv_member WHERE cid=? AND username=?", (cid, u))
                if cur.rowcount:
                    got.append(u)
            if got:
                c.execute("UPDATE conv SET updated=? WHERE id=?", (int(time.time()), cid))
                c.commit()
            return got
        finally:
            c.close()


def remove(cid, username):
    with _LOCK:
        c = _conn()
        try:
            row = c.execute("SELECT owner FROM conv WHERE id=?", (cid,)).fetchone()
            if not row:
                return False, "会话不存在"
            if (row["owner"] or "").lower() != (username or "").lower():
                return False, "只有群主能删除该对话"
            c.execute("DELETE FROM conv_msg WHERE cid=?", (cid,))
            c.execute("DELETE FROM conv_member WHERE cid=?", (cid,))
            c.execute("DELETE FROM conv WHERE id=?", (cid,))
            c.commit()
            try:
                from . import grouppage as _gp
                _gp.purge(cid)
            except Exception:  # noqa: BLE001
                pass
            return True, ""
        finally:
            c.close()


def list_for(username):
    u = (username or "").lower()
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("""
                SELECT v.id, v.title, v.owner, v.created, v.updated,
                       m.role AS my_role,
                       (SELECT COUNT(*) FROM conv_member x WHERE x.cid=v.id) AS member_count,
                       (SELECT substr(replace(content,char(10),' '),1,60) FROM conv_msg g
                          WHERE g.cid=v.id AND (g.private_to IS NULL OR g.private_to=?)
                          ORDER BY g.id DESC LIMIT 1) AS last_preview,
                       (SELECT MAX(created) FROM conv_msg g WHERE g.cid=v.id) AS last_at
                FROM conv v
                JOIN conv_member m ON m.cid=v.id AND m.username=?
                ORDER BY COALESCE(last_at, v.updated) DESC
                LIMIT 100
            """, (u, u)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["member_count"] = int(d.get("member_count") or 0)
                out.append(d)
            return out
        finally:
            c.close()


# ------------------------------------------------------------------ 消息
def add_msg(cid, author, author_name, role, content, private_to=None, msg_type="chat"):
    now = int(time.time())
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute(
                "INSERT INTO conv_msg(cid,author,author_name,role,content,private_to,msg_type,created) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (cid, (author or "").lower(), author_name or author, role,
                 content or "", (private_to or "").lower() or None, msg_type, now))
            mid = cur.lastrowid
            c.execute("UPDATE conv SET updated=? WHERE id=?", (now, cid))
            c.commit()
        finally:
            c.close()
    with _cond(cid):
        _cond(cid).notify_all()
    return mid


def get_msgs(cid, username, after=0, limit=200):
    u = (username or "").lower()
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("""
                SELECT id, author, author_name, role, content, private_to,
                       COALESCE(msg_type,'chat') AS msg_type, created
                FROM conv_msg
                WHERE cid=? AND id>? AND (private_to IS NULL OR private_to=?)
                ORDER BY id ASC LIMIT ?
            """, (cid, int(after or 0), u, max(1, min(int(limit), 500)))).fetchall()
            return [dict(r) for r in rows]
        finally:
            c.close()


def wait_for_msgs(cid, username, after=0, timeout=24, draft_seq=0):
    """长轮询：挂起直到有新消息/草稿更新，或超时。返回 (msgs, had_new)。"""
    end = time.time() + max(1, int(timeout))
    while True:
        msgs = get_msgs(cid, username, after=after)
        if msgs:
            return msgs, True
        d = get_draft(cid)
        if d and int(d.get("seq") or 0) != int(draft_seq or 0):
            return [], True
        remain = end - time.time()
        if remain <= 0:
            return [], False
        with _cond(cid):
            _cond(cid).wait(min(remain, 5.0))


def last_ai_at(cid):
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT MAX(created) AS t FROM conv_msg WHERE cid=? "
                          "AND role='assistant' AND private_to IS NULL", (cid,)).fetchone()
            return int(r["t"] or 0) if r else 0
        finally:
            c.close()


def last_ai_text(cid):
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT content FROM conv_msg WHERE cid=? AND role='assistant' "
                          "AND private_to IS NULL ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
            return (r["content"] or "") if r else ""
        finally:
            c.close()


def human_turns_since_ai(cid, limit=40):
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT role, content FROM conv_msg WHERE cid=? AND private_to IS NULL "
                             "ORDER BY id DESC LIMIT ?", (cid, max(1, int(limit)))).fetchall()
            turns, chars = 0, 0
            for r in rows:
                if r["role"] == "assistant":
                    break
                txt = (r["content"] or "").strip()
                if txt:
                    turns += 1
                    chars += len(txt)
            return turns, chars
        finally:
            c.close()


def discussion_for_chime(cid, username, limit=8, before_id=0):
    """给"参与讨论"用的历史：只放人说的话，助手自己的发言整条剔除。
    🔴 不放助手原话：模型会整段复读或顺着"我说过了"的占位编造。"""
    u = (username or "").lower()
    with _LOCK:
        c = _conn()
        try:
            if before_id:
                rows = c.execute("""
                    SELECT author_name, role, content FROM conv_msg
                    WHERE cid=? AND id<? AND (private_to IS NULL OR private_to=?)
                    ORDER BY id DESC LIMIT ?
                """, (cid, int(before_id), u, max(1, min(int(limit), 20)) * 2)).fetchall()
            else:
                rows = c.execute("""
                    SELECT author_name, role, content FROM conv_msg
                    WHERE cid=? AND (private_to IS NULL OR private_to=?)
                    ORDER BY id DESC LIMIT ?
                """, (cid, u, max(1, min(int(limit), 20)) * 2)).fetchall()
        finally:
            c.close()
    out = []
    for r in reversed(rows):
        txt = (r["content"] or "").strip()
        if not txt or r["role"] == "assistant":
            continue
        who = r["author_name"] or ""
        out.append({"role": "user", "content": f"[{who}] {txt}"})
    return out


def history_for(cid, username, limit=8):
    """给 @助手 走 run_round 用的历史：只取我可见的消息，保留助手回答。"""
    u = (username or "").lower()
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("""
                SELECT role, author_name, content, private_to FROM conv_msg
                WHERE cid=? AND (private_to IS NULL OR private_to=?)
                ORDER BY id DESC LIMIT ?
            """, (cid, u, max(1, min(int(limit), 30)))).fetchall()
        finally:
            c.close()
    out = []
    for r in reversed(rows):
        txt = (r["content"] or "").strip()
        if not txt:
            continue
        role = "user" if r["role"] == "user" else "assistant"
        if role == "user":
            txt = f"[{r['author_name'] or ''}] {txt}"
        out.append({"role": role, "content": txt})
    return out


def discussion_for_summary(cid, username):
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("""
                SELECT author_name, content FROM conv_msg
                WHERE cid=? AND role='user' AND private_to IS NULL ORDER BY id DESC LIMIT 120
            """, (cid,)).fetchall()
        finally:
            c.close()
    lines = []
    for r in reversed(rows):
        t = (r["content"] or "").strip()
        if t:
            lines.append(f"{r['author_name'] or ''}: {t}")
    return lines, len(lines)


# ------------------------------------------------------------------ 助手参与（规则判"该不该说"，模型判"说什么"）
_CHIME_Q = ("？", "?", "怎么", "如何", "为什么", "为啥", "能不能", "可不可以", "是否",
            "谁", "多少", "几个", "哪些", "什么时候", "哪天", "在哪", "有没有",
            "是不是", "要不要", "行不行", "对不对", "合适吗", "有戏吗")
_CHIME_HELP = ("怎么办", "建议", "帮我想", "帮看", "评估", "确认一下", "定一下",
               "结论", "方案", "风险", "注意什么", "有没有办法", "靠不靠谱", "取舍",
               "划算", "值不值", "帮我", "查一下", "什么情况")
_CHIME_QUIET = ("好", "好的", "行", "可以", "收到", "嗯", "嗯嗯", "ok", "OK", "okay",
                "谢谢", "多谢", "辛苦了", "明白", "了解", "知道了", "在", "稍等", "对",
                "是", "没问题", "开始吧", "那就这样")
CHIME_COOLDOWN = 20


def is_quiet(t):
    parts = [p for p in re.split(r"[，,。.!！~、\s]+", t or "") if p]
    return bool(parts) and all(p in _CHIME_QUIET for p in parts)


def should_chime(cid, text):
    """三态：False=不用交给观察者（太短/纯应答）；None=进入群聊观察队列，由观察者模型决定说/问/记/静默。"""
    t = (text or "").strip()
    if len(t) < 2 or is_quiet(t):
        return False, "太短或纯应答"
    return None, "交给观察者判断"


_CHIME_JUDGE = """下面这些是群里最近的话。每一句都会给你看，但你不必每句都接。
判断最后这一条，你现在要不要开口。

要开口：在问事、征求意见、讨论方案/风险/排期、需要有人推一下结论、有人说的事实明显不对。
不要开口：打招呼、应答（好/收到/嗯）、别人已经答完的问答、纯通报行程、跟你无关的安排、玩笑。

只输出一行：「说」或「不说」，冒号后加不超过 8 字的理由。
例：不说：只是确认收到"""


def chime_judge(text, hist):
    """轻量判定：llm.chat 非流式，只出 20 token。模型不可用时放行。"""
    msgs = [{"role": "system", "content": _CHIME_JUDGE}]
    msgs.extend((hist or [])[-6:])
    msgs.append({"role": "user", "content": "最后这条：" + (text or "")})
    try:
        res = llm.chat(msgs, max_tokens=20, temperature=0.0)
        out = (res.get("content") or "").strip()
    except Exception:  # noqa: BLE001
        return True
    return out.startswith("说") and not out.startswith("不说")


_CHIME_DATA = ("多少", "几人", "几个", "哪些人", "名单", "统计", "数量", "比例", "率",
               "待办", "审批", "超时", "积压", "工号", "到期", "故障", "告警",
               "磁盘", "内存", "备份", "证书", "在岗", "在职", "编制")


def chime_needs_data(text):
    return any(k in (text or "") for k in _CHIME_DATA)


_CHIME_SYS = """你是公司一个工作群里的成员，不是主持人。现在轮到你接一句。
今天 {today}，刚说话的是 {name}（{dept}）。

只输出你要说的那一句，不要解释自己。
1 一句话，40 字以内：要么补一个别人还没提到的要点，要么问一个能推进的问题。
2 不许出现任何人名，不许说"刚才提到/刚才说/你提到"。
3 时间、人名、数字只能来自他们说过的话，不许自己编。
4 不要"首先/其次/综上"，不要客套，不要说自己是 AI。"""

_CHIME_SYS_STRICT = """你是群里的成员，接一句话。
{name} 刚说了话。你只输出一句话：一个判断，或者一个问题，40 字以内。
不许出现人名，不许说"刚才提到"，不许出现具体时间或数字。不要解释。"""


def chime_chat(text, hist, user, strict=False):
    name = user.get("name") or ""
    if strict:
        sysmsg = _CHIME_SYS_STRICT.format(name=name)
    else:
        sysmsg = _CHIME_SYS.format(today=dt.datetime.now().strftime("%Y-%m-%d %A"),
                                   name=name, dept=user.get("dept") or "未登记")
    msgs = [{"role": "system", "content": sysmsg}]
    msgs.extend(hist or [])
    msgs.append({"role": "user", "content": text})
    res = llm.chat(msgs)
    return (res.get("content") or "").strip()


_RE_TELL = re.compile(r"(刚才|刚刚)\s*(提到|说|确认|讲|问|定|表示)")
_RE_TIME = re.compile(r"(周[一二三四五六日天末]|星期[一二三四五六日天]|礼拜[一二三四五六日天]"
                      r"|\d{1,2}\s*[点时](?:半|\d{1,2}\s*分)?|\d{1,2}\s*:\s*\d{2}"
                      r"|[上下]午\s*\d{1,2}\s*点?|\d{1,2}\s*月\s*\d{1,2}\s*[日号])")


def similar(a, b):
    a = re.sub(r"\s+", "", a or "")
    b = re.sub(r"\s+", "", b or "")
    if len(a) < 6 or len(b) < 6:
        return False
    ga = {a[i:i + 2] for i in range(len(a) - 1)}
    gb = {b[i:i + 2] for i in range(len(b) - 1)}
    if not ga or not gb:
        return False
    return len(ga & gb) / max(1, min(len(ga), len(gb))) > 0.6


_DW = {"at": 0, "words": set()}


def _dept_words():
    now = time.time()
    if _DW["words"] and now - _DW["at"] < 300:
        return _DW["words"]
    words = set()
    try:
        from . import org
        people = org._people()
        for d in {(p.get("dept") or "").strip() for p in people.values()}:
            if len(d) < 3:
                continue
            words.add(d)
            core = re.sub(r"(部|组|中心|项目|办)$", "", d)
            if len(core) >= 2:
                words.add(core)
            if len(core) >= 3:
                words.add(core[-2:])
    except Exception:  # noqa: BLE001
        pass
    _DW["words"], _DW["at"] = words, now
    return words


def chime_violation(final, origin):
    """参与发言的硬校验（程序兜底，不指望模型自觉）。"""
    if not final:
        return "空回复"
    if _RE_TELL.search(final):
        return "复述别人说过的话"
    if similar(final, origin):
        return "整句都是在重复别人"
    for m in _RE_TIME.finditer(final):
        frag = re.sub(r"\s+", "", m.group(0))
        if frag and frag not in re.sub(r"\s+", "", origin or ""):
            return f"凭空给出时间「{m.group(0)}」"
    flat_f, flat_o = re.sub(r"\s+", "", final), re.sub(r"\s+", "", origin or "")
    for w in _dept_words():
        if len(w) >= 2 and w in flat_f and w not in flat_o:
            return f"凭空提到「{w}」"
    return ""


# ------------------------------------------------------------------ 群聊参与调度（按会话排队，避免打满模型）
_Q_LOCK = threading.Lock()
_JOB = {}
_BUSY = set()


def schedule_chime(cid, user, text, mid, run_round=None):
    """把新消息排进该群的观察队列（不立即调模型）：等静默窗口结束后成批交给观察者决定说/问/记/静默。"""
    with _Q_LOCK:
        _JOB[cid] = {"user": dict(user), "text": text, "mid": mid, "ts": time.time(), "run_round": run_round}
        if cid in _BUSY:
            return
        _BUSY.add(cid)
    threading.Thread(target=_chime_worker, args=(cid,), daemon=True,
                     name="observe-" + cid[:8]).start()


def _chime_worker(cid):
    """群聊观察者调度：同一群串行；等最后一条消息静默 group_observe_debounce_sec 秒（期间有新消息会顺延）再评估一批。"""
    import traceback
    try:
        deb = float(config.get("loop.group_observe_debounce_sec", 6) or 6)
        deb = max(1.0, min(20.0, deb))
        while True:
            with _Q_LOCK:
                if cid not in _JOB:
                    return
            while True:
                with _Q_LOCK:
                    job = _JOB.get(cid)
                if not job:
                    break
                left = deb - (time.time() - float(job.get("ts") or 0))
                if left <= 0:
                    break
                time.sleep(min(left, 1.0))
            with _Q_LOCK:
                job = _JOB.pop(cid, None)
            if not job:
                return
            try:
                from . import group_observe
                group_observe.observe(cid, run_round=job.get("run_round"), trigger_user=job.get("user"))
            except Exception:  # noqa: BLE001
                traceback.print_exc()
    finally:
        with _Q_LOCK:
            _BUSY.discard(cid)


def _ai_chime(cid, user, text, before_id=0, run_round=None):
    """群聊接话：纳入 AOA 自适应内核。

    每一句需要开口的话都走 run_round(group_chat=True)——同一套「看→判断→改→回传→停」循环，
    能查真实数据、能读写记忆自优化；群聊模式在内核层只放行只读+记忆动作、收紧轮次。
    纯对话 chime_chat 仅作模型不可用时的降级。
    """
    import sys
    username = user.get("username") or ""
    hist = discussion_for_chime(cid, username, before_id=before_id)
    try:
        if not chime_judge(text, hist):
            return
        set_typing(cid, True)
        final = ""
        used_adaptive = False
        if run_round:
            # 群聊场景不推 SSE 给前端（结果以一条消息落库），emit 收进草稿一次性展示。
            acc = []

            def _emit(kind, obj):
                if kind in ("final", "answer"):
                    acc.append(str(obj.get("content") or obj.get("text") or ""))

            try:
                result = run_round(text, user, "personal", history=hist,
                                   emit=_emit, group_chat=True, conv_id=cid)
                final = (result.get("answer") or "".join(acc)).strip()
                used_adaptive = bool(final)
            except Exception:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                final = ""
        if not used_adaptive:
            # 降级：内核不可用/未产出时退回轻量纯对话，仍走硬校验兜底。
            origin = "".join(h.get("content", "") for h in hist if h.get("role") == "user")
            final = chime_chat(text, hist, user)
            bad = chime_violation(final, origin)
            if bad:
                clear_draft(cid)
                final = chime_chat(text, hist, user, strict=True)
                bad = chime_violation(final, origin)
                if bad:
                    sys.stderr.write(f"[chime] 丢弃（{bad}）：{(final or '')[:60]}\n")
                    return
        # 自适应结果做长度与复读兜底（程序层，不指望模型自觉压到 60 字）。
        final = (final or "").strip()
        if not final:
            return
        if len(final) > 240:
            cut = final[:240]
            p = max(cut.rfind("。"), cut.rfind("！"), cut.rfind("？"))
            final = cut[:p + 1] if p > 80 else cut.rstrip() + "…"
        if similar(final, last_ai_text(cid)):
            sys.stderr.write(f"[chime] 与上一条重复，丢弃：{final[:50]}\n")
            return
        set_draft(cid, final, user.get("name") or "助手")
        add_msg(cid, "assistant", "助手", "assistant", final)
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
    finally:
        set_typing(cid, False)
        clear_draft(cid)
