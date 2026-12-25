"""配置加载：JSON 文件 + 点路径读取。环境变量 AAO_CONFIG 可覆盖路径。"""
import json
import os
import threading

_LOCK = threading.Lock()
_CACHE = {"mtime": None, "data": None}
DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json")


def path():
    return os.environ.get("AAO_CONFIG", DEFAULT_PATH)


def load(force=False):
    p = path()
    try:
        mtime = os.path.getmtime(p)
    except OSError:
        raise RuntimeError(f"配置文件不存在: {p}")
    with _LOCK:
        if not force and _CACHE["data"] is not None and _CACHE["mtime"] == mtime:
            return _CACHE["data"]
        with open(p, "r", encoding="utf-8") as f:
            raw = json.load(f)
        _CACHE.update(mtime=mtime, data=raw)
        return raw


def get(dotted, default=None):
    node = load()
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def pdir(path_key):
    """取 paths.<key>，允许环境变量 AAO_<KEY> 覆盖（本地测试用）；相对路径按 config.json 所在目录解析。"""
    env = os.environ.get("AAO_" + path_key.upper())
    if env:
        return env
    v = get("paths." + path_key)
    if v and not os.path.isabs(str(v)):
        base = os.path.dirname(os.path.abspath(path()))
        return os.path.normpath(os.path.join(base, str(v)))
    return v


def secret(dotted, env_name=None):
    if env_name:
        v = os.environ.get(env_name)
        if v:
            return v
    return get(dotted)


_TOP_KEYS = {"server", "llm", "datasources", "paths", "auth", "access", "approval", "loop", "hands", "org",
             "background", "notify", "features", "federation", "updates"}
_SIGNAL_KEYS = {"enabled", "interval_sec", "disk_warn_pct", "mem_avail_warn_pct", "load_warn_factor", "_note"}


def check():
    """轻量配置体检：返回可疑项列表（未知键/类型不对），供 /api/health 与自测提示；不阻塞启动。"""
    out = []
    try:
        d = load(force=True)
    except Exception as e:  # noqa: BLE001
        return [f"配置加载失败：{e}"]
    if not isinstance(d, dict):
        return ["配置根不是 JSON 对象"]
    for k in d:
        if k not in _TOP_KEYS and not str(k).startswith("_"):
            out.append(f"未知顶层键：{k}")
    appr = d.get("approval") or {}
    for k in ("dev_no_approval", "company_requires_approval"):
        if k in appr and not isinstance(appr[k], bool):
            out.append(f"approval.{k} 应为 true/false，实际 {type(appr[k]).__name__}")
    sig = ((d.get("hands") or {}).get("signals") or {})
    for k in sig:
        if k not in _SIGNAL_KEYS:
            out.append(f"hands.signals 未知键（不会被读取）：{k}")
    if "enabled" in sig and not isinstance(sig["enabled"], bool):
        out.append("hands.signals.enabled 应为 true/false")
    feat = d.get("features") or {}
    if "skill_names" in feat and not isinstance(feat["skill_names"], (dict, str)):
        out.append("features.skill_names 应为 {技能: 名字} 或字符串")
    return out
