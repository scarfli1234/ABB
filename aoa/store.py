"""SQLite 存储：审计、审批单、告警信号、对话消息。纯标准库。"""
import json
import os
import sqlite3
import threading

from . import config
from .common import now_str

_LOCK = threading.Lock()


def _data_dir():
    d = config.pdir("data_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    os.makedirs(d, exist_ok=True)
    return d


def _db_path():
    return os.path.join(_data_dir(), "aoa.db")


def _conn():
    c = sqlite3.connect(_db_path(), timeout=10)
    c.row_factory = sqlite3.Row
    return c


def _now():
    # 统一走 common.now_str（格式化逻辑只有一份，store 不另写）
    return now_str()


def now_str():
    """公共时间戳（= common.now_str 的别名，供同包模块用 store.now_str() 调用）。"""
    from .common import now_str as _n
    return _n()


def conn():
    """公共数据库连接（= _conn 的对外名）。"""
    return _conn()


def init():
    with _LOCK:
        c = _conn()
        try:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS audit(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  ts TEXT, actor TEXT, actor_name TEXT, dept TEXT, page TEXT, scope TEXT,
                  kind TEXT, risk TEXT, event TEXT, detail TEXT, ok INTEGER DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS tickets(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  ts TEXT, requester TEXT, requester_name TEXT, dept TEXT, page TEXT,
                  action TEXT, title TEXT, risk TEXT, approver_scope TEXT,
                  second_confirm INTEGER DEFAULT 0, confirm_stage INTEGER DEFAULT 0,
                  params TEXT, preview TEXT, rollback_plan TEXT,
                  status TEXT DEFAULT 'pending',
                  approver TEXT, approver_name TEXT, decided_ts TEXT, note TEXT,
                  exec_state TEXT DEFAULT 'not_run', exec_result TEXT, exec_ts TEXT,
                  fingerprint TEXT
                );
                CREATE TABLE IF NOT EXISTS signals(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  kind TEXT UNIQUE, severity TEXT, title TEXT, detail TEXT,
                  open INTEGER DEFAULT 1, hits INTEGER DEFAULT 1,
                  created_ts TEXT, last_ts TEXT, closed_ts TEXT, note TEXT
                );
                CREATE TABLE IF NOT EXISTS messages(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  ts TEXT, username TEXT, page TEXT, role TEXT, content TEXT, meta TEXT
                );
                CREATE TABLE IF NOT EXISTS page_configs(
                  page TEXT, owner_key TEXT, config TEXT, rev INTEGER DEFAULT 0,
                  updated_ts TEXT, updated_by TEXT, updated_name TEXT,
                  PRIMARY KEY(page, owner_key)
                );
                CREATE TABLE IF NOT EXISTS page_revs(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  ts TEXT, page TEXT, owner_key TEXT, rev INTEGER,
                  actor TEXT, actor_name TEXT, summary TEXT, config TEXT
                );
                CREATE TABLE IF NOT EXISTS tools(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  owner TEXT,            -- 归属人 username（账号的一部分，可被继承）
                  name TEXT,             -- 工具名
                  kind TEXT,             -- links / iframe / kpi / note / custom
                  spec TEXT,             -- JSON 内容（url/items/text/icon 等）
                  status TEXT DEFAULT 'active',   -- active / inheritable / inherited
                  inheritable INTEGER DEFAULT 0,  -- 离职后可被认领
                  shared_with TEXT DEFAULT '',     -- 在职时授权可见（逗号分隔的用户名），默认空
                  source TEXT DEFAULT '',          -- 来源：创建人 / 继承自谁
                  created_ts TEXT, updated_ts TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_tools_owner ON tools(owner);
                CREATE INDEX IF NOT EXISTS idx_tools_status ON tools(status);
                CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit(ts);
                CREATE INDEX IF NOT EXISTS idx_msg_user_page ON messages(username, page, id);
                CREATE INDEX IF NOT EXISTS idx_page_revs ON page_revs(page, owner_key, rev);
                """
            )
            c.commit()
        finally:
            c.close()


# ------------------------------------------------------------------ 审计

def audit(actor, actor_name, dept, page, scope, kind, risk, event, detail="", ok=True):
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute(
                "INSERT INTO audit(ts,actor,actor_name,dept,page,scope,kind,risk,event,detail,ok) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (_now(), actor or "", actor_name or "", dept or "", page or "", scope or "", kind or "", risk or "",
                 event or "", detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False), 1 if ok else 0),
            )
            c.commit()
            return cur.lastrowid
        finally:
            c.close()


def _audit_row(r):
    d = dict(r)
    d["ok"] = bool(d.get("ok"))
    return d


def audit_list(user, page, limit=80):
    page = page or "personal"
    lim = max(1, min(int(limit or 80), 300))
    where, args = "", []
    if user.get("username") not in (config.get("access.admins") or []):
        if page == "company":
            return []
        if page == "dept":
            where = "WHERE (dept=? OR actor=?)"
            args = [user.get("dept") or "", user.get("username") or ""]
        else:
            where = "WHERE actor=?"
            args = [user.get("username") or ""]
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute(f"SELECT * FROM audit {where} ORDER BY id DESC LIMIT ?", args + [lim]).fetchall()
            return [_audit_row(r) for r in rows]
        finally:
            c.close()


# ------------------------------------------------------------------ 审批单

TICKET_COLS = ("id", "ts", "requester", "requester_name", "dept", "page", "action", "title", "risk",
               "approver_scope", "second_confirm", "confirm_stage", "params", "preview", "rollback_plan",
               "status", "approver", "approver_name", "decided_ts", "note", "exec_state", "exec_result",
               "exec_ts", "fingerprint")


def _ticket_row(r):
    d = dict(r)
    d["second_confirm"] = bool(d.get("second_confirm"))
    d["confirm_stage"] = int(d.get("confirm_stage") or 0)
    try:
        d["params"] = json.loads(d.get("params") or "{}")
    except Exception:  # noqa: BLE001
        d["params"] = {"_raw": d.get("params")}
    return d


def ticket_create(**kw):
    fields = ["ts", "requester", "requester_name", "dept", "page", "action", "title", "risk", "approver_scope",
              "second_confirm", "params", "preview", "rollback_plan", "status", "fingerprint"]
    vals = [
        _now(), kw.get("requester") or "", kw.get("requester_name") or "", kw.get("dept") or "", kw.get("page") or "",
        kw.get("action") or "", kw.get("title") or "", kw.get("risk") or "high", kw.get("approver_scope") or "company",
        1 if kw.get("second_confirm") else 0,
        json.dumps(kw.get("params") or {}, ensure_ascii=False) if not isinstance(kw.get("params"), str) else kw.get("params"),
        kw.get("preview") or "", kw.get("rollback_plan") or "", kw.get("status") or "pending", kw.get("fingerprint") or "",
    ]
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute(
                f"INSERT INTO tickets({','.join(fields)}) VALUES({','.join('?' * len(fields))})", vals)
            c.commit()
            return cur.lastrowid
        finally:
            c.close()


def ticket_get(tid):
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT * FROM tickets WHERE id=?", (int(tid),)).fetchone()
            return _ticket_row(r) if r else None
        finally:
            c.close()


def ticket_update(tid, **kw):
    allowed = {"status", "approver", "approver_name", "decided_ts", "note", "confirm_stage",
               "exec_state", "exec_result", "exec_ts"}
    sets, args = [], []
    for k, v in kw.items():
        if k not in allowed:
            raise ValueError(f"不允许更新字段: {k}")
        sets.append(f"{k}=?")
        args.append(v)
    if not sets:
        return
    with _LOCK:
        c = _conn()
        try:
            c.execute(f"UPDATE tickets SET {','.join(sets)} WHERE id=?", args + [int(tid)])
            c.commit()
        finally:
            c.close()


def ticket_list(user, page, limit=60):
    lim = max(1, min(int(limit or 60), 200))
    page = page or "personal"
    is_admin = user.get("username") in (config.get("access.admins") or [])
    where, args = "", []
    if is_admin:
        pass
    elif page == "company":
        return []
    elif page == "dept":
        where = "WHERE dept=? OR requester=?"
        args = [user.get("dept") or "", user.get("username") or ""]
    else:
        where = "WHERE requester=?"
        args = [user.get("username") or ""]
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute(f"SELECT * FROM tickets {where} ORDER BY id DESC LIMIT ?", args + [lim]).fetchall()
            return [_ticket_row(r) for r in rows]
        finally:
            c.close()


# ------------------------------------------------------------------ 告警信号

def signal_upsert(kind, severity, title, detail=""):
    now = _now()
    with _LOCK:
        c = _conn()
        try:
            row = c.execute("SELECT id, open FROM signals WHERE kind=?", (kind,)).fetchone()
            if row:
                if row["open"]:
                    c.execute("UPDATE signals SET severity=?, title=?, detail=?, hits=hits+1, last_ts=? WHERE id=?",
                              (severity, title, detail, now, row["id"]))
                    c.commit()
                    return row["id"], False
                c.execute("UPDATE signals SET severity=?, title=?, detail=?, open=1, hits=1, last_ts=?, closed_ts=NULL, note=NULL WHERE id=?",
                          (severity, title, detail, now, row["id"]))
                c.commit()
                return row["id"], True
            cur = c.execute("INSERT INTO signals(kind,severity,title,detail,open,hits,created_ts,last_ts) VALUES(?,?,?,?,1,1,?,?)",
                            (kind, severity, title, detail, now, now))
            c.commit()
            return cur.lastrowid, True
        finally:
            c.close()


def signal_close(kind, note=""):
    with _LOCK:
        c = _conn()
        try:
            c.execute("UPDATE signals SET open=0, closed_ts=?, note=? WHERE kind=?", (_now(), note, kind))
            c.commit()
        finally:
            c.close()


def signals_open():
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT * FROM signals WHERE open=1 ORDER BY CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, id DESC").fetchall()
            return [dict(r) for r in rows]
        finally:
            c.close()


def signals_recent(limit=30):
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT * FROM signals ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
            return [dict(r) for r in rows]
        finally:
            c.close()


# ------------------------------------------------------------------ 对话消息

def msg_add(username, page, role, content, meta=None):
    with _LOCK:
        c = _conn()
        try:
            c.execute("INSERT INTO messages(ts,username,page,role,content,meta) VALUES(?,?,?,?,?,?)",
                      (_now(), username, page, role, content or "", json.dumps(meta or {}, ensure_ascii=False)))
            c.commit()
        finally:
            c.close()


def msg_recent(username, page, limit=8):
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT * FROM messages WHERE username=? AND page=? ORDER BY id DESC LIMIT ?",
                             (username, page, int(limit))).fetchall()
            out = []
            for r in reversed(rows):
                d = dict(r)
                try:
                    d["meta"] = json.loads(d.get("meta") or "{}")
                except Exception:  # noqa: BLE001
                    d["meta"] = {}
                out.append(d)
            return out
        finally:
            c.close()


# ------------------------------------------------------------------ 页面定制（个人/部门/公司）

def _cfg_parse(raw):
    try:
        v = json.loads(raw or "{}")
        return v if isinstance(v, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def page_cfg_get(page, owner):
    """取某页面某归属的配置。返回 {config, rev, updated_ts, updated_by, updated_name}。"""
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT config, rev, updated_ts, updated_by, updated_name FROM page_configs WHERE page=? AND owner_key=?",
                          (page, owner)).fetchone()
            if not r:
                return {"config": {}, "rev": 0, "updated_ts": "", "updated_by": "", "updated_name": ""}
            return {"config": _cfg_parse(r["config"]), "rev": int(r["rev"] or 0),
                    "updated_ts": r["updated_ts"] or "", "updated_by": r["updated_by"] or "",
                    "updated_name": r["updated_name"] or ""}
        finally:
            c.close()


def page_cfg_all():
    """列出已有配置的页面（用于判断部门页/公司页是否已被建出来）。"""
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT page, owner_key, rev FROM page_configs").fetchall()
            return [{"page": r["page"], "owner_key": r["owner_key"], "rev": r["rev"]} for r in rows]
        finally:
            c.close()


def page_cfg_set(page, owner, config, actor="", actor_name="", summary=""):
    """保存页面配置：写前把新版本记入 page_revs（rev 递增），返回 rev 号。"""
    now = _now()
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT rev FROM page_configs WHERE page=? AND owner_key=?", (page, owner)).fetchone()
            rev = (int(r["rev"] or 0) if r else 0) + 1
            raw = json.dumps(config or {}, ensure_ascii=False)
            c.execute("INSERT INTO page_revs(ts,page,owner_key,rev,actor,actor_name,summary,config) VALUES(?,?,?,?,?,?,?,?)",
                      (now, page, owner, rev, actor or "", actor_name or "", summary or "", raw))
            c.execute(
                "INSERT INTO page_configs(page,owner_key,config,rev,updated_ts,updated_by,updated_name) VALUES(?,?,?,?,?,?,?) "
                "ON CONFLICT(page,owner_key) DO UPDATE SET config=excluded.config, rev=excluded.rev, "
                "updated_ts=excluded.updated_ts, updated_by=excluded.updated_by, updated_name=excluded.updated_name",
                (page, owner, raw, rev, now, actor or "", actor_name or ""))
            c.commit()
            return rev
        finally:
            c.close()


def page_revs(page, owner, limit=20):
    lim = max(1, min(int(limit or 20), 100))
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute(
                "SELECT id, ts, page, owner_key, rev, actor, actor_name, summary, config FROM page_revs "
                "WHERE page=? AND owner_key=? ORDER BY id DESC LIMIT ?", (page, owner, lim)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["config"] = _cfg_parse(d.get("config") if isinstance(d.get("config"), str) else "{}")
                out.append(d)
            return out
        finally:
            c.close()


def page_mark_newest(page, owner, rev):
    """记录切回旧版之前的「新版」rev，供恢复控制台一键切回最新版。"""
    fp = os.path.join(_data_dir(), "page_newest.json")
    with _LOCK:
        d = {}
        if os.path.isfile(fp):
            try:
                with open(fp, encoding="utf-8") as f:
                    d = json.load(f) or {}
            except Exception:  # noqa: BLE001
                d = {}
        d[f"{page}:{owner}"] = {"rev": int(rev), "ts": _now()}
        try:
            tmp = fp + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
            os.replace(tmp, fp)
        except OSError:
            pass


def page_newest(page, owner):
    """取回退前记录的最新版 rev（没有则返回 0）。"""
    fp = os.path.join(_data_dir(), "page_newest.json")
    if not os.path.isfile(fp):
        return 0
    try:
        with open(fp, encoding="utf-8") as f:
            d = json.load(f) or {}
        return int(d.get(f"{page}:{owner}", {}).get("rev") or 0)
    except Exception:  # noqa: BLE001
        return 0


def page_rev_get(page, owner, rev):
    with _LOCK:
        c = _conn()
        try:
            r = c.execute(
                "SELECT id, ts, page, owner_key, rev, actor, actor_name, summary, config FROM page_revs "
                "WHERE page=? AND owner_key=? AND rev=? ORDER BY id DESC LIMIT 1", (page, owner, int(rev))).fetchone()
            if not r:
                return None
            d = dict(r)
            d["config"] = _cfg_parse(d.get("config") if isinstance(d.get("config"), str) else "{}")
            return d
        finally:
            c.close()


# ------------------------------------------------------------------ 工具（账号的一部分，可继承）

def tool_add(owner, name, kind, spec, source=""):
    """新增一个工具。返回新 id。"""
    now = _now()
    with _LOCK:
        c = _conn()
        try:
            cur = c.execute(
                "INSERT INTO tools(owner,name,kind,spec,status,inheritable,shared_with,source,created_ts,updated_ts) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (owner, name, kind, json.dumps(spec or {}, ensure_ascii=False), "active", 0, "", source or "", now, now))
            c.commit()
            return cur.lastrowid
        finally:
            c.close()


def tool_rows(where="", params=()):
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute("SELECT * FROM tools" + (" WHERE " + where if where else "") + " ORDER BY id DESC", params).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                try:
                    d["spec"] = json.loads(d.get("spec") or "{}")
                except Exception:  # noqa: BLE001
                    d["spec"] = {}
                out.append(d)
            return out
        finally:
            c.close()


def tool_update(tid, **kw):
    """更新工具字段（name/kind/spec/status/inheritable/shared_with/source）"""
    if not kw:
        return False
    cols = []
    vals = []
    for k in ("name", "kind", "spec", "status", "inheritable", "shared_with", "source"):
        if k in kw:
            cols.append(k + "=?")
            vals.append(json.dumps(kw[k], ensure_ascii=False) if k == "spec" else kw[k])
    cols.append("updated_ts=?")
    vals.append(_now())
    vals.append(int(tid))
    with _LOCK:
        c = _conn()
        try:
            c.execute("UPDATE tools SET " + ", ".join(cols) + " WHERE id=?", vals)
            c.commit()
            return True
        finally:
            c.close()
