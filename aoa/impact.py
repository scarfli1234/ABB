# -*- coding: utf-8 -*-
"""模块依赖认知与改动影响面推演（纯程序化，不耗模型）。

回答三个问题：
1. 每个模块管什么、被谁依赖、改坏了会断哪条链（MODULE_MAP）；
2. 这次改动是不是「重大功能缺失 / 重大卡点」（RULES + 变更内容识别）；
3. 只在重大时给红色提醒，轻微改动静默（本来就有快照与版本回退，不打扰用户）。

被 core.py 在写动作执行时调用，也被 self.impact 动作主动查询。
"""
import re

# 模块职责与依赖链（ABB 对自身结构的认知）
MODULE_MAP = {
    "aoa/guard.py": {
        "role": "风险分级、审批策略、外部系统只读护栏、写前快照与回滚",
        "used_by": ["aoa/core.py", "aoa/hands/files.py", "aoa/hands/host.py", "aoa/hands/__init__.py", "aoa/selfcheck.py"],
        "breakage": "风险降级拦截、外部只读、写前快照全部失效；所有写动作的安全兜底消失",
    },
    "aoa/core.py": {
        "role": "自主多轮循环、动作调度、护栏执行、重启与记忆落账",
        "used_by": ["aoa/server.py"],
        "breakage": "所有对话无法执行动作或收尾，页面请求报 500",
    },
    "aoa/core_prompt.py": {
        "role": "模型行为规则、协议约束、自适应裁决",
        "used_by": ["aoa/core.py"],
        "breakage": "模型不再按 JSON 协议输出或不懂动作目录，对话答非所问",
    },
    "aoa/server.py": {
        "role": "HTTP / SSE 接口、登录态、页面与静态资源分发",
        "used_by": ["aoa/ui.py"],
        "breakage": "页面打不开、接口 500、前端所有请求失败",
    },
    "aoa/ui.py": {
        "role": "单文件前端：布局、交互开关、消息渲染、手机手势",
        "used_by": ["aoa/server.py"],
        "breakage": "页面白屏或按钮失效（内联 JS 语法错会被 selfcheck 检出）",
    },
    "aoa/auth.py": {
        "role": "账号登录、令牌签发与校验",
        "used_by": ["aoa/server.py", "aoa/core.py"],
        "breakage": "所有人登不进去或会话全部失效（401）",
    },
    "aoa/config.py": {
        "role": "配置加载、点路径读取、本地覆盖合并",
        "used_by": ["几乎全部模块"],
        "breakage": "服务启动即失败，任何功能都不可用",
    },
    "aoa/limits.py": {
        "role": "自主预算基线、硬上限 CAPS",
        "used_by": ["aoa/core.py", "aoa/hands/limits.py"],
        "breakage": "轮次/读取/预算闸门失效，可能跑飞与烧费",
    },
    "aoa/selfcheck.py": {
        "role": "体检、自愈回退、基线副本、教训沉淀",
        "used_by": ["aoa/background.py", "aoa/hands/selfaudit.py"],
        "breakage": "改坏了没人发现、不会自动退回快照，只能人工救",
    },
    "aoa/restart.py": {
        "role": "答复后延迟重启自身，让代码改动生效",
        "used_by": ["aoa/core.py", "aoa/hands/host.py"],
        "breakage": "改完 .py 无法重启生效，新代码永远不加载",
    },
    "aoa/memory.py": {
        "role": "分层记忆 p7_* 读写、种子与索引",
        "used_by": ["aoa/core.py", "aoa/selfcheck.py"],
        "breakage": "记忆读写失败，上下文与自学习链路断开",
    },
    "aoa/store.py": {
        "role": "SQLite（页面配置、对话、审计、确认单）",
        "used_by": ["aoa/server.py", "aoa/core.py", "aoa/hands/*"],
        "breakage": "页面配置、对话历史、审计全部无法读写",
    },
    "aoa/hands/__init__.py": {
        "role": "动作插件注册与发现",
        "used_by": ["aoa/core.py", "aoa/server.py"],
        "breakage": "全部动作加载失败，ABB 变成只会说话不会做事",
    },
    "aoa/hands/pages.py": {
        "role": "页面定制配置、组件与交互开关 ui_flags",
        "used_by": ["aoa/server.py", "aoa/ui.py"],
        "breakage": "页面配置读写失败，或交互开关与前端埋点脱节",
    },
    "aoa/healer.py": {
        "role": "自我修复引擎：服务拉起、模块热重载、界面回退重载、页面配置修正、自研页面停用、记忆重建",
        "used_by": ["aoa/hands/selfheal.py", "aoa/background.py", "aoa/server.py", "aoa/rescue.py"],
        "breakage": "ABB 失去「自己修自己」的能力：坏了只能靠人工或 /rescue 手修",
    },
    "aoa/watchdog.py": {
        "role": "外部看门狗：ABB 进程整个不在了/端口不通时由它拉起",
        "used_by": [],
        "breakage": "最底层依赖：ABB 进程没了就没人拉起来（除非外部有进程管理器）",
    },
    "aoa/background.py": {
        "role": "后台自检 tick、习惯自省、更新检查",
        "used_by": ["aoa/server.py"],
        "breakage": "后台自检/自愈停摆，问题不会自动发现",
    },
    "aoa/rescue.py": {
        "role": "恢复控制台（逃生舱）：主界面坏掉时的独立对话入口与一键恢复动作",
        "used_by": ["aoa/server.py"],
        "breakage": "主界面/对话框被改坏后无法通过独立通道拉回来，只能手工改文件",
    },
    "config.json": {
        "role": "全局默认配置（中性、可提交）",
        "used_by": ["aoa/config.py"],
        "breakage": "端口、模型、审批、权限默认值变化，影响全部模块",
    },
    "config.local.json": {
        "role": "本机覆盖配置（深合并覆盖 config.json，真正生效）",
        "used_by": ["aoa/config.py"],
        "breakage": "本机端口、模型、登录凭据、开关变化，影响全部模块",
    },
}

