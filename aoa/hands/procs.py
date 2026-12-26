"""手：进程 / 服务管理。读动作只读；重启动作是中危写（走审批，受写执行开关约束）。"""
import subprocess

from .. import config
from . import register_action
from .util import HandError, blob, pick, rx


def _sh(argv, timeout=6):
    from ..common import run_quiet
    return run_quiet(argv, timeout)


def _run_list(ctx, args):
    lines = []
    units = config.get("hands.procs.watch_units") or []
    states = []
    for u in units:
        st = _sh(["systemctl", "is-active", str(u)], 4) or "n/a"
        states.append(f"{u}={st}")
    lines.append("关键服务：" + "，".join(states))
    top = _sh(["ps", "-eo", "pid,comm,%cpu,%mem,etime", "--sort=-%cpu"], 6)
    if top:
        rows = top.splitlines()[1:11]
        lines.append("CPU 占用 Top：")
        lines.extend("  " + " ".join(r.split()) for r in rows)
    running = _sh(["systemctl", "list-units", "--type=service", "--state=running", "--no-pager", "--no-legend", "--plain"], 6)
    if running:
        names = [" ".join(r.split()[:1]) for r in running.splitlines()[:20] if r.strip()]
        lines.append("运行中的服务(前20)：" + "，".join(names))
    return "\n".join(lines) or "无法获取进程列表"


def _restart_unit(args):
    text = blob(args)
    unit = pick(args, "unit", "service", "服务")
    if not unit:
        unit = rx(r"(?:unit|service|服务)\s*[:=：]?\s*([A-Za-z0-9_.@-]+)", text)
    if not unit:
        for u in (config.get("hands.procs.restart_whitelist") or []):
            if u and u in text:
                unit = u
                break
    unit = (unit or "").strip().lower().replace(".service", "")
    allowed = [str(u).lower() for u in (config.get("hands.procs.restart_whitelist") or [])]
    if not unit or unit not in allowed:
        raise HandError(f"服务不在重启白名单内: {unit or '(空)'}；允许: {', '.join(allowed)}")
    return unit


def _preview_restart(ctx, args):
    unit = _restart_unit(args)
    preview = (
        f"将执行：systemctl restart {unit}.service\n"
        f"影响面：{unit} 会短暂中断（数秒），期间依赖它的页面/采集请求可能失败；不影响同机其它服务。\n"
        f"当前状态：{_sh(['systemctl', 'is-active', unit], 4) or 'n/a'}\n"
        f"前置：审批通过 + 执行前乐观锁校验（配置/关键服务状态未变）"
    )
    rollback = (
        f"1) 重启后立即 systemctl is-active {unit} 校验；\n"
        f"2) 若启动失败，读 journalctl -u {unit} -n 80 --no-pager 定位；\n"
        f"3) 配置类失败回滚最近一次变更文件，再 restart；\n"
        f"4) 仍失败保持原状并升级人工处理。"
    )
    return preview, rollback


def _company_mode():
    try:
        feats = config.get("features") or {}
        return bool(feats.get("governance") or feats.get("company_mode") or feats.get("tickets"))
    except Exception:  # noqa: BLE001
        return False


def _run_restart(ctx, args):
    # 公司场景：非管理员不许重启（程序层直拒）；管理员也要先热更新/适配校验
    user = ctx.get("user") or {}
    scope = str(user.get("scope") or "").strip()
    if _company_mode():
        if scope != "all":
            raise HandError("公司场景下不允许重启服务（会影响所有正在使用的人）；请改为热更新。")
        try:
            from .. import hotreload as _hr
            r = _hr.try_reload("procs.restart 前热更新")
            if r.get("ok"):
                return "公司场景：已热更新代码，未重启服务（不影响其他人）。如确需重启，请再次发起。"
        except Exception:  # noqa: BLE001
            pass
    unit = _restart_unit(args)
    if not config.get("hands.write_execute_enabled", False):
        return (f"【未执行】写执行开关关闭（hands.write_execute_enabled=false）。"
                f"重启 {unit}.service 的审批闭环已记录，待你确认开启后再落地。")
    r = subprocess.run(["systemctl", "restart", f"{unit}.service"], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise HandError(f"systemctl restart {unit} 失败：{(r.stderr or r.stdout)[:200]}")
    st = _sh(["systemctl", "is-active", unit], 4)
    return f"已重启 {unit}.service，当前状态：{st or 'unknown'}"


register_action({
    "id": "procs.list", "label": "进程与服务清单", "aliases": ["procs", "进程", "服务列表", "ps"],
    "hand": "procs", "kind": "read", "risk": "low", "min_scope": "dept",
    "desc": "关键服务状态、CPU 占用 Top 进程、运行中的服务（只读）",
    "params": "无需参数", "run": _run_list,
})
register_action({
    "id": "procs.restart", "label": "重启非关键服务", "aliases": ["restart", "重启服务", "重启"],
    "hand": "procs", "kind": "write", "risk": "medium", "min_scope": "dept",
    "desc": "重启白名单内的非关键服务（中危写：需审批，批准后受写执行开关约束）",
    "params": "how 里写 unit=<服务名>，仅允许 procs.restart_whitelist 内的服务",
    "preview": _preview_restart, "run": _run_restart,
})
