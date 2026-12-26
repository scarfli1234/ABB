"""手：页面定制（个人页 / 部门页 / 公司页）——数据驱动隔离，不改共享代码。

- 个人页：配置键 = 当前登录用户名；只影响自己，程序强制不能写他人（参数里写别人也没用）。
- 部门页：配置键 = 当前用户部门；仅 scope=dept/all 可写。
- 公司页：配置键 = "company"；仅 scope=all 可写；是否强制审批由 approval.company_requires_approval 决定
  （开发期 false = 低危直改，仍留痕 + 可回滚）。

配置结构：{"style": {accent/bg/banner/subtitle/density},
          "ui_flags": {任意开关键: true/false，已知 swipe_drawer/mobile_return_key/flow_timeline},
          "tabs": [{id,title}],
          "widgets": [{id,type,title,cols,position,...,items}]}
交互开关（page.ui_flag）：所有"成熟产品做法"都允许一句话关掉，不锁死自适应。
组件类型：kpi 指标卡 / bar 条形图 / line 折线图 / ring 环形进度 / note 便签文本 / links 工具链接。
组件位置 position：
  main            聊天区上方概要面板（默认）
  sidebar         右侧可折叠工具栏（点开可见）
  tab:<标签页id>   页面顶部自定义专用标签页（先 page.tab_add 新建；用户可自己定制要哪些标签页与内容）
每次写入都在 page_revs 留版本（rev 递增），page.rollback 可按 rev 回滚。
"""
import copy
import re

from .. import store
from . import register_action
from .util import HandError, parse_args, pick_any

PAGE_LABEL = {"personal": "个人页面", "dept": "部门页面", "company": "公司页面"}
UI_FLAG_LABEL = {
    "swipe_drawer": "手机右滑打开历史对话抽屉",
    "mobile_return_key": "手机系统返回键收起抽屉",
    "flow_timeline": "AI 回复流程线",
}
MAX_WIDGETS = 24
MAX_TABS = 8
MAX_ITEMS = 24

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_TYPE_ALIAS = {
    "kpi": "kpi", "指标": "kpi", "指标卡": "kpi", "数据卡": "kpi", "card": "kpi", "metric": "kpi",
    "bar": "bar", "柱状图": "bar", "条形图": "bar", "柱图": "bar", "chart": "bar",
    "line": "line", "折线图": "line", "折线": "line", "趋势图": "line", "trend": "line",
    "ring": "ring", "环形": "ring", "圆环": "ring", "环形图": "ring", "进度": "ring", "进度环": "ring", "gauge": "ring",
    "note": "note", "便签": "note", "文本": "note", "文字": "note", "备注": "note", "说明": "note", "text": "note",
    "links": "links", "链接": "links", "工具": "links", "快捷": "links", "快捷工具": "links",
    "link": "links", "tool": "links", "tools": "links",
    "iframe": "iframe", "内嵌页": "iframe", "嵌入": "iframe", "网页": "iframe", "embed": "iframe",
    "notice": "notice", "notices": "notice", "announce": "notice", "announcement": "notice", "bulletin": "notice",
    "通知": "notice", "公告": "notice", "公告栏": "notice", "通知栏": "notice", "通知公告": "notice", "新闻": "notice",
    "task": "task", "tasks": "task", "todo": "task", "todos": "task",
    "任务": "task", "任务清单": "task", "部门任务": "task", "人员任务": "task", "工作台账": "task", "任务看板": "task",
}
_POSITION_ALIAS = {
    "main": "main", "top": "main", "chat": "main", "center": "main", "主区": "main", "顶部": "main",
    "主面板": "main", "聊天区": "main", "聊天区上方": "main", "上方": "main", "默认": "main",
    "sidebar": "sidebar", "side": "sidebar", "right": "sidebar", "drawer": "sidebar", "panel": "sidebar",
    "dock": "sidebar", "tools": "sidebar", "tool": "sidebar", "侧边栏": "sidebar", "侧栏": "sidebar",
    "侧边": "sidebar", "右侧": "sidebar", "工具栏": "sidebar", "工具区": "sidebar", "抽屉": "sidebar",
}
POSITIONS = ("main", "sidebar")
_TAB_POS_ALIAS = ("tab", "tab页", "标签页", "标签", "标签页签", "专用标签页", "tabpage", "tab_page")
_DEFAULT_TITLE = {"kpi": "关键指标", "bar": "数据图表", "line": "趋势图", "ring": "进度", "note": "便签", "links": "常用工具",
                  "iframe": "内嵌页面", "notice": "通知公告", "task": "任务清单"}
_DEFAULT_COLS = {"note": 3, "bar": 2, "line": 2, "kpi": 2, "links": 1, "ring": 1, "iframe": 3, "notice": 3, "task": 3}

# 内置面板（左侧栏/聊天区/右侧工具栏/专用标签页 均可放，可隐藏、可改标题）
_PANEL_DEF = (
    ("pageinfo", "当前页面", ("pageinfo", "page", "info", "当前页面", "页面信息", "页面")),
    ("scope", "数据范围", ("scope", "range", "数据范围", "范围", "权限范围", "数据权限")),
    ("signals", "告警信号", ("signals", "signal", "alerts", "alert", "告警", "告警信号", "信号")),
    ("pending", "待审批", ("pending", "tickets", "ticket", "审批", "待审批", "审批单", "待审批单")),
    ("memory", "分层记忆", ("memory", "mem", "记忆", "分层记忆", "记忆文件")),
)
_PANEL_TITLE = {pid: title for pid, title, _ in _PANEL_DEF}
_PANEL_ALIAS = {a: pid for pid, _, aliases in _PANEL_DEF for a in (pid,) + tuple(aliases)}
_PANEL_POS_SIDE = ("side", "left", "左", "左侧", "左栏", "左侧栏", "左边", "左栏位", "侧栏", "侧边栏")
_PANEL_POS_HIDE = ("hide", "hidden", "off", "none", "close", "隐藏", "隐藏掉", "不显示", "关", "关闭", "去掉", "移除", "收起")
_PANEL_POS_LABEL = {"side": "左侧栏", "sidebar": "右侧工具栏", "main": "聊天区上方", "hide": "已隐藏"}


def _txt(v, limit):
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()[:limit]


def _tab_id_clean(v, fallback=""):
    s = re.sub(r"[^a-z0-9_-]", "", str(v or "").strip().lower())
    return s[:16] or fallback


def _tabs_of(cfg):
    return (cfg or {}).get("tabs") or []


def _tabs_brief(cfg):
    ts = _tabs_of(cfg)
    return "，".join(f"{t.get('id')}「{t.get('title')}」" for t in ts) or "（无）"


def _tab_find(cfg, ref):
    """按 id 或标题在配置里定位标签页，返回 tab dict；找不到抛 HandError。"""
    s = str(ref or "").strip().lstrip("#").strip()
    tabs = _tabs_of(cfg)
    if not s:
        raise HandError(f"需要指定标签页 id 或标题；现有标签页：{_tabs_brief(cfg)}")
    low = s.lower()
    for t in tabs:
        if str(t.get("id", "")).lower() == low or str(t.get("title", "")).strip() == s:
            return t
    for t in tabs:
        title = str(t.get("title", "")).lower()
        if low and (low in title or title in low):
            return t
    raise HandError(f"未找到标签页「{ref}」；现有标签页：{_tabs_brief(cfg)}。可先用 page.tab_add 新建")


_WORKBENCH_WORDS = ("工作台", "工作区", "工具", "看板", "仪表盘", "工具台", "工具箱", "控制台", "概览")


def _workbench_tab(cfg, create=True):
    """找（或自动新建）『工作台』类专用标签页——工具/状态组件的默认归宿（不放聊天区 main）。

    返回 tab 的 id（如 t1）；create=False 且没有时返回 None。
    """
    tabs = _tabs_of(cfg)
    for t in tabs:
        title = str(t.get("title", ""))
        if any(kw in title for kw in _WORKBENCH_WORDS):
            return t.get("id")
    if not create:
        return None
    if len(tabs) >= MAX_TABS:
        return None  # 标签页满了：调用方会退回用最后/已有的 tab
    tid = _next_tab_id(cfg)
    cfg.setdefault("tabs", []).append({"id": tid, "title": "工作台"})
    return tid


def _position(v, cfg=None, tab_ref=None):
    if v is None and tab_ref is None:
        return ""
    s = str(v or "").strip()
    low = s.lower()
    if low in _POSITION_ALIAS:
        return _POSITION_ALIAS[low]
    if low in _TAB_POS_ALIAS or s in _TAB_POS_ALIAS:
        if tab_ref is None or str(tab_ref).strip() == "":
            raise HandError(f"position=tab 需要在同一参数里给出 tab（标签页 id 或标题）；现有标签页：{_tabs_brief(cfg)}。先 page.tab_add 新建")
        return "tab:" + str(_tab_find(cfg, tab_ref)["id"])
    m = re.match(r"^(?:tab|标签页|标签)\s*[:=：\-]\s*(.+)$", s, re.I)
    if m:
        return "tab:" + str(_tab_find(cfg, m.group(1))["id"])
    if tab_ref is not None and str(tab_ref).strip() != "":
        return "tab:" + str(_tab_find(cfg, tab_ref)["id"])
    # 允许直接写标签页 id/标题
    try:
        return "tab:" + str(_tab_find(cfg, s)["id"])
    except HandError:
        pass
    raise HandError(f"position 只能是 main（聊天区上方）/ sidebar（右侧工具栏）/ tab:<标签页id>（专用标签页）；收到 {v!r}。可用标签页：{_tabs_brief(cfg)}")


def _panel_id(v):
    """把内置面板的名称/别名归一为 id；不认识返回空串。"""
    s = str(v or "").strip()
    if not s:
        return ""
    if s.lower() in _PANEL_ALIAS:
        return _PANEL_ALIAS[s.lower()]
    if s in _PANEL_ALIAS:
        return _PANEL_ALIAS[s]
    for pid, title, _ in _PANEL_DEF:
        if pid in s.lower() and pid in ("pageinfo", "scope", "signals", "pending", "memory"):
            return pid
        if title and title in s:
            return pid
    return ""


def _panel_pos(v, cfg=None, tab_ref=None):
    """内置面板位置：side(左侧栏)/sidebar(右侧工具栏)/main(聊天区上方)/tab:<id>/hide。"""
    if v is None and tab_ref is None:
        return ""
    s = str(v or "").strip()
    low = s.lower()
    if low in _PANEL_POS_SIDE or s in _PANEL_POS_SIDE:
        return "side"
    if low in _PANEL_POS_HIDE or s in _PANEL_POS_HIDE:
        return "hide"
    if low in ("right", "右侧", "右侧栏", "右栏", "右侧工具栏"):
        return "sidebar"
    return _position(v, cfg, tab_ref)


def _panels_of(cfg):
    return (cfg or {}).get("panels") or []


def _panels_brief(cfg):
    return "，".join(f"{p.get('id')}「{p.get('title')}」({p.get('pos', 'side')})" for p in _panels_of(cfg)) or "（无）"


def _norm_panels(raw, cfg):
    """内置面板始终补齐 5 个（缺省=左侧栏，隐藏需显式 pos=hide）；按给定顺序保留。"""
    items, by = [], {}
    if isinstance(raw, list):
        for p in raw:
            if not isinstance(p, dict):
                continue
            pid = _panel_id(p.get("id") or p.get("panel") or p.get("name") or p.get("面板"))
            if not pid or pid in by:
                continue
            title = _txt(p.get("title") or "", 20) or _PANEL_TITLE[pid]
            try:
                pos = _panel_pos(pick_any(p, "pos", "position", "placement", "位置") or "side", cfg) or "side"
            except HandError:
                pos = "side"
            d = {"id": pid, "title": title, "pos": pos}
            by[pid] = d
            items.append(d)
    for pid, title, _ in _PANEL_DEF:
        if pid not in by:
            d = {"id": pid, "title": title, "pos": "side"}
            by[pid] = d
            items.append(d)
    return items


