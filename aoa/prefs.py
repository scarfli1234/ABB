"""员工「我的偏好」：p7_kb_pref_<账号>.md。

- 每个员工自己的一份长期偏好（回答风格、称呼、默认做法等），本人可看/改/清空；
- 存放为业务档案前缀 p7_kb_*，但 memory.kb_items 只把「自己的」偏好放进召回，别人的看不到；
- 改前做快照（guard.snapshot_file），可回滚；写后刷新记忆索引。
"""
import os
import time

from . import guard, memory

PREFIX = "p7_kb_pref_"
MAX_CHARS = 2000


def name_for(username):
    return PREFIX + memory.safe_obj(username) + ".md"


def is_pref(name):
    return str(name or "").startswith(PREFIX)


def _body(path):
    try:
        raw = open(path, "r", encoding="utf-8", errors="replace").read()
    except OSError:
        return ""
    lines = raw.replace("\r\n", "\n").split("\n")
    body = []
    for ln in lines:
        if not body and (ln.startswith("#") or ln.startswith(">")):
            continue
        body.append(ln)
    return "\n".join(body).strip()


def get(username):
    if not username:
        return ""
    try:
        p = memory.path_of(name_for(username))
    except ValueError:
        return ""
    if not os.path.isfile(p):
        return ""
    return _body(p)


def set(username, text):
    if not username:
        return {"ok": False, "error": "未识别账号"}
    t = str(text or "").replace("\r\n", "\n").strip()[:MAX_CHARS]
    name = name_for(username)
    p = memory.path_of(name)
    if not t:
        return clear(username)
    snap = guard.snapshot_file(p) if os.path.isfile(p) else ""
    safe_user = memory.safe_obj(username)
    content = (f"# 我的偏好 · {safe_user}\n"
               f"> 员工 {safe_user} 本人设置的长期偏好（仅本人与 AOA 可见，可随时修改/清空）。\n\n"
               f"{t}\n")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    try:
        memory.refresh_index()
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "name": name, "chars": len(t), "snapshot": snap, "updated": time.strftime("%Y-%m-%d %H:%M:%S")}


def clear(username):
    if not username:
        return {"ok": False, "error": "未识别账号"}
    name = name_for(username)
    p = memory.path_of(name)
    if not os.path.isfile(p):
        return {"ok": True, "name": name, "removed": False}
    snap = guard.snapshot_file(p)
    try:
        os.remove(p)
    except OSError:
        return {"ok": False, "error": "删除失败"}
    try:
        memory.refresh_index()
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "name": name, "removed": True, "snapshot": snap}
