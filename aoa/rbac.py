"""权限模型：三档作用域 + 三级页面。

scope（数据范围）：self 仅本人 / dept 本部门 / all 全公司
page（页面）    ：personal 个人页面（所有人）/ dept 部门页面（dept、all）/ company 公司页面（仅 all）

推导顺序：管理员 → 账号级覆盖 → 部门范围开关 → 规则（角色/职位）→ 部门白名单 → 默认 self。
"""
from . import config

SCOPES = ("self", "dept", "all")
_RANK = {s: i for i, s in enumerate(SCOPES)}
PAGES = ["personal", "dept", "company"]
PAGE_LABEL = {"personal": "个人页面", "dept": "部门页面", "company": "公司页面"}

DEFAULTS = {
    "default_scope": "self",
    "admins": [],
    "account_overrides": {},
    "allow_dept_scope": True,
    "scope_rules": [
        {"if_roles_any": ["分管高管", "高管", "董事长", "CEO", "CFO", "CTO", "COO", "总裁", "副总裁"], "scope": "all", "why": "高管层"},
        {"if_job_any": ["董事长", "总裁", "副总裁", "首席", "总经理"], "scope": "all", "why": "高管职位"},
        {"if_roles_any": ["部门负责人", "部门分管"], "scope": "dept", "why": "部门负责人"},
        {"if_job_any": ["总监", "经理", "主任", "主管"], "scope": "dept", "why": "中层管理"},
    ],
    "dept_overrides": {},
}


def _cfg(key):
    v = config.get("access." + key)
    return DEFAULTS[key] if v is None else v


def derive_scope(person):
    """返回 (scope, 依据)。"""
    username = (person.get("username") or "").strip().lower()
    admins = {str(a).strip().lower() for a in (_cfg("admins") or []) if a}
    if username and username in admins:
        return "all", "管理员"

    for acc, sc in (_cfg("account_overrides") or {}).items():
        if acc and str(acc).strip().lower() == username and sc in _RANK:
            return sc, f"账号授权（{acc}）"

    if not _cfg("allow_dept_scope"):
        return _cfg("default_scope"), "默认仅本人（未开放部门视图）"

    roles = person.get("roles") or ""
    job = person.get("job") or ""
    dept = person.get("dept") or ""
    for rule in _cfg("scope_rules") or []:
        hit = (any(k in roles for k in rule.get("if_roles_any", []))
               or any(k in job for k in rule.get("if_job_any", [])))
        if hit:
            return rule["scope"], rule.get("why", "规则命中")

    for d, sc in (_cfg("dept_overrides") or {}).items():
        if d and d == dept and sc in _RANK:
            return sc, f"部门授权（{d}）"

    return _cfg("default_scope"), "默认档（普通员工）"


def pages_for(scope):
    """默认只给「个人」；部门/公司页只有在被建出来之后才出现（环境是长出来的，不是预设的）。"""
    return ["personal"]


def pages_for_with_pages(user):
    """在 pages_for 基础上，把「已经存在配置」的部门/公司页加上（它们被创建/用到过才算存在）。"""
    s = (user or {}).get("scope") or "self"
    base = [p for p in pages_for(s)]
    have = set()
    try:
        from . import store
        rows = store.page_cfg_all() if hasattr(store, "page_cfg_all") else []
        for r in rows:
            pg = str((r or {}).get("page") or "") if isinstance(r, dict) else str(r or "")
            if pg:
                have.add(pg)
    except Exception:  # noqa: BLE001
        pass
    for p in ("dept", "company"):
        if p in have and p in PAGES and p not in base:
            if p == "dept" and s in ("dept", "all"):
                base.append(p)
            elif p == "company" and s == "all":
                base.append(p)
    return base


def can_page(user, page):
    """页面访问权限：个人页永远可进；部门/公司页需要「有权限」且「已被建出来」——没建出来之前不进也不显示。"""
    if page == "personal":
        return True
    if page not in ("dept", "company"):
        return False
    s = (user or {}).get("scope") or "self"
    if page == "dept" and s not in ("dept", "all"):
        return False
    if page == "company" and s != "all":
        return False
    return page in pages_for_with_pages(user)


def describe(user):
    """给前端的账号/权限描述：个人/小环境不出现「全公司」「审批单」这些公司语义。"""
    scope = (user or {}).get("scope", "self")
    why = (user or {}).get("scope_why", "")
    gov = bool((config.get("features") or {}).get("governance"))
    if gov:
        label = {"self": "仅本人", "dept": f"本部门（{(user or {}).get('dept') or ''}）", "all": "全公司"}.get(scope, scope)
    else:
        label = {"self": "仅本人", "dept": "本部门", "all": "所有者"}.get(scope, scope)
    if config.get("approval.dev_no_approval", False):
        dev_note = ("写操作：开发期免审批，直接执行并留痕可回滚（上线前改回恢复审批单）" if gov
                    else "写操作：开发期免审批，直接执行并留痕可回滚")
        policy = {"personal": dev_note, "dept": dev_note, "company": dev_note}
    else:
        policy = {
            "personal": "写操作：低危直改（只影响自己，留痕+可回滚），中危起走审批",
            "dept": "写操作：小改直改（本部门可见），中危部门负责人审批，高危/危险公司审批",
            "company": "写操作：默认强制审批单，通过才执行；开发期低危可直改（approval.company_requires_approval=false），仍留痕+可回滚",
        }
    return {
        "scope": scope, "label": label, "reason": why,
        "pages": pages_for_with_pages(user),
        "page_policy": policy,
    }