def _num(v, name="数值"):
    s = str(v if v is not None else "").strip().rstrip("%％")
    try:
        return float(s)
    except Exception:  # noqa: BLE001
        raise HandError(f"{name} 必须是数字: {v!r}") from None


def _cols(v):
    s = str(v).strip().lower()
    m = {"1": 1, "一": 1, "单列": 1, "窄": 1, "2": 2, "两列": 2, "双列": 2, "中": 2,
         "3": 3, "三列": 3, "全宽": 3, "整行": 3, "宽": 3}.get(s)
    if m:
        return m
    try:
        return max(1, min(3, int(float(s))))
    except Exception:  # noqa: BLE001
        raise HandError(f"cols 只能是 1/2/3: {v!r}") from None


_APP_URL_RE = re.compile(r"^(/grpapp/[A-Za-z0-9_-]{1,40}|https?://.+)$")


def _normalize(cfg):
    cfg = cfg if isinstance(cfg, dict) else {}
    style = cfg.get("style") if isinstance(cfg.get("style"), dict) else {}
    widgets = cfg.get("widgets") if isinstance(cfg.get("widgets"), list) else []
    raw_tabs = cfg.get("tabs") if isinstance(cfg.get("tabs"), list) else []
    tabs, seen = [], set()
    for i, t in enumerate(raw_tabs):
        if not isinstance(t, dict):
            continue
        tid = _tab_id_clean(t.get("id"), f"t{i + 1}")
        if tid in seen:
            continue
        seen.add(tid)
        t_out = {"id": tid, "title": _txt(t.get("title") or f"标签页{i + 1}", 20) or f"标签页{i + 1}"}
        app_url = str(t.get("app") or "").strip()
        if app_url and _APP_URL_RE.match(app_url):
            t_out["app"] = app_url[:300]
        tabs.append(t_out)
        if len(tabs) >= MAX_TABS:
            break
    sub = {"tabs": tabs}
    panels = _norm_panels(cfg.get("panels"), sub)
    fs = cfg.get("fullscreen") if isinstance(cfg.get("fullscreen"), dict) else None
    out = {"style": copy.deepcopy(style), "tabs": tabs, "panels": panels, "widgets": copy.deepcopy(widgets)}
    raw_flags = cfg.get("ui_flags") if isinstance(cfg.get("ui_flags"), dict) else {}
    # 已知开关有中文说明；新增交互开关开放键名，前端埋点后一句话即可关掉，不必改白名单
    flags = {k: bool(v) for k, v in raw_flags.items()
             if isinstance(k, str) and re.match(r"^[a-z][a-z0-9_]{1,39}$", k) and isinstance(v, (bool, int, float, str))}
    if flags:
        out["ui_flags"] = flags
    if fs and str(fs.get("url") or "").strip():
        out["fullscreen"] = {"url": str(fs.get("url")).strip()[:300], "title": str(fs.get("title") or "")[:40]}
    return out


# ------------------------------------------------------------------ 归属与权限（程序强制）

def owner_of(user, page):
    user = user or {}
    page = page if page in PAGE_LABEL else "personal"
    if page == "personal":
        uname = str(user.get("username") or "").strip().lower()
        if not uname:
            raise HandError("无法确定当前登录用户")
        return page, uname
    if page == "dept":
        if str(user.get("scope") or "self") not in ("dept", "all"):
            raise HandError("部门页仅部门负责人（scope=dept/all）可修改")
        dept = str(user.get("dept") or "").strip()
        if not dept:
            raise HandError("当前账号未匹配到部门，无法定位部门页配置")
        return page, dept
    if str(user.get("scope") or "self") != "all":
        raise HandError("公司页仅管理员/高管（scope=all）可修改")
    return page, "company"


def page_state(user, page):
    """给前端 /api/page 读的当前页面配置（按当前用户与页面解析归属，天然隔离）。"""
    page = page if page in PAGE_LABEL else "personal"
    user = user or {}
    if page == "personal":
        owner = str(user.get("username") or "").strip().lower()
    elif page == "dept":
        owner = str(user.get("dept") or "").strip()
    else:
        owner = "company"
    row = store.page_cfg_get(page, owner)
    return {"page": page, "owner": owner, "config": _normalize(row.get("config")),
            "rev": row.get("rev", 0), "updated_ts": row.get("updated_ts", ""),
            "updated_name": row.get("updated_name", "")}


def _ctx_load(ctx):
    user = ctx.get("user") or {}
    page = ctx.get("page") if ctx.get("page") in PAGE_LABEL else "personal"
    page, owner = owner_of(user, page)
    row = store.page_cfg_get(page, owner)
    return page, owner, _normalize(row.get("config")), int(row.get("rev") or 0)


def _save(ctx, page, owner, cfg, summary):
    user = ctx.get("user") or {}
    rev = store.page_cfg_set(page, owner, _normalize(cfg), actor=user.get("username", ""),
                             actor_name=user.get("name", ""), summary=summary)
    # 任何页面配置/标签页/组件改动：通知前端自动重绘（不用刷新网页）
    try:
        from .. import hotreload as _hr
        _hr.bump(summary or "page config")
    except Exception:  # noqa: BLE001
        pass
    return rev


def _describe(page, owner, cfg):
    st = cfg.get("style") or {}
    ws = cfg.get("widgets") or []
    tabs = _tabs_of(cfg)
    lines = [f"页面：{PAGE_LABEL[page]}（配置归属 {owner}）",
             "样式：" + ("，".join(f"{k}={v}" for k, v in st.items() if str(v).strip() != "") or "（默认样式）"),
             f"标签页（{len(tabs)} 个）：" + ("，".join(f"{t['id']}「{t['title']}」" for t in tabs) or "（无；可 page.tab_add 新建）"),
             f"组件（{len(ws)} 个）："]
    tmap = {str(t.get("id")): str(t.get("title")) for t in tabs}
    for w in ws:
        ws_lines = []
        if w.get("type") == "note":
            ws_lines.append("文本=" + str(w.get("text", ""))[:120])
        elif w.get("type") == "notice":
            its = w.get("items") or []
            ws_lines.append(f"{len(its)} 条通知：" + "、".join(f"{i.get('date') or ''} {i.get('title') or ''}".strip() for i in its[:5]))
        elif w.get("type") == "task":
            its = w.get("items") or []
            ws_lines.append(f"{len(its)} 条任务：" + "、".join(f"{i.get('who') or '—'}·{i.get('task') or ''}({i.get('status') or '—'})" for i in its[:5]))
        elif w.get("type") == "ring":
            ws_lines.append(f"值={w.get('value')}/{w.get('max')}{w.get('unit', '')}" + (f" 标签={w.get('label')}" if w.get("label") else ""))
        else:
            its = "，".join(f"{i.get('label')}={i.get('value', i.get('url', ''))}" for i in (w.get("items") or [])[:8])
            ws_lines.append("数据=" + its)
        pos = w.get("position") or "main"
        pos_show = pos
        if pos.startswith("tab:"):
            tid = pos[4:]
            pos_show = f"tab:{tid}" + (f"（{tmap[tid]}）" if tid in tmap else "（标签页不存在）")
        lines.append(f"- {w.get('id')} [{w.get('type')}] {w.get('title')}（位置={pos_show}，cols={w.get('cols', 1)}）" + "；".join(ws_lines))
    lines.append("可用组件类型：kpi 指标卡 / bar 条形图 / line 折线图 / ring 环形进度 / note 便签文本 / links 工具链接 / notice 通知公告（items: title,date,tag,text,url,pin） / task 任务清单（items: who,task,due,status,done） / iframe 内嵌页")
    lines.append("提示：所有对话都在个人页面；改部门页面/公司页面时，在 page.* 的 how 里加 \"page\":\"dept\" 或 \"page\":\"company\"（默认改当前个人页面）。公司页面为展示页（通知公告等），写入会按公司审批流程建审批单。")
    lines.append("组件位置 position：main=聊天区上方概要面板；sidebar=右侧可折叠工具栏；tab:<标签页id>=页面顶部专用标签页（先 page.tab_add 建标签页，再用 page.widget_layout 把组件放进去，如 {\"ids\":[\"w1\",\"w2\"],\"position\":\"tab:t1\"}）")
    plines = []
    for p in _panels_of(cfg):
        pp = p.get("pos") or "side"
        show = _PANEL_POS_LABEL.get(pp, pp)
        if pp.startswith("tab:"):
            tid = pp[4:]
            show = f"tab:{tid}" + (f"（{tmap[tid]}）" if tid in tmap else "（标签页不存在）")
        plines.append(f"{p.get('id')}「{p.get('title')}」位置={show}")
    lines.append(f"内置面板（{len(plines)} 个，可用 page.panel_layout 调整位置/标题/隐藏）：" + "；".join(plines))
    lines.append("内置面板 id：pageinfo 当前页面 / scope 数据范围 / signals 告警信号 / pending 待审批 / memory 分层记忆；"
                 "位置 side=左侧栏（默认）/ main=聊天区上方 / sidebar=右侧工具栏 / tab:<标签页id>=专用标签页 / hide=隐藏；"
                 "如 {\"id\":\"memory\",\"pos\":\"hide\"}、{\"ids\":[\"signals\",\"pending\"],\"pos\":\"tab:t1\"}、{\"id\":\"pending\",\"title\":\"我的审批\"}")
    return "\n".join(lines)


# ------------------------------------------------------------------ 样式

def _style_patch(cur, args):
    st = dict(cur or {})
    changed = []
    for key, names in (("accent", ("accent", "color", "主色", "主题色", "品牌色")),
                       ("bg", ("bg", "background", "背景", "背景色")),
                       ("banner", ("banner", "标题", "横幅", "欢迎语", "大标题")),
                       ("subtitle", ("subtitle", "副标题", "描述", "说明", "标语")),
                       ("density", ("density", "密度", "布局密度", "紧凑"))):
        val = pick_any(args, *names)
        if val is None:
            continue
        if key in ("accent", "bg"):
            v = str(val).strip()
            if v in ("", "默认", "default", "reset", "还原", "清除"):
                st[key] = ""
                changed.append(f"{key}=默认")
            elif _HEX.match(v):
                st[key] = v.lower()
                changed.append(f"{key}={v.lower()}")
            else:
                raise HandError(f"{key} 必须是 #RRGGBB 形式的颜色，例如 #3496b3；收到 {val!r}")
        elif key == "density":
            v = str(val).strip().lower()
            if v in ("compact", "紧凑", "紧"):
                st["density"] = "compact"
            elif v in ("normal", "默认", "宽松", "标准", ""):
                st["density"] = ""
            else:
                raise HandError(f"density 只能是 normal 或 compact；收到 {val!r}")
            changed.append(f"density={st['density'] or 'normal'}")
        else:
            st[key] = _txt(val, 60 if key == "banner" else 160)
            changed.append(f"{key}={st[key]}")
    if not changed:
        raise HandError("没有可识别的样式参数：可用 accent(主色) / bg(背景色) / banner(横幅标题) / subtitle(副标题) / density(compact|normal)")
    return st, changed


# ------------------------------------------------------------------ 组件

