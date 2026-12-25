"""手插件公共工具。"""
import json
import re

from .. import protocol


class HandError(RuntimeError):
    """手执行失败（会作为动作结果回给模型/用户，不崩流程）。"""


def blob(args):
    """把参数对象压成一段文本，便于用正则提取（容忍 how 是自然语言）。"""
    if isinstance(args, dict):
        return json.dumps(args, ensure_ascii=False) + " " + str(args.get("_raw") or "")
    return str(args or "")


def parse_args(args):
    """把 how 参数统一成 dict：容忍 dict、JSON、散文嵌 JSON、未转义引号、裸换行、双重转义、带引号键、k=v。

    标准格式照旧（how 建议写 JSON 对象字符串），但格式上的小失误由这里修补，别让模型把注意力压在格式上。
    """
    if isinstance(args, dict):
        d = {k: v for k, v in args.items() if k not in ("_raw",)}
        if d:
            return d
        args = args.get("_raw") or ""
    s = str(args or "").strip()
    if not s:
        return {}
    cands = [s]
    if '\\"' in s:
        cands.append(s.replace('\\"', '"').replace("\\'", "'"))
    try:
        if s.startswith('"') and s.endswith('"'):
            v = json.loads(s)
            if isinstance(v, str):
                cands.append(v)
    except Exception:  # noqa: BLE001
        pass
    for cand in cands:
        v = protocol.loads_lenient(cand)
        if isinstance(v, dict) and v and not any("\\" in str(k) or '"' in str(k) for k in v):
            return v
    # 兜底：正则按 key: value 提取（键可带引号、值可跨行、值内允许未转义引号直到下一个 key）
    out = {}
    key_re = re.compile(r'(?:^|[\s,;{(\[（\'"])["\']?([A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff .\-]{0,31})["\']?\s*[:=：]\s*')
    marks = []
    for m in key_re.finditer(s):
        k = m.group(1).strip()
        if k.lower() in ("http", "https"):
            continue
        marks.append((m.start(), m.end(), k))
    for idx, (st, en, k) in enumerate(marks):
        nxt = marks[idx + 1][0] if idx + 1 < len(marks) else len(s)
        seg = s[en:nxt].strip().rstrip(",;，；").strip()
        if len(seg) >= 2 and seg[0] == seg[-1] and seg[0] in "\"'":
            seg = seg[1:-1]
        seg = seg.replace('\\"', '"').replace("\\'", "'").replace("\\n", "\n").replace("\\t", "\t")
        if seg != "" and k not in out:
            out[k] = seg
    return out


def pick_any(d, *names, default=None):
    """从 dict 里按多个别名（大小写不敏感）取原始值（不转字符串）。"""
    if not isinstance(d, dict):
        return default
    low = {str(k).lower(): v for k, v in d.items()}
    for n in names:
        if n in d and d[n] is not None and str(d[n]).strip() != "":
            return d[n]
        if n.lower() in low and low[n.lower()] is not None and str(low[n.lower()]).strip() != "":
            return low[n.lower()]
    return default


def pick(args, *names, default=""):
    if isinstance(args, dict):
        low = {str(k).lower(): v for k, v in args.items()}
        for n in names:
            if n in args and str(args[n]).strip():
                return str(args[n]).strip()
            if n.lower() in low and str(low[n.lower()]).strip():
                return str(low[n.lower()]).strip()
    return default


def rx(pattern, text, flags=re.I, default=""):
    m = re.search(pattern, text or "", flags)
    if not m:
        return default
    return (m.group(1) if m.groups() else m.group(0)).strip()


def clip(text, limit):
    text = str(text or "")
    if len(text) <= limit:
        return text
    return (text[:limit]
            + f"\n…（已截断：原文共 {len(text)} 字，你只拿到前 {limit} 字，还差 {len(text) - limit} 字未给你。"
              f"这是程序按上限截的，不是你看到了全部——别把这次结果当完整结果。"
              f"要拿剩下的：换更小的范围（加 pattern / 限定文件 / 分页参数）再拿一次。）")


_REDACT = re.compile(r"(?i)(password|passwd|pwd|secret|token|api[_-]?key)(\s*[=:：]\s*)(\S+)")


def redact(text):
    return _REDACT.sub(r"\1\2***", str(text or ""))
