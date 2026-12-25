"""个人定时提醒：remind.add → 到点写一条站内通知（notices，顶栏铃铛）。

- 每个账号自己的提醒，只能看/取消自己的；到点由后台线程（15s 一次）触发，写 notices(kind=remind)。
- 时间解析支持自然语言：「30分钟后」「2小时后」「今天17:30」「下午5点」「明天9点」「后天早上8点半」
  「12月26日 09:00」「2026-12-31 18:00」；带「每天/每日」记为每日重复。
- 只做站内通知，不发邮件/企业微信。
"""
import datetime as dt
import re
import sqlite3
import threading
import time

from . import notices, store

_LOCK = threading.Lock()
_STARTED = {"t": False}

_CN = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _conn():
    c = sqlite3.connect(store._db_path(), timeout=10)
    c.row_factory = sqlite3.Row
    return c


def _now_s():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init():
    with _LOCK:
        c = _conn()
        try:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS reminders(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  ts TEXT, username TEXT, text TEXT,
                  due_ts REAL, due TEXT, repeat TEXT DEFAULT '',
                  done INTEGER DEFAULT 0, done_ts TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_rem_user ON reminders(username, done, due_ts);
                """
            )
            c.commit()
        finally:
            c.close()


def _num(s):
    s = str(s or "").strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if s in _CN:
        return _CN[s]
    if s.startswith("十") and len(s) == 2:
        return 10 + _CN.get(s[1], 0)
    if s.endswith("十") and len(s) == 2:
        return _CN.get(s[0], 0) * 10
    if len(s) == 3 and s[1] == "十":
        return _CN.get(s[0], 0) * 10 + _CN.get(s[2], 0)
    return None


def _period_add(h, period):
    p = str(period or "")
    if p in ("下午", "晚上", "傍晚", "晚间") and h < 12:
        return h + 12
    if p == "中午" and h < 11:
        return h + 12
    if p == "凌晨" and h == 12:
        return 0
    return h


def parse_when(text, now=None):
    """自然语言时间 → (due_ts, 'YYYY-MM-DD HH:MM')。看不懂就抛 ValueError。"""
    s = str(text or "").strip().replace("：", ":")
    if not s:
        raise ValueError("缺少时间，例如「30分钟后」「今天17:30」「明天9点」")
    now = now or dt.datetime.now()

    # 1) 相对时间：N 分钟/小时/天 后
    m = re.search(r"([0-9]+|[零一二两三四五六七八九十]+)\s*(分钟|分|min|小时|钟头|个?小时|天)\s*(?:之?后|以后)", s)
    if not m:
        m = re.search(r"([0-9]+|[零一二两三四五六七八九十]+)\s*(分钟|分|min|小时|钟头|个?小时|天)", s)
    if m:
        n = _num(m.group(1))
        unit = m.group(2)
        if n is not None and n > 0:
            if unit.startswith("分") or unit == "min":
                due = now + dt.timedelta(minutes=n)
            elif "小时" in unit or "钟头" in unit:
                due = now + dt.timedelta(hours=n)
            else:
                due = now + dt.timedelta(days=n)
            return due.timestamp(), due.strftime("%Y-%m-%d %H:%M")

    def mk(day, h, mi):
        return day.replace(hour=h, minute=mi, second=0, microsecond=0)

    # 2) 完整日期 时间：2026-12-31 18:00 / 2026年12月31日 18点 / 12月31日 18:00 / 12月31号 下午3点
    m = re.search(r"(?:(\d{4})[-/年])?(\d{1,2})[-/月](\d{1,2})[日号]?\s*(上午|下午|中午|晚上|早上|凌晨)?\s*(\d{1,2})[:时点](\d{1,2})?", s)
    if m:
        y = int(m.group(1)) if m.group(1) else now.year
        mo, d = int(m.group(2)), int(m.group(3))
        h = _period_add(int(m.group(5)), m.group(4))
        mi = int(m.group(6) or 0)
        try:
            due = mk(dt.datetime(y, mo, d), h, mi)
        except ValueError:
            raise ValueError(f"日期不合法：{text}") from None
        if not m.group(1) and due < now:
            due = mk(dt.datetime(y + 1, mo, d), h, mi)
        return due.timestamp(), due.strftime("%Y-%m-%d %H:%M")

    # 3) 今天/明天/后天 [+时间段] + 时刻（可省时刻：明天/后天默认 09:00；今天不写时刻按 1 小时后）
    m = re.search(r"(今天|今日|明天|明日|后天|大后天)\s*(上午|下午|中午|晚上|早上|凌晨)?\s*(?:(\d{1,2})[:时点](\d{1,2})?分?)?", s)
    if m:
        w = m.group(1)
        off = {"今天": 0, "今日": 0, "明天": 1, "明日": 1, "后天": 2, "大后天": 3}[w]
        day = (now + dt.timedelta(days=off)).replace(second=0, microsecond=0)
        if m.group(3):
            h = _period_add(int(m.group(3)), m.group(2))
            mi = int(m.group(4) or 0)
            due = mk(day, h, mi)
            if due <= now:
                due = due + dt.timedelta(days=1)
        else:
            due = (now + dt.timedelta(hours=1)).replace(second=0, microsecond=0) if off == 0 else mk(day, 9, 0)
        return due.timestamp(), due.strftime("%Y-%m-%d %H:%M")

    # 4) 只有时刻：下午5点 / 17:30 / 9点半
    m = re.search(r"(上午|下午|中午|晚上|早上|凌晨)?\s*(\d{1,2})[:时点](\d{1,2})?\s*(半|分)?", s)
    if m and (m.group(1) or ":" in s or "点" in s or "时" in s):
        h = _period_add(int(m.group(2)), m.group(1))
        mi = 30 if m.group(4) == "半" else int(m.group(3) or 0)
        if 0 <= h <= 23 and 0 <= mi <= 59:
            due = mk(now, h, mi)
            if due <= now:
                due = due + dt.timedelta(days=1)
            return due.timestamp(), due.strftime("%Y-%m-%d %H:%M")

    raise ValueError(f"没看懂提醒时间「{text}」，可以说：30分钟后 / 今天17:30 / 明天9点 / 12月26日 09:00")


def add(username, text, when_text, repeat=""):
    txt = " ".join(str(text or "").split())[:200]
    if not txt:
        raise ValueError("缺少提醒内容")
    if not repeat and re.search(r"每天|每日|天天", str(when_text or "") + str(text or "")):
        repeat = "daily"
    due_ts, disp = parse_when(when_text)
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute(
                "INSERT INTO reminders(ts,username,text,due_ts,due,repeat,done) VALUES(?,?,?,?,?,?,0)",
                (_now_s(), username, txt, float(due_ts), disp, repeat or ""))
            c.commit()
            rid = int(cur.lastrowid)
        finally:
            c.close()
    return {"ok": True, "id": rid, "text": txt, "due": disp, "repeat": repeat or ""}


def _row(r):
    return {"id": r["id"], "text": r["text"], "due": r["due"], "repeat": r["repeat"] or "",
            "done": int(r["done"] or 0), "ts": r["ts"]}


def list_for(username, include_done=False):
    with _LOCK:
        c = _conn()
        try:
            q = "SELECT * FROM reminders WHERE username=?"
            if not include_done:
                q += " AND done=0"
            q += " ORDER BY done ASC, due_ts ASC LIMIT 50"
            rows = c.execute(q, (username,)).fetchall()
        finally:
            c.close()
    return [_row(r) for r in rows]


def cancel(username, rid):
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute("UPDATE reminders SET done=2, done_ts=? WHERE id=? AND username=? AND done=0",
                            (_now_s(), int(rid), username))
            c.commit()
            ok = cur.rowcount > 0
        finally:
            c.close()
    return {"ok": bool(ok)}


def _fire(r, now_ts):
    notices.add(r["username"], "personal", "提醒：" + str(r["text"])[:30], str(r["text"]), kind="remind")
    rep = str(r["repeat"] or "")
    with _LOCK:
        c = _conn()
        try:
            if rep == "daily":
                due = float(r["due_ts"] or 0)
                while due <= now_ts:
                    due += 86400
                disp = dt.datetime.fromtimestamp(due).strftime("%Y-%m-%d %H:%M")
                c.execute("UPDATE reminders SET due_ts=?, due=? WHERE id=?", (due, disp, r["id"]))
            else:
                c.execute("UPDATE reminders SET done=1, done_ts=? WHERE id=?", (_now_s(), r["id"]))
            c.commit()
        finally:
            c.close()


def tick(now_ts=None):
    """检查到点的提醒并触发（返回处理条数）。"""
    now_ts = time.time() if now_ts is None else float(now_ts)
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT * FROM reminders WHERE done=0 AND due_ts<=? ORDER BY due_ts ASC LIMIT 100",
                             (now_ts,)).fetchall()
        finally:
            c.close()
    n = 0
    for r in rows:
        try:
            _fire(dict(r), now_ts)
            n += 1
        except Exception:  # noqa: BLE001
            pass
    return n


def start_background(interval=15):
    if _STARTED["t"]:
        return

    def _loop():
        while True:
            try:
                tick()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(max(5, int(interval)))

    th = threading.Thread(target=_loop, name="aoa-reminders", daemon=True)
    th.start()
    _STARTED["t"] = True
