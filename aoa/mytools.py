"""我的工具（可执行）：把员工反复要办的事沉淀成工具，下次直接执行、不重复推理。

存在既有 tools 表（owner=归属账号，spec 里带 "agent_tool": true + "run" 定义），
所以天然沿用「归属账号 / 可继承 / 可共享」的模型；这里只加「能执行」的部分。

run 三种模式（都尽量不耗模型算力）：
- calc   表单计算器：fields 输入 + formula 公式（+ - * / % ( ) 数字 字段名 round/min/max/abs/ceil/floor），
         0 算力，前后端同一个语义（后端用 ast 白名单求值，不用 eval）。
- action 一键查询/执行：绑定一个**只读动作 id**（如 approvals.list / yzj.approvals / page.get），
         params 里可用 "{{field}}" 引用输入项；每次执行前按调用人权限校验（admin_only 动作绑不上），0 算力。
- guide  固定做法/模板：存 steps（怎么做）+ example（怎么问）；AOA 照这个回答，员工也可点一下把它发到输入框。

命名：kind 存 calc/action/guide；spec:
  {"agent_tool": true, "desc": "给员工看的一句话说明", "tags": "报销,请假", "run": {...}, "calls": 0}
"""
import ast
import datetime as dt
import json
import math
import re

from . import store

MODES = ("calc", "action", "guide")
_MODE_ALIAS = {
    "calc": "calc", "计算": "calc", "计算器": "calc", "公式": "calc", "formula": "calc", "calculator": "calc",
    "action": "action", "动作": "action", "查询": "action", "一键": "action", "query": "action",
    "guide": "guide", "流程": "guide", "说明": "guide", "模板": "guide", "steps": "guide", "howto": "guide", "怎么用": "guide",
}
FIELD_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,23}$")
MAX_FIELDS = 12
MAX_NAME = 20
MAX_DESC = 120

_FUNCS = {
    "round": lambda *a: round(float(a[0]), int(a[1]) if len(a) > 1 else 0),
    "min": lambda *a: min(float(x) for x in a),
    "max": lambda *a: max(float(x) for x in a),
    "abs": lambda *a: abs(float(a[0])),
    "ceil": lambda *a: math.ceil(float(a[0])),
    "floor": lambda *a: math.floor(float(a[0])),
}


# ------------------------------------------------------------------ 清洗

def _one(v, limit):
    return " ".join(str(v if v is not None else "").split())[:limit]


def _txt(v, limit):
    t = str(v if v is not None else "").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(x.rstrip() for x in t.split("\n")).strip()[:limit]


def _num(v, default=0.0):
    if v is None or v == "":
        return default
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    try:
        x = float(str(v).replace(",", "").replace("，", "").strip())
        return x if math.isfinite(x) else default
    except Exception:  # noqa: BLE001
        return default


def norm_fields(raw):
    out, used = [], set()
    for i, f in enumerate((raw or [])[:MAX_FIELDS] if isinstance(raw, (list, tuple)) else []):
        if not isinstance(f, dict):
            continue
        key = str(f.get("key") or "").strip()
        if not FIELD_KEY_RE.match(key):
            key = "v%d" % (i + 1)
            while key in used:
                key = key + "x"
        if key in used:
            continue
        used.add(key)
        out.append({"key": key, "label": _one(f.get("label"), 30) or key,
                    "default": _one(f.get("default"), 24), "unit": _one(f.get("unit"), 8)})
    return out


def eval_formula(expr, variables):
    """安全求值（ast 白名单，无 eval）：数字、字段名、+ - * / % ( )、round/min/max/abs/ceil/floor。"""
    src = str(expr or "").strip()
    if not src:
        raise ValueError("公式为空")
    if len(src) > 300:
        raise ValueError("公式过长")
    try:
        tree = ast.parse(src, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"公式语法错误：{e.msg}") from None

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError("公式里只能有数字")
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in variables:
                raise ValueError(f"未知变量 {node.id}")
            return _num(variables.get(node.id))
        if isinstance(node, ast.UnaryOp):
            v = ev(node.operand)
            if isinstance(node.op, ast.USub):
                return -v
            if isinstance(node.op, ast.UAdd):
                return v
            raise ValueError("公式里有不支持的运算")
        if isinstance(node, ast.BinOp):
            a, b = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.Div):
                return 0.0 if b == 0 else a / b
            if isinstance(node.op, ast.Mod):
                return 0.0 if b == 0 else a % b
            raise ValueError("公式里有不支持的运算")
        if isinstance(node, ast.Call):
            if node.keywords or not isinstance(node.func, ast.Name):
                raise ValueError("不支持的函数调用")
            fn = _FUNCS.get(node.func.id.lower())
            if not fn:
                raise ValueError(f"不支持的函数 {node.func.id}（可用 round/min/max/abs/ceil/floor）")
            args = [ev(a) for a in node.args]
            if not args:
                raise ValueError("函数缺参数")
            try:
                return float(fn(*args))
            except Exception:  # noqa: BLE001
                raise ValueError("函数参数不合法") from None
        raise ValueError("公式里有不支持的写法")

    val = ev(tree)
    if not math.isfinite(val):
        raise ValueError("计算结果不是有效数字")
    return val


