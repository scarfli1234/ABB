"""单人对话会话（多会话列表 + 每条会话独立历史）。复用同一个 aoa.db。

- chats 表：id / username / page / title / preview / pinned / created / updated / updated_ts / deleted
- messages 表加 chat_id 列；老消息（无 chat_id）按 (username, page) 自动归到一条「历史对话」，不丢历史。
- 群聊（conv.py）是另一套共享会话，不走这里。
"""
import datetime as dt
import json
import re
import sqlite3
import threading
import time
import uuid

from . import store

_LOCK = threading.Lock()


def _conn():
    c = sqlite3.connect(store._db_path(), timeout=10)
    c.row_factory = sqlite3.Row
    return c


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init():
    with _LOCK:
        c = _conn()
        try:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS chats(
                  id TEXT PRIMARY KEY,
                  username TEXT, page TEXT,
                  title TEXT, preview TEXT DEFAULT '',
                  pinned INTEGER DEFAULT 0,
                  created TEXT, updated TEXT, updated_ts REAL DEFAULT 0,
                  deleted INTEGER DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_chats_user ON chats(username, page, deleted, pinned, updated_ts);
                """
            )
            cols = [r[1] for r in c.execute("PRAGMA table_info(messages)").fetchall()]
            if "chat_id" not in cols:
                c.execute("ALTER TABLE messages ADD COLUMN chat_id TEXT DEFAULT ''")
            c.execute("CREATE INDEX IF NOT EXISTS idx_msg_chat ON messages(chat_id, id)")
            # 老数据没有任何 chat_id：按 (username, page) 归到一条「历史对话」
            c.execute("UPDATE messages SET page='personal' WHERE page IS NULL OR page=''")
            groups = c.execute(
                "SELECT username, page, MIN(ts), MAX(ts) FROM messages "
                "WHERE COALESCE(chat_id,'')='' AND username<>'' GROUP BY username, page").fetchall()
            for un, pg, mn, mx in groups:
                cid = "c_hist_" + uuid.uuid5(uuid.NAMESPACE_URL, f"aoa:{un}:{pg}").hex[:12]
                c.execute("INSERT OR IGNORE INTO chats(id,username,page,title,preview,pinned,created,updated,updated_ts,deleted) "
                          "VALUES(?,?,?,?,?,?,?,?,?,0)",
                          (cid, un, pg, "历史对话", "", 0, mn or _now(), mx or _now(), time.time()))
                c.execute("UPDATE messages SET chat_id=? WHERE username=? AND page=? AND COALESCE(chat_id,'')=''",
                          (cid, un, pg))
            # 预览回填（幂等）：没有预览的老会话，用该会话最后一条用户消息补上
            for (cid,) in c.execute("SELECT id FROM chats WHERE COALESCE(preview,'')=''").fetchall():
                row = c.execute("SELECT content FROM messages WHERE chat_id=? AND role='user' "
                                "ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
                if row and row[0]:
                    c.execute("UPDATE chats SET preview=? WHERE id=?",
                              (" ".join(str(row[0]).split())[:60], cid))
            c.commit()
        finally:
            c.close()


def _row(r):
    if not r:
        return None
    d = dict(r)
    return {"id": d["id"], "title": d.get("title") or "新对话", "preview": d.get("preview") or "",
            "pinned": bool(d.get("pinned")), "created": d.get("created") or "",
            "updated": d.get("updated") or "", "page": d.get("page") or "personal",
            "ts": float(d.get("updated_ts") or 0)}


def auto_title(text, limit=22):
    t = str(text or "")
    t = re.sub(r"\[(?:img|file):[^\]]*\]", "", t)
    t = re.sub(r"^\[当前视图：[^\]]*\]\s*", "", t)
    t = " ".join(t.split())
    if not t:
        return "新对话"
    return t if len(t) <= limit else t[:limit] + "…"


def create(username, page, title=""):
    cid = "c_" + uuid.uuid4().hex[:14]
    now, ts = _now(), time.time()
    t = " ".join(str(title or "").split())[:60] or "新对话"
    with _LOCK:
        c = _conn()
        try:
            c.execute("INSERT INTO chats(id,username,page,title,preview,pinned,created,updated,updated_ts,deleted) "
                      "VALUES(?,?,?,?,?,?,?,?,?,0)", (cid, username, page, t, "", 0, now, now, ts))
            c.commit()
        finally:
            c.close()
    return {"id": cid, "title": t, "preview": "", "pinned": False, "created": now, "updated": now, "page": page}


def list_chats(username, page, limit=60):
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute(
                "SELECT * FROM chats WHERE username=? AND page=? AND deleted=0 "
                "ORDER BY pinned DESC, updated_ts DESC LIMIT ?", (username, page, int(limit))).fetchall()
            counts = dict(c.execute(
                "SELECT chat_id, COUNT(*) FROM messages WHERE username=? AND page=? GROUP BY chat_id",
                (username, page)).fetchall())
        finally:
            c.close()
    out = []
    for r in rows:
        d = _row(r)
        d["msg_count"] = int(counts.get(d["id"], 0) or 0)
        out.append(d)
    return out


def get(username, chat_id):
    """按 id 取会话（只返回本人、未删除的；别人账号的返回 None）。"""
    cid = str(chat_id or "").strip()
    if not cid or not username:
        return None
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT * FROM chats WHERE id=? AND username=? AND deleted=0",
                          (cid, username)).fetchone()
        finally:
            c.close()
    return _row(r)


def ensure(username, page, chat_id=""):
    """有合法 chat_id 就用它；否则新建一条。返回 (chat, created)。"""
    g = get(username, chat_id)
    if g and g.get("page") == page:
        return g, False
    return create(username, page), True


def rename(username, chat_id, title):
    t = " ".join(str(title or "").split())[:40] or "新对话"
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute("UPDATE chats SET title=?, updated=?, updated_ts=? WHERE id=? AND username=? AND deleted=0",
                            (t, _now(), time.time(), str(chat_id or ""), username))
            c.commit()
            ok = cur.rowcount > 0
        finally:
            c.close()
    return {"ok": ok, "id": chat_id, "title": t} if ok else {"ok": False, "error": "会话不存在或不属于你"}


def pin(username, chat_id, pinned):
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute("UPDATE chats SET pinned=? WHERE id=? AND username=? AND deleted=0",
                            (1 if pinned else 0, str(chat_id or ""), username))
            c.commit()
            ok = cur.rowcount > 0
        finally:
            c.close()
    return {"ok": True, "id": chat_id, "pinned": bool(pinned)} if ok else {"ok": False, "error": "会话不存在或不属于你"}


def delete(username, chat_id):
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute("UPDATE chats SET deleted=1 WHERE id=? AND username=? AND deleted=0",
                            (str(chat_id or ""), username))
            c.commit()
            ok = cur.rowcount > 0
        finally:
            c.close()
    return {"ok": True, "id": chat_id} if ok else {"ok": False, "error": "会话不存在或不属于你"}


def add_message(username, page, chat_id, role, content, meta=None):
    """写一条消息并更新会话的预览/时间；首条用户消息自动成为会话标题（原名还是「新对话」时）。"""
    now, ts = _now(), time.time()
    with _LOCK:
        c = _conn()
        try:
            c.execute("INSERT INTO messages(ts,username,page,role,content,meta,chat_id) VALUES(?,?,?,?,?,?,?)",
                      (now, username, page, role, content or "", json.dumps(meta or {}, ensure_ascii=False), chat_id))
            row = c.execute("SELECT title FROM chats WHERE id=?", (chat_id,)).fetchone()
            title = (row["title"] if row else "") or ""
            if role == "user" and (not title or title == "新对话"):
                title = auto_title(content)
                c.execute("UPDATE chats SET title=? WHERE id=?", (title, chat_id))
            pv = " ".join(str(content or "").split())[:60]
            c.execute("UPDATE chats SET updated=?, updated_ts=?, preview=COALESCE(?, preview) WHERE id=?",
                      (now, ts, pv if role == "user" else None, chat_id))
            c.commit()
        finally:
            c.close()
    return {"chat_id": chat_id, "title": title, "updated": now}


def last_user_message(username, chat_id):
    """取该会话最后一条用户消息原文（重试时用）。"""
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT content FROM messages WHERE username=? AND chat_id=? AND role='user' "
                          "ORDER BY id DESC LIMIT 1", (username, chat_id)).fetchone()
        finally:
            c.close()
    return (r["content"] if r and r["content"] else "")


def drop_trailing_assistant(username, chat_id):
    """重试前删掉会话里最后一条助手回复（若它紧跟在最后一条用户消息之后），避免历史里重复一问两答。"""
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT id, role FROM messages WHERE username=? AND chat_id=? ORDER BY id DESC LIMIT 1",
                          (username, chat_id)).fetchone()
            if not r or r["role"] != "assistant":
                return False
            c.execute("DELETE FROM messages WHERE id=?", (r["id"],))
            c.commit()
            return True
        finally:
            c.close()


def _like(q):
    s = str(q or "")
    for ch in ("\\", "%", "_"):
        s = s.replace(ch, "\\" + ch)
    return "%" + s + "%"


def _snippet(text, q, width=34):
    t = " ".join(str(text or "").split())
    if not t:
        return ""
    i = t.lower().find(str(q).lower())
    if i < 0:
        return t[: width * 2] + ("…" if len(t) > width * 2 else "")
    a = max(0, i - width)
    b = min(len(t), i + len(q) + width + 16)
    return ("…" if a > 0 else "") + t[a:b] + ("…" if b < len(t) else "")


def search(username, q, limit=40):
    """在自己的历史会话里搜（标题/预览 + 全部消息内容），返回会话 + 命中片段 + 命中条数。"""
    q = " ".join(str(q or "").split()).strip()
    if not q or not username:
        return []
    like = _like(q)
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute(
                "SELECT DISTINCT c.* FROM chats c LEFT JOIN messages m ON m.chat_id=c.id AND m.username=c.username "
                "WHERE c.username=? AND c.deleted=0 AND (c.title LIKE ? ESCAPE '\\' OR c.preview LIKE ? ESCAPE '\\' "
                "OR m.content LIKE ? ESCAPE '\\') ORDER BY c.pinned DESC, c.updated_ts DESC LIMIT ?",
                (username, like, like, like, int(limit))).fetchall()
            out = []
            for r in rows:
                d = _row(r)
                hits = c.execute("SELECT COUNT(*) FROM messages WHERE chat_id=? AND username=? AND content LIKE ? ESCAPE '\\'",
                                 (d["id"], username, like)).fetchone()[0]
                m = c.execute("SELECT role, content FROM messages WHERE chat_id=? AND username=? AND content LIKE ? ESCAPE '\\' "
                              "ORDER BY id ASC LIMIT 1", (d["id"], username, like)).fetchone()
                if m:
                    d["snippet"] = _snippet(m["content"], q)
                    d["snippet_role"] = m["role"]
                else:
                    d["snippet"] = _snippet(d.get("preview") or d.get("title") or "", q)
                    d["snippet_role"] = ""
                d["hits"] = int(hits or 0)
                out.append(d)
        finally:
            c.close()
    return out


def messages(username, chat_id, limit=40):
    """取某条会话最近 limit 条消息（正序返回，meta 解析为 dict）。"""
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT * FROM messages WHERE username=? AND chat_id=? ORDER BY id DESC LIMIT ?",
                             (username, chat_id, int(limit))).fetchall()
        finally:
            c.close()
    out = []
    for r in reversed(rows):
        d = dict(r)
        try:
            d["meta"] = json.loads(d.get("meta") or "{}")
        except Exception:  # noqa: BLE001
            d["meta"] = {}
        out.append(d)
    return out

_STOP = set("的了吗呢吧啊是在有和与及或就都也还我你他她它们这那哪个什么怎么怎样如何可以能否要不要一下一些请帮我给把对向从到为以于将关于")


def _keys(text):
    """抽几个短关键词（英文/数字整词 + 中文 2-gram），用于找历史里类似问法。"""
    t = str(text or "").strip().lower()
    out = []
    for w in re.findall(r"[a-z0-9_]{2,}", t):
        if w not in out:
            out.append(w)
    segs = re.findall(r"[\u4e00-\u9fff]+", t)
    for seg in segs:
        for i in range(len(seg) - 1):
            g = seg[i:i + 2]
            if g[0] in _STOP and g[1] in _STOP:
                continue
            if g not in out:
                out.append(g)
    return out[:16]


def similar_count(username, text, exclude_text=None):
    """统计历史上「同一类问法」（关键词命中 ≥2 个）出现过几次；返回 (次数, 最近示例列表)。

    只数 user 消息，只数自己的；忽略与当前完全相同（刚写入的那条）的消息。
    """
    un = (username or "").strip().lower()
    keys = _keys(text)
    if not un or len(keys) < 2:
        return 0, []
    ex = " ".join(str(exclude_text or text or "").split())
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT content FROM messages WHERE username=? AND role='user' "
                             "ORDER BY id DESC LIMIT 400", (un,)).fetchall()
        finally:
            c.close()
    hits = 0
    samples = []
    for r in rows:
        ct = " ".join(str(r[0] or "").split())
        if not ct or ct == ex:
            continue
        low = ct.lower()
        n = 0
        for k in keys:
            if re.match(r"^[a-z0-9_]+$", k):
                if re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", low):
                    n += 1
            elif k in low:
                n += 1
        if n >= 2:
            hits += 1
            if len(samples) < 3:
                samples.append(ct[:50])
    return hits, samples

def last_assistant(username, within_min=30):
    """该账号最近一条助手回复（默认 30 分钟内，跨会话）——用于识别员工「好，做成工具吧」这类确认。"""
    un = (username or "").strip().lower()
    if not un:
        return ""
    cut = (dt.datetime.now() - dt.timedelta(minutes=max(1, int(within_min or 30)))).strftime("%Y-%m-%d %H:%M:%S")
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT content FROM messages WHERE username=? AND role='assistant' AND ts>=? "
                          "ORDER BY id DESC LIMIT 1", (un, cut)).fetchone()
        finally:
            c.close()
    return str(r[0] or "") if r else ""