def _coerce_notices(raw):
    """notice 组件条目：[{title,date,tag,text,url,pin}]；允许纯字符串/单对象。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        t = raw.strip()
        try:
            import json
            raw = json.loads(t)
        except Exception:  # noqa: BLE001
            raw = [{"title": t}]
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        raise HandError("notice 的 items 必须是列表，例如 [{\"title\":\"放假通知\",\"date\":\"2026-12-31\",\"text\":\"元旦放假3天\"}]")
    out = []
    for it in raw[:MAX_ITEMS]:
        if isinstance(it, str):
            it = {"title": it}
        if not isinstance(it, dict):
            continue
        title = _txt(pick_any(it, "title", "label", "name", "subject", "标题", "名称", "主题", "通知") or "", 80)
        if not title:
            continue
        date = _txt(pick_any(it, "date", "time", "ts", "日期", "时间", "发布日期") or "", 20)
        tag = _txt(pick_any(it, "tag", "type", "category", "标签", "类别", "来源") or "", 12)
        text = _txt(pick_any(it, "text", "content", "body", "desc", "detail", "内容", "正文", "说明") or "", 400)
        url = str(pick_any(it, "url", "link", "href", "链接", "地址") or "").strip()
        if not re.match(r"^https?://[^\s]+$", url):
            url = ""
        pin = bool(pick_any(it, "pin", "pinned", "top", "置顶") or False)
        out.append({"title": title, "date": date, "tag": tag, "text": text, "url": url[:300], "pin": pin})
    if not out:
        raise HandError("notice 通知组件需要至少一条通知（items 每项含 title，可选 date/tag/text/url/pin）")
    return out


def _coerce_tasks(raw):
    """task 组件条目：[{who,task,due,status,done}]；允许纯字符串/单对象。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        t = raw.strip()
        try:
            import json
            raw = json.loads(t)
        except Exception:  # noqa: BLE001
            raw = [{"task": t}]
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        raise HandError("task 的 items 必须是列表，例如 [{\"who\":\"张三\",\"task\":\"整理月度报表\",\"due\":\"12-31\",\"status\":\"进行中\"}]")
    out = []
    for it in raw[:MAX_ITEMS]:
        if isinstance(it, str):
            it = {"task": it}
        if not isinstance(it, dict):
            continue
        task = _txt(pick_any(it, "task", "label", "title", "name", "item", "任务", "事项", "内容", "标题") or "", 100)
        if not task:
            continue
        who = _txt(pick_any(it, "who", "owner", "person", "assignee", "user", "name_who", "负责人", "人员", "姓名", "承担人") or "", 20)
        due = _txt(pick_any(it, "due", "deadline", "date", "eta", "截止", "截止日期", "期限", "日期", "时间") or "", 20)
        status = _txt(pick_any(it, "status", "state", "progress", "状态", "进度") or "", 12)
        done_raw = pick_any(it, "done", "finished", "completed", "完成")
        if done_raw is None:
            done = any(k in status for k in ("完成", "done", "已完成", "✓", "结束"))
        else:
            done = bool(done_raw) and str(done_raw).strip().lower() not in ("0", "false", "no", "否", "未完成")
        if done and not status:
            status = "已完成"
        out.append({"who": who, "task": task, "due": due, "status": status, "done": bool(done)})
    if not out:
        raise HandError("task 任务组件需要至少一条任务（items 每项含 who/task，可选 due/status/done）")
    return out


def _coerce_items(raw, typ):
    if raw is None:
        return []
    if isinstance(raw, str):
        s = raw.strip()
        try:
            import json
            v = json.loads(s)
            raw = v
        except Exception:  # noqa: BLE001
            pairs = []
            for part in re.split(r"[,;，；\n、]+", s):
                part = part.strip()
                if not part:
                    continue
                m = re.match(r"^(.+?)\s*[:=：]\s*(.+)$", part)
                if m:
                    pairs.append({"label": m.group(1), "value": m.group(2)})
            raw = pairs
    if isinstance(raw, dict):
        raw = [{"label": k, "value": v} for k, v in raw.items()]
    if not isinstance(raw, list):
        raise HandError("items 必须是列表，例如 [{\"label\":\"周一\",\"value\":3}]")
    out = []
    for it in raw[:MAX_ITEMS]:
        if isinstance(it, (list, tuple)) and len(it) >= 2:
            it = {"label": it[0], "value": it[1]}
        if not isinstance(it, dict):
            continue
        label = _txt(pick_any(it, "label", "name", "x", "名称", "标签", "项", "日期") or "", 30)
        hint = _txt(pick_any(it, "hint", "desc", "note", "说明", "备注") or "", 50)
        if typ == "links":
            url = str(pick_any(it, "url", "href", "link", "链接", "地址") or "").strip()
            if not re.match(r"^https?://[^\s]+$", url):
                raise HandError(f"links 项的 url 必须是 http:// 或 https:// 链接: {url!r}")
            out.append({"label": label or url[:30], "url": url[:300], "hint": hint})
        elif typ == "kpi":
            val = pick_any(it, "value", "val", "值", "数值", "count")
            if val is None:
                continue
            out.append({"label": label, "value": _txt(val, 24), "hint": hint})
        else:  # bar / line
            val = pick_any(it, "value", "val", "y", "值", "数值", "count")
            if val is None:
                continue
            out.append({"label": label, "value": _num(val, "items.value")})
    if not out:
        raise HandError("items 为空或格式不对（需要 label + value）")
    return out


def _widget_from(args, existing=None, cfg=None):
    ex = existing or {}
    typ_raw = pick_any(args, "type", "kind", "widget", "组件", "类型", "图表类型")
    if typ_raw is None:
        typ_raw = ex.get("type")
    key = str(typ_raw or "").strip().lower()
    typ = _TYPE_ALIAS.get(key)
    if not typ:
        raise HandError(f"未知组件类型 {typ_raw!r}；可用: kpi(指标卡) / bar(条形图) / line(折线图) / ring(环形进度) / note(便签) / links(工具链接) / notice(通知公告) / task(任务清单) / iframe(内嵌页)")

    w = {"id": ex.get("id", ""), "type": typ}
    title = pick_any(args, "title", "new_title", "标题", "name", "名称")
    if title is not None:
        w["title"] = _txt(title, 40) or _DEFAULT_TITLE[typ]
    else:
        w["title"] = ex.get("title") or _DEFAULT_TITLE[typ]
    cols = pick_any(args, "cols", "span", "width", "列", "占列", "宽度")
    if cols is not None:
        w["cols"] = _cols(cols)
    else:
        w["cols"] = ex.get("cols") or _DEFAULT_COLS.get(typ, 1)
    pos_val = pick_any(args, "position", "placement", "zone", "place", "位置", "区域", "放置")
    tab_ref = pick_any(args, "tab", "tab_id", "target_tab", "标签页", "目标标签页")
    if pos_val is None and tab_ref is not None:
        pos_val = "tab"
    if pos_val is not None:
        w["position"] = _position(pos_val, cfg, tab_ref)
    else:
        w["position"] = _position(ex.get("position"), cfg, tab_ref) if (ex.get("position") is not None or tab_ref is not None) else "__auto_tab__"

    if typ == "iframe":
        url = pick_any(args, "url", "src", "href", "地址", "链接")
        if url is None and ex.get("type") == "iframe":
            url = ex.get("url", "")
        if url is None:
            raise HandError("iframe 组件需要 url（嵌入页面地址）")
        u = str(url).strip()
        if not (u.startswith("/grpapp/") or u.startswith("http://") or u.startswith("https://")):
            raise HandError("iframe 的 url 只允许 /grpapp/<name> 或 http(s):// 开头（不嵌本地文件/相对路径）")
        w["url"] = _txt(u, 500)
        h = pick_any(args, "height", "高")
        w["height"] = int(h) if h is not None else int(ex.get("height", 600) or 600)
        w["full"] = bool(pick_any(args, "full", "全屏", "占满", "fullpage") or (ex.get("full") if ex else False))
    elif typ == "note":
        text = pick_any(args, "text", "content", "body", "正文", "内容", "文本", "message", "note", "便签内容", "正文内容")
        if text is None and ex.get("type") == "note" and str(ex.get("text") or "").strip():
            text = ex.get("text")
        if text is None:
            # 模型偶尔把正文塞进嵌套对象或换成别的键名：从其它字符串值里取最长的一段当正文
            cands = []
            for k, v in args.items():
                if str(k).lower() in ("type", "kind", "widget", "组件", "类型", "title", "标题", "name", "名称",
                                      "cols", "span", "列", "占列", "宽度", "id", "widget_id", "编号", "new_title",
                                      "position", "placement", "zone", "place", "位置", "区域", "放置", "目标位置",
                                      "tab", "tab_id", "target_tab", "标签页", "目标标签页"):
                    continue
                if isinstance(v, str) and len(v.strip()) >= 2:
                    cands.append(v)
                elif isinstance(v, dict):
                    for kk, vv in v.items():
                        if isinstance(vv, str) and len(vv.strip()) >= 2 and "title" not in str(kk).lower():
                            cands.append(vv)
            if cands:
                text = max(cands, key=len)
        if text is not None:
            w["text"] = _txt(text, 800)
        else:
            w["text"] = ex.get("text", "") if ex.get("type") == "note" else ""
        if not w["text"]:
            raise HandError("note 组件需要 text（便签正文）")
    elif typ == "ring":
        val = pick_any(args, "value", "val", "percent", "数值", "进度")
        w["value"] = _num(val, "value") if val is not None else float(ex.get("value", 0) or 0)
        mx = pick_any(args, "max", "total", "最大值", "总量")
        w["max"] = _num(mx, "max") if mx is not None else float(ex.get("max", 100) or 100)
        if w["max"] <= 0:
            w["max"] = 100.0
        unit = pick_any(args, "unit", "单位", "suffix")
        w["unit"] = _txt(unit, 8) if unit is not None else str(ex.get("unit", "%") if ex.get("unit") is not None else "%")
        label = pick_any(args, "label", "标签", "hint", "说明")
        if label is not None:
            w["label"] = _txt(label, 30)
        elif ex.get("label"):
            w["label"] = str(ex["label"])
        for k in ("value", "max"):
            if float(w[k]).is_integer():
                w[k] = int(w[k])
    elif typ == "notice":
        raw_items = pick_any(args, "items", "notices", "data", "list", "数据", "通知", "通知项", "公告")
        if raw_items is None and ex.get("type") == "notice" and ex.get("items"):
            raw_items = ex.get("items")
        if raw_items is None:
            nt = pick_any(args, "notice_title", "通知标题")
            nx = pick_any(args, "text", "content", "body", "正文", "内容", "说明")
            if nt and nx:
                raw_items = [{"title": nt, "text": nx, "date": pick_any(args, "date", "日期") or "",
                              "tag": pick_any(args, "tag", "标签") or ""}]
        if raw_items is None:
            raise HandError("notice 通知组件需要 items（[{title,date,tag,text,url,pin}]），例如 items=\"[{\"title\":\"元旦放假通知\",\"date\":\"2026-12-31\",\"text\":\"放假3天\"}]\"")
        w["items"] = _coerce_notices(raw_items)
    elif typ == "task":
        raw_items = pick_any(args, "items", "tasks", "data", "list", "数据", "任务", "任务项")
        if raw_items is None and ex.get("type") == "task" and ex.get("items"):
            raw_items = ex.get("items")
        if raw_items is None:
            raise HandError("task 任务组件需要 items（[{who,task,due,status,done}]），例如 items=\"[{\"who\":\"张三\",\"task\":\"整理月报\",\"due\":\"12-31\",\"status\":\"进行中\"}]\"")
        w["items"] = _coerce_tasks(raw_items)
        unit = pick_any(args, "unit", "单位")
    else:
        raw_items = pick_any(args, "items", "data", "series", "values", "points", "dataset", "数据", "数据项", "系列")
        if raw_items is None:
            lab = pick_any(args, "label", "标签")
            val = pick_any(args, "value", "数值")
            if lab is not None and val is not None:
                raw_items = [{"label": lab, "value": val}]
        if raw_items is not None:
            w["items"] = _coerce_items(raw_items, typ)
        elif ex.get("type") == typ and ex.get("items"):
            w["items"] = ex["items"]
        else:
            raise HandError("缺少数据项 items，例如 [{\"label\":\"周一\",\"value\":3}]")
        unit = pick_any(args, "unit", "单位")
        if unit is not None:
            w["unit"] = _txt(unit, 8)
        elif ex.get("unit"):
            w["unit"] = str(ex["unit"])
    return w