def fmt_num(v):
    try:
        x = float(v)
    except Exception:  # noqa: BLE001
        return str(v)
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return ("%.4f" % x).rstrip("0").rstrip(".")


def norm_run(raw, for_make=True):
    """清洗可执行定义；不合规抛 ValueError（文案给模型看，便于它改）。"""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:  # noqa: BLE001
            raise ValueError('run 必须是对象，如 {"mode":"calc","fields":[...],"formula":"days*8"}') from None
    if not isinstance(raw, dict):
        raise ValueError('run 必须是对象，如 {"mode":"calc","fields":[...],"formula":"..."}')
    mode = str(raw.get("mode") or raw.get("type") or "").strip().lower()
    mode = _MODE_ALIAS.get(mode, mode)
    if mode not in MODES:
        raise ValueError('run.mode 只能是 calc（计算器）/ action（一键查询）/ guide（做法说明）')
    out = {"mode": mode}
    if mode == "calc":
        fields = norm_fields(raw.get("fields"))
        if not fields:
            raise ValueError('calc 需要 fields（输入项），如 [{"key":"days","label":"天数"},{"key":"hours","label":"每天工时","default":"8"}]')
        formula = _one(raw.get("formula"), 300)
        if not formula:
            raise ValueError('calc 需要 formula（公式），如 "days * hours / 8"')
        sample = {}
        for f in fields:
            if str(f.get("default") or "").strip() != "":
                try:
                    sample[f["key"]] = float(f["default"])
                    continue
                except Exception:  # noqa: BLE001
                    pass
            sample[f["key"]] = 1
        try:
            eval_formula(formula, sample)
        except ValueError as e:
            raise ValueError(f"公式有问题：{e}") from None
        out["fields"] = fields
        out["formula"] = formula
        out["result_label"] = _one(raw.get("result_label"), 24) or "结果"
        out["result_unit"] = _one(raw.get("result_unit"), 12)
        if raw.get("desc"):
            out["desc"] = _txt(raw.get("desc"), MAX_DESC)
    elif mode == "action":
        aid = _one(raw.get("action") or raw.get("action_id"), 40)
        if not aid:
            raise ValueError('action 需要 action（绑定一个只读动作 id，如 "approvals.list"）')
        params = raw.get("params") or {}
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except Exception:  # noqa: BLE001
                raise ValueError("run.params 必须是对象（可用 {{字段key}} 引用输入）") from None
        if not isinstance(params, dict):
            raise ValueError("run.params 必须是对象")
        fields = norm_fields(raw.get("fields"))
        if not fields:
            # action 类型没单独列 fields 时，从 params 里抽取 {{key}}
            keys = []
            for v in params.values():
                for k in re.findall(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}", str(v)):
                    if k not in keys:
                        keys.append(k)
            fields = [{"key": k, "label": k, "default": "", "unit": ""} for k in keys[:MAX_FIELDS]]
        out["action"] = aid
        out["params"] = params
        out["fields"] = fields
    else:  # guide
        steps = _txt(raw.get("steps") or raw.get("text") or raw.get("how"), 4000)
        if not steps:
            raise ValueError("guide 需要 steps（怎么做/注意事项）")
        out["steps"] = steps
        out["example"] = _one(raw.get("example"), 200)
        out["tags"] = _one(raw.get("tags"), 80)
    return out


def _norm_row(t):
    """把 tools 表一行变成一个可执行工具对象；非可执行工具返回 None。"""
    if not t:
        return None
    spec = t.get("spec") or {}
    if not isinstance(spec, dict) or not spec.get("agent_tool"):
        return None
    run = spec.get("run")
    try:
        run = norm_run(run)
    except ValueError:
        return None
    mode = run["mode"]
    out = {"id": int(t["id"]), "owner": t.get("owner") or "", "name": t.get("name") or "",
           "kind": mode, "mode": mode, "desc": _one(spec.get("desc"), MAX_DESC),
           "tags": _one(spec.get("tags"), 80), "run": run, "calls": int(spec.get("calls") or 0),
           "created_ts": t.get("created_ts") or "", "updated_ts": t.get("updated_ts") or ""}
    if mode == "guide":
        out["tags"] = out["tags"] or run.get("tags") or ""
    return out


