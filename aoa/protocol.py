"""严格 JSON 输出协议 + 兜底解析。

模型只需关注"判断本身"，格式噪声由程序容忍：
  代码块包裹 / 夹在散文中 / 单引号 / 中文引号 / 尾逗号 / 字段别名 /
  枚举别称 / 截断 / 缺外层花括号 —— 逐层回退，都失败时把原文当"判断"，不判唤醒失败。
"""
import ast
import json
import re

RISK_WORDS = {
    "low": "low", "低": "low", "低风险": "low", "低危": "low", "1": "low",
    "medium": "medium", "mid": "medium", "中": "medium", "中风险": "medium", "中危": "medium", "2": "medium",
    "high": "high", "高": "high", "高风险": "high", "高危": "high", "3": "high",
    "danger": "danger", "dangerous": "danger", "危险": "danger", "危险级": "danger", "极高": "danger", "4": "danger",
}

_NEED_ACT = {"act", "action", "change", "changes", "yes", "true", "要改", "改", "需要", "是", "需要改", "改动", "执行", "1"}
_NEED_STOP = {"stop", "no", "false", "停", "不动", "否", "不改", "结束", "无需", "不需要", "0", ""}

_KEY_ALIASES = {
    "need": ("need", "action_needed", "是否改动", "动作", "是否", "决定"),
    "read": ("read", "reads", "recall", "召回", "读取", "要看"),
    "judgement": ("judgement", "judgment", "判断", "结论", "analysis", "reason", "分析"),
    "changes": ("changes", "change", "改动", "修改", "actions", "动作清单", "edits"),
    "lesson": ("lesson", "lessons", "经验", "教训", "经验教训"),
    "todo": ("todo", "todos", "待办", "留给下次"),
    "answer": ("answer", "reply", "回复", "答复", "回答", "final", "message"),
    "risk_suggest": ("risk_suggest", "risk", "suggested_risk", "建议风险等级", "建议风险"),
}


def _strip_fence(t):
    t = t.strip()
    m = re.match(r"^```[a-zA-Z0-9_-]*\s*\n?(.*?)\n?```\s*$", t, re.S)
    if m:
        return m.group(1).strip()
    return t


def _escape_ctrl(t):
    """字符串值里出现裸换行/制表符时转义（模型常把多行 answer/judgement 直接换行）。"""
    out = []
    in_str = False
    quote = ""
    esc = False
    for ch in t:
        if in_str:
            if esc:
                out.append(ch)
                esc = False
                continue
            if ch == "\\":
                out.append(ch)
                esc = True
                continue
            if ch == quote:
                in_str = False
                out.append(ch)
                continue
            if ch == "\n":
                out.append("\\n")
                continue
            if ch == "\r":
                continue
            if ch == "\t":
                out.append("\\t")
                continue
            out.append(ch)
            continue
        if ch in ('"', "'"):
            in_str = True
            quote = ch
        out.append(ch)
    return "".join(out)


def _fix_common(t):
    t = t.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    t = _escape_ctrl(t)
    t = re.sub(r",\s*([}\]])", r"\1", t)          # 尾逗号
    return t


def _close_truncated(s):
    """把被截断的 JSON 补齐：字符串/数组/对象逐层闭合。"""
    out = []
    stack = []
    in_str = False
    esc = False
    quote = ""
    for ch in s:
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote:
                in_str = False
            continue
        if ch in ('"', "'"):
            in_str = True
            quote = ch
            out.append('"' if ch == "'" else ch)
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
            out.append(ch)
        elif ch in "}]":
            if stack and stack[-1] == ch:
                stack.pop()
            out.append(ch)
        else:
            out.append(ch)
    if in_str:
        if esc:
            out.pop()
        out.append('"')
    while stack:
        out.append(stack.pop())
    return "".join(out)


