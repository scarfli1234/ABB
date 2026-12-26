"""配置加载：JSON 文件 + 点路径读取。环境变量 AAO_CONFIG 可覆盖路径。"""
import json
import os
import threading

_LOCK = threading.Lock()
_CACHE = {"mtime": None, "data": None}
DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json")


def path():
    return os.environ.get("AAO_CONFIG", DEFAULT_PATH)


def _root_dir():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def local_path():
    """本地覆盖配置的路径：AAO_LOCAL_CONFIG > AAO_CONFIG（若它已是本地配置）> <root>/config.local.json。
    这个文件由首次配置向导写入，含本机凭据与模型接口，不应提交到代码仓库。"""
    env = os.environ.get("AAO_LOCAL_CONFIG")
    if env:
        return env
    p = path()
    if os.path.basename(p).startswith("config.local"):
        return p
    return os.path.join(_root_dir(), "config.local.json")


def _deep_merge(base, override):
    """递归合并：override 覆盖 base 的同名键；两者都是 dict 时逐键合并，其余以 override 为准。"""
    if not isinstance(base, dict) or not isinstance(override, dict):
        return override
    out = dict(base)
    for k, v in override.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _read_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def load(force=False):
    p = path()
    lp = local_path()
    try:
        mtime = os.path.getmtime(p)
    except OSError:
        raise RuntimeError(f"配置文件不存在: {p}")
    try:
        lmtime = os.path.getmtime(lp)
    except OSError:
        lmtime = -1  # 无 local 配置
    sig = (mtime, lmtime)
    with _LOCK:
        if not force and _CACHE["data"] is not None and _CACHE["mtime"] == sig:
            return _CACHE["data"]
        raw = _read_json(p)
        if lmtime >= 0:
            # 本地覆盖配置（首次配置向导写入）深合并到 base 之上；local 优先。
            try:
                local = _read_json(lp)
                if isinstance(local, dict):
                    raw = _deep_merge(raw, local)
            except Exception:  # noqa: BLE001
                pass
        _CACHE.update(mtime=sig, data=raw)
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