# ------------------------------------------------------------------ 读写

def list_own(username):
    u = (username or "").strip().lower()
    if not u:
        return []
    out = []
    for t in store.tool_rows("owner=?", (u,)):
        if str(t.get("status") or "active") in ("deleted", "inherited"):
            continue
        x = _norm_row(t)
        if x:
            out.append(x)
    out.sort(key=lambda x: x["id"])
    return out


def _find_own(username, ref):
    u = (username or "").strip().lower()
    ref_s = str(ref if ref is not None else "").strip().lstrip("#")
    rows = list_own(u)
    if not ref_s:
        return None
    if ref_s.isdigit():
        for x in rows:
            if x["id"] == int(ref_s):
                return x
        return None
    low = ref_s.lower()
    for x in rows:
        if x["name"].lower() == low:
            return x
    for x in rows:
        if low and (low in x["name"].lower() or x["name"].lower() in low):
            return x
    return None


def make(user, name, desc="", run=None, tags=""):
    """创建/更新一个可执行工具（只能归到自己名下）；同名则更新，"保留 id"。返回 (tool, created)。"""
    u = str((user or {}).get("username") or "").strip().lower()
    if not u:
        raise PermissionError("无法确定当前账号")
    nm = _one(name, MAX_NAME)
    if not nm:
        raise ValueError("工具名不能为空（1~20 字，如「请假天数估算」）")
    r = norm_run(run)
    if r["mode"] == "action":
        # 建的时候就校验：只读、且调用人有权用；避免造出跑不动的工具
        from . import hands as _hands
        act = _hands.resolve(r["action"])
        if not act:
            raise ValueError(f"动作不存在：{r['action']}（要绑定只读动作 id，如 approvals.list / yzj.approvals / page.get）")
        if str(act.get("kind") or "") != "read":
            raise ValueError(f"工具只能绑定只读动作（{act['id']} 是写动作）")
        scope = str((user or {}).get("scope") or "self")
        if act["id"] not in {a["id"] for a in _hands.catalog(scope, user)}:
            raise ValueError(f"你当前账号无权使用这个动作：{act['id']}（只能绑定你动作目录里的只读动作）")
        r["action"] = act["id"]
    ds = _txt(desc, MAX_DESC)
    tg = _one(tags, 80)
    spec = {"agent_tool": True, "desc": ds, "tags": tg, "run": r, "calls": 0}
    rows = store.tool_rows("owner=?", (u,))
    hit = None
    for t in rows:
        if str(t.get("status") or "active") in ("deleted", "inherited"):
            continue
        if (t.get("name") or "") == nm and isinstance(t.get("spec"), dict) and t["spec"].get("agent_tool"):
            hit = t
            break
    if hit:
        old = hit["spec"] or {}
        spec["calls"] = int(old.get("calls") or 0)
        store.tool_update(hit["id"], kind=r["mode"], spec=spec)
        return _norm_row(store.tool_rows("id=?", (hit["id"],))[0]), False
    nid = store.tool_add(u, nm, r["mode"], spec, source="对话里沉淀的工具")
    return _norm_row(store.tool_rows("id=?", (nid,))[0]), True


def remove(user, ref):
    u = str((user or {}).get("username") or "").strip().lower()
    x = _find_own(u, ref)
    if not x:
        raise LookupError(f"你名下没有这个工具：{ref}（用 tool.list 看我的工具）")
    store.tool_update(x["id"], status="deleted")
    return x


def _fill_params(params, inputs):
    """把 params 里的 "{{key}}" 用输入值替换（整串就是 {{key}} 时保留类型：数字转数字）。"""
    def sub(v):
        if not isinstance(v, str):
            return v
        m = re.fullmatch(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}", v.strip())
        if m:
            k = m.group(1)
            val = inputs.get(k)
            if isinstance(val, str):
                s = val.strip()
                try:
                    return float(s) if s and re.fullmatch(r"-?\d+(\.\d+)?", s) else val
                except Exception:  # noqa: BLE001
                    return val
            return val
        return re.sub(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}",
                      lambda mm: str(inputs.get(mm.group(1), "")), v)
    out = {}
    for k, v in (params or {}).items():
        if isinstance(v, dict):
            out[k] = _fill_params(v, inputs)
        elif isinstance(v, list):
            out[k] = [sub(i) for i in v]
        else:
            out[k] = sub(v)
    return out