def _loads_candidates(text):
    t = _strip_fence(text)
    cands = [t]
    i, j = t.find("{"), t.rfind("}")
    if i >= 0 and j > i:
        sub = t[i:j + 1]
        cands += [sub, _fix_common(sub)]
    elif i < 0 and ('"need"' in t or "判断" in t):
        cands.append("{" + t + "}")
    cands += [_fix_common(t), _close_truncated(t)]
    if i >= 0:
        cands.append(_close_truncated(t[i:]))
    seen = set()
    for c in cands:
        if not c or c in seen:
            continue
        seen.add(c)
        try:
            v = json.loads(c)
            if isinstance(v, dict):
                return v
        except Exception:  # noqa: BLE001
            pass
        try:
            v = ast.literal_eval(c)
            if isinstance(v, dict):
                return v
        except Exception:  # noqa: BLE001
            pass
    return None


def _pick(d, names, default=None):
    for n in names:
        if n in d:
            return d[n]
        for k in d:
            if isinstance(k, str) and k.strip().lower() == n.lower():
                return d[k]
    return default


def _to_str(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v.strip()
    if isinstance(v, (list, tuple)):
        return "；".join(_to_str(x) for x in v if _to_str(x))
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def normalise(raw):
    """把任意 dict 归一化为协议对象。"""
    d = raw if isinstance(raw, dict) else {}
    need_raw = _pick(d, _KEY_ALIASES["need"], "")
    if isinstance(need_raw, bool):
        need = "act" if need_raw else "stop"
    else:
        need = _to_str(need_raw).lower()
        if need in _NEED_ACT:
            need = "act"
        elif need in _NEED_STOP:
            need = "stop"
        elif any(w in need for w in ("act", "改", "change", "执行", "需要")):
            need = "act"
        else:
            need = "stop"

    reads = _pick(d, _KEY_ALIASES["read"], [])
    if isinstance(reads, str):
        reads = [x.strip() for x in re.split(r"[,，\s、]+", reads) if x.strip()]
    reads = [str(x).strip() for x in reads if str(x).strip()] if isinstance(reads, list) else []

    changes_raw = _pick(d, _KEY_ALIASES["changes"], [])
    if isinstance(changes_raw, dict):
        changes_raw = [changes_raw]
    if isinstance(changes_raw, str):
        changes_raw = [changes_raw] if changes_raw.strip() else []
    changes = []
    if isinstance(changes_raw, list):
        for c in changes_raw:
            if isinstance(c, str):
                if c.strip():
                    changes.append({"what": c.strip(), "why": "", "how": ""})
            elif isinstance(c, dict):
                what = _to_str(_pick(c, ("what", "action", "id", "操作", "动作", "改哪", "target"), ""))
                why = _to_str(_pick(c, ("why", "reason", "依据", "原因", "because"), ""))
                how = _pick(c, ("how", "params", "args", "parameters", "参数", "怎么改"), "")
                if not how:
                    extra = {k: v for k, v in c.items() if k not in _KNOWN_CHANGE_KEYS and v not in (None, "")}
                    if extra:
                        how = extra
                if isinstance(how, (dict, list)):
                    how = json.dumps(how, ensure_ascii=False)
                how = _to_str(how)
                if what:
                    changes.append({"what": what, "why": why, "how": how})

    risk_raw = _pick(d, _KEY_ALIASES["risk_suggest"], "")
    risk_suggest = RISK_WORDS.get(_to_str(risk_raw).lower(), "")

    return {
        "need": need,
        "read": reads,
        "judgement": _to_str(_pick(d, _KEY_ALIASES["judgement"], "")),
        "changes": changes,
        "lesson": _to_str(_pick(d, _KEY_ALIASES["lesson"], "")),
        "todo": _to_str(_pick(d, _KEY_ALIASES["todo"], "")),
        "answer": _to_str(_pick(d, _KEY_ALIASES["answer"], "")),
        "risk_suggest": risk_suggest,
        "fallback": False,
    }


def _extract_fields(text):
    """从坏掉的 JSON 文本里按字段名抽出字符串值（兜底，避免把协议原文当回复展示）。"""
    out = {}
    for key in ("need", "judgement", "judgment", "answer", "lesson", "todo"):
        m = re.search(r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)"' % key, text, re.S)
        if not m:
            continue
        try:
            v = json.loads('"' + m.group(1) + '"')
        except Exception:  # noqa: BLE001
            v = m.group(1).replace("\\n", "\n")
        if key == "judgment":
            key = "judgement"
        if key not in out:
            out[key] = v
    return out


_MISS = object()
_KNOWN_CHANGE_KEYS = {
    "what", "action", "id", "操作", "动作", "改哪", "target",
    "why", "reason", "依据", "原因", "because",
    "how", "params", "args", "parameters", "参数", "怎么改",
}


class _LenientParser:
    """宽容 JSON 解析器：容忍键无引号 / 未转义引号 / 字符串内裸换行 / 嵌套 JSON 文本 / 尾逗号 / 截断。

    只在严格 json 解析失败后兜底——标准格式仍是标准格式，小失误由程序修补，不让模型把注意力耗在格式上。
    """

    def __init__(self, text):
        self.s = str(text or "")[:200000]
        self.n = len(self.s)
        self.i = 0
        self.ctx = []
        self.ops = 0
        self.max_ops = 5 * self.n + 10000

    def _skip(self):
        while self.i < self.n and self.s[self.i] in " \t\r\n\ufeff":
            self.i += 1

    def parse(self):
        s = self.s
        start = s.find("{")
        if start < 0:
            start = s.find("[")
        if start < 0:
            return None
        self.i = start
        v = self._value()
        if isinstance(v, (dict, list)):
            return v
        return None

    def _value(self):
        self._skip()
        self.ops += 1
        if self.ops > self.max_ops:
            self.i = self.n
            return _MISS
        if self.i >= self.n:
            return _MISS
        ch = self.s[self.i]
        if ch == "{":
            return self._obj()
        if ch == "[":
            return self._arr()
        if ch in "\"'":
            return self._string(ch)
        return self._bare()

    def _bare(self):
        start = self.i
        while self.i < self.n and self.s[self.i] not in ",}]\n\r":
            self.i += 1
        tok = self.s[start:self.i].strip()
        if not tok:
            return _MISS
        low = tok.lower()
        if low == "true":
            return True
        if low == "false":
            return False
        if low in ("null", "none", "nil"):
            return None
        try:
            return int(tok)
        except Exception:  # noqa: BLE001
            try:
                return float(tok)
            except Exception:  # noqa: BLE001
                return tok.strip("\"'")

    def _key(self):
        self._skip()
        if self.i >= self.n:
            return ""
        if self.s[self.i] == '"':
            return str(self._string('"', key=True)).strip()
        if self.s[self.i] == "'":
            return str(self._string("'", key=True)).strip()
        start = self.i
        while self.i < self.n and self.s[self.i] not in ":：=":
            if self.s[self.i] in ",}\n":
                break
            self.i += 1
        return self.s[start:self.i].strip().strip("\"'")

    def _expect_colon(self):
        self._skip()
        if self.i < self.n and self.s[self.i] in ":：=":
            self.i += 1
            return True
        return False

    def _obj(self):
        self.i += 1
        self.ctx.append("obj")
        out = {}
        try:
            while self.i < self.n:
                self._skip()
                if self.i >= self.n:
                    break
                ch = self.s[self.i]
                if ch == "}":
                    self.i += 1
                    break
                if ch in ",;":
                    self.i += 1
                    continue
                k = self._key()
                if not k:
                    self.i += 1
                    continue
                if not self._expect_colon():
                    if self.i < self.n and self.s[self.i] in ",\n}":
                        continue
                    self.i += 1
                    continue
                before = self.i
                v = self._value()
                if v is not _MISS:
                    out[k] = v
                elif self.i <= before:
                    self.i += 1
                self._skip()
                if self.i < self.n and self.s[self.i] in ",;":
                    self.i += 1
        finally:
            self.ctx.pop()
        return out

    def _arr(self):
        self.i += 1
        self.ctx.append("arr")
        out = []
        try:
            while self.i < self.n:
                self._skip()
                if self.i >= self.n:
                    break
                ch = self.s[self.i]
                if ch == "]":
                    self.i += 1
                    break
                if ch in ",;":
                    self.i += 1
                    continue
                before = self.i
                v = self._value()
                if v is not _MISS:
                    out.append(v)
                elif self.i <= before:
                    self.i += 1
                self._skip()
                if self.i < self.n and self.s[self.i] in ",;":
                    self.i += 1
        finally:
            self.ctx.pop()
        return out

    def _looks_like_close(self, q):
        j = self.i + 1
        while j < self.n and self.s[j] in " \t\r\n":
            j += 1
        if j >= self.n:
            return True
        nxt = self.s[j]
        if self.ctx and self.ctx[-1] == "arr":
            return nxt in ",]}"
        if nxt in "}]":
            return True
        if nxt not in ",;":
            return False
        k = j + 1
        while k < self.n and self.s[k] in " \t\r\n":
            k += 1
        if k >= self.n or self.s[k] in "}]":
            return True
        return bool(re.match(r'["\']?[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff .\-]{0,48}["\']?\s*[:：]', self.s[k:]))

    def _string(self, q, key=False):
        self.i += 1
        out = []
        depth = 0
        while self.i < self.n:
            ch = self.s[self.i]
            if ch == "\\":
                if self.i + 1 < self.n:
                    nxt = self.s[self.i + 1]
                    if nxt == "n":
                        out.append("\n")
                    elif nxt == "t":
                        out.append("\t")
                    elif nxt == "r":
                        out.append("\r")
                    elif nxt == "u" and self.i + 6 <= self.n:
                        try:
                            out.append(chr(int(self.s[self.i + 2:self.i + 6], 16)))
                            self.i += 6
                            continue
                        except Exception:  # noqa: BLE001
                            out.append(nxt)
                    else:
                        out.append(nxt)
                    self.i += 2
                    continue
                self.i += 1
                continue
            if ch == q:
                if key or depth <= 0:
                    if key or self._looks_like_close(q):
                        self.i += 1
                        return "".join(out)
                out.append(ch)
                self.i += 1
                continue
            if ch in "{[":
                depth += 1
                out.append(ch)
                self.i += 1
                continue
            if ch in "}]":
                if depth > 0:
                    depth -= 1
                out.append(ch)
                self.i += 1
                continue
            out.append(ch)
            self.i += 1
        return "".join(out)


def loads_lenient(text):
    """宽容加载任意 JSON 近似文本（dict/list）。严格 JSON 优先，失败才走修复式扫描。"""
    s = _strip_fence(str(text or ""))
    if not s:
        return None
    try:
        v = json.loads(s)
        if isinstance(v, (dict, list)):
            return v
    except Exception:  # noqa: BLE001
        pass
    try:
        return _LenientParser(s).parse()
    except Exception:  # noqa: BLE001
        return None


def tolerant_parse(text):
    """解析模型输出。最终失败 → 原文当判断（不判唤醒失败）。"""
    text = text or ""
    raw = _loads_candidates(text)
    if raw is None:
        v = loads_lenient(text)
        if isinstance(v, dict):
            raw = v
    if raw is None:
        ex = _extract_fields(text)
        body = {
            "need": ex.get("need", "stop"), "read": [], "changes": [],
            "judgement": ex.get("judgement") or "",
            "lesson": ex.get("lesson", ""), "todo": ex.get("todo", ""),
            "answer": ex.get("answer", ""), "risk_suggest": "",
        }
        out = normalise(body)
        if not out.get("judgement"):
            out["judgement"] = text.strip()[:800]
        out["fallback"] = True
        return out
    out = normalise(raw)
    return out
