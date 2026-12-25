"""群聊共享页签（群工作区）：每个群对话（cid）自带一组共享页签，所有成员都能看到。

用途：几个同事在群里讨论时，让 AOA 把讨论整理成页签（讨论纪要 / 方案对比 / 待办清单），
或做成一个群内共用的小工具页（表单计算器、指标卡、表格、链接、清单），
后续在群里说「哪里不满意」时由 AOA 直接改这个页签（有版本历史可回滚）。

存储（同一个 aoa.db）：
- group_pages(cid PRIMARY KEY, config, rev, updated_ts, updated_by, updated_name)
- group_page_revs(cid, rev, ts, actor, actor_name, summary, config)  版本历史

config = {"tabs": [tab, ...]}，tab 两种：
- doc:   {"id","title","kind":"doc","md","updated_ts","updated_by","updated_name"}
- board: {"id","title","kind":"board","widgets":[w,...],"updated_ts","updated_by","updated_name"}

widget 类型：
- note   {"id","type":"note","title","text"}
- kpi    {"id","type":"kpi","title","items":[{"label","value","unit","trend"}]}
- table  {"id","type":"table","title","cols":[...],"rows":[[...]]}
- list   {"id","type":"list","title","items":[{"label","value","done"}]}
- links  {"id","type":"links","title","items":[{"label","url","desc"}]}
- form   {"id","type":"form","title","desc","fields":[{"key","label","default","unit"}],
          "formula":"people * days * rate","result_label","result_unit"}
          （formula 只支持 + - * / % ( )、数字、fields 的 key，以及 round/min/max/abs/ceil/floor）

权限：谁能改/看由调用方（actions 层）校验 conv 成员身份；本模块只负责数据与校验，不判断权限。
所有写入都会记版本（rev 递增），可 rollback(cid, rev)；所有文本原样存、前端按纯文本/转义渲染，不存 HTML。
"""
import copy
import datetime as dt
import json
import re
import sqlite3
import threading

from . import store

_LOCK = threading.RLock()
_INIT = {"done": False}
MAX_TABS = 10
MAX_WIDGETS = 16
MAX_MD = 20000
MAX_ROWS = 80
MAX_COLS = 12
MAX_ITEMS = 30
TAB_ID_RE = re.compile(r"^t\d{1,3}$")
WID_RE = re.compile(r"^w\d{1,3}$")
KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,23}$")
TAB_KINDS = {"doc": "doc", "document": "doc", "md": "doc", "文档": "doc", "纪要": "doc", "总结": "doc", "方案": "doc",
             "board": "board", "page": "board", "tool": "board", "widgets": "board", "工具": "board", "看板": "board", "页面": "board"}
WIDGET_TYPES = {"note": "note", "文本": "note", "说明": "note", "便签": "note", "text": "note",
                "iframe": "iframe", "内嵌": "iframe", "内嵌页": "iframe", "frame": "iframe", "嵌入": "iframe", "网页": "iframe",
                "kpi": "kpi", "指标": "kpi", "指标卡": "kpi", "数据卡": "kpi", "metric": "kpi", "card": "kpi",
                "table": "table", "表格": "table", "清单表": "table",
                "list": "list", "列表": "list", "待办": "list", "要点": "list", "checklist": "list",
                "links": "links", "链接": "links", "link": "links", "链接组": "links",
                "form": "form", "工具": "form", "计算器": "form", "计算": "form", "calc": "form", "calculator": "form",
                "app": "app", "应用": "app", "工具页": "app", "自研页": "app", "自研工具": "app", "自定义页": "app", "自定义页面": "app"}