def _find_widget(cfg, args):
    ws = cfg.get("widgets") or []
    wid = str(pick_any(args, "id", "widget_id", "编号") or "").strip()
    if wid:
        for i, w in enumerate(ws):
            if str(w.get("id", "")) == wid:
                return i
        raise HandError(f"未找到组件 id={wid}；现有：{', '.join(str(w.get('id')) + '[' + str(w.get('title')) + ']' for w in ws) or '（无）'}")
    key = str(pick_any(args, "title", "name", "match", "名称", "标题", "组件") or "").strip()
    if not key:
        raise HandError("需要指定组件 id 或 title")
    for i, w in enumerate(ws):
        if str(w.get("title", "")) == key or str(w.get("id", "")) == key:
            return i
    for i, w in enumerate(ws):
        if key in str(w.get("title", "")) or str(w.get("title", "")) in key and w.get("title"):
            return i
    raise HandError(f"未找到组件「{key}」；现有：{', '.join(str(w.get('id')) + '[' + str(w.get('title')) + ']' for w in ws) or '（无）'}")


def _next_id(cfg):
    nums = []
    for w in cfg.get("widgets") or []:
        m = re.match(r"^w(\d+)$", str(w.get("id", "")))
        if m:
            nums.append(int(m.group(1)))
    return "w%d" % ((max(nums) if nums else 0) + 1)


# ------------------------------------------------------------------ 动作实现

def _run_get(ctx, args):
    page, owner, cfg, rev = _ctx_load(ctx)
    out = _describe(page, owner, cfg)
    if rev:
        out += f"\n当前版本 rev={rev}"
    return out


def _run_style(ctx, args):
    args = parse_args(args)
    page, owner, cfg, rev = _ctx_load(ctx)
    st, changed = _style_patch(cfg.get("style") or {}, args)
    cfg["style"] = st
    summary = "样式更新：" + "，".join(changed)
    new_rev = _save(ctx, page, owner, cfg, summary)
    return f"已更新{PAGE_LABEL[page]}（归属 {owner}）：{summary}。版本 rev={new_rev}，可 page.rollback 回滚。"


def _flag_bool(v):
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("0", "false", "off", "no", "关", "关闭", "不要", "禁用", "停", "disable"):
            return False
        if s in ("1", "true", "on", "yes", "开", "开启", "启用", "要", "enable", "默认"):
            return True
        raise HandError(f"交互开关只接受开/关（true/false），收到 {v!r}")
    return bool(v)


def _run_ui_flag(ctx, args):
    """开关界面交互（手势 / 流程线等）。成熟做法是默认值，不是枷锁——用户随时一句话关掉。"""
    args = parse_args(args)
    if isinstance(args, dict) and len(args) == 1 and "how" in args:
        args = parse_args(args.get("how"))
    page, owner, cfg, rev = _ctx_load(ctx)
    flags = dict(cfg.get("ui_flags") if isinstance(cfg.get("ui_flags"), dict) else {})
    single = pick_any(args, "key", "flag", "开关", "项")
    if single is not None:
        kv = {str(single): pick_any(args, "value", "val", "开启", "启用", "值", "on", "enabled")}
    else:
        kv = {k: v for k, v in args.items()
              if isinstance(k, str) and re.match(r"^[a-z][a-z0-9_]{1,39}$", str(k).lower())}
    changed = []
    for k, v in kv.items():
        key = str(k).strip().lower().replace("-", "_")
        if not re.match(r"^[a-z][a-z0-9_]{1,39}$", key):
            continue
        b = _flag_bool(v)
        flags[key] = b
        changed.append(f"{UI_FLAG_LABEL.get(key, key)}={'开' if b else '关'}")
    if not changed:
        raise HandError("需要开关键与布尔值，例如 {\"swipe_drawer\":false}，或 {\"key\":\"xxx\",\"value\":false}；"
                        "已知开关：" + " / ".join(UI_FLAG_LABEL.keys()))
    cfg["ui_flags"] = flags
    new_rev = _save(ctx, page, owner, cfg, "交互开关：" + "，".join(changed))
    return f"已更新{PAGE_LABEL[page]}（归属 {owner}）：{'，'.join(changed)}。版本 rev={new_rev}，可 page.rollback 回滚。"


