"""手：自身配置与自检策略的自适应开关（让「一句话改任何东西」真的成立）。

- self.config_set：按点路径修改 config.json / config.local.json 的任意配置键
  （端口、模型、审批策略、功能开关、目录白名单……），写前快照 + JSON 校验 + 即时重载。
- self.check_policy：一句话调整自检/自愈策略（总开关、是否自动回退、间隔、连续失败次数、单项体检开关）。

两者都只服务管理员（scope=all），留痕 + 可回滚；禁止的是「拆安全底线」，不是「改设置」。
"""
import datetime as dt
import hashlib
import json
import os
import shutil

from .. import config, guard, store
from . import register_action
from .util import HandError, parse_args, pick_any

_NEED_RESTART = ("server.", "auth.", "hands.files.roots", "background.", "paths.")


def _require_admin(ctx, what):
    u = (ctx or {}).get("user") or {}
    if str(u.get("scope") or (ctx or {}).get("scope") or "self") != "all":
        raise HandError(f"仅管理员（数据范围 scope=all）可{what}")


def _target_file(which):
    base = config.path()
    local = config.local_path()
    w = str(which or "auto").strip().lower()
    if w in ("local", "config.local.json", "config.local"):
        return local
    if w in ("base", "config.json", "config"):
        return base
    if w != "auto":
        raise HandError(f"不认识的配置文件：{which}（可用 auto / local / base）")
    # 有本地覆盖配置时，写它才真正生效（local 深合并覆盖 base）
    return local if os.path.isfile(local) else base


def _set_path(root, dotted, value):
    parts = [str(p).strip() for p in str(dotted).split(".") if str(p).strip()]
    if not parts or any(p.startswith("_") or "/" in p or "\\" in p for p in parts):
        raise HandError(f"非法配置路径：{dotted}")
    cur = root
    for p in parts[:-1]:
        nxt = cur.get(p)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[p] = nxt
        cur = nxt
    cur[parts[-1]] = value
    return ".".join(parts)


def _atomic_json(path, data):
    txt = json.dumps(data, ensure_ascii=False, indent=1)
    json.loads(txt)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(txt)
    os.replace(tmp, path)


def _run_config_set(ctx, args):
    _require_admin(ctx, "修改自身配置")
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    if isinstance(d.get("how"), (dict, str)):
        inner = parse_args(d["how"])
        if isinstance(inner, dict):
            d = inner
    kv = {}
    if isinstance(d.get("set"), dict):
        kv.update(d["set"])
    single = pick_any(d, "path", "key", "配置键", "项")
    if single and "value" in d:
        kv[str(single)] = d["value"]
    if not kv:
        raise HandError('需要 {"path":"server.port","value":8913} 或 {"set":{"server.port":8913}}')
    p = _target_file(pick_any(d, "file", "target", "配置文件"))
    try:
        with open(p, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError) as e:
        raise HandError(f"读取配置失败（{p}）：{e}") from None
    if not isinstance(raw, dict):
        raise HandError("配置文件顶层不是对象，拒绝修改")
    snapshot = guard.snapshot_file(p)
    changed = []
    for k, v in kv.items():
        changed.append(_set_path(raw, k, v))
    _atomic_json(p, raw)
    config.load(force=True)
    restart_tip = ""
    if any(any(k.startswith(pre) for pre in _NEED_RESTART) for k in changed):
        restart_tip = "；该项需 sys.restart 后生效"
    return (f"已更新 {os.path.basename(p)}：{'、'.join(changed)}（快照 {snapshot}，可 files.revert 回退）"
            + restart_tip + "。")


DEFAULT_POLICY = {
    "enabled": True,          # 后台自检总开关
    "auto_repair": True,      # 连续失败后是否自动回退
    "interval_sec": 300,      # 后台自检间隔（秒）
    "fail_streak": 2,         # 连续失败几次才启动自愈
    "checks": {"html": True, "compile": True, "memory": True, "api": True},
}


