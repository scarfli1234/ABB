"""「手」插件注册表：内核只负责循环与记忆，不感知具体场景；动作按插件注册。

每个动作声明：id / label / hand / kind(read|write) / risk(预设) / min_scope / desc / params。
- 读动作：run(ctx, args) -> 文本
- 写动作：preview(ctx, args) -> (影响面与预案文本, 回滚预案文本)；run(ctx, args) -> 文本（仅审批通过后由审批流调用）
可选 risk_fn(ctx, args) 覆盖预设风险（只允许在该动作预定的风险档内上浮，如 ssh.exec 按命令分级）。
"""
import importlib
import os

_ACTIONS = {}
_ALIAS = {}
_LOAD_ERRORS = {}
_DISCOVER_CACHE = None
_LOADED = False

SCOPE_RANK = {"self": 0, "dept": 1, "all": 2}
HANDS = ("status", "logs", "procs", "netdiag", "netwatch", "alerts", "approvals", "ssh_exec",
         "pages", "files", "host", "selfmem", "signals_ctl", "selfaudit",
         "websearch", "tools", "grouppage", "limits", "mcp", "pc", "pref", "remind", "deliver", "federation", "skills", "habit", "updates", "textfind", "selfcfg")


def as_dict(args):
    """把手参数统一成 dict（None/字符串/JSON/自然语言都能吃）。各手模块直接调它，别各写一份 _d。"""
    from .util import parse_args
    return parse_args(args) if args is not None else {}


def user_of(ctx):
    """从 ctx 里取当前用户（dict）。各手模块直接调它，别各写一份 _user。"""
    u = (ctx or {}).get("user") or {}
    return u if isinstance(u, dict) else {}


def require_admin(ctx, what="执行此操作"):
    """仅管理员（scope=all）可用；否则抛 HandError。各手模块直接调它，别各写一份 _require_admin。"""
    from .util import HandError
    u = user_of(ctx)
    if str(u.get("scope") or (ctx or {}).get("scope") or "self") != "all":
        raise HandError(f"仅管理员（数据范围 scope=all）可{what}")


def _norm(s):
    s = str(s or "").strip().lower()
    s = s.replace("－", "-").replace("：", ":").replace(" ", "")
    s = s.replace("-", ".").replace("_", ".")
    return s


def register_action(meta):
    # 程序硬红线：外部业务系统动作只允许只读，注册阶段即拒绝任何写动作（不受 dev_no_approval 影响）
    # 唯一窄例外：库更新（病毒库/漏洞库/特征库）由用户显式授权，仅 external_write_allow == "lib_update" 且 id 为 sec.library_update
    if meta.get("external") and meta.get("kind") != "read":
        if not (meta.get("external_write_allow") == "lib_update" and meta.get("id") == "sec.library_update"):
            raise ValueError(f"外部系统动作 {meta.get('id')} 只允许只读，程序拒绝注册写动作")
    aid = meta["id"]
    _ACTIONS[aid] = meta
    for a in [aid, meta.get("label", "")] + list(meta.get("aliases") or []):
        if a:
            _ALIAS[_norm(a)] = aid
            _ALIAS[str(a).strip().lower()] = aid


def _discover(force=False):
    """自动发现 hands/ 下所有子模块（新模块 = 放一个文件即可，无需改 HANDS）。

    保留 HANDS 里的顺序优先（向后兼容）；目录里新增的 .py 自动追加在后。
    跳过以下划线开头的（__init__/私有工具）和 util（工具模块，靠别人 import）。
    结果有缓存：热插拔新模块后调用 _discover(force=True) 或 hands.reload() 刷新。
    """
    global _DISCOVER_CACHE
    if _DISCOVER_CACHE is not None and not force:
        return list(_DISCOVER_CACHE)
    names = list(HANDS)
    try:
        d = os.path.dirname(os.path.abspath(__file__))
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".py") or fn.startswith("_") or fn == "util.py":
                continue
            name = fn[:-3]
            if name not in names:
                names.append(name)
    except Exception:  # noqa: BLE001
        pass
    _DISCOVER_CACHE = list(names)
    return names


def reload(clear=False):
    """热插拔支持：清掉发现缓存（clear=True 时同时清空已注册动作再重载）。"""
    global _LOADED, _DISCOVER_CACHE
    _DISCOVER_CACHE = None
    if clear:
        _ACTIONS.clear()
        _ALIAS.clear()
        _LOAD_ERRORS.clear()
        _LOADED = False
    load_all()


def load_all():
    global _LOADED
    if _LOADED:
        return
    for name in _discover():
        try:
            importlib.import_module(f"{__name__}.{name}")
        except Exception as e:  # noqa: BLE001
            # 单个手模块加载失败不拖垮整个注册表（记录但继续加载其余）
            import sys
            _LOAD_ERRORS[name] = f"{type(e).__name__}: {e}"
            sys.stderr.write(f"[hands] 跳过加载失败的模块 {name}: {e}\n")
    _LOADED = True


def resolve(action_id):
    load_all()
    if not action_id:
        return None
    key = str(action_id).strip()
    if key in _ACTIONS:
        return _ACTIONS[key]
    if _norm(key) in _ALIAS:
        return _ACTIONS.get(_ALIAS[_norm(key)])
    if key.lower() in _ALIAS:
        return _ACTIONS.get(_ALIAS[key.lower()])
    # 模型可能写成 "动作：status.snapshot（说明）"
    for a in sorted(_ACTIONS, key=len, reverse=True):
        if a in key or key in a:
            return _ACTIONS[a]
    for alias, aid in _ALIAS.items():
        if len(alias) >= 3 and alias in _norm(key):
            return _ACTIONS.get(aid)
    return None


def catalog(scope, user=None):
    load_all()
    rank = SCOPE_RANK.get(scope, 0)
    admin = user is not None and str((user or {}).get("scope") or "") == "all"
    out = []
    for aid, a in _ACTIONS.items():
        if SCOPE_RANK.get(a.get("min_scope", "dept"), 1) > rank:
            continue
        if a.get("admin_only") and user is not None and not admin:
            continue
        if a.get("external") and a.get("kind") != "read":
            continue
        out.append({
                "id": aid, "label": a.get("label", ""), "kind": a.get("kind", "read"),
                "risk": a.get("risk", "low"), "min_scope": a.get("min_scope", "dept"),
                "desc": a.get("desc", ""), "params": a.get("params", ""),
            })
    order = {"read": 0, "write": 1}
    out.sort(key=lambda x: (order.get(x["kind"], 0), SCOPE_RANK.get(x["min_scope"], 1), x["id"]))
    return out


def allowed(meta, scope):
    return SCOPE_RANK.get(meta.get("min_scope", "dept"), 1) <= SCOPE_RANK.get(scope, 0)