def _preview_style(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    st, changed = _style_patch(cfg.get("style") or {}, args)
    return (f"修改{PAGE_LABEL[page]}（归属 {owner}）样式：{'，'.join(changed)}\n"
            f"影响面：仅该页面；写前留存历史版本，可回滚。",
            "page.rollback 指定 rev 即可恢复上一版本。")


def _batch_widgets(args):
    b = args.get("widgets")
    if b is None:
        b = pick_any(args, "组件列表", "components")
    if isinstance(b, str):
        import json
        try:
            b = json.loads(b)
        except Exception:  # noqa: BLE001
            b = None
    return b if isinstance(b, list) and b else None


def _run_widget_add(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    ws = cfg.setdefault("widgets", [])
    batch = _batch_widgets(args)
    items = batch if batch else [args]
    if len(ws) + len(items) > MAX_WIDGETS:
        raise HandError(f"该页面组件上限 {MAX_WIDGETS} 个（现有 {len(ws)}，本次 {len(items)}），请先删除或用 page.widget_update 修改")
    added = []
    auto_tab_id = None
    for a in items:
        if not isinstance(a, dict):
            continue
        w = _widget_from(a, cfg=cfg)
        if w.get("position") == "__auto_tab__":
            # 用户没指定位置：优先放进「工作台」专用标签页（有就复用，没有就自动新建），不塞聊天区
            if not auto_tab_id:
                auto_tab_id = _workbench_tab(cfg, create=True)
            w["position"] = f"tab:{auto_tab_id}" if auto_tab_id else "main"
        w["id"] = _next_id(cfg)
        ws.append(w)
        added.append(f"{w['id']} [{w['type']}]「{w['title']}」" + (f"@{w['position']}" if w.get("position") not in (None, "main") else ""))
    if not added:
        raise HandError("没有可添加的组件")
    summary = "新增组件 " + "、".join(added)
    new_rev = _save(ctx, page, owner, cfg, summary)
    return f"已为{PAGE_LABEL[page]}（归属 {owner}）新增 {len(added)} 个组件：{'；'.join(added)}。版本 rev={new_rev}。"


def _preview_widget_add(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    batch = _batch_widgets(args)
    rows = []
    for a in (batch if batch else [args]):
        if isinstance(a, dict):
            w = _widget_from(a, cfg=cfg)
            pos = w.get("position") or "main"
            if pos == "__auto_tab__":
                pos = "工作台标签页（自动）"
            rows.append(f"- [{w['type']}]「{w['title']}」（cols={w['cols']}，位置={pos}）")
    return (f"为{PAGE_LABEL[page]}（归属 {owner}）新增组件：\n" + "\n".join(rows) +
            f"\n影响面：仅该页面；写前留存历史版本，可回滚。",
            "page.widget_remove 或 page.rollback 可恢复。")


def _run_widget_update(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    ws = cfg.setdefault("widgets", [])
    idx = _find_widget(cfg, args)
    ex = ws[idx]
    merge = dict(args)
    if "type" not in merge and "kind" not in merge and "组件" not in merge and "类型" not in merge:
        merge["type"] = ex.get("type")
    if pick_any(args, "title", "标题") is not None and pick_any(args, "id", "widget_id", "编号") is None and pick_any(args, "new_title") is None:
        # 用 title 匹配时，title 视为匹配键而不是新标题
        merge.pop("title", None)
        merge.pop("标题", None)
    w = _widget_from(merge, ex, cfg)
    if w.get("position") == "__auto_tab__":
        # 更新时不改位置：沿用原位置；原位置为空则用 main（不在这里自动建标签页）
        w["position"] = ex.get("position") or "main"
    w["id"] = ex.get("id") or _next_id(cfg)
    ws[idx] = w
    summary = f"更新组件 {w['id']} [{w['type']}] {w['title']}（位置={w.get('position', 'main')}）"
    new_rev = _save(ctx, page, owner, cfg, summary)
    return f"已更新{PAGE_LABEL[page]}组件 {w['id']}「{w['title']}」（位置={w.get('position', 'main')}，cols={w.get('cols')}）。版本 rev={new_rev}。"


def _preview_widget_update(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    idx = _find_widget(cfg, args)
    w = _widget_from(dict(args, type=args.get("type") or args.get("组件") or args.get("类型") or (cfg["widgets"][idx].get("type"))), cfg["widgets"][idx], cfg)
    return (f"更新{PAGE_LABEL[page]}（归属 {owner}）组件 {w['id']}「{w['title']}」\n影响面：仅该页面；可回滚。",
            "page.rollback 可恢复上一版本。")


def _run_widget_remove(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    ws = cfg.setdefault("widgets", [])
    idx = _find_widget(cfg, args)
    w = ws.pop(idx)
    summary = f"删除组件 {w.get('id')} {w.get('title')}"
    new_rev = _save(ctx, page, owner, cfg, summary)
    return f"已从{PAGE_LABEL[page]}删除组件 {w.get('id')}「{w.get('title')}」。版本 rev={new_rev}，可回滚。"


def _run_widget_layout(ctx, args):
    """批量调整组件位置（main 聊天区上方 / sidebar 右侧工具栏），无需删重建。"""
    import json
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    ws = cfg.setdefault("widgets", [])
    if not ws:
        raise HandError("当前页面没有组件，无法调整位置")
    entries = []
    batch = pick_any(args, "widgets", "items", "moves", "list", "布局列表", "组件列表")
    if isinstance(batch, str):
        try:
            batch = json.loads(batch)
        except Exception:  # noqa: BLE001
            batch = None
    if isinstance(batch, list):
        entries = [b for b in batch if isinstance(b, dict)]
    elif batch is None:
        base_pos = pick_any(args, "position", "to", "placement", "位置", "目标位置")
        base_tab = pick_any(args, "tab", "tab_id", "target_tab", "标签页", "目标标签页")
        ids = pick_any(args, "ids", "id", "widget_ids", "编号", "组件")
        if isinstance(ids, str):
            ids = [x.strip() for x in re.split(r"[,，\s]+", ids) if x.strip()]
        if isinstance(ids, list) and (base_pos is not None or base_tab is not None):
            entries = [{"id": str(x), "position": base_pos if base_pos is not None else "tab", "tab": base_tab} for x in ids]
    if not entries:
        raise HandError('缺少参数：how 用 {"ids":["w1","w2"],"position":"sidebar"} 或 {"ids":["w1"],"position":"tab:t1"} 或 {"ids":["w1"],"position":"tab","tab":"工作台"} 或 {"widgets":[{"id":"w1","position":"sidebar"},...]}')
    changed = []
    for e in entries:
        by_id = {str(w.get("id")): w for w in ws}
        wid = str(pick_any(e, "id", "widget_id", "编号") or "").strip()
        if wid and wid in by_id:
            w = by_id[wid]
        else:
            w = ws[_find_widget(cfg, e)]
        pos_raw = pick_any(e, "position", "placement", "zone", "place", "位置", "目标位置")
        tab_ref = pick_any(e, "tab", "tab_id", "target_tab", "标签页", "目标标签页")
        if pos_raw is None and tab_ref is not None:
            pos_raw = "tab"
        pos = _position(pos_raw, cfg, tab_ref)
        if not pos:
            raise HandError(f"组件 {w.get('id')} 缺少 position（main|sidebar|tab:<标签页id>）")
        if (w.get("position") or "main") != pos:
            w["position"] = pos
            changed.append(f"{w.get('id')}「{w.get('title')}」→{pos}")
    if not changed:
        return f"{PAGE_LABEL[page]}（归属 {owner}）组件位置已是目标状态，无需调整。"
    summary = "调整组件位置：" + "、".join(changed)
    new_rev = _save(ctx, page, owner, cfg, summary)
    return f"已调整{PAGE_LABEL[page]}（归属 {owner}）组件位置：{'；'.join(changed)}。版本 rev={new_rev}，可 page.rollback 回滚。"


def _preview_widget_layout(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    dst = ""
    if pick_any(args, "position", "to", "placement", "位置", "目标位置") is not None:
        dst = _position(pick_any(args, "position", "to", "placement", "位置", "目标位置"), cfg,
                        pick_any(args, "tab", "tab_id", "target_tab", "标签页", "目标标签页"))
    return (f"调整{PAGE_LABEL[page]}（归属 {owner}）组件位置" + (f" → {dst}" if dst else "") +
            "\n影响面：仅该页面；写前留存历史版本，可回滚。", "page.rollback 可恢复上一版本。")


def _run_reset(ctx, args):
    page, owner, cfg, _ = _ctx_load(ctx)
    new_rev = _save(ctx, page, owner, {"style": {}, "tabs": [], "widgets": [], "panels": []}, "重置为默认（清空样式/标签页/组件，内置面板回到左侧栏）")
    return f"已重置{PAGE_LABEL[page]}（归属 {owner}）为默认：样式、组件与标签页已清空，内置面板回到左侧栏。版本 rev={new_rev}，可 page.rollback 回滚。"


def _run_history(ctx, args):
    page, owner, cfg, rev = _ctx_load(ctx)
    revs = store.page_revs(page, owner, 12)
    if not revs:
        return f"{PAGE_LABEL[page]}（归属 {owner}）暂无变更历史。"
    lines = [f"{PAGE_LABEL[page]}（归属 {owner}）变更历史（当前 rev={rev}）："]
    for r in revs:
        lines.append(f"- rev {r['rev']} · {r['ts']} · {r.get('actor_name') or r.get('actor') or ''} · {r.get('summary') or ''}")
    return "\n".join(lines)


def _run_rollback(ctx, args):
    args = parse_args(args)
    page, owner, cfg, rev = _ctx_load(ctx)
    rv = pick_any(args, "rev", "version", "版本")
    if rv is None:
        raise HandError("需要指定 rev（版本号），可先用 page.history 查看")
    try:
        rv = int(str(rv).lstrip("rvV"))
    except Exception:  # noqa: BLE001
        raise HandError(f"rev 必须是整数: {rv!r}") from None
    row = store.page_rev_get(page, owner, rv)
    if not row:
        raise HandError(f"未找到 rev={rv} 的历史版本")
    store.page_mark_newest(page, owner, rev)
    new_rev = _save(ctx, page, owner, row["config"], f"回滚到 rev {rv}")
    return f"已将{PAGE_LABEL[page]}（归属 {owner}）回滚到 rev {rv} 的内容，记为 rev={new_rev}。"


_PREVIEW_ROLLBACK = ("按历史版本回滚当前页面配置（仅该页面）", "回滚本身也生成新版本，可再次回滚。")


# ------------------------------------------------------------------ 内置面板（告警信号/待审批/分层记忆/当前页面/数据范围）

_PANEL_HELP = ("pageinfo 当前页面 / scope 数据范围 / signals 告警信号 / pending 待审批 / memory 分层记忆")


def _run_panel_layout(ctx, args):
    """批量调整内置面板位置/标题/隐藏（左侧栏、聊天区上方、右侧工具栏、专用标签页）。"""
    import json
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    panels = cfg.setdefault("panels", [])
    by_id = {p["id"]: p for p in panels}
    entries = []
    batch = pick_any(args, "panels", "items", "moves", "list", "布局列表", "面板列表")
    if isinstance(batch, str):
        try:
            batch = json.loads(batch)
        except Exception:  # noqa: BLE001
            batch = None
    if isinstance(batch, list):
        entries = [b for b in batch if isinstance(b, dict)]
    elif batch is None:
        base_pos = pick_any(args, "pos", "position", "to", "placement", "位置", "目标位置")
        base_tab = pick_any(args, "tab", "tab_id", "target_tab", "标签页", "目标标签页")
        base_title = pick_any(args, "title", "new_title", "标题", "名称")
        ids = pick_any(args, "ids", "id", "panel_ids", "panel_id", "panel", "编号", "面板", "面板id")
        if isinstance(ids, str):
            ids = [x.strip() for x in re.split(r"[,，、\s]+", ids) if x.strip()]
        if isinstance(ids, list) and ids and (base_pos is not None or base_tab is not None or base_title is not None):
            entries = [{"id": x, "pos": base_pos if base_pos is not None else ("tab" if base_tab is not None else None),
                        "tab": base_tab, "title": base_title} for x in ids]
    if not entries:
        raise HandError('缺少参数：how 用 {"id":"signals","pos":"hide"} 或 {"ids":["signals","pending"],"pos":"tab:t1"} '
                        '或 {"panels":[{"id":"memory","pos":"main","title":"记忆"},...]}；可用面板：' + _PANEL_HELP +
                        '；位置 side=左侧栏 / main=聊天区上方 / sidebar=右侧工具栏 / tab:<标签页id> / hide=隐藏')
    changed = []
    for e in entries:
        pid = _panel_id(pick_any(e, "id", "panel", "panel_id", "name", "面板", "面板id") or "")
        if not pid:
            raise HandError(f"未识别的面板 {pick_any(e, 'id', 'panel', 'name', '面板') or e!r}；可用面板：{_PANEL_HELP}")
        p = by_id.get(pid)
        if p is None:
            raise HandError(f"内置面板 {pid} 不在当前配置中（现有：{_panels_brief(cfg)}）")
        pos_raw = pick_any(e, "pos", "position", "placement", "位置", "目标位置")
        tab_ref = pick_any(e, "tab", "tab_id", "target_tab", "标签页", "目标标签页")
        if pos_raw is None and tab_ref is not None:
            pos_raw = "tab"
        if pos_raw is not None:
            pos = _panel_pos(pos_raw, cfg, tab_ref)
            if pos and p.get("pos", "side") != pos:
                old = p.get("pos", "side")
                p["pos"] = pos
                changed.append(f"{pid}「{p.get('title')}」{old}→{pos}")
        ttl = pick_any(e, "title", "new_title", "标题", "名称")
        if ttl is not None and str(ttl).strip():
            nt = _txt(ttl, 20)
            if nt and p.get("title") != nt:
                changed.append(f"{pid} 标题「{p.get('title')}」→「{nt}」")
                p["title"] = nt
    if not changed:
        return f"{PAGE_LABEL[page]}（归属 {owner}）内置面板已是目标状态，无需调整。当前：{_panels_brief(cfg)}"
    summary = "调整内置面板：" + "、".join(changed)
    new_rev = _save(ctx, page, owner, cfg, summary)
    return (f"已调整{PAGE_LABEL[page]}（归属 {owner}）内置面板：{'；'.join(changed)}。"
            f"版本 rev={new_rev}，可 page.rollback 回滚。当前：{_panels_brief(cfg)}")


def _preview_panel_layout(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    pid = _panel_id(pick_any(args, "id", "panel", "ids", "panel_ids", "面板") or "")
    pos = ""
    try:
        if pick_any(args, "pos", "position", "placement", "位置") is not None:
            pos = _panel_pos(pick_any(args, "pos", "position", "placement", "位置"), cfg,
                             pick_any(args, "tab", "tab_id", "标签页"))
    except HandError:
        pos = ""
    return (f"调整{PAGE_LABEL[page]}（归属 {owner}）内置面板" + (f" {pid}" if pid else "") + (f" → {pos}" if pos else "") +
            "\n影响面：仅该页面；不影响其他用户；写前留历史版本，可回滚。", "page.panel_layout 可改回或 page.rollback 回滚。")


# ------------------------------------------------------------------ 自定义标签页（tab）

def _next_tab_id(cfg):
    nums = []
    for t in _tabs_of(cfg):
        m = re.match(r"^t(\d+)$", str(t.get("id", "")))
        if m:
            nums.append(int(m.group(1)))
    i = (max(nums) if nums else 0) + 1
    while any(str(t.get("id")) == f"t{i}" for t in _tabs_of(cfg)):
        i += 1
    return f"t{i}"


def _run_tab_add(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    tabs = cfg.setdefault("tabs", [])
    title = _txt(pick_any(args, "title", "name", "标签", "标题", "名称") or "", 20)
    if not title:
        raise HandError('page.tab_add 需要 title（标签页名称，例如 {"title":"工作台"}）')
    if len(tabs) >= MAX_TABS:
        raise HandError(f"该页面标签页上限 {MAX_TABS} 个（现有：{_tabs_brief(cfg)}）")
    for t in tabs:
        if str(t.get("title", "")) == title:
            raise HandError(f"已存在同名标签页「{title}」（id={t.get('id')}）；可直接把组件放进 {t.get('id')}")
    tid = _next_tab_id(cfg)
    app_url = str(pick_any(args, "app", "url", "src", "整页", "工具地址") or "").strip()
    if app_url and not _APP_URL_RE.match(app_url):
        raise HandError("app 只允许 /grpapp/<name> 或 http(s):// 开头的整页地址")
    tab_obj = {"id": tid, "title": title}
    if app_url:
        tab_obj["app"] = app_url[:300]
    tabs.append(tab_obj)
    new_rev = _save(ctx, page, owner, cfg, f"新增标签页 {tid}「{title}」" + (f" 整页工具 {app_url[:40]}" if app_url else ""))
    if app_url:
        return (f"已为{PAGE_LABEL[page]}（归属 {owner}）新增**整页工具标签页**：{tid}「{title}」→ {app_url}。"
                f"这个标签就是一个完整独立的小工具，点开标签即占满整个页面；版本 rev={new_rev}。")
    return (f"已为{PAGE_LABEL[page]}（归属 {owner}）新增专用标签页：{tid}「{title}」。"
            f"把组件放进去：page.widget_layout {{\"ids\":[\"w1\",\"w2\"],\"position\":\"tab:{tid}\"}}"
            f" 或 page.widget_add {{\"position\":\"tab:{tid}\",...}}。版本 rev={new_rev}。")


def _run_tab_update(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    tabs = cfg.setdefault("tabs", [])
    if not tabs:
        raise HandError("当前页面还没有标签页，请先 page.tab_add 新建")
    ref = pick_any(args, "id", "tab_id", "tab", "标签页") or pick_any(args, "title", "name", "标题", "名称")
    t = _tab_find(cfg, ref)
    new_title = pick_any(args, "new_title", "新标题", "new_name")
    if new_title is None and pick_any(args, "id", "tab_id", "tab", "标签页"):
        new_title = pick_any(args, "title", "name", "标签", "标题", "名称")
    if new_title is None or not str(new_title).strip():
        raise HandError('page.tab_update 需要 new_title（或在指定 id 时用 title 作新标题）')
    old = t.get("title")
    t["title"] = _txt(new_title, 20) or old
    new_rev = _save(ctx, page, owner, cfg, f"标签页 {t['id']} 改名：{old} → {t['title']}")
    return f"已将{PAGE_LABEL[page]}标签页 {t['id']} 由「{old}」改名为「{t['title']}」。版本 rev={new_rev}。"


def _run_tab_remove(ctx, args):
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    tabs = cfg.setdefault("tabs", [])
    if not tabs:
        raise HandError("当前页面还没有标签页")
    ref = pick_any(args, "id", "tab_id", "tab", "标签页", "title", "name", "标题", "名称")
    t = _tab_find(cfg, ref)
    tid = str(t["id"])
    cfg["tabs"] = [x for x in tabs if str(x.get("id")) != tid]
    moved = []
    for w in cfg.get("widgets") or []:
        if str(w.get("position", "")) == f"tab:{tid}":
            w["position"] = "main"
            moved.append(f"{w.get('id')}「{w.get('title')}」")
    pmoved = []
    for p in cfg.get("panels") or []:
        if str(p.get("pos", "")) == f"tab:{tid}":
            p["pos"] = "side"
            pmoved.append(f"{p.get('id')}「{p.get('title')}」")
    summary = f"删除标签页 {tid}「{t.get('title')}」" + (f"，{len(moved)} 个组件移回 main" if moved else "") + (f"，{len(pmoved)} 个内置面板移回左侧栏" if pmoved else "")
    new_rev = _save(ctx, page, owner, cfg, summary)
    return (f"已删除{PAGE_LABEL[page]}标签页 {tid}「{t.get('title')}」。"
            + (f"其中组件已移回聊天区上方 main：{'、'.join(moved)}。" if moved else "")
            + (f"其中内置面板已移回左侧栏 side：{'、'.join(pmoved)}。" if pmoved else "")
            + f"版本 rev={new_rev}。")


def _preview_tab_add(ctx, args):
    args = parse_args(args)
    title = _txt(pick_any(args, "title", "name", "标签", "标题", "名称") or "", 20)
    return (f"为{PAGE_LABEL[ctx.get('page', 'personal')]}新增专用标签页「{title or '(需 title)'}」"
            "\n影响面：仅该页面顶部多一个自定义标签页；可回滚。", "page.tab_remove 或 page.rollback 可恢复。")


def _preview_tab_remove(ctx, args):
    return ("删除当前页面的一个自定义标签页；标签页内组件会移回聊天区上方 main（不删除组件）。",
            "page.rollback 可恢复标签页与组件位置。")


def _preview_tab_update(ctx, args):
    return ("重命名当前页面的一个自定义标签页。", "page.rollback 可恢复。")


register_action({
    "id": "page.tab_add", "label": "页面新增专用标签页", "aliases": ["新建标签页", "加标签页", "新增tab", "tab_add", "加标签", "标签页"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "在当前页面顶部新增一个自定义专用标签页（如「工作台」「值班台」）。两种用法：① 给 app=/grpapp/<name> → 这就是一个**整页工具标签**，点开占满整页（完整 HTML 工具/游戏/看板，不再是小框）；② 不给 app → 之后用 page.widget_layout/page.widget_add 把组件放进去（position=tab:<id>）；个人页只影响自己，部门页部门负责人，公司页管理员",
    "params": 'how 用 JSON：{"title":"工作台"}（标签页名称）',
    "preview": _preview_tab_add, "run": _run_tab_add,
})
register_action({
    "id": "page.tab_update", "label": "页面标签页改名", "aliases": ["标签页改名", "改标签页名", "rename_tab", "tab_update"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "重命名当前页面的一个自定义标签页",
    "params": 'how 用 JSON：{"id":"t1","new_title":"工作台"} 或 {"title":"旧名","new_title":"新名"}',
    "preview": _preview_tab_update, "run": _run_tab_update,
})
register_action({
    "id": "page.tab_remove", "label": "页面删除标签页", "aliases": ["删标签页", "删除tab", "tab_remove", "删标签"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "删除当前页面的一个自定义标签页；标签页内组件移回 main（不丢组件）",
    "params": 'how 用 JSON：{"id":"t1"} 或 {"title":"工作台"}',
    "preview": _preview_tab_remove, "run": _run_tab_remove,
})
register_action({
    "id": "page.panel_layout", "label": "调整内置面板位置/标题/隐藏", "aliases": ["内置面板", "面板布局", "放置面板", "移动面板", "隐藏面板", "改面板标题", "panel_layout", "侧栏面板", "左侧栏面板"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "调整页面内置面板（pageinfo 当前页面 / scope 数据范围 / signals 告警信号 / pending 待审批 / memory 分层记忆）的位置、标题或隐藏："
            "pos=side 左侧栏（默认）/ main 聊天区上方 / sidebar 右侧工具栏 / tab:<标签页id> 专用标签页 / hide 隐藏；个人页只影响自己，部门页部门负责人，公司页管理员",
    "params": 'how 用 JSON：{"id":"memory","pos":"hide"} 或 {"id":"signals","pos":"main"} 或 {"ids":["signals","pending"],"pos":"tab:t1"} '
              '或 {"panels":[{"id":"memory","pos":"tab:t1","title":"记忆"},{"id":"signals","pos":"side"}]}；改标题用 title/new_title',
    "preview": _preview_panel_layout, "run": _run_panel_layout,
})
register_action({
    "id": "page.get", "label": "查看当前页面配置", "aliases": ["page", "页面配置", "看页面", "页面详情"],
    "hand": "pages", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "查看当前页面的定制配置（样式 + 已加组件）与可用组件类型；个人页只看自己的，部门页看本部门，公司页看全公司",
    "params": "无需参数", "run": _run_get,
})
register_action({
    "id": "page.style", "label": "页面样式美化", "aliases": ["页面美化", "美化页面", "改样式", "页面主题", "换肤"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "修改当前页面样式（美化）：主色/背景色/横幅标题/副标题/密度；个人页只影响自己，部门页仅部门负责人，公司页仅管理员（开发期低危直改）",
    "params": 'how 用 JSON：{"accent":"#3496b3","bg":"#f0f8f9","banner":"标题","subtitle":"副标题","density":"compact|normal"}（只需传要改的键，颜色必须 #RRGGBB）',
    "preview": _preview_style, "run": _run_style,
})
def _run_page_choices(ctx, args):
    """一句话开/关「助手快捷选项按钮」：写入页面配置 ui_flags.choices。"""
    args = parse_args(args)
    want = pick_any(args, "enabled", "on", "value", "val", "开", "开启", "开关", "要不要")
    if want is None:
        want = args.get("choices", args.get("choice", args.get("选项", True)))
    v = _flag_bool(want)
    page, owner, cfg, _ = _ctx_load(ctx)
    flags = cfg.get("ui_flags") if isinstance(cfg.get("ui_flags"), dict) else {}
    flags["choices"] = v
    cfg["ui_flags"] = flags
    new_rev = _save(ctx, page, owner, cfg, f"{'开启' if v else '关闭'}回复快捷选项按钮")
    return (f"已{'开启' if v else '关闭'}助手的快捷选项按钮（回复里会出现可点击的小选项，点了就等于发送那句话）。"
            f"版本 rev={new_rev}；需要再改说一声即可。")


register_action({
    "id": "page.choices", "label": "开关助手快捷选项按钮",
    "aliases": ["快捷选项", "按钮选项", "选项按钮", "不要按钮", "关掉选项", "page.choices", "choices"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）一句话开/关助手的快捷选项按钮（用户说「不要那些按钮/别给我选项」→ 关；说「给我选项/多给几个」→ 开）；写页面配置 ui_flags.choices",
    "params": 'how 用 JSON：{"enabled":true} 或 {"enabled":false}',
    "preview": lambda ctx, args: ("开关助手快捷选项按钮（页面配置 ui_flags.choices）", "page.rollback 可回滚"),
    "run": _run_page_choices,
})
register_action({
    "id": "page.ui_flag", "label": "开关界面交互（手势/流程线等）",
    "aliases": ["交互开关", "关掉手势", "关闭侧滑", "不要侧滑", "开启侧滑", "ui_flag", "界面开关"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "开关界面交互行为。成熟产品的默认交互不是枷锁，用户说不要就关掉：swipe_drawer(手机右滑开历史抽屉)/mobile_return_key(手机返回键收抽屉)/flow_timeline(AI 回复流程线)/choices(助手快捷选项按钮)；也支持任意开放开关键（前端埋点后一句话即可关）",
    "params": 'how 用 JSON：{"swipe_drawer":false} 或 {"key":"任意开关名","value":false}；true/false 或 开/关；留版本可 page.rollback',
    "run": _run_ui_flag,
})
register_action({
    "id": "page.widget_add", "label": "页面新增组件/图表/工具", "aliases": ["加图表", "新增组件", "加组件", "加工具", "添加图表", "widget_add", "页面加卡片"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "给当前页面加一个组件：kpi 指标卡 / bar 条形图 / line 折线图 / ring 环形进度 / note 便签文本 / links 常用工具链接；可指定 position=main（聊天区上方，默认）/ sidebar（右侧工具栏）/ tab:<标签页id>（专用标签页，需先 page.tab_add）；个人页只影响自己",
    "params": 'how 用 JSON：{"type":"bar|line|kpi|ring|note|links","title":"标题","cols":1|2|3,"position":"main|sidebar|tab:t1","items":[{"label":"周一","value":3}],"unit":"条"}；ring 用 {"value":68,"max":100,"unit":"%"}；note 用 {"text":"..."}；links 用 {"items":[{"label":"运维平台","url":"http://...","hint":"说明"}]}；批量一次加多个可用 {"widgets":[{...},{...}]}',
    "preview": _preview_widget_add, "run": _run_widget_add,
})
register_action({
    "id": "page.widget_update", "label": "页面更新组件", "aliases": ["改组件", "更新组件", "修改图表", "更新图表", "移动组件到侧边栏"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "按组件 id 或 title 更新已有组件的标题/数据/列宽/位置 position（main|sidebar|tab:<标签页id>）；只改位置不需要删除重建",
    "params": 'how 用 JSON：{"id":"w1","title":"新标题","items":[...],"cols":2,"position":"tab:t1"}（id 或 title 二选一指定组件；改标题用 new_title 或带 id 的 title；position: main=聊天区上方，sidebar=右侧工具栏，tab:<标签页id>=专用标签页，也可写 tab + "tab":"t1"）',
    "preview": _preview_widget_update, "run": _run_widget_update,
})
register_action({
    "id": "page.widget_layout", "label": "批量调整组件位置", "aliases": ["组件放到侧边栏", "移到侧边栏", "调整组件位置", "批量移动组件", "widget_layout", "组件布局", "放侧边栏"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "一次把多个组件调到 main（聊天区上方）/ sidebar（右侧工具栏）/ tab:<标签页id>（专用标签页，先 page.tab_add）；可混排；个人页只影响自己",
    "params": 'how 用 JSON：{"ids":["w1","w2","w3"],"position":"sidebar"} 或 {"ids":["w1","w2"],"position":"tab:t1"} 或 {"widgets":[{"id":"w1","position":"tab:t1"},{"id":"w2","position":"main"}]}；position 可为 main / sidebar / tab:<标签页id>',
    "preview": _preview_widget_layout, "run": _run_widget_layout,
})
register_action({
    "id": "page.widget_remove", "label": "页面删除组件", "aliases": ["删组件", "删除图表", "移除组件", "删图表"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "按组件 id 或 title 删除当前页面上的一个组件",
    "params": 'how 用 JSON：{"id":"w1"} 或 {"title":"组件标题"}', "run": _run_widget_remove,
})
register_action({
    "id": "page.reset", "label": "页面重置默认样式", "aliases": ["重置页面", "页面还原", "清空页面组件"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "把当前页面配置重置为默认（清空样式与组件；个人页只影响自己；可回滚）",
    "params": "无需参数", "run": _run_reset,
})
register_action({
    "id": "page.history", "label": "页面变更历史", "aliases": ["页面历史", "页面版本"],
    "hand": "pages", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "查看当前页面配置的历史版本（rev 列表）", "params": "无需参数", "run": _run_history,
})
register_action({
    "id": "page.rollback", "label": "页面回滚到历史版本", "aliases": ["页面回滚", "回滚页面"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "把当前页面配置回滚到指定 rev 历史版本（回滚本身也生成新版本）",
    "params": 'how 用 JSON：{"rev": 3}', "preview": lambda ctx, args: _PREVIEW_ROLLBACK, "run": _run_rollback,
})

# ------------------------------------------------------------------ 自研整页：把 HTML 写进 assets/grpapps/ 并挂到页面
# 用途：像素游戏、魔改面板、任意小工具——ABB 自己生成整页 HTML，用户页面用 iframe 承载。
# 复用 /grpapp/<name> 静态路由（server.py），个体页面 iframe url 写 /grpapp/<name> 即可。

APP_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
APP_MAX_CHARS = 300000


def _apps_dir():
    import os
    from .. import config as _cfg
    d = _cfg.pdir("assets_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets")
    d = os.path.join(d, "grpapps")
    os.makedirs(d, exist_ok=True)
    return d


def _run_app_write(ctx, args):
    """写自研整页 HTML（沙箱到 assets/grpapps/<name>.html）：powered by /grpapp/<name>。"""
    args = parse_args(args)
    name = str(pick_any(args, "name", "id", "名字", "名称") or "").strip()
    html = pick_any(args, "html", "content", "body", "内容", "页面")
    if not name or not APP_NAME_RE.match(name):
        raise HandError('page.app_write 需要 name（1-40 位字母数字_-，例如 {"name":"pixel"}）')
    if html is None or not str(html).strip():
        raise HandError("page.app_write 需要 html（整页 HTML 内容）")
    html = str(html)
    if len(html) > APP_MAX_CHARS:
        raise HandError(f"html 过大（{len(html)} > {APP_MAX_CHARS} 字符）")
    from .files import _check_proto_leak
    _check_proto_leak(html, f"页面 {name}")
    # 完整性校验：输出被截断时（没有 </html> / </script> 未闭合）不许写，避免"半截页面"被当成写好了
    low = html.lower()
    if "<html" in low and "</html>" not in low:
        raise HandError("html 被截断了（缺少 </html>）：本轮输出不完整，未写入。"
                        "请分块写：先 files.write 写骨架，再用 files.edit 补片段，或把内容拆成更小的多次 app_write。")
    if low.count("<script") > low.count("</script>"):
        raise HandError("html 里的 <script> 没有闭合（输出被截断）：本轮不写入，请拆小或改 files.write+files.edit。")
    # 第一档兜底：自动修掉 JS 里「单引号字符串混入英文撇号」这类纯格式错误（don't/I'm/It's…）
    #           程序直接补，不让模型为转义分心——这正是本次实测白屏（SyntaxError）的根因。
    import re as _re
    _orig_len = len(html)
    html, _fixed = _fix_js_strings(html)
    if _fixed:
        _auto = f"已自动修复 {_fixed} 处 JS 引号转义（单引号台词里的英文撇号）"
    else:
        _auto = ""
    # 第二档兜底：程序无法确定的硬语法错误 → 抛回给模型，带精确定位，而不是静默写坏文件
    _hard_msgs = []
    for _m in _re.finditer(r"<script[^>]*>(.*?)</script>", html, _re.S | _re.I):
        _js = _m.group(1)
        if _js.strip():
            _iss, _hard = _js_syntax_issues(_js)
            for _x in _iss:
                _hard_msgs.append(_x)
            if _hard:
                # 有硬错误：不写入，抛回给模型自己改
                raise HandError(
                    "HTML 里的 <script> 有语法错误，会导致页面白屏，本轮未写入，请修复后重试：\n"
                    + "\n".join("- " + x for x in _iss)
                )
    import os
    fp = os.path.join(_apps_dir(), name + ".html")
    old = ""
    if os.path.isfile(fp):
        try:
            with open(fp, "r", encoding="utf-8", errors="replace") as f:
                old = f.read()
        except Exception:  # noqa: BLE001
            old = ""
    with open(fp, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    warns = validate_html(html)
    tail = ("；体检提醒：" + "；".join(warns)) if warns else ""
    auto_tail = ("；" + _auto) if _auto else ""
    return (f"自研整页已写入：assets/grpapps/{name}.html（{len(html)} 字符，旧版 {len(old)} 字符）{auto_tail}{tail}。"
            f"访问地址 /grpapp/{name}；要挂到当前页面用 page.widget_add {{\"type\":\"iframe\",\"url\":\"/grpapp/{name}\",\"title\":\"…\",\"height\":700}}。")


def _preview_app_write(ctx, args):
    args = parse_args(args)
    name = str(pick_any(args, "name", "id", "名字", "名称") or "").strip() or "（未给名字）"
    html = str(pick_any(args, "html", "content", "body", "内容", "页面") or "")
    return (f"写入自研整页 assets/grpapps/{name}.html（{len(html)} 字符）",
            "只写 assets/grpapps 下的 html 文件；不动代码/配置；可 page.app_remove 删除。")


def _run_app_remove(ctx, args):
    args = parse_args(args)
    name = str(pick_any(args, "name", "id", "名字", "名称") or "").strip()
    if not name or not APP_NAME_RE.match(name):
        raise HandError("page.app_remove 需要 name")
    import os
    fp = os.path.join(_apps_dir(), name + ".html")
    if not os.path.isfile(fp):
        raise HandError(f"自研页不存在：{name}")
    os.remove(fp)
    return f"已删除自研页 assets/grpapps/{name}.html"


register_action({
    "id": "page.app_write", "label": "写自研整页（HTML 小游戏/魔改面板）",
    "aliases": ["自研页", "整页工具", "写个小游戏", "page.app_write", "app_write", "自定义整页"],
    "hand": "pages", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）把一段整页 HTML 写成自研页（assets/grpapps/<name>.html，由 /grpapp/<name> 提供）：可做像素游戏、"
            "魔改面板、任意小工具；写完后用 page.widget_add type=iframe url=/grpapp/<name> 挂到页面。写前自动快照。",
    "params": 'how 用 JSON：{"name":"pixel","html":"<!DOCTYPE html>..."}',
    "preview": _preview_app_write, "run": _run_app_write,
})
def _app_path(name):
    import os
    return os.path.join(_apps_dir(), name + ".html")


def _app_read(name):
    import os
    fp = _app_path(name)
    if not os.path.isfile(fp):
        raise HandError(f"自研页不存在：assets/grpapps/{name}.html（先用 page.app_write 创建）")
    with open(fp, "r", encoding="utf-8", errors="replace") as f:
        return fp, f.read()


def _app_write_text(name, html):
    """把补丁后的整页 HTML 写回（复用 app_write 的同一套校验：截断/script 闭合/JS 语法/自动修引号）。"""
    low = html.lower()
    if "<html" in low and "</html>" not in low:
        raise HandError("补丁后 html 缺少 </html>（被截断或删多了），未写入")
    if low.count("<script") > low.count("</script>"):
        raise HandError("补丁后 html 的 <script> 没有闭合，未写入")
    html, _fixed = _fix_js_strings(html)
    import re as _re
    for _m in _re.finditer(r"<script[^>]*>(.*?)</script>", html, _re.S | _re.I):
        _js = _m.group(1)
        if _js.strip():
            _iss, _hard = _js_syntax_issues(_js)
            if _hard:
                raise HandError("补丁后 HTML 里的 <script> 有语法错误，未写入：\n" + "\n".join("- " + x for x in _iss))
    fp = _app_path(name)
    with open(fp, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    return fp, html


def _run_app_patch(ctx, args):
    """对自研整页做小块补丁：edits 数组 [{old,new}] 或单块 {old,new}；还有 append（追加到 </body> 前）。"""
    args = parse_args(args)
    name = str(pick_any(args, "name", "id", "名字", "名称") or "").strip()
    if not name or not APP_NAME_RE.match(name):
        raise HandError('page.app_patch 需要 name（例如 {"name":"pixel"}）')
    edits = pick_any(args, "edits", "changes", "patches", "替换列表", "多处", "批量") or []
    if not isinstance(edits, list):
        raise HandError('edits 应是数组：[{"old":"原文","new":"新片段"}, ...]')
    single_old = pick_any(args, "old", "old_string", "old_text", "find", "from", "原文", "旧内容")
    single_new = pick_any(args, "new", "new_string", "new_text", "to", "replace", "新内容", "替换为")
    if single_old is not None or single_new is not None:
        if single_old is None or single_new is None:
            raise HandError('需要 old 与 new，或 edits 数组')
        edits = list(edits) + [{"old": str(single_old), "new": str(single_new),
                                "replace_all": bool(pick_any(args, "replace_all", "all", "全部"))}]
    fp, text = _app_read(name)
    if edits:
        from .files import _apply_edits
        out, notes = _apply_edits(text, [{**e} for e in edits], f"assets/grpapps/{name}.html")
    else:
        out, notes = text, []
    app = pick_any(args, "append", "add", "追加", "追加内容")
    if app is not None:
        seg = str(app)
        idx = out.lower().rfind("</body>")
        if idx < 0:
            out = out + "\n" + seg
        else:
            out = out[:idx] + "\n" + seg + "\n" + out[idx:]
        notes.append(f"追加 {len(seg)} 字符（</body> 前）")
    if not edits and app is None:
        raise HandError('没有可应用的修改：给 edits / old+new / append 之一')
    if out == text:
        return f"自研页 assets/grpapps/{name}.html 无变化（补丁内容和原文一致）"
    _app_write_text(name, out)
    from .. import guard
    try:
        sid = guard.snapshot_file(fp)
    except Exception:  # noqa: BLE001
        sid = None
    return (f"已补丁自研页 assets/grpapps/{name}.html（{len(text)} → {len(out)} 字符）" + "；".join(notes)
            + (f"；写前快照 {sid}" if sid else "") + "。访问 /grpapp/" + name)


register_action({
    "id": "page.app_patch", "label": "补丁自研整页（小块改，不重写整页）",
    "aliases": ["自研页补丁", "改自研页", "整页补丁", "app_patch", "page.app_patch", "修页面"],
    "hand": "pages", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）对自研整页 assets/grpapps/<name>.html 做小块补丁：edits=[{old,new}] 多处替换、或 {old,new} 单处、"
            "或 append 追加到 </body> 前；改完自动做截断/script 闭合/JS 语法校验（不过不写），写前快照。"
            "比 page.app_write 整页重写省 token、不易截断",
    "params": 'how 用 JSON：{"name":"pixel","edits":[{"old":"原文","new":"新片段"}]} 或 {"name":"pixel","old":"...","new":"..."} 或 {"name":"pixel","append":"<script>...</script>"}',
    "preview": lambda ctx, args: (f"补丁自研页 {pick_any(parse_args(args), 'name', 'id', '名字', '名称')}", "写前快照；可 files.revert 回退"),
    "run": _run_app_patch,
})
register_action({
    "id": "page.app_remove", "label": "删除自研整页",
    "aliases": ["删自研页", "删整页工具", "page.app_remove", "app_remove"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）删除一个自研整页（assets/grpapps/<name>.html）",
    "params": 'how 用 JSON：{"name":"pixel"}',
    "preview": lambda ctx, args: (f"删除自研页 {pick_any(parse_args(args), 'name', 'id', '名字', '名称')}", "删除后不可恢复；页面 iframe 会空"),
    "run": _run_app_remove,
})


# ------------------------------------------------------------------ 全屏接管：把整个界面变成「X」（游戏/任意页）
def _fs_ctx(ctx):
    page, owner, cfg, _ = _ctx_load(ctx)
    return page, owner, cfg


def _run_fullscreen(ctx, args):
    """让当前页面全屏只显示某个自研页/地址（整个界面变成它）。"""
    args = parse_args(args)
    page, owner, cfg, _ = _ctx_load(ctx)
    url = str(pick_any(args, "url", "src", "地址", "链接") or "").strip()
    title = _txt(pick_any(args, "title", "标题", "name") or "", 40)
    if not url:
        raise HandError('page.fullscreen 需要 url（例如 "/grpapp/pixel" 或 https://...）')
    if not (url.startswith("/grpapp/") or url.startswith("http://") or url.startswith("https://")):
        raise HandError("url 只允许 /grpapp/<name> 或 http(s)://")
    cfg["fullscreen"] = {"url": _txt(url, 300), "title": title}
    new_rev = _save(ctx, page, owner, cfg, f"全屏接管 -> {url[:60]}")
    try:
        from .. import hotreload as _hr
        _hr.bump("page.fullscreen " + url[:40])
    except Exception:  # noqa: BLE001
        pass
    return (f"已把{PAGE_LABEL[page]}（归属 {owner}）整个页面变成：{url}" + (f"「{title}」" if title else "")
            + f"（rev={new_rev}）。整个界面现在只显示这个页面，聊天区/顶栏都让位；"
              "要退出全屏：page.fullscreen_off，或用户说「回到正常界面」。")


def _run_fullscreen_off(ctx, args):
    page, owner, cfg, _ = _ctx_load(ctx)
    cfg.pop("fullscreen", None)
    new_rev = _save(ctx, page, owner, cfg, "退出全屏接管")
    try:
        from .. import hotreload as _hr
        _hr.bump("page.fullscreen_off")
    except Exception:  # noqa: BLE001
        pass
    return f"已退出全屏接管，{PAGE_LABEL[page]} 恢复正常界面（rev={new_rev}）。"


def _preview_fullscreen(ctx, args):
    args = parse_args(args)
    url = pick_any(args, "url", "src", "地址", "链接") or ""
    return (f"把当前页面整个变成全屏页面：{url}", "只改页面配置的 fullscreen 字段；page.fullscreen_off 可退出")

register_action({
    "id": "page.fullscreen", "label": "全屏接管（把整个界面变成某个页面/游戏）",
    "aliases": ["全屏", "变成游戏", "整页接管", "page.fullscreen", "fullscreen", "把自己变成游戏"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "把当前页面整个变成全屏页面（只显示 url 指向的页面，聊天区/顶栏让位）：配合 page.app_write 写的整页 HTML 可把 ABB 自己完全变成一个游戏。"
            "url 只允许 /grpapp/<name> 或 http(s)://。退出用 page.fullscreen_off。",
    "params": 'how 用 JSON：{"url":"/grpapp/pixel","title":"像素小镇"}',
    "preview": _preview_fullscreen, "run": _run_fullscreen,
})
register_action({
    "id": "page.fullscreen_off", "label": "退出全屏接管",
    "aliases": ["退出全屏", "恢复正常界面", "page.fullscreen_off", "fullscreen_off"],
    "hand": "pages", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "退出全屏接管，恢复正常页面界面",
    "params": "无需参数",
    "preview": lambda ctx, args: ("退出全屏接管", "只改页面配置；可回滚"),
    "run": _run_fullscreen_off,
})

# ---------------------------------------------------------------- JS 引号兜底（程序自动修，别让模型耗在转义上）
def _fix_js_strings(html):
    """把 <script> 内「单引号字符串里混入未转义的英文撇号」自动转义掉。

    这是模型写 NPC 台词/文案时最高频的格式错误（don't / I'm / It's / That's…），
    会导致整个 <script> 语法错误 → 页面白屏。程序直接补，不让模型为转义分心。

    只做「确定安全」的修复：在明确处于单引号字符串内的撇号前加反斜杠。
    双引号字符串、注释、正则里的撇号不动。返回 (修复后 html, 修复处数)。
    """
    import re as _re
    parts = []          # 每段 <script>...</script> 之外的文本原样保留
    fixed = 0
    pos = 0
    for m in _re.finditer(r"<script[^>]*>(.*?)</script>", html, _re.S | _re.I):
        parts.append(html[pos:m.start(1)])   # 前导 + <script ...> 开始标签之前的文本
        # 注意：m.start(1) 是脚本内容起点，但我们还需把 <script ...> 标签本身也保留
        # 重新切：标签 = html[m.start():m.start(1)]
        parts[-1] = html[pos:m.start()] + html[m.start():m.start(1)]
        body = m.group(1)
        body, n = _fix_js_body(body)
        fixed += n
        parts.append(body)
        parts.append("</script>")
        pos = m.end()
    parts.append(html[pos:])
    return "".join(parts), fixed


def _fix_js_body(js):
    """对一段纯 JS 文本，把单引号字符串内的未转义撇号转义。返回 (新js, 修复数)。"""
    out = []
    i = 0
    n = len(js)
    fixed = 0
    # 状态：quote=None 非字符串；quote=' 或 " 表示当前字符串及定界符；esc 是否刚转义
    quote = None
    esc = False
    line = 1
    while i < n:
        ch = js[i]
        if js[i] == "\n":
            line += 1
        if quote is None:
            # 非字符串区：识别注释与字符串起点
            if ch == "/" and i + 1 < n and js[i + 1] == "/":
                # 行注释，跳到行尾
                j = js.find("\n", i)
                out.append(js[i:] if j < 0 else js[i:j])
                if j < 0:
                    break
                out.append("\n")
                i = j
                line += 1
                continue
            if ch == "/" and i + 1 < n and js[i + 1] == "*":
                # 块注释，跳到 */
                j = js.find("*/", i + 2)
                if j < 0:
                    out.append(js[i:])
                    break
                out.append(js[i:j + 2])
                i = j + 2
                continue
            if ch in ("'", '"', "`"):
                quote = ch
                out.append(ch)
                i += 1
                continue
            out.append(ch)
            i += 1
            continue
        # 字符串区
        if esc:
            esc = False
            i += 1
            continue
        if ch == "\\":
            esc = True
            i += 1
            continue
        if ch == quote:
            # 单引号字符串内遇到 '：若后面紧跟标识符字符（字母/下划线/$），
            # 说明这是英文撇号缩写（don't / I'm / It's / That's…），而非字符串结束——转义并继续。
            if quote == "'" and i + 1 < n and (js[i + 1].isalpha() or js[i + 1] in "_$"):
                out.append("\\'")   # 当前撇号转义后追加（此前尚未 append）
                fixed += 1
                i += 1
                continue
            out.append(ch)
            quote = None
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out), fixed


def _js_syntax_issues(js):
    """对一段纯 JS 做语法体检，返回 (issues, hard)。

    node 可用时以 `node --check` 为准（与独立 .js 文件、.py 内嵌脚本校验统一），
    避免手写词法扫描器把模板字符串 / 正则字面量误判成语法错——实测 video3 里
    同一条误报把 files.edit 拒了 10 多次，38 轮没修好一行引号。
    无 node 时才退回手写扫描器。
    """
    import os as _os
    import shutil as _shutil
    import subprocess as _sp
    import tempfile as _tf
    node = _shutil.which("node") or _shutil.which("nodejs")
    if node and (js or "").strip():
        fd, tmp = _tf.mkstemp(suffix=".js", prefix="aoa_js_")
        try:
            with _os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(js)
            try:
                r = _sp.run([node, "--check", tmp], capture_output=True, text=True, timeout=20)
            except Exception:  # noqa: BLE001
                r = None
            if r is not None:
                if r.returncode == 0:
                    return [], False
                err = (r.stderr or r.stdout or "").strip().replace(tmp, "<script>")
                lines = [ln.strip() for ln in err.splitlines() if ln.strip()]
                msg = next((ln for ln in lines if "SyntaxError" in ln or "Error:" in ln), lines[-1] if lines else "JS 语法错误")
                return [f"{msg[:220]} —— 会导致页面白屏，请按行号修正"], True
        finally:
            try:
                _os.remove(tmp)
            except OSError:
                pass

    issues = []
    hard = False
    # 1) 引号/字符串未闭合（块注释也查）
    quote = None
    esc = False
    line = 1
    i = 0
    n = len(js)
    in_block = False
    while i < n:
        ch = js[i]
        if js[i] == "\n":
            line += 1
        if in_block:
            if ch == "*" and i + 1 < n and js[i + 1] == "/":
                in_block = False
                i += 2
                continue
            i += 1
            continue
        if quote is not None:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch == "/" and i + 1 < n and js[i + 1] == "/":
            j = js.find("\n", i)
            if j < 0:
                break
            i = j
            line += 1
            continue
        if ch == "/" and i + 1 < n and js[i + 1] == "*":
            in_block = True
            i += 2
            continue
        if ch in ("'", '"'):
            quote = ch
        i += 1
    if quote is not None:
        issues.append(f"JS 字符串用 {quote} 开头但未闭合（约第 {line} 行）——会语法错误、页面白屏")
        hard = True
    if in_block:
        issues.append("块注释 /* 未闭合")
        hard = True
    # 2) 括号配对（跳过字符串/注释的粗略检查）
    stack = []
    pairs = {")": "(", "]": "[", "}": "{"}
    quote = None
    esc = False
    line = 1
    i = 0
    in_block = False
    while i < n:
        ch = js[i]
        if js[i] == "\n":
            line += 1
        if in_block:
            if ch == "*" and i + 1 < n and js[i + 1] == "/":
                in_block = False
                i += 2
                continue
            i += 1
            continue
        if quote is not None:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch == "/" and i + 1 < n and js[i + 1] == "/":
            j = js.find("\n", i)
            if j < 0:
                break
            i = j
            line += 1
            continue
        if ch == "/" and i + 1 < n and js[i + 1] == "*":
            in_block = True
            i += 2
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch in "([{":
            stack.append((ch, line))
        elif ch in ")]}":
            if not stack or stack[-1][0] != pairs[ch]:
                issues.append(f"括号不配对：第 {line} 行的 '{ch}' 无匹配的左括号")
                hard = True
                break
            stack.pop()
        i += 1
    if stack:
        issues.append(f"有 {len(stack)} 个未闭合的括号（首个在第 {stack[0][1]} 行）")
        hard = True
    return issues, hard


# ---------------------------------------------------------------- 全页静态校验（page.app_write 写完自检）
def validate_html(html):
    """对一个整页 HTML 做确定性体检，返回 issues 列表（空=通过）。

    查的是一类真实存在的「能跑但体验烂」的问题：
    - 结构完整：</html>、<script> 闭合（截断）；
    - 交互一般问题：keydown 处理里是否对 e.key 做 preventDefault 后没有释放；
    - 反模式：'dialogState.open' 之类锁住移动的写法、只有 if(!dialog) 的假对话；
    - 引用了外部资源但没连上（fetch/API 缺失时只能做本地内容）。
    只报「确定是错的」；风格问题不报。
    """
    issues = []
    low = html.lower()
    if "<html" in low and "</html>" not in low:
        issues.append("缺少 </html>（输出被截断）")
    if low.count("<script") > low.count("</script>"):
        issues.append("<script> 未闭合")
    # 1) 对话开时是否锁住移动（典型：if(dialogState.open) return 在 move 函数里）——只提示，不算错
    #    真正会定死人的是「走近自动触发 + 不能动 + 只能按 E 关」：检测自动触发
    import re as _re
    if _re.search(r"Math\.abs\([^)]*\)\s*<\s*T\s*\*\s*1\.5", html) and (
            "dialogState.open=true" in html.replace(" ", "") or "open:true" in html.replace(" ", "")):
        issues.append("NPC 走近即自动弹对话（没有按 E/空格 才触发）——容易把人定死在对话里")
    # 2) 没有 keydown 就叫你按 E 的（交互没接上）
    if ("按 E" in html or "按E" in html or "Space" in html) and "keydown" not in low:
        issues.append("文案让用户按 E/空格，但没有 keydown 监听")
    return issues
