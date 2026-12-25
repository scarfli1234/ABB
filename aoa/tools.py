"""工具（工具化资产）：归属于某个账号，随账号走；离职后可被继承，在职时可由本人授权共享。

设计（按用户口径）：
  - 工具是「账号的一部分」：不是页面上的一个链接，而是有归属人的独立实体；
  - 离职继承：组织人员 status=SUSPENDED（离职/停用）时，其工具自动标 inheritable，进「待认领列表」；
    部门负责人 / 管理员可把离职同事的工具「继承」到自己（或指定接收人）名下（复制 spec，记录来源）；
  - 在职授权：他人页面/工具默认私有；本人可 shared_with 指定部门负责人可见（只读）；
  - 查看权限：本人永远可看自己；部门负责人可看本部门离职员工的工具；管理员可看全部。
"""
import datetime as dt
import json
import os

from . import config, org, rbac, store

# 离职/停用的 status 判定（组织人员 status）
_OUT_STATUS = {"SUSPENDED", "DISABLED", "LEFT", "RESIGNED", "INACTIVE"}


def _people():
    try:
        return org._people() or {}
    except Exception:  # noqa: BLE001
        return {}


def _person_status(username):
    """查某账号在组织架构里的在职状态；查不到返回空串（未知）。"""
    u = (username or "").strip().lower()
    for pid, p in _people().items():
        if (p.get("jobNo") or "").lower() == u or (p.get("email") or "").lower().split("@")[0] == u:
            return str(p.get("status") or "").upper(), p
    return "", None


def is_left(username):
    """是否已离职/停用（依据组织人员 status）。"""
    st, _ = _person_status(username)
    return st in _OUT_STATUS


def is_dept_manager(user):
    """是否部门负责人（scope=dept 或 all）。"""
    return str((user or {}).get("scope") or "self") in ("dept", "all")


def can_see(user, tool):
    """能否查看某工具：本人 / 管理员 / 部门负责人（本部门离职者的工具或共享给我的）。"""
    u = (user or {}).get("username") or ""
    if not tool:
        return False
    if tool.get("owner") == u:
        return True
    if str((user or {}).get("scope") or "") == "all":
        return True
    if is_dept_manager(user):
        # 本部门离职员工的工具 或 对方 shared_with 包含我/本部门负责人
        owner = tool.get("owner") or ""
        if is_left(owner):
            _, p = _person_status(owner)
            if p and str(p.get("dept") or "") == str((user or {}).get("dept") or "") and (user or {}).get("dept"):
                return True
        sw = {x.strip().lower() for x in str(tool.get("shared_with") or "").split(",") if x.strip()}
        if u.lower() in sw:
            return True
    return False


def can_inherit(user, tool):
    """能否认领（继承）某工具：管理员；或部门负责人（本部门 + 离职者）。"""
    if not tool:
        return False
    if str((user or {}).get("scope") or "") == "all":
        return True
    if not is_dept_manager(user):
        return False
    owner = tool.get("owner") or ""
    if not is_left(owner):
        return False
    _, p = _person_status(owner)
    return bool(p and str(p.get("dept") or "") == str((user or {}).get("dept") or "") and (user or {}).get("dept"))


def list_own(username):
    return store.tool_rows("owner=? AND COALESCE(status,'active') NOT IN ('deleted','inherited')", (username,))


def list_inheritable(user):
    """可被认领的工具：状态 inheritable 或 归属人已离职的树。"""
    rows = store.tool_rows("", ())
    out = []
    for t in rows:
        if not can_see(user, t):
            continue
        if t.get("owner") == (user or {}).get("username"):
            continue
        if str(t.get("status")) == "inheritable" or is_left(t.get("owner") or ""):
            out.append(t)
    return out


def mark_inheritable():
    """把离职员工名下 active 的工具标为 inheritable（由定时/动作触发）。返回改动数。"""
    n = 0
    for t in store.tool_rows("status<>?", ("inheritable",)):
        if is_left(t.get("owner") or ""):
            store.tool_update(t["id"], status="inheritable", inheritable=1)
            n += 1
    return n


def inherit(user, tool_id, to_user=None):
    """继承某工具：复制到 to_user（默认自己）名下，记 source（继承自谁）。"""
    rows = store.tool_rows("id=?", (int(tool_id),))
    if not rows:
        raise ValueError(f"工具 {tool_id} 不存在")
    t = rows[0]
    if not can_inherit(user, t):
        raise PermissionError("无权继承该工具（仅本部门负责人可认领本部门离职员工的工具，或管理员）")
    target = (to_user or (user or {}).get("username") or "").strip().lower()
    if not target:
        raise ValueError("缺少继承目标账号")
    spec = dict(t.get("spec") or {})
    spec["_inherited_from"] = {"owner": t.get("owner"), "name": t.get("name"), "id": t.get("id")}
    nid = store.tool_add(target, t.get("name"), t.get("kind"), spec,
                         source=f"继承自 {t.get('owner')}")
    # 原工具标记为已继承（保留原记录，便于追溯）
    store.tool_update(tool_id, status="inherited")
    return nid


def share(user, tool_id, shared_with):
    """在职授权：本人把工具共享给指定人（部门负责人）只读可见。"""
    rows = store.tool_rows("id=?", (int(tool_id),))
    if not rows:
        raise ValueError(f"工具 {tool_id} 不存在")
    t = rows[0]
    if t.get("owner") != (user or {}).get("username") and str((user or {}).get("scope") or "") != "all":
        raise PermissionError("只有本人（或管理员）能设置该工具的共享")
    sw = ",".join(sorted({x.strip().lower() for x in str(shared_with or "").split(",") if x.strip()}))
    store.tool_update(tool_id, shared_with=sw)
    return sw


def sync_from_page(username):
    """把某人个人页上的组件同步为「工具」实体（幂等，按 name 去重）。

    页面组件（links/iframe/kpi/ring/bar/note）本身就是这个人的「工具」；
    同步后它们有了归属、可共享、可被继承。
    返回 (新增数, 已存在数)。
    """
    u = (username or "").strip().lower()
    if not u:
        return 0, 0
    row = store.page_cfg_get("personal", u)
    cfg = row.get("config") or {}
    ws = cfg.get("widgets") or []
    existing = {str(t.get("name") or "") for t in store.tool_rows("owner=?", (u,))}
    added = skipped = 0
    for w in ws:
        name = str(w.get("title") or "").strip()
        if not name or name in existing:
            skipped += 1
            continue
        spec = {k: v for k, v in w.items() if k in ("type", "url", "text", "items", "value", "max", "label", "unit", "height", "cols")}
        store.tool_add(u, name, str(w.get("type") or "custom"), spec, source="来自个人页组件")
        existing.add(name)
        added += 1
    return added, skipped
