"""首次配置向导：判断是否已完成初始化 + 测试模型连接 + 保存配置。

约定：
- 初始化完成标记：<data_dir>/.initialized（只记时间/账号/模型名，不含密码）
- 未初始化时，首页返回初始化页（ui.SETUP_HTML），配置完成前业务 API 一律 403；
- 首次配置写入 config.local.json（或 AAO_CONFIG 指向的本地配置文件）并立即合并进当前进程配置；
  config.json 的安全默认永远保留、不写密码。
"""
import json
import os
import time

from . import config

MIN_PASSWORD = 6


def _data_dir():
    return config.pdir("data_dir") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def _root_dir():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def marker_path():
    return os.path.join(_data_dir(), ".initialized")


def is_initialized():
    return os.path.isfile(marker_path())


def local_cfg_path():
    """首次配置写入的位置：AAO_LOCAL_CONFIG > AAO_CONFIG（若它已是本地配置）> <root>/config.local.json。"""
    env = os.environ.get("AAO_LOCAL_CONFIG")
    if env:
        return env
    p = config.path()
    if os.path.basename(p).startswith("config.local"):
        return p
    return os.path.join(_root_dir(), "config.local.json")


def _read_local():
    try:
        with open(local_cfg_path(), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _write_local(d):
    p = local_cfg_path()
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)
    return p


def _fresh_live():
    """重新读一遍当前的 config（含 config. 前缀的点路径），避免用缓存里的旧值覆盖。"""
    try:
        return config.load(force=True)
    except Exception:  # noqa: BLE001
        return {}


def test_llm(cfg):
    """测试模型连接：用最简 prompt 打一次 /chat/completions（不写任何数据）。"""
    import urllib.error
    import urllib.request
    base = str(cfg.get("base") or "").strip().rstrip("/")
    key = str(cfg.get("key") or "")
    model = str(cfg.get("model") or "").strip()
    if not base or not model:
        return {"ok": False, "message": "base 和 model 都不能为空"}
    body = {"model": model, "messages": [{"role": "user", "content": "ping（只回复：pong）"}],
            "max_tokens": 16, "temperature": 0, "stream": False}
    if cfg.get("think") is False:
        body["chat_template_kwargs"] = {"enable_thinking": False}
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base + "/chat/completions", data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", "Bearer " + key)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    t0 = time.time()
    try:
        with opener.open(req, timeout=25) as r:
            raw = json.loads(r.read().decode("utf-8", "replace"))
        ms = int((time.time() - t0) * 1000)
        msg = ((raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        return {"ok": True, "reply": msg[:80], "ms": ms, "model": raw.get("model") or model}
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")[:200]
        except Exception:  # noqa: BLE001
            body = str(e)
        return {"ok": False, "message": f"HTTP {e.code}：{body}"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "message": f"连接失败：{type(e).__name__} {str(e)[:160]}"}


def validate(d):
    """校验首次配置；返回 (ok, err)。"""
    u = str((d or {}).get("username") or "").strip()
    pw = str((d or {}).get("password") or "")
    if not u or not pw:
        return False, "请填写用户名和密码"
    if len(pw) < MIN_PASSWORD:
        return False, f"密码至少 {MIN_PASSWORD} 位"
    llm = (d or {}).get("llm") or {}
    if not str(llm.get("base") or "").strip():
        return False, "请填写模型接口地址（base）"
    if not str(llm.get("model") or "").strip():
        return False, "请填写模型名称（model）"
    return True, ""


def complete(d):
    """保存首次配置 → 合入运行进程 → 写标记文件。返回写入的本地配置文件路径。"""
    ok, err = validate(d)
    if not ok:
        raise ValueError(err)
    import secrets as _secrets
    d = dict(d or {})
    d["username"] = str(d["username"]).strip()
    llm_in = dict(d.get("llm") or {})
    secret = str(d.get("secret") or "").strip() or _secrets.token_urlsafe(24)
    title = str(d.get("title") or "").strip() or (config.get("server.title") or "ABB")
    display = str(d.get("display_name") or "").strip() or str(d.get("username") or "").strip()

    live = _fresh_live()
    local = {**(live if isinstance(live, dict) else {})}
    llm = local.setdefault("llm", {})
    o = llm.setdefault("openai", {})
    for k in ("base", "key", "model", "model_label", "context_window", "max_output_tokens", "think"):
        if k in llm_in and llm_in[k] not in (None, ""):
            o[k] = llm_in[k]
    o.setdefault("think", False)
    o.setdefault("timeout", 100)
    o.setdefault("max_tokens", 1800)
    o.setdefault("temperature", 0.2)

    auth = local.setdefault("auth", {})
    auth["dev_bypass"] = True
    auth["secret"] = secret
    auth["local_accounts"] = [{
        "user": d["username"], "password": d["password"], "name": display,
        "dept": "", "job": "", "scope": "all",
    }]
    local.setdefault("server", {})["title"] = title
    local["_doc"] = "首次配置向导生成：含本机凭据与模型接口；不要提交到代码仓库"

    path = _write_local(local)
    # 当前进程立即生效（config.load 的缓存按 mtime 自动失效；这里强制刷新一次）
    config.load(force=True)

    os.makedirs(_data_dir(), exist_ok=True)
    with open(marker_path(), "w", encoding="utf-8") as f:
        json.dump({"completed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "username": d["username"], "model": o.get("model") or ""}, f, ensure_ascii=False)
    return path


def status():
    d = _fresh_live()
    return {"initialized": is_initialized(),
            "title": d.get("server", {}).get("title") or "ABB",
            "has_local_cfg": os.path.isfile(local_cfg_path())}
