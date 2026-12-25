"""组织与人员档案（可选）：从 config.org.people 读取静态人员表，供登录推导权限与找部门审批人。

未配置 org.people 时返回空（登录仍可用本地账号/AD），核心不依赖任何特定组织数据源；
需要对接 HR/通讯录系统时，可在外部实现 _people() 并返回同结构 dict（key 任意，值含 name/dept/job/roles/status/jobNo/email）。
"""
import threading
import time

from . import config, rbac

_LOCK = threading.Lock()
_CACHE = {"at": 0.0, "map": {}}
_TTL = 300


def _people():
    """返回 {personId: {name, dept, job, roles, status, jobNo, email}}。"""
    now = time.time()
    with _LOCK:
        if _CACHE["map"] and now - _CACHE["at"] < _TTL:
            return _CACHE["map"]
    raw = config.get("org.people") or []
    m = {}
    if isinstance(raw, dict):
        for pid, p in raw.items():
            if isinstance(p, dict):
                m[str(pid)] = p
    elif isinstance(raw, list):
        for i, p in enumerate(raw):
            if isinstance(p, dict):
                m[str(p.get("personId") or p.get("id") or i)] = p
    with _LOCK:
        _CACHE.update(at=now, map=m)
    return m


def _login_name(p):
    jn = (p.get("jobNo") or "").strip().lower()
    if jn:
        return jn
    em = (p.get("email") or "").strip().lower()
    if "@" in em:
        return em.split("@")[0]
    return ""


def profile(username):
    username = (username or "").strip().lower()
    try:
        people = _people()
    except Exception:  # noqa: BLE001
        return None
    hit = None
    for pid, p in people.items():
        if (p.get("jobNo") or "").lower() == username or (p.get("username") or "").lower() == username:
            hit = (pid, p)
            break
    if hit is None:
        for pid, p in people.items():
            if _login_name(p) == username:
                hit = (pid, p)
                break
    if hit is None:
        return None
    pid, p = hit
    base = {"username": username, **p}
    scope, why = rbac.derive_scope(base)
    return {
        "username": username,
        "personId": pid,
        "name": p.get("name") or username,
        "dept": p.get("dept") or "",
        "job": p.get("job") or "",
        "roles": p.get("roles") or "",
        "status": p.get("status") or "",
        "jobNo": p.get("jobNo") or "",
        "email": p.get("email") or "",
        "scope": scope,
        "scope_why": why,
    }