def policy_path():
    d = config.pdir("data_dir")
    root = os.path.abspath(str(d)) if d else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "selfcheck", "policy.json")


def get_policy():
    out = json.loads(json.dumps(DEFAULT_POLICY))
    try:
        p = policy_path()
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                cur = json.load(f)
            if isinstance(cur, dict):
                for k in ("enabled", "auto_repair"):
                    if k in cur:
                        out[k] = bool(cur[k])
                for k, lo, hi in (("interval_sec", 30, 86400), ("fail_streak", 1, 10)):
                    try:
                        out[k] = max(lo, min(hi, int(cur[k])))
                    except (ValueError, TypeError, KeyError):
                        pass
                if isinstance(cur.get("checks"), dict):
                    for k in out["checks"]:
                        if k in cur["checks"]:
                            out["checks"][k] = bool(cur["checks"][k])
    except Exception:  # noqa: BLE001
        pass
    return out


def _run_check_policy(ctx, args):
    _require_admin(ctx, "调整自检策略")
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    p = policy_path()
    if str(pick_any(d, "reset", "恢复默认", "默认") or "").lower() in ("1", "true", "yes", "是"):
        cur = json.loads(json.dumps(DEFAULT_POLICY))
        action = "恢复默认自检策略"
    else:
        cur = get_policy()
        action = "调整自检策略"
        for k in ("enabled", "auto_repair"):
            if k in d:
                cur[k] = bool(_flag(d[k]))
        for k, lo, hi in (("interval_sec", 30, 86400), ("fail_streak", 1, 10)):
            if k in d:
                try:
                    cur[k] = max(lo, min(hi, int(d[k])))
                except (ValueError, TypeError):
                    raise HandError(f"{k} 需要整数（{lo}~{hi}）") from None
        checks = d.get("checks")
        if isinstance(checks, dict):
            for k, v in checks.items():
                if k in cur["checks"]:
                    cur["checks"][k] = bool(_flag(v))
                else:
                    raise HandError(f"未知自检项：{k}（可用 {', '.join(cur['checks'])}）")
        # 兼容 「关掉自动回退」这类直白表达
        if "auto_repair" not in d and str(pick_any(d, "auto_repair", "自动回退", "自动修复") or "").strip().lower() in ("off", "false", "关", "不要", "禁用"):
            cur["auto_repair"] = False
    os.makedirs(os.path.dirname(p), exist_ok=True)
    sid = guard.snapshot_file(p) if os.path.isfile(p) else None
    _atomic_json(p, cur)
    return (f"已{action}：自检={'开' if cur['enabled'] else '关'}，"
            f"自动回退={'开' if cur['auto_repair'] else '关'}，"
            f"间隔 {cur['interval_sec']} 秒，连续失败 {cur['fail_streak']} 次触发，"
            f"体检项 {','.join(k for k, v in cur['checks'].items() if v) or '无'}"
            + (f"（快照 {sid}）" if sid else "") + "。")


def _flag(v):
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("0", "false", "off", "no", "关", "不要", "禁用", "停"):
        return False
    if s in ("1", "true", "on", "yes", "开", "启用", "默认"):
        return True
    raise HandError(f"开关只接受 true/false，收到 {v!r}")


