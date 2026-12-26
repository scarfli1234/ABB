"""更新源：ABB 去仓库读 updates.md，发现「新能力」就告诉用户，问要不要。

跟传统软件更新不一样——这里不覆盖文件。它做的是：
1. 去仓库读 updates.md（一个只写「新增了什么能力」的 markdown）；
2. 和上次读过的比，找出新条目；
3. 把「有新能力」告诉 ABB / 用户，由用户决定要不要（ABB 自己就能加）。

配置在 config.updates：
  url          updates.md 的地址（默认 github raw）
  last_seen    上次读到的条目标识（由程序写，用户不必管）
"""
import datetime as dt
import hashlib
import json
import os
import urllib.request

from . import config

DEFAULT_URL = "https://raw.githubusercontent.com/scarfli1234/ABB/main/updates.md"


def _url():
    return str(config.get("updates.url") or DEFAULT_URL)


def _state_path():
    d = os.environ.get("AAO_DATA_DIR") or config.pdir("data_dir") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "updates_state.json")


def _load_state():
    try:
        from .common import read_json
        return read_json(_state_path())
    except Exception:  # noqa: BLE001
        return {}


def _save_state(st):
    p = _state_path()
    try:
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
        os.replace(p + ".tmp", p)
    except Exception:  # noqa: BLE001
        pass


def _fetch(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "aoa-update-check/1.0"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:
        return r.read(200_000).decode("utf-8", "replace")


def _parse_items(text):
    """从 updates.md 里抽出条目：以 `- ` 开头的行，按日期分组。"""
    items = []
    date = ""
    for ln in (text or "").splitlines():
        s = ln.strip()
        if s.startswith("## "):
            date = s[3:].strip()
        elif s.startswith("- "):
            body = s[2:].strip()
            if body:
                sig = hashlib.sha1(body.encode("utf-8")).hexdigest()[:10]
                items.append({"sig": sig, "date": date, "text": body})
    return items


def check(force=False, url=None):
    """读仓库的 updates.md，找新条目。返回 {ok, new:[...], all, fetched}。

    new 是「上次没见过的」；第一次读（没有 last_seen）时把现有条目都当「新」，方便用户先看一遍。
    """
    u = url or _url()
    try:
        text = _fetch(u)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"读取更新源失败：{type(e).__name__} {e}", "new": [], "all": []}
    items = _parse_items(text)
    st = _load_state()
    seen = set(st.get("seen") or [])
    new_items = [it for it in items if it["sig"] not in seen]
    if new_items:
        st["seen"] = sorted(seen | {it["sig"] for it in new_items})
        st["last_check"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st["last_count"] = len(items)
        _save_state(st)
    return {"ok": True, "new": new_items, "all": items, "fetched": u}


def latest_text():
    """给对话里展示用的：当前看到的更新条目。"""
    r = check()
    if not r.get("ok"):
        return f"读取更新失败：{r.get('error')}"
    items = r.get("new") or []
    if not items:
        return "目前没有新能力（更新源里没有新条目）。"
    lines = ["发现新的能力："]
    for it in items:
        lines.append(f"- {it['text']}" + (f"（{it['date']}）" if it.get("date") else ""))
    lines.append("要不要我帮你加上？说一声就行。")
    return "\n".join(lines)