# 重大改动规则：level=critical 才标红提醒；warn 一句话带过；其余静默
RULES = [
    {
        "id": "guard_core",
        "level": "critical",
        "files": ("aoa/guard.py", "aoa/auth.py", "aoa/config.py", "aoa/hands/__init__.py", "aoa/store.py", "aoa/rescue.py"),
        "title": "动了安全/身份/存储内核",
        "chain": "该文件 → 全部动作调度与写前快照 → 每一次对话与改动",
        "consequence": "一旦改坏，风险护栏、登录或数据读写可能整体失效，服务可能起不来",
    },
    {
        "id": "runtime_entry",
        "level": "critical",
        "files": ("aoa/core.py", "aoa/server.py", "aoa/restart.py", "aoa/limits.py"),
        "title": "动了运行主链路",
        "chain": "该文件 → 自主循环 / HTTP 入口 / 重启生效",
        "consequence": "可能导致对话全部报 500、页面打不开，或改完代码不再生效",
    },
    {
        "id": "cfg_port",
        "level": "critical",
        "keys": ("server.port", "server.host"),
        "title": "改了服务监听地址或端口",
        "chain": "server.host/port → 当前浏览器地址 + 局域网/外网访问 + selfcheck 健康接口 + ui_check",
        "consequence": "当前页面和手机/局域网登录地址会失效，必须用新地址重开；自检健康接口也跟着换端口",
        "recovery": "用新地址访问，或把 server.port 改回原值并 sys.restart",
    },
    {
        "id": "cfg_llm",
        "level": "critical",
        "keys": ("llm.openai.base", "llm.openai.model", "llm.openai.key", "llm.provider"),
        "title": "改了模型接口或模型名",
        "chain": "llm.openai.* → llm.py → core.py 每一轮推理",
        "consequence": "若新地址/模型不可用，所有对话会卡住或返回模型不可用",
        "recovery": "用 /api/llm/test 或对话里问一句验证；不行就改回原档案",
    },
    {
        "id": "cfg_approval",
        "level": "critical",
        "keys": ("approval.dev_no_approval", "approval.company_requires_approval", "approval.provider", "hands.write_execute_enabled"),
        "title": "改了审批/写执行策略",
        "chain": "approval.* → guard.policy_for → core.py::_apply_change → tickets.py",
        "consequence": "关闭免审批后，原本一句话直改的代码/配置会开始生成确认单，自动改自己会被卡住；关闭写执行则批准了也不落盘",
        "recovery": "若只是想临时放宽，改回原值即可；确认单可在确认单列表里处理",
    },
    {
        "id": "cfg_auth",
        "level": "critical",
        "keys": ("auth.secret", "auth.dev_bypass", "auth.users", "auth.password"),
        "title": "改了登录凭据或鉴权开关",
        "chain": "auth.* → auth.py → server.py 登录会话",
        "consequence": "当前已登录会话可能全部失效，需要重新登录",
        "recovery": "用新凭据重新登录，或改回原配置",
    },
    {
        "id": "cfg_roots",
        "level": "critical",
        "keys": ("hands.files.roots", "hands.files.deny_prefixes", "hands.files.core_protect_allowlist", "paths.data_dir", "paths.memory_dir", "paths.snapshot_dir"),
        "title": "改了文件根目录或核心保护白名单",
        "chain": "hands.files.* → files._resolve / _protect_core → host._guard_rules",
        "consequence": "可能读不到自己的代码、找不到记忆/快照；加白核心文件会绕过语义护栏，拆掉防自毁底线",
        "recovery": "把对应键改回原值并 sys.restart",
    },
    {
        "id": "selfcheck_off",
        "level": "critical",
        "keys": ("self.check_policy.auto_repair", "self.check_policy.enabled", "self.check_policy.checks"),
        "title": "关掉了自检或自动回退",
        "chain": "self.check_policy → data/selfcheck/policy.json → background._selfcheck_tick → selfcheck.run",
        "consequence": "改坏文件后不再自动回退到快照，甚至不再体检，只能靠人工发现与 files.revert",
        "recovery": "self.check_policy {\"reset\":true} 恢复默认，或手动 self.check {\"repair\":true}",
    },
    {
        "id": "core_override",
        "level": "critical",
        "actions": ("self.core_override",),
        "title": "高危越线覆盖核心文件",
        "chain": "self.core_override → 绕过核心语义护栏 → 直接改写安全/内核文件",
        "consequence": "安全锚点可能失效，服务重启后可能无法启动；已强制写前快照 + 完整备份",
        "recovery": "files.revert 到快照，或把 data/core_backup/ 里的备份复制回原路径",
    },
    {
        "id": "features_toggle",
        "level": "warn",
        "keys": ("features.governance", "features.tickets", "features.group_chat", "features.multi_model", "features.federation", "features.pc_link", "features.dept_company_pages"),
        "title": "开关了功能模块",
        "chain": "features.* → server.py 路由/前端入口 → 对应 hands 动作显隐",
        "consequence": "对应功能入口会出现或消失；审批/治理类开关只在公司/组织语境下才用得上",
    },
    {
        "id": "signals_cfg",
        "level": "warn",
        "keys": ("hands.signals.enabled", "hands.signals.interval_sec"),
        "title": "改了自建探针配置",
        "chain": "hands.signals → signals.scan → 告警信号",
        "consequence": "探针巡检节奏或开关变化，不影响主对话链路",
    },
    {
        "id": "ui_flag_key",
        "level": "warn",
        "actions": ("page.ui_flag",),
        "title": "改了界面交互开关",
        "chain": "page.ui_flag → 页面配置 ui_flags → ui.py 读取",
        "consequence": "若是新开关键而前端尚未埋点，开关不会生效；已埋点的开关即时生效且可 page.rollback",
    },
]


