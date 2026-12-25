"""模型调用：OpenAI 兼容接口为主，本机 Ollama 兜底。纯标准库。"""
import json
import os
import urllib.error
import urllib.request

from . import config

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _openai(cfg, messages, max_tokens=None, temperature=None):
    base = (cfg.get("base") or "").rstrip("/")
    key = os.environ.get("AAO_LLM_KEY") or cfg.get("key") or ""
    model = cfg.get("model") or ""
    timeout = int(cfg.get("timeout") or 90)
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": int(max_tokens or cfg.get("max_tokens") or 1600),
        "temperature": float(cfg.get("temperature", 0.2) if temperature is None else temperature),
        "stream": False,
    }
    if cfg.get("think", True) is False:
        # Qwen4/3.5 类模型默认把预算花在 reasoning 上（Content 可能为空或被截断）；llama.cpp 支持该开关
        body["chat_template_kwargs"] = {"enable_thinking": False}
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base + "/chat/completions", data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + key)
    with _OPENER.open(req, timeout=timeout) as r:
        raw = json.loads(r.read().decode("utf-8", "replace"))
    choice = (raw.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    return {
        "content": msg.get("content") or "",
        "reasoning": msg.get("reasoning_content") or msg.get("reasoning") or "",
        "finish": choice.get("finish_reason") or "",
        "model": raw.get("model") or model,
        "provider": "openai",
        "usage": raw.get("usage") or {},
    }


def _ollama(cfg, messages, max_tokens=None, temperature=None):
    base = (cfg.get("base") or "http://127.0.0.1:11434").rstrip("/")
    model = cfg.get("model") or "qwen3.5:4b"
    timeout = int(cfg.get("timeout") or 120)
    opts = {
        "num_ctx": int(cfg.get("num_ctx") or 16384),
        "num_predict": int(max_tokens or cfg.get("num_predict") or 900),
        "temperature": float(cfg.get("temperature", 0.2) if temperature is None else temperature),
    }
    body = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": bool(cfg.get("think", False)),
        "options": opts,
    }
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base + "/api/chat", data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    with _OPENER.open(req, timeout=timeout) as r:
        raw = json.loads(r.read().decode("utf-8", "replace"))
    msg = raw.get("message") or {}
    return {
        "content": msg.get("content") or "",
        "reasoning": msg.get("thinking") or "",
        "finish": raw.get("done_reason") or "",
        "model": raw.get("model") or model,
        "provider": "ollama",
        "usage": {"prompt_tokens": raw.get("prompt_eval_count"), "completion_tokens": raw.get("eval_count")},
    }


def chat(messages, max_tokens=None, temperature=None, profile=None):
    """返回 {content, reasoning, finish, model, provider, usage}。主用不可用时按配置兜底。

    profile: 可选，指定用哪个模型配置（多模型讨论用）：
             - None → 走默认 llm.provider/openai
             - dict  → 直接给 {base, key, model, timeout, max_tokens, temperature, think}
             - str   → config.llm.profiles[<name>] 里的配置
    """
    if profile is not None:
        cfg = profile if isinstance(profile, dict) else (config.get("llm.profiles") or {}).get(str(profile)) or {}
        if not cfg or not cfg.get("base"):
            raise RuntimeError(f"模型配置不存在或缺 base：{profile if isinstance(profile, str) else '(dict)'}")
        try:
            res = _openai(cfg, messages, max_tokens, temperature) if (cfg.get("provider") or "openai") == "openai" else _ollama(cfg, messages, max_tokens, temperature)
            res["profile"] = profile if isinstance(profile, str) else "custom"
            return res
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"模型不可用: {type(e).__name__} {e}") from e
    provider = (config.get("llm.provider") or "openai").lower()
    errors = []
    order = ["openai", "ollama"] if provider == "openai" else ["ollama", "openai"]
    if not config.get("llm.ollama.fallback", True):
        order = order[:1]
    for name in order:
        cfg = config.get(f"llm.{name}") or {}
        if not cfg or not cfg.get("base") or (name == "openai" and not (os.environ.get("AAO_LLM_KEY") or cfg.get("key"))):
            continue
        try:
            res = _openai(cfg, messages, max_tokens, temperature) if name == "openai" else _ollama(cfg, messages, max_tokens, temperature)
            res["fallback"] = bool(errors)
            if errors:
                res["errors"] = errors
            return res
        except Exception as e:  # noqa: BLE001
            detail = ""
            if isinstance(e, urllib.error.HTTPError):
                try:
                    detail = e.read().decode("utf-8", "replace")[:200]
                except Exception:  # noqa: BLE001
                    detail = ""
            errors.append(f"{name}: {type(e).__name__} {e} {detail}".strip())
    raise RuntimeError("模型不可用: " + " | ".join(errors or ["未配置可用模型"]))


def health():
    provider = (config.get("llm.provider") or "openai").lower()
    out = {"provider": provider, "ok": False, "model": config.get("llm.openai.model") if provider == "openai" else config.get("llm.ollama.model")}
    try:
        res = chat([{"role": "user", "content": "回复 ok"}], max_tokens=8, temperature=0)
        out.update(ok=bool((res.get("content") or "").strip()), model=res.get("model"), via=res.get("provider"))
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:300]
    return out