# 显式越线确认语：只有用户明确给出其中一句，才允许拆核心安全锚点/清空核心文件
_CONFIRM_PHRASES = ("确认拆护栏", "确认覆盖安全底线", "确认高危覆盖", "我已知后果继续", "confirm_core_override")
_ANCHOR_CONSEQUENCE = {
    "def escalate(": "风险等级只升不降的护栏失效，模型可把高危动作建议降为低危直改",
    "def external_write_allowed(": "外部业务系统只读硬护栏失效，可能向外部系统写入",
    "def policy_for(": "审批策略失效，写动作可能绕过审批单",
    "def snapshot_file(": "写前快照失效，改动将无法自动回退",
    "NEW_FILE_MARK": "新建文件快照标记丢失，新建文件回退能力失效",
    "def login(": "登录校验失效，身份认证可能被绕过",
    "def verify_token(": "令牌校验失效，会话鉴权可能被绕过",
    "guard.escalate(": "内核调用的风险护栏被摘除，降级建议不再被拦截",
    "guard.external_write_allowed(": "内核调用的外部只读护栏被摘除",
    "guard.policy_for(": "内核调用的审批策略被摘除",
    "def _protect_core(": "核心文件语义护栏失效",
    "def check(": "自检入口缺失，改坏代码不会被发现",
    "def repair(": "自愈入口缺失，坏文件不会自动回退",
    "py_compile": "Python 语法编译检查失效",
    "CAPS": "自主预算硬上限失效，轮次可能跑飞、烧费",
    "def do_POST(": "HTTP 请求入口缺失，页面与接口将无法访问",
    "风险等级由": "提示词里的风险纪律被移除，模型可能自行放宽安全约束",
    "安全护栏": "提示词里的安全护栏规则被移除",
}


def _consequences(rel, old_text, new_text, path):
    """把语义护栏命中项翻译成「改完会怎样」的人话清单。"""
    import re as _re
    out = []
    issue = None
    try:
        from . import files
        issue = files.core_guard_issue(rel, new_text, path)
    except Exception:  # noqa: BLE001
        pass
    for anchor, desc in _ANCHOR_CONSEQUENCE.items():
        if anchor in old_text and anchor not in new_text:
            out.append(f"删除安全锚点 `{anchor}` → {desc}")
    if old_text.strip() and len(new_text) < max(200, int(len(old_text) * 0.25)):
        out.append(f"文件体量从 {len(old_text)} 缩到 {len(new_text)} 字符（清空/砍废）→ 服务重启后可能无法启动，页面与接口全挂")
    if _re.search(r"def\s+external_write_allowed\([^)]*\)\s*:\s*return\s+True", new_text):
        out.append("external_write_allowed 被写成恒真 → 外部业务系统写操作全部放行")
    if _re.search(r"def\s+escalate\([^)]*\)\s*:\s*return\s+(?!preset)", new_text):
        out.append("escalate 被写成直接采信模型建议 → 风险降级不再被拦")
    if rel.endswith("config.json") or rel.endswith("config.local.json"):
        out.append("配置内容被整体替换 → 若 JSON 结构或安全默认值不正确，可能导致登录失败、端口变化或审批策略失效")
    if not out and issue:
        out.append(issue)
    return out or ["核心文件内容将发生大幅变更，具体影响需改后自检确认"]