def _changed_lines(old, new):
    """抽出真正新增/修改的非注释代码行（忽略纯注释、空行与纯文案差异判断的粗筛）。"""
    a = set(x.strip() for x in str(old or "").splitlines() if x.strip() and not x.strip().startswith(("#", "//", "/*", "*")))
    b = [x.strip() for x in str(new or "").splitlines() if x.strip() and not x.strip().startswith(("#", "//", "/*", "*"))]
    return [x for x in b if x not in a]


def _config_keys(aid, args, action=None):
    """从动作参数里抽出被改的配置键（含点路径）。"""
    d = args if isinstance(args, dict) else {}
    if isinstance(d.get("how"), str):
        try:
            import json
            d = json.loads(d["how"])
        except Exception:  # noqa: BLE001
            pass
    out = []
    if aid == "self.config_set":
        p = d.get("path") or d.get("key")
        if p:
            out.append(str(p))
        s = d.get("set")
        if isinstance(s, dict):
            out.extend(str(k) for k in s)
    elif aid == "self.check_policy":
        if d.get("auto_repair") is not None or ("auto_repair" in d):
            out.append("self.check_policy.auto_repair")
        if d.get("enabled") is not None:
            out.append("self.check_policy.enabled")
        if isinstance(d.get("checks"), dict):
            out.append("self.check_policy.checks")
        if d.get("reset"):
            out.append("self.check_policy.reset")
    elif aid == "signals.set":
        for k in ("enabled", "interval_sec"):
            if k in d:
                out.append("hands.signals." + k)
    elif aid == "page.ui_flag":
        out.append("page.ui_flag")
    return out


