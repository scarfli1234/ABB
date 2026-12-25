"""站内通知：长任务完成、审批结果等，只给本人看（顶栏铃铛 + 未读）。

- 存 aoa.db 的 notices 表；每次只读本人未读/最近记录；
- 保留 30 天，init 时顺手清理过期记录；
- 不做对外推送（不外发邮件/企业微信），只在 AOA 页面里提示；浏览器系统通知由前端在用户授权后本地弹出。
"""
import datetime as dt
import sqlite3
import threading
import time

from . import store

_LOCK = threading.Lock()
KEEP_DAYS = 30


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
                CREATE TABLE IF NOT EXISTS notices(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  ts TEXT, username TEXT, page TEXT, kind TEXT,
                  title TEXT, text TEXT, link TEXT,
                  read INTEGER DEFAULT 0, created_ts REAL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_notices_user ON notices(username, read, id);
                """
            )
            c.execute("DELETE FROM notices WHERE created_ts < ?", (time.time() - KEEP_DAYS * 86400,))
            c.commit()
        finally:
            c.close()


def add(username, page, title, text="", kind="task", link=""):
    """给某个账号记一条站内通知。link 约定：长任务存 chat_id（前端点击会打开对应会话）。"""
    if not username:
        return None
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute(
                "INSERT INTO notices(ts,username,page,kind,title,text,link,read,created_ts) "
                "VALUES(?,?,?,?,?,?,?,0,?)",
                (_now(), username, page or "personal", kind or "task", str(title or "")[:120],
                 str(text or "")[:300], str(link or "")[:120], time.time()))
            c.commit()
            return int(cur.lastrowid)
        finally:
            c.close()


def list_for(username, limit=20):
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT * FROM notices WHERE username=? ORDER BY id DESC LIMIT ?",
                             (username, int(limit))).fetchall()
            unread = c.execute("SELECT COUNT(*) FROM notices WHERE username=? AND read=0",
                               (username,)).fetchone()[0]
        finally:
            c.close()
    items = []
    for r in rows:
        d = dict(r)
        items.append({"id": d["id"], "ts": d.get("ts") or "", "page": d.get("page") or "personal",
                      "kind": d.get("kind") or "task", "title": d.get("title") or "",
                      "text": d.get("text") or "", "link": d.get("link") or "", "read": bool(d.get("read"))})
    return {"items": items, "unread": int(unread or 0)}


def mark_read(username, notice_id=None):
    """notice_id 为空 → 本人全部标已读；否则只标这一条（只能标自己的）。"""
    if not username:
        return {"ok": False, "error": "未识别账号"}
    with _LOCK:
        c = _conn()
        try:
            if notice_id:
                cur = c.execute("UPDATE notices SET read=1 WHERE id=? AND username=?",
                                (int(notice_id), username))
            else:
                cur = c.execute("UPDATE notices SET read=1 WHERE username=? AND read=0", (username,))
            c.commit()
            n = cur.rowcount
        finally:
            c.close()
    return {"ok": True, "updated": int(n or 0)}
