"""手：日志采集（只读 + 脱敏，本机 systemd journal）。"""
import subprocess

from .. import config
from . import register_action
from .util import HandError, blob, clip, pick, redact, rx


def _args(ctx, args):
    unit = pick(args, "unit", "service", "服务", "单元")
    text = blob(args)
    if not unit:
        unit = rx(r"(?:unit|service|服务|单元)\s*[:=：]?\s*([A-Za-z0-9_.@-]+)", text)
    if not unit:
        # 允许直接在文本里点出白名单单元名
        for u in (config.get("hands.logs.units") or []):
            if u and u in str(args):
                unit = u
                break
    lines_raw = pick(args, "lines", "n", "行数")
    if not lines_raw:
        lines_raw = rx(r"(\d{1,3})\s*(?:行|lines?)", text)
    try:
        lines = int(str(lines_raw or config.get("hands.logs.default_lines", 30)).strip())
    except ValueError:
        lines = int(config.get("hands.logs.default_lines", 30))
    lines = max(1, min(lines, int(config.get("hands.logs.max_lines", 80))))
    return unit.strip().lower().replace(".service", ""), lines


def _run_logs(ctx, args):
    unit, lines = _args(ctx, args)
    allowed = [str(u).lower() for u in (config.get("hands.logs.units") or [])]
    if not unit or unit not in allowed:
        raise HandError(f"unit 不在日志白名单内: {unit or '(空)'}；允许: {', '.join(allowed)}")
    try:
        r = subprocess.run(["journalctl", "-u", unit, "-n", str(lines), "--no-pager", "-o", "short-iso"],
                           capture_output=True, text=True, timeout=8)
    except FileNotFoundError:
        raise HandError("本机无 journalctl（非 systemd 环境）") from None
    except subprocess.TimeoutExpired:
        raise HandError("journalctl 超时")
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    if not out:
        return f"单元 {unit} 最近 {lines} 行日志为空。" + (f"（{err[:120]}）" if err else "")
    return redact(clip(out, 3500))


def _preview(ctx, args):
    unit, lines = _args(ctx, args)
    return f"将读取 {unit} 最近 {lines} 行 systemd 日志（只读、脱敏）", "只读，无需回滚"


register_action({
    "id": "logs.journal", "label": "读 systemd 日志", "aliases": ["logs", "日志", "journal", "看日志", "logs.read"],
    "hand": "logs", "kind": "read", "risk": "low", "min_scope": "dept",
    "desc": "读取指定 systemd 单元的最近日志（只读，敏感字段自动脱敏）",
    "params": 'how 里写 unit=<单元名>，可选 lines=<行数，默认30，最大80>；例：unit=your-service lines=40',
    "run": _run_logs, "preview": _preview,
})