WIDGET_TITLE_DEFAULT = {"note": "说明", "kpi": "指标", "table": "表格", "list": "清单", "links": "相关链接", "form": "小工具", "iframe": "内嵌页", "app": "工具页"}


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _conn():
    c = sqlite3.connect(store._db_path(), timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _LOCK:
        c = _conn()
        try:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS group_pages(
                  cid TEXT PRIMARY KEY, config TEXT, rev INTEGER DEFAULT 0,
                  updated_ts TEXT, updated_by TEXT, updated_name TEXT
                );
                CREATE TABLE IF NOT EXISTS group_page_revs(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  cid TEXT, rev INTEGER, ts TEXT, actor TEXT, actor_name TEXT, summary TEXT, config TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_gp_revs ON group_page_revs(cid, rev);
                """
            )
            c.commit()
            _INIT["done"] = True
        finally:
            c.close()


def _ensure():
    if not _INIT["done"]:
        init()


# ------------------------------------------------------------------ 清洗 / 归一

def _s(v, limit):
    return " ".join(str(v if v is not None else "").replace("\r\n", "\n").replace("\r", "\n").split("\n")).strip()[:limit] if limit else str(v if v is not None else "")


def _txt(v, limit):
    """保留换行的多行文本（去尾部空白、限长）。"""
    t = str(v if v is not None else "").replace("\r\n", "\n").replace("\r", "\n")
    t = "\n".join(x.rstrip() for x in t.split("\n")).strip()
    return t[:limit]


def _one(v, limit):
    return " ".join(str(v if v is not None else "").split())[:limit]


def _bool(v):
    if isinstance(v, bool):
        return v
    return str(v or "").strip().lower() in ("1", "true", "yes", "y", "是", "完成", "done", "✓")


def _norm_tab(t):
    if not isinstance(t, dict):
        return None
    tid = str(t.get("id") or "").strip()
    if not TAB_ID_RE.match(tid):
        return None
    title = _one(t.get("title"), 30) or "未命名页签"
    kind = TAB_KINDS.get(str(t.get("kind") or "doc").strip().lower(), "doc")
    out = {"id": tid, "title": title, "kind": kind,
           "updated_ts": str(t.get("updated_ts") or ""), "updated_by": str(t.get("updated_by") or ""),
           "updated_name": str(t.get("updated_name") or "")}
    if kind == "doc":
        out["md"] = _txt(t.get("md"), MAX_MD)
    else:
        ws = []
        for w in (t.get("widgets") or []):
            nw = _norm_widget(w)
            if nw:
                ws.append(nw)
        out["widgets"] = ws[:MAX_WIDGETS]
    return out


def _norm_cfg(raw):
    if not isinstance(raw, dict):
        raw = {}
    tabs = []
    seen = set()
    for t in (raw.get("tabs") or []):
        nt = _norm_tab(t)
        if nt and nt["id"] not in seen:
            seen.add(nt["id"])
            tabs.append(nt)
    # 群目标卡（这个群/页面给谁用、解决什么、口径约束）：做事前先定目标，长期保留
    g0 = raw.get("goal") if isinstance(raw.get("goal"), dict) else {}
    goal = {"who": _one(g0.get("who"), 200), "what": _one(g0.get("what"), 500),
            "rules": _one(g0.get("rules"), 500), "ts": str(g0.get("ts") or ""), "by": _one(g0.get("by"), 40)}
    return {"tabs": tabs[:MAX_TABS], "goal": goal if any(goal.values()) else {}}


def _norm_widget(raw, wid=None):
    if not isinstance(raw, dict):
        return None
    typ = WIDGET_TYPES.get(str(raw.get("type") or "").strip().lower())
    if not typ:
        return None
    out = {"id": str(raw.get("id") or wid or "").strip(), "type": typ,
           "title": _one(raw.get("title"), 40) or WIDGET_TITLE_DEFAULT[typ]}
    if not out["id"]:
        return None
    if typ == "note":
        out["text"] = _txt(raw.get("text"), 4000)
    elif typ == "kpi":
        items = []
        for it in (raw.get("items") or [])[:8]:
            if not isinstance(it, dict):
                continue
            lb = _one(it.get("label"), 24)
            if not lb:
                continue
            items.append({"label": lb, "value": _one(it.get("value"), 24), "unit": _one(it.get("unit"), 8),
                          "trend": _one(it.get("trend"), 12)})
        out["items"] = items
    elif typ == "table":
        cols = [_one(c, 24) for c in (raw.get("cols") or []) if str(c if c is not None else "").strip()][:MAX_COLS]
        rows = []
        for r in (raw.get("rows") or [])[:MAX_ROWS]:
            if isinstance(r, dict):
                r = [r.get(c, "") for c in cols]
            if not isinstance(r, (list, tuple)):
                continue
            cells = [_one(c, 60) for c in r]
            if cols:
                cells = (cells + [""] * len(cols))[:len(cols)]
            else:
                cells = cells[:MAX_COLS]
            rows.append(cells)
        out["cols"] = cols
        out["rows"] = rows
    elif typ == "list":
        items = []
        for it in (raw.get("items") or [])[:MAX_ITEMS]:
            if isinstance(it, str):
                it = {"label": it}
            if not isinstance(it, dict):
                continue
            lb = _one(it.get("label") or it.get("text"), 80)
            if not lb:
                continue
            items.append({"label": lb, "value": _one(it.get("value"), 60), "done": _bool(it.get("done"))})
        out["items"] = items
    elif typ == "links":
        items = []
        for it in (raw.get("items") or [])[:12]:
            if not isinstance(it, dict):
                continue
            lb = _one(it.get("label"), 30)
            url = str(it.get("url") or "").strip()[:300]
            if not lb or not url:
                continue
            if not (url.startswith("http://") or url.startswith("https://") or url.startswith("/")):
                continue
            items.append({"label": lb, "url": url, "desc": _one(it.get("desc"), 60)})
        out["items"] = items
    elif typ == "form":
        fields = []
        used = set()
        for i, f in enumerate((raw.get("fields") or [])[:12]):
            if not isinstance(f, dict):
                continue
            key = str(f.get("key") or "").strip()
            if not KEY_RE.match(key):
                key = "v%d" % (i + 1)
                while key in used:
                    key = key + "x"
            if key in used:
                continue
            used.add(key)
            lb = _one(f.get("label"), 30) or key
            fields.append({"key": key, "label": lb, "default": _one(f.get("default"), 24),
                           "unit": _one(f.get("unit"), 8)})
        formula = _one(raw.get("formula"), 300)
        out["desc"] = _txt(raw.get("desc"), 200)
        out["fields"] = fields
        out["formula"] = formula
        out["result_label"] = _one(raw.get("result_label"), 24) or "结果"
        out["result_unit"] = _one(raw.get("result_unit"), 12)
    elif typ == "iframe":
        out["url"] = str(raw.get("url") or raw.get("src") or "").strip()[:500]
        try:
            out["height"] = max(120, min(4000, int(float(raw.get("height") or 600))))
        except Exception:  # noqa: BLE001
            out["height"] = 600
    elif typ == "app":
        # AOA 自研工具页：只允许 AOA 自己托管 /grpapp/<name>（assets/grpapps/<name>.html + AOA 数据接口），不指向外部系统
        src = str(raw.get("src") or raw.get("url") or "").strip()[:300]
        if not re.match(r"^/grpapp/[A-Za-z0-9_-]{1,40}$", src):
            return None
        out["src"] = src
        try:
            out["height"] = max(400, min(3000, int(float(raw.get("height") or 760))))
        except Exception:  # noqa: BLE001
            out["height"] = 760
        out["full"] = True
    # 整页承载：full=true 的组件占满整行（可放整页 iframe / 复杂看板）
    if _bool(raw.get("full")):
        out["full"] = True
    return out


# ------------------------------------------------------------------ 读写

def get(cid):
    _ensure()
    cid = str(cid or "").strip()
    if not cid:
        return {"tabs": [], "goal": {}, "rev": 0, "updated_ts": "", "updated_name": "", "updated_by": ""}
    with _LOCK:
        c = _conn()
        try:
            r = c.execute("SELECT config, rev, updated_ts, updated_by, updated_name FROM group_pages WHERE cid=?",
                          (cid,)).fetchone()
        finally:
            c.close()
    if not r:
        return {"tabs": [], "goal": {}, "rev": 0, "updated_ts": "", "updated_name": "", "updated_by": ""}
    try:
        cfg = _norm_cfg(json.loads(r["config"] or "{}"))
    except Exception:  # noqa: BLE001
        cfg = {"tabs": [], "goal": {}}
    return {"tabs": cfg["tabs"], "goal": cfg.get("goal") or {}, "rev": int(r["rev"] or 0),
            "updated_ts": r["updated_ts"] or "", "updated_by": r["updated_by"] or "",
            "updated_name": r["updated_name"] or ""}


def rev_of(cid):
    _ensure()
    c = _conn()
    try:
        r = c.execute("SELECT rev FROM group_pages WHERE cid=?", (str(cid or "").strip(),)).fetchone()
        return int(r["rev"]) if r else 0
    finally:
        c.close()


def _save(cid, cfg, actor="", actor_name="", summary=""):
    """保存配置并记版本（rev+1）。调用方需持有或即将持有 _LOCK。"""
    cid = str(cid or "").strip()
    if not cid:
        raise ValueError("缺少群会话 cid")
    cfg = _norm_cfg(cfg)
    now = _now()
    c = _conn()
    try:
        r = c.execute("SELECT rev FROM group_pages WHERE cid=?", (cid,)).fetchone()
        rev = (int(r["rev"] or 0) if r else 0) + 1
        raw = json.dumps(cfg, ensure_ascii=False)
        c.execute("INSERT INTO group_page_revs(cid,rev,ts,actor,actor_name,summary,config) VALUES(?,?,?,?,?,?,?)",
                  (cid, rev, now, actor or "", actor_name or "", summary or "", raw))
        c.execute("INSERT INTO group_pages(cid,config,rev,updated_ts,updated_by,updated_name) VALUES(?,?,?,?,?,?) "
                  "ON CONFLICT(cid) DO UPDATE SET config=excluded.config, rev=excluded.rev, "
                  "updated_ts=excluded.updated_ts, updated_by=excluded.updated_by, updated_name=excluded.updated_name",
                  (cid, raw, rev, now, actor or "", actor_name or ""))
        c.commit()
        return rev
    finally:
        c.close()


def _find_tab(cfg, ref):
    ref = str(ref if ref is not None else "").strip()
    if not ref:
        return None, -1
    tabs = cfg.get("tabs") or []
    for i, t in enumerate(tabs):
        if t["id"] == ref:
            return t, i
    low = ref.lower().lstrip("#")
    for i, t in enumerate(tabs):
        if t["title"].lower() == low:
            return t, i
    for i, t in enumerate(tabs):
        if low and low in t["title"].lower():
            return t, i
    return None, -1


def _find_widget(tab, ref):
    ref = str(ref if ref is not None else "").strip()
    ws = tab.get("widgets") or []
    if not ref:
        return None, -1
    for i, w in enumerate(ws):
        if w["id"] == ref:
            return w, i
    low = ref.lower()
    for i, w in enumerate(ws):
        if low and low == w["title"].lower():
            return w, i
    for i, w in enumerate(ws):
        if low and low in w["title"].lower():
            return w, i
    return None, -1


def _next_tab_id(cfg):
    n = 1
    have = {t["id"] for t in (cfg.get("tabs") or [])}
    while "t%d" % n in have:
        n += 1
    return "t%d" % n


def _next_wid(tab):
    n = 1
    have = {w["id"] for w in (tab.get("widgets") or [])}
    while "w%d" % n in have:
        n += 1
    return "w%d" % n


def _stamp(tab, actor, actor_name):
    tab["updated_ts"] = _now()
    tab["updated_by"] = actor or ""
    tab["updated_name"] = actor_name or ""


# ------------------------------------------------------------------ 操作（供动作层调用，均在锁内读改写）

def add_tab(cid, title, kind="doc", md="", widgets=None, actor="", actor_name=""):
    title = _one(title, 30)
    if not title:
        raise ValueError("页签标题不能为空")
    k = TAB_KINDS.get(str(kind or "doc").strip().lower(), "doc")
    with _LOCK:
        cur = get(cid)
        cfg = {"tabs": cur["tabs"], "goal": cur.get("goal") or {}}
        if len(cfg["tabs"]) >= MAX_TABS:
            raise ValueError(f"页签数量已达上限 {MAX_TABS} 个，先删掉不用的页签")
        for t in cfg["tabs"]:
            if t["title"] == title:
                raise ValueError(f"已存在同名页签「{title}」（{t['id']}）；要改它请用 grp.tab_update / grp.widget_*")
        tab = {"id": _next_tab_id(cfg), "title": title, "kind": k,
               "updated_ts": "", "updated_by": "", "updated_name": ""}
        if k == "doc":
            tab["md"] = _txt(md, MAX_MD)
        else:
            tab["widgets"] = []
            # 允许 board 建页时直接带初始组件（widgets=[{type,...}, ...]）
            for w in (widgets or []):
                nw = _norm_widget(w, _next_wid(tab))
                if nw:
                    tab["widgets"].append(nw)
        _stamp(tab, actor, actor_name)
        cfg["tabs"].append(tab)
        rev = _save(cid, cfg, actor, actor_name, f"新建页签「{title}」({k})")
    return {"rev": rev, "tab": tab}


def update_tab(cid, ref, title=None, md=None, append=None, actor="", actor_name=""):
    with _LOCK:
        cur = get(cid)
        cfg = {"tabs": cur["tabs"], "goal": cur.get("goal") or {}}
        tab, _i = _find_tab(cfg, ref)
        if not tab:
            raise ValueError(f"找不到页签「{ref}」（现有：{', '.join(t['id'] + ' ' + t['title'] for t in cfg['tabs']) or '无'}）")
        if str(title if title is not None else "").strip():
            nt = _one(title, 30)
            if not nt:
                raise ValueError("标题不能为空")
            if nt != tab["title"] and any(t["title"] == nt and t["id"] != tab["id"] for t in cfg["tabs"]):
                raise ValueError(f"已有同名页签「{nt}」")
            tab["title"] = nt
        if tab["kind"] == "doc":
            if append is not None and str(append).strip():
                add = _txt(append, MAX_MD)
                base = (tab.get("md") or "").rstrip()
                tab["md"] = (base + ("\n\n" if base else "") + add)[:MAX_MD]
            if md is not None and not (append is not None and str(append).strip() and not str(md).strip()):
                if str(md).strip() or md == "":
                    tab["md"] = _txt(md, MAX_MD)
        else:
            raise ValueError("这是组件型页签（board）：标题可用本动作改，内容请用 grp.widget_add/update/remove")
        _stamp(tab, actor, actor_name)
        rev = _save(cid, cfg, actor, actor_name, f"更新页签「{tab['title']}」")
    return {"rev": rev, "tab": tab}


def remove_tab(cid, ref, actor="", actor_name=""):
    with _LOCK:
        cur = get(cid)
        cfg = {"tabs": cur["tabs"], "goal": cur.get("goal") or {}}
        tab, i = _find_tab(cfg, ref)
        if not tab:
            raise ValueError(f"找不到页签「{ref}」")
        cfg["tabs"].pop(i)
        rev = _save(cid, cfg, actor, actor_name, f"删除页签「{tab['title']}」")
    return {"rev": rev, "removed": tab["id"], "title": tab["title"]}


def add_widget(cid, tab_ref, spec, actor="", actor_name=""):
    if not isinstance(spec, dict):
        raise ValueError("组件 spec 必须是对象（含 type/title/...）")
    with _LOCK:
        cur = get(cid)
        cfg = {"tabs": cur["tabs"], "goal": cur.get("goal") or {}}
        tab, _i = _find_tab(cfg, tab_ref)
        if not tab:
            raise ValueError(f"找不到页签「{tab_ref}」")
        if tab["kind"] != "board":
            raise ValueError(f"页签「{tab['title']}」是文档型（doc），不能放组件；要工具/看板请新建 board 类页签")
        if len(tab.get("widgets") or []) >= MAX_WIDGETS:
            raise ValueError(f"该页签组件已达上限 {MAX_WIDGETS} 个")
        raw = dict(spec)
        if raw.get("type") and not WIDGET_TYPES.get(str(raw.get("type")).strip().lower()):
            raise ValueError(f"不支持的组件类型：{raw.get('type')}（可用：note/kpi/table/list/links/form/iframe/app）")
        nw = _norm_widget(raw, _next_wid(tab))
        if not nw:
            raise ValueError("组件参数不合法（需要 type=note/kpi/table/list/links/form/iframe/app 及对应字段；app 的 src 必须形如 /grpapp/<name>）")
        if nw["type"] == "form" and not nw.get("formula"):
            raise ValueError("form 工具组件需要 formula（如 \"people * days * rate\"）；例：fields=[{key:'people',label:'人数'},{key:'days',label:'天数'},{key:'rate',label:'每天标准',default:'350'}], formula='people*days*rate'")
        if nw["type"] == "form" and not nw.get("fields"):
            raise ValueError("form 工具组件需要 fields（输入项，key 用英文字母/数字/下划线）")
        tab.setdefault("widgets", []).append(nw)
        _stamp(tab, actor, actor_name)
        rev = _save(cid, cfg, actor, actor_name, f"页签「{tab['title']}」新增组件 {nw['id']} {nw['type']}「{nw['title']}」")
    return {"rev": rev, "tab_id": tab["id"], "widget": nw}


def update_widget(cid, tab_ref, widget_ref, patch, actor="", actor_name=""):
    if not isinstance(patch, dict):
        raise ValueError("patch 必须是对象")
    with _LOCK:
        cur = get(cid)
        cfg = {"tabs": cur["tabs"], "goal": cur.get("goal") or {}}
        tab, _i = _find_tab(cfg, tab_ref)
        if not tab or tab["kind"] != "board":
            raise ValueError(f"找不到组件型页签「{tab_ref}」")
        w, _j = _find_widget(tab, widget_ref)
        if not w:
            raise ValueError(f"页签「{tab['title']}」里找不到组件「{widget_ref}」（现有：{', '.join(x['id'] + ' ' + x['title'] for x in tab.get('widgets') or []) or '无'}）")
        merged = copy.deepcopy(w)
        for k, v in patch.items():
            if k in ("id", "type"):
                continue
            merged[k] = v
        # 部分字段用追加语义：items_add / rows_add
        if isinstance(patch.get("items_add"), list):
            merged["items"] = list(merged.get("items") or []) + list(patch["items_add"])
        if isinstance(patch.get("rows_add"), list):
            merged["rows"] = list(merged.get("rows") or []) + list(patch["rows_add"])
        nw = _norm_widget(merged, w["id"])
        if not nw:
            raise ValueError("更新后的组件参数不合法")
        idx = [k for k, x in enumerate(tab["widgets"]) if x["id"] == w["id"]][0]
        tab["widgets"][idx] = nw
        _stamp(tab, actor, actor_name)
        rev = _save(cid, cfg, actor, actor_name, f"页签「{tab['title']}」修改组件 {nw['id']}「{nw['title']}」")
    return {"rev": rev, "tab_id": tab["id"], "widget": nw}


def remove_widget(cid, tab_ref, widget_ref, actor="", actor_name=""):
    with _LOCK:
        cur = get(cid)
        cfg = {"tabs": cur["tabs"], "goal": cur.get("goal") or {}}
        tab, _i = _find_tab(cfg, tab_ref)
        if not tab or tab["kind"] != "board":
            raise ValueError(f"找不到组件型页签「{tab_ref}」")
        w, j = _find_widget(tab, widget_ref)
        if not w:
            raise ValueError(f"页签「{tab['title']}」里找不到组件「{widget_ref}」")
        tab["widgets"].pop(j)
        _stamp(tab, actor, actor_name)
        rev = _save(cid, cfg, actor, actor_name, f"页签「{tab['title']}」删除组件 {w['id']}「{w['title']}」")
    return {"rev": rev, "tab_id": tab["id"], "removed": w["id"]}


def purge(cid):
    """群对话被删除时清理它的共享页签与版本历史。"""
    _ensure()
    cid = str(cid or "").strip()
    if not cid:
        return
    with _LOCK:
        c = _conn()
        try:
            c.execute("DELETE FROM group_pages WHERE cid=?", (cid,))
            c.execute("DELETE FROM group_page_revs WHERE cid=?", (cid,))
            c.commit()
        finally:
            c.close()


def history(cid, limit=20):
    _ensure()
    c = _conn()
    try:
        rows = c.execute("SELECT rev, ts, actor, actor_name, summary FROM group_page_revs WHERE cid=? "
                         "ORDER BY rev DESC LIMIT ?", (str(cid or ""), int(limit))).fetchall()
    finally:
        c.close()
    return [dict(r) for r in rows]


def rollback(cid, rev, actor="", actor_name=""):
    _ensure()
    c = _conn()
    try:
        r = c.execute("SELECT config FROM group_page_revs WHERE cid=? AND rev=?",
                      (str(cid or ""), int(rev))).fetchone()
    finally:
        c.close()
    if not r:
        raise ValueError(f"找不到版本 {rev}")
    cfg = _norm_cfg(json.loads(r["config"] or "{}"))
    cur = get(cid)
    if cur.get("goal") and not cfg.get("goal"):
        cfg["goal"] = cur["goal"]
    with _LOCK:
        new_rev = _save(cid, cfg, actor, actor_name, f"回滚到版本 v{rev}")
    return {"rev": new_rev, "from_rev": int(rev)}


# ------------------------------------------------------------------ 描述（给模型/提示词看）

def set_goal(cid, who="", what="", rules="", actor="", actor_name=""):
    """设定/更新本群目标卡（给谁用 / 解决什么 / 口径约束）。空值不覆盖原值。"""
    cur = get(cid)
    old = cur.get("goal") or {}
    w1 = _one(who, 200) or old.get("who") or ""
    w2 = _one(what, 500) or old.get("what") or ""
    w3 = _one(rules, 500) or old.get("rules") or ""
    if not (w1 or w2 or w3):
        raise ValueError("群目标至少写 what（这个群/页面要解决什么）/ who（给谁用）/ rules（口径与约束）之一")
    g = {"who": w1, "what": w2, "rules": w3, "ts": _now(), "by": actor_name or actor or ""}
    with _LOCK:
        cfg = {"tabs": cur["tabs"], "goal": g}
        rev = _save(cid, cfg, actor, actor_name, "更新群目标：" + _one(w2 or w1, 40))
    return {"rev": rev, "goal": g}


def goal_text(cid):
    """群目标一句话（供上下文注入）；没有则空串。"""
    g = (get(cid) or {}).get("goal") or {}
    if not g:
        return ""
    parts = []
    if g.get("what"):
        parts.append("要解决什么：" + g["what"])
    if g.get("who"):
        parts.append("给谁用：" + g["who"])
    if g.get("rules"):
        parts.append("口径/约束：" + g["rules"])
    if not parts:
        return ""
    tail = ("（%s 更新于 %s）" % (g.get("by"), g.get("ts"))) if g.get("by") else ""
    return "；".join(parts) + tail


def describe(cid, max_tabs=10):
    cur = get(cid)
    tabs = cur["tabs"]
    _gt = goal_text(cid)
    _gline = ("【群目标】" + _gt + "\n") if _gt else ""
    if not tabs:
        return _gline + "（本群还没有共享页签；可用 grp.tab_add 新建（kind=doc 文档纪要 / kind=board 工具看板））"
    lines = [f"本群共享页签（rev={cur['rev']}，更新于 {cur['updated_ts'] or '—'}）："]
    for t in tabs[:max_tabs]:
        if t["kind"] == "doc":
            md = t.get("md") or ""
            head = _one(md.replace("\n", " / "), 160)
            lines.append(f"- {t['id']}「{t['title']}」文档型 doc，{len(md)} 字：" + (head or "（空，待填）"))
        else:
            ws = t.get("widgets") or []
            items = []
            for w in ws:
                extra = ""
                if w["type"] == "form":
                    flds = ",".join(f"{f['key']}→{f['label']}" for f in w.get("fields") or [])
                    extra = f"；输入[{flds}] 公式={w.get('formula') or ''}"
                elif w["type"] == "table":
                    extra = f"；{len(w.get('cols') or [])}列×{len(w.get('rows') or [])}行"
                elif w["type"] == "kpi":
                    extra = "；" + "、".join(f"{i.get('label')}={i.get('value')}{i.get('unit') or ''}" for i in (w.get("items") or [])[:6])
                elif w["type"] in ("list", "links"):
                    extra = "；" + "、".join(str(i.get("label") or "") for i in (w.get("items") or [])[:6])
                elif w["type"] == "note":
                    extra = "；" + _one(str(w.get("text") or "").replace("\n", " "), 80)
                items.append(f"{w['id']} {w['type']}「{w['title']}」{extra}")
            lines.append(f"- {t['id']}「{t['title']}」工具看板 board，{len(ws)} 个组件：" + ("；".join(items) if items else "（空，待加组件）"))
    if len(tabs) > max_tabs:
        lines.append(f"…共 {len(tabs)} 个页签")
    return _gline + "\n".join(lines)
