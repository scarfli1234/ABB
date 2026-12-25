"""手：联网搜索（只读）——受超时/条数/输出长度限制的正式动作。

- web.search：DuckDuckGo HTML → Bing 兜底，返回标题/链接/摘要。不依赖 API Key。
  仅管理员可用；网络不通时返回中文说明，不抛异常打断多轮。
"""
import html
import re
import urllib.parse
import urllib.request

from . import register_action
from .util import HandError, parse_args, pick_any


def _fetch(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; aoa/1.0)"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:
        return r.read(400000).decode("utf-8", errors="replace")


def _text(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def _ddg(q, limit):
    body = _fetch("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q))
    out = []
    for m in re.finditer(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', body, re.S):
        sn = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', body[m.end():m.end() + 2000], re.S)
        out.append({"title": _text(m.group(2)), "url": html.unescape(m.group(1)), "snippet": _text(sn.group(1)) if sn else ""})
        if len(out) >= limit:
            break
    return out


def _bing(q, limit):
    body = _fetch("https://www.bing.com/search?q=" + urllib.parse.quote(q) + "&count=" + str(limit))
    out = []
    for m in re.finditer(r'<li class="b_algo"[^>]*>(.*?)</li>', body, re.S):
        t = re.search(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', m.group(1), re.S)
        p = re.search(r"<p[^>]*>(.*?)</p>", m.group(1), re.S)
        if t:
            out.append({"title": _text(t.group(2)), "url": html.unescape(t.group(1)), "snippet": _text(p.group(1)) if p else ""})
        if len(out) >= limit:
            break
    return out


def _run_search(ctx, args):
    u = (ctx or {}).get("user") or {}
    if str(u.get("scope") or (ctx or {}).get("scope") or "self") != "all":
        raise HandError("联网搜索仅管理员可用")
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    q = str(pick_any(d, "query", "q", "关键词", "搜索") or "").strip()
    if not q:
        raise HandError('需要 query（搜索关键词），例如 {"query":"PVE Ceph 空间清理"}')
    if len(q) > 120 or any(ord(c) < 32 for c in q):
        raise HandError("关键词过长或含控制字符（上限 120 字）")
    try:
        limit = max(1, min(5, int(float(pick_any(d, "limit", "条数") or 5))))
    except Exception:  # noqa: BLE001
        limit = 5
    errs = []
    for fn in (_ddg, _bing):
        try:
            hits = fn(q, limit)
            if hits:
                lines = [f"联网搜索「{q}」命中 {len(hits)} 条："]
                for i, h in enumerate(hits, 1):
                    lines.append(f"{i}. {h['title']}\n   {h['url']}\n   {h['snippet'][:220]}")
                return "\n".join(lines)[:6000]
            errs.append(f"{fn.__name__}: 无结果")
        except Exception as e:  # noqa: BLE001
            errs.append(f"{fn.__name__}: {str(e)[:120]}")
    return f"联网搜索「{q}」未成功（内网可能无外网）：" + "；".join(errs)


register_action({
    "id": "web.search", "label": "联网搜索", "aliases": ["联网搜索", "搜一下", "上网查", "web_search", "互联网搜索"],
    "hand": "websearch", "kind": "read", "risk": "medium", "min_scope": "all", "admin_only": True,
    "desc": "（仅管理员）联网查公开资料（DuckDuckGo/Bing 兜底），返回标题/链接/摘要；外网不通会返回中文提示",
    "params": 'how 用 JSON：{"query":"关键词","limit":5}（limit 可空）', "run": _run_search,
})
