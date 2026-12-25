"""回答反馈（👍 / 👎）：员工对某条回答表态，只存库供管理员改进回答质量用。

- feedback 表：key 唯一（username + chat_id + 回答文本前 400 字的 sha1），同一回答反复点只更新评分；
- 不做任何排名、不关联考核，不进入员工可见界面（只回一句「感谢反馈」）。
"""
import datetime as dt
import hashlib
import sqlite3

from . import store

MAX_ANSWER = 1500


def _conn():
    c = sqlite3.connect(store._db_path(), timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init():
    c = _conn()
    try:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS feedback(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ts TEXT, username TEXT, page TEXT DEFAULT 'personal',
              chat_id TEXT DEFAULT '', question TEXT DEFAULT '',
              answer TEXT DEFAULT '', rating INTEGER DEFAULT 0,
              key TEXT UNIQUE
            );
            """
        )
        c.commit()
    finally:
        c.close()


def _key(username, chat_id, answer):
    raw = f"{username}|{chat_id}|{str(answer or '')[:400]}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]


def add(username, chat_id, rating, answer, question="", page="personal"):
    try:
        rv = int(rating)
    except (TypeError, ValueError):
        rv = 0
    if rv not in (1, -1):
        return {"ok": False, "error": "rating 只能是 1（赞）或 -1（踩）"}
    r = rv
    ans = str(answer or "").strip()[:MAX_ANSWER]
    if not ans:
        return {"ok": False, "error": "缺少回答内容"}
    key = _key(username, chat_id, ans)
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c = _conn()
    try:
        c.execute(
            "INSERT INTO feedback(ts,username,page,chat_id,question,answer,rating,key) VALUES(?,?,?,?,?,?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET rating=excluded.rating, ts=excluded.ts, question=excluded.question",
            (now, username, page or "personal", str(chat_id or ""), str(question or "")[:400], ans, r, key))
        c.commit()
    finally:
        c.close()
    return {"ok": True, "rating": r}


def rating_for(username, chat_id, answer):
    key = _key(username, chat_id, answer)
    c = _conn()
    try:
        row = c.execute("SELECT rating FROM feedback WHERE key=?", (key,)).fetchone()
    finally:
        c.close()
    return int(row["rating"]) if row else 0


def summary(limit=60):
    c = _conn()
    try:
        rows = c.execute("SELECT ts,username,page,question,answer,rating FROM feedback ORDER BY id DESC LIMIT ?",
                         (int(limit),)).fetchall()
        cnt = c.execute("SELECT rating, COUNT(*) n FROM feedback GROUP BY rating").fetchall()
    finally:
        c.close()
    counts = {int(r["rating"]): int(r["n"]) for r in cnt}
    return {"up": counts.get(1, 0), "down": counts.get(-1, 0),
            "items": [dict(r) for r in rows]}