def _file_of(aid, args):
    d = args if isinstance(args, dict) else {}
    if isinstance(d.get("how"), str):
        try:
            import json
            d = json.loads(d["how"])
        except Exception:  # noqa: BLE001
            pass
    if aid in ("files.write", "files.edit", "files.revert", "self.core_override"):
        p = d.get("path") or d.get("file") or d.get("路径") or d.get("文件") or ""
        return str(p).replace("\\", "/").lstrip("/").lower()
    if aid == "page.app_write":
        return "assets/grpapps/" + str(d.get("name") or "").lower()
    return ""


def analyze(aid, args, old_text=None, new_text=None):
    """推演一次改动的影响面。返回 {level, title, items, text}。"""
    keys = _config_keys(aid, args)
    rel = _file_of(aid, args)
    # 纯注释/空行改动不算重大改动
    changed = _changed_lines(old_text, new_text) if (old_text is not None or new_text is not None) else None
    if changed is not None and not changed:
        return {"level": "none", "title": "", "items": [], "text": ""}
    hits, level = [], "none"
    for rule in RULES:
        matched = False
        if rule.get("actions") and aid in rule["actions"]:
            matched = True
        if rule.get("files") and rel and any(rel == f or rel.endswith("/" + f) for f in rule["files"]):
            matched = True
        if rule.get("keys") and any(k.startswith(rk) or rk.startswith(k + ".") for k in keys for rk in rule["keys"]):
            matched = True
        if matched:
            hits.append(rule)
            if rule["level"] == "critical":
                level = "critical"
            elif level == "none":
                level = "warn"
    if not hits:
        return {"level": "none", "title": "", "items": [], "text": ""}
    return {"level": level, "title": hits[0]["title"], "items": hits, "text": format_impact({"level": level, "title": hits[0]["title"], "items": hits})}


def format_impact(res):
    """把影响面渲染成给用户看的提醒：重大=红色块，中等=一句话，轻微=空。"""
    if not res or res.get("level") == "none":
        return ""
    items = res.get("items") or []
    if res.get("level") == "critical":
        lines = [":::danger", f"**改动影响提醒：{res.get('title', '重大改动')}**"]
        for r in items:
            lines.append("- 影响链：" + r.get("chain", ""))
            lines.append("- 可能后果：" + r.get("consequence", ""))
            if r.get("recovery"):
                lines.append("- 恢复：" + r["recovery"])
        lines.append("- 已留写前快照 / 版本记录，需要退回时说一声即可")
        lines.append(":::")
        return "\n".join(lines)
    return "提示：" + "；".join(r.get("title", "") for r in items) + "（已留版本，可随时退回）"


def module_info(name=None):
    """给 self.impact 动作查依赖认知。"""
    if name:
        n = str(name).replace("\\", "/").lstrip("/").lower()
        for k, v in MODULE_MAP.items():
            if n == k or n == k.split("/")[-1]:
                return {"module": k, **v}
        return None
    return {k: v["role"] for k, v in MODULE_MAP.items()}


def impact_of_file(rel):
    """纯查某文件改动的静态影响（不依赖具体参数）。"""
    r = str(rel or "").replace("\\", "/").lstrip("/").lower()
    hits = [x for x in RULES if x.get("files") and any(r == f or r.endswith("/" + f) for f in x["files"])]
    info = module_info(r)
    return {"module": info, "rules": hits}