def run_tool(user, ref, inputs=None):
    """执行某个工具（只能执行自己名下的）。返回 {ok, mode, text, ...} 或抛异常。"""
    u = str((user or {}).get("username") or "").strip().lower()
    if not u:
        raise PermissionError("无法确定当前账号")
    if not isinstance(inputs, dict):
        inputs = {}
    x = _find_own(u, ref)
    if not x:
        raise LookupError(f"你名下没有这个工具：{ref}（用 tool.list 看我的工具；或让 AOA 用 tool.make 做一个）")
    r = x["run"]
    mode = r["mode"]
    if mode == "calc":
        vals = {}
        for f in r.get("fields") or []:
            raw = inputs.get(f["key"], None)
            if raw is None or str(raw).strip() == "":
                raw = f.get("default")
            vals[f["key"]] = _num(raw, 0.0)
        try:
            res = eval_formula(r["formula"], vals)
        except ValueError as e:
            return {"ok": False, "mode": "calc", "tool": x["name"], "error": str(e)}
        unit = r.get("result_unit") or ""
        text = f"{r.get('result_label') or '结果'}：{fmt_num(res)}{(' ' + unit) if unit else ''}"
        _bump(x)
        return {"ok": True, "mode": "calc", "tool": x["name"], "result": res,
                "result_label": r.get("result_label") or "结果", "result_unit": unit,
                "inputs": vals, "text": text}
    if mode == "action":
        return run_bound_action(user, x, r, inputs)
    # guide
    _bump(x)
    lines = [f"「{x['name']}」的做法：", r.get("steps") or ""]
    if r.get("example"):
        lines.append(f"可以这样说：{r['example']}")
    return {"ok": True, "mode": "guide", "tool": x["name"], "steps": r.get("steps") or "",
            "example": r.get("example") or "", "text": "\n".join(lines)}


def _bump(x):
    try:
        rows = store.tool_rows("id=?", (x["id"],))
        if rows:
            sp = dict(rows[0].get("spec") or {})
            sp["calls"] = int(sp.get("calls") or 0) + 1
            store.tool_update(x["id"], spec=sp)
    except Exception:  # noqa: BLE001
        pass


def run_bound_action(user, x, r, inputs):
    from . import hands
    aid = r.get("action")
    act = hands.resolve(aid) if aid else None
    if not act:
        return {"ok": False, "mode": "action", "tool": x["name"],
                "error": f"工具「{x['name']}」绑定的动作不存在：{aid}"}
    if str(act.get("kind") or "") != "read":
        return {"ok": False, "mode": "action", "tool": x["name"],
                "error": f"工具只能绑定只读动作（{aid} 不是只读的）"}
    scope = str((user or {}).get("scope") or "self")
    allowed = {a["id"] for a in hands.catalog(scope, user)}
    if act["id"] not in allowed:
        return {"ok": False, "mode": "action", "tool": x["name"],
                "error": f"你当前账号无权使用这个工具绑定的动作：{act['id']}"}
    params = _fill_params(r.get("params") or {}, inputs or {})
    ctx = {"user": user or {}, "page": "personal"}
    try:
        out = act["run"](ctx, params)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "mode": "action", "tool": x["name"], "error": str(e)[:300]}
    _bump(x)
    return {"ok": True, "mode": "action", "tool": x["name"], "action": act["id"],
            "params": params, "text": str(out if out is not None else "")[:4000]}


def run_for_user(user, ref, inputs=None):
    """统一入口（动作层 / HTTP 都用它）：执行自己名下的工具。"""
    return run_tool(user, ref, inputs)


def prompt_text(user, limit=8):
    """给模型看的「我的工具」清单（员工/管理员都按自己名下）；没有则返回空串。"""
    rows = list_own((user or {}).get("username"))
    if not rows:
        return ""
    lines = ["【我的工具（之前沉淀下来的；可直接用 tool.run 执行，快、不耗算力）】"]
    for x in rows[:limit]:
        r = x["run"]
        if r["mode"] == "calc":
            ins = "、".join(f"{f['key']}({f['label']}{('/' + f['unit']) if f.get('unit') else ''}"
                           f"{('，默认 ' + f['default']) if f.get('default') else ''})"
                           for f in r.get("fields") or [])
            lines.append(f"- #{x['id']} {x['name']} [计算] 输入：{ins}｜公式：{r.get('formula')}｜{x['desc']}")
        elif r["mode"] == "action":
            ins = "、".join(f"{f['key']}({f['label']})" for f in r.get("fields") or []) or "无"
            lines.append(f"- #{x['id']} {x['name']} [一键查询→{r.get('action')}] 输入：{ins}｜{x['desc']}")
        else:
            lines.append(f"- #{x['id']} {x['name']} [做法说明] {x['desc']}（示例：{r.get('example') or '—'}）")
    if len(rows) > limit:
        lines.append(f"（还有 {len(rows) - limit} 个，用 tool.list 看全部）")
    lines.append("员工问的事如果匹配上面的工具：直接 tool.run {id 或 名称, inputs:{...}} 拿结果回答，不要重新推一遍流程。")
    return "\n".join(lines)