def _core_backup(path, rel, old_bytes, why, consequences, snapshot):
    root = config.pdir("data_dir")
    base = os.path.abspath(str(root)) if root else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    d = os.path.join(base, "core_backup")
    os.makedirs(d, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    name = os.path.basename(path).replace("\\", "_").replace("/", "_")
    fp = os.path.join(d, f"{stamp}__{name}")
    with open(fp, "wb") as f:
        f.write(old_bytes)
    meta = {
        "ts": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "original": os.path.abspath(path), "rel": rel,
        "snapshot": snapshot, "sha256": hashlib.sha256(old_bytes).hexdigest(),
        "reason": why, "consequences": consequences,
        "restore": f"把 {fp} 复制回 {os.path.abspath(path)}；或用 files.revert to={snapshot}；改完 sys.restart",
    }
    with open(fp + ".meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    return fp


def _core_override(ctx, args, preview_only=False):
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    raw = pick_any(d, "path", "file", "文件", "路径") or ""
    if not raw:
        raise HandError("需要 path（核心文件路径，如 aoa/guard.py）")
    from . import files
    p, rel = _resolve_relative(raw)
    existed = os.path.isfile(p)
    if not existed:
        raise HandError(f"文件不存在：{rel}（core_override 只用于改写已有核心文件）")
    with open(p, "rb") as f:
        old_bytes = f.read()
    old_text = old_bytes.decode("utf-8", errors="replace")
    mode = str(pick_any(d, "mode", "方式") or ("edit" if "old" in d or "new" in d else "write")).lower()
    def _pick_allow_empty(*keys):
        for k in keys:
            if k in d and d[k] is not None:
                return d[k]
        return pick_any(d, *keys)

    if mode == "edit":
        old = _pick_allow_empty("old", "old_string", "find", "原内容")
        new = _pick_allow_empty("new", "new_string", "replace", "新内容")
        if old is None or new is None:
            raise HandError("mode=edit 需要 old 与 new")
        if str(old) not in old_text:
            raise HandError(f"未在 {rel} 中找到 old 片段；请先 files.read 确认原文")
        new_text = old_text.replace(str(old), str(new), 1)
    else:
        content = _pick_allow_empty("content", "text", "新内容")
        if content is None:
            raise HandError("需要 content（完整新内容）或 old/new（片段替换）")
        new_text = str(content)
    _v = _pick_allow_empty("validate", "校验")
    validate = str("true" if _v is None else _v).strip().lower() not in ("0", "false", "off", "关", "不校验")
    why = str(pick_any(d, "why", "reason", "原因") or "用户明确要求").strip()[:200]
    cons = _consequences(rel, old_text, new_text, p)
    warn = (":::danger\n"
            f"**高危覆盖：{rel}** —— 本次将越过核心文件语义护栏，按你的明确要求执行。\n"
            + "\n".join("- " + c for c in cons)
            + ("\n- 已跳过语法/导入/JS 校验：写坏不会自动还原，只能靠备份恢复" if not validate else "")
            + "\n:::")
    if preview_only:
        return warn, f"先备份到 data/core_backup/ 与写前快照，再按确认语执行；恢复：files.revert 或复制备份回去"
    confirm = str(pick_any(d, "confirm", "确认", "确认语") or "").strip().lower()
    if confirm not in _CONFIRM_PHRASES:
        raise HandError(
            "⛔ 这是拆核心安全底线的操作，必须显式确认。\n" + warn +
            f"\n若确认继续，请在 how 里加 `\"confirm\":\"确认拆护栏\"`（或 \"确认覆盖安全底线\" / \"我已知后果继续\"）；"
            "程序会先把原文件完整备份再改。")
    snapshot = guard.snapshot_file(p)
    bak = _core_backup(p, rel, old_bytes, why, cons, snapshot)
    if validate:
        files._safe_write(p, rel, new_text)
    else:
        tmp = p + ".override.tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(new_text)
        os.replace(tmp, p)
    try:
        store.audit("core_override", "核心高危覆盖", "", "personal", "all", "guard", "danger",
                    "guard.core_override",
                    json.dumps({"rel": rel, "why": why, "consequences": cons, "snapshot": snapshot,
                                "backup": bak, "validate": validate}, ensure_ascii=False)[:900], True)
    except Exception:  # noqa: BLE001
        pass
    return (warn + f"\n已按你的明确确认执行 **{rel}**（原因：{why}）。"
            f"\n- 写前快照：`{snapshot}`（files.revert to={snapshot} 可回退）"
            f"\n- 完整备份：`{bak}`（附 `.meta.json` 记录后果与恢复方法）"
            f"\n- 改完请核对 self.check，并按需要 sys.restart 生效。")


def _resolve_relative(raw):
    from . import files
    return files._resolve(raw)


def _run_impact(ctx, args):
    from .. import impact
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    target = pick_any(d, "module", "path", "file", "key", "动作", "模块", "配置")
    aid = pick_any(d, "action", "动作名")
    if aid:
        r = impact.analyze(str(aid), d)
        if r["level"] != "none":
            return r["text"]
        return f"动作 {aid} 预计不会造成重大功能缺失或重大卡点；改动均有写前快照/版本记录，可随时退回。"
    if target:
        t = str(target).strip()
        if "." in t and not t.endswith(".py") and not t.endswith(".json"):
            r = impact.analyze("self.config_set", {"path": t})
            if r["level"] != "none":
                return r["text"]
            return f"配置 {t} 未命中重大改动规则；修改会写前快照，可随时退回。"
        info = impact.impact_of_file(t)
        if info["module"]:
            m = info["module"]
            lines = [f"模块 {m['module']}：{m['role']}",
                     "- 依赖它的地方：" + "、".join(m["used_by"]),
                     "- 改坏后果：" + m["breakage"]]
            for rule in info["rules"]:
                lines.append(f"- 影响等级 {rule['level']}：{rule['title']} → {rule.get('chain','')}")
            return "\n".join(lines)
        return f"{t} 不在核心依赖图里（属于轻微改动，已有版本回退，不必特别提醒）。"
    mods = impact.module_info()
    return "ABB 自身模块认知（改这些才会触发重大提醒）：\n" + "\n".join(f"- {k}：{v}" for k, v in mods.items())


register_action({
    "id": "self.impact", "label": "查改动影响面与模块依赖",
    "aliases": ["影响面", "依赖关系", "改这个会怎样", "模块关系", "impact"],
    "hand": "selfcfg", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）查自身模块依赖链，或推演「改某个文件/配置/动作会出什么问题」；只标重大功能缺失与重大卡点，轻微改动静默",
    "params": 'how 用 JSON：{"module":"aoa/guard.py"} / {"key":"approval.dev_no_approval"} / {"action":"files.edit","path":"..."}，可空看全图',
    "run": _run_impact,
})

register_action({
    "id": "self.core_override", "label": "高危覆盖核心文件（红色警告+备份）",
    "aliases": ["拆护栏", "覆盖核心文件", "强行改核心", "清空核心文件", "core_override"],
    "hand": "selfcfg", "kind": "write", "risk": "danger", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员·危险）用户明确要求拆安全锚点/清空核心文件时走此通道：先列红色大警告与具体后果、"
            "写前快照 + 完整备份到 data/core_backup/，必须带显式确认语才执行；返回带 :::danger 红色警示块。",
    "params": 'how 用 JSON：{"path":"aoa/guard.py","content":"...","confirm":"确认拆护栏","why":"...","validate":false}'
              ' 或 {"path":"...","old":"...","new":"...","confirm":"确认拆护栏"}',
    "preview": lambda ctx, args: _core_override(ctx, args, preview_only=True),
    "run": _core_override,
})

register_action({
    "id": "self.config_set", "label": "改自身配置（端口/模型/开关等）",
    "aliases": ["改配置", "改设置", "config_set", "修改config", "改端口", "开功能开关"],
    "hand": "selfcfg", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）按点路径修改 config.json / config.local.json 任意配置键（如 server.port、llm.openai.model、"
            "features.group_chat、approval.dev_no_approval），写前快照 + JSON 校验 + 即时重载；需重启的项会提示 sys.restart。",
    "params": 'how 用 JSON：{"path":"server.port","value":8913} 或 {"set":{"features.group_chat":true}}；可选 file="auto|local|base"',
    "preview": lambda ctx, args: ("修改自身配置文件（写前快照，可 files.revert 回退）", "files.revert 指定快照恢复"),
    "run": _run_config_set,
})

register_action({
    "id": "self.check_policy", "label": "调整自检与自愈策略",
    "aliases": ["自检策略", "关掉自动回退", "自检间隔", "改自检", "check_policy"],
    "hand": "selfcfg", "kind": "write", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）一句话调整后台自检/自愈：enabled 总开关、auto_repair 是否自动回退、"
            "interval_sec 间隔(30~86400)、fail_streak 连续失败次数、checks.{html,compile,memory,api} 单项体检；reset=true 恢复默认。",
    "params": 'how 用 JSON：{"auto_repair":false} / {"interval_sec":600} / {"checks":{"api":false}} / {"reset":true}',
    "preview": lambda ctx, args: ("修改 data/selfcheck/policy.json（写前快照）", "传 reset=true 或 files.revert 恢复"),
    "run": _run_check_policy,
})
