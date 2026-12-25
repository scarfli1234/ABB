"""手：SSH 执行器（M4 预留）。

本期（M1–M3）：白名单校验 + dry-run 预案 + 审批单闭环；写执行开关默认关闭，不建立任何 SSH 连接。
开启 execute_enabled 也还需要配置密钥与主机密钥校验（未验证前拒绝执行）。
"""
import re

from .. import config
from . import register_action
from .util import HandError, blob, pick, rx


def _parse(args):
    text = blob(args)
    host = pick(args, "host", "ip", "主机", "目标")
    cmd = pick(args, "command", "cmd", "命令", "exec")
    if not host:
        host = rx(r"((?:\d{1,3}\.){3}\d{1,3})", text)
    if not cmd:
        cmd = rx(r"(?:command|cmd|命令)\s*[:=：]?\s*([^\n\"}]+)", text)
    return (host or "").strip(), (cmd or "").strip()


def _classify(host, cmd):
    ssh = config.get("hands.ssh") or {}
    targets = [str(x) for x in (ssh.get("targets") or [])]
    if not host or host not in targets:
        raise HandError(f"SSH 目标不在白名单内: {host or '(空)'}；允许: {', '.join(targets)}")
    if not cmd:
        raise HandError("缺少 command 参数")
    danger = any(re.search(p, cmd, re.I) for p in (ssh.get("danger_patterns") or []))
    allowed = any(re.match(p, cmd) for p in (ssh.get("command_whitelist") or []))
    if not allowed and not danger:
        raise HandError(f"命令不在白名单内（拒绝）: {cmd}")
    return "danger" if danger else "high", allowed, danger


def _plan(host, cmd, risk, allowed, danger):
    title = "危险级命令（命中危险模式）" if danger else "高危命令（白名单内）"
    lines = [
        f"目标主机：{host}",
        f"命令：{cmd}",
        f"分级：{title}（风险等级 {risk}，由命令预设，模型不能降级）",
        f"白名单校验：{'通过' if allowed else '未命中白名单'}；危险模式：{'命中' if danger else '未命中'}",
        "执行方式：本期写执行开关关闭，仅生成审批单与执行预案，不建立 SSH 连接、不落地。",
    ]
    return "\n".join(lines)


def _dryrun(ctx, args):
    host, cmd = _parse(args)
    risk, allowed, danger = _classify(host, cmd)
    plan = _plan(host, cmd, risk, allowed, danger)
    ssh = config.get("hands.ssh") or {}
    flag = "开启" if ssh.get("execute_enabled") else "关闭"
    return plan + f"\n当前写执行开关：{flag}（hands.ssh.execute_enabled）。本轮未执行任何远程操作。"


def _preview_exec(ctx, args):
    host, cmd = _parse(args)
    risk, allowed, danger = _classify(host, cmd)
    preview = _plan(host, cmd, risk, allowed, danger)
    rollback = (
        "SSH 执行不可自动回滚（影响面评估优先于回滚）：\n"
        "1) 执行前记录目标机当前配置/服务状态；\n"
        "2) 优先只读命令验证；需要变更时准备等价回退命令并人工复核；\n"
        "3) 涉及重启/配置变更须准备回退预案并由审批人二次确认；\n"
        "4) 全程命令与输出进审计。"
    )
    return preview, rollback


def _exec(ctx, args):
    host, cmd = _parse(args)
    risk, allowed, danger = _classify(host, cmd)
    if not config.get("hands.ssh.execute_enabled", False):
        return (f"【未执行】SSH 写执行开关关闭（hands.ssh.execute_enabled=false）。"
                f"审批通过仅代表流程走完，本期不建立 SSH 连接、不执行命令：{host} → {cmd}")
    raise HandError("M4 真执行通道尚未配置主机密钥与凭据校验，拒绝执行（请先完成 M4 接入）")


register_action({
    "id": "ssh.dryrun", "label": "SSH 执行预案（dry-run）", "aliases": ["ssh", "ssh预案", "远程预案", "dryrun"],
    "hand": "ssh", "kind": "read", "risk": "low", "min_scope": "dept",
    "desc": "对远程命令做白名单/危险模式校验并输出执行预案；不连远端、不执行",
    "params": "how 里写 host=<目标IP> command=<命令>；host 必须在 hands.ssh.targets 白名单内",
    "run": _dryrun,
})
register_action({
    "id": "ssh.exec", "label": "SSH 远程执行", "aliases": ["ssh执行", "远程执行", "exec"],
    "hand": "ssh", "kind": "write", "risk": "high", "min_scope": "dept",
    "desc": "远程执行白名单命令（高危写；危险命令自动升为危险级；强制审批；写执行开关默认关闭）",
    "params": "how 里写 host=<目标IP> command=<命令>",
    "risk_fn": lambda ctx, args: _classify(*_parse(args))[0],
    "preview": _preview_exec, "run": _exec,
})
