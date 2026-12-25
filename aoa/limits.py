"""自主预算（轮次 / 上下文窗口）自调：AOA 按任务复杂度与当前模型能力，在程序硬上限内调整自己的预算。

三层：
  1) 基线：config.json 的 loop.*（2026-12-25 换 DeepSeek V4.1-Flash 后已上调）
  2) 覆盖：data/limits_override.json（AOA 自己通过 self.limits_set 写入；重启保持；reset 恢复基线）
  3) 硬上限：本文件 CAPS / FLOORS —— 无论 config 还是覆盖值都不能突破（防止跑飞、烧费）。

说明：hard_max_rounds 是总闸——现在也允许覆盖（受 CAPS["hard_max_rounds"] 保护，默认 60），
      这样「写程序 / 做复杂东西」这类用途可以自己把总闸抬高；不覆盖时仍用 config 里的值（默认 24）。
"""
import json
import os
import threading
import time

from . import config

_LOCK = threading.Lock()

# 可被 AOA 覆盖的键 → 硬上限（token / 字符 / 轮数）
CAPS = {
    "max_rounds": 60,
    "hard_max_rounds": 60,
    "conv_max_rounds": 30,
    "group_max_rounds": 15,
    "explore_rounds": 8,
    "resume_explore_rounds": 6,
    "max_stop_pushes": 5,
    "decision_max_tokens": 8000,
    "obs_rounds": 8,
    "obs_max_chars": 80000,
    "history_chars": 6000,
    "history_turns": 12,
    "max_changes": 10,
    "max_reads": 16,
    "read_clip_chars": 12000,
    "tool_clip_chars": 20000,
}

FLOORS = {
    "max_rounds": 1,
    "hard_max_rounds": 1,
    "conv_max_rounds": 1,
    "group_max_rounds": 1,
    "explore_rounds": 1,
    "resume_explore_rounds": 1,
    "max_stop_pushes": 0,
    "decision_max_tokens": 600,
    "obs_rounds": 1,
    "obs_max_chars": 1500,
    "history_chars": 120,
    "history_turns": 1,
    "max_changes": 1,
    "max_reads": 1,
    "read_clip_chars": 400,
    "tool_clip_chars": 400,
}

# 给 AI 看的中文名
LABELS = {
    "max_rounds": "单次唤醒最多自主轮次",
    "hard_max_rounds": "轮次总闸（程序硬上限，可自己抬）",
    "conv_max_rounds": "群聊@直答最多轮次",
    "group_max_rounds": "群聊自动接话最多轮次",
    "explore_rounds": "改代码前最多只读调研轮次",
    "resume_explore_rounds": "续作任务最多只读调研轮次",
    "max_stop_pushes": "无写动作提前停止阈值（轮）",
    "decision_max_tokens": "每轮判断输出 token 上限",
    "obs_rounds": "完整保留最近几轮动作结果",
    "obs_max_chars": "动作结果观察窗字符上限",
    "history_chars": "最近对话每条字符上限",
    "history_turns": "带入最近对话轮数",
    "max_changes": "每轮最多动作数",
    "max_reads": "每轮最多选读召回条目",
    "read_clip_chars": "召回/读取单条截断字符",
    "tool_clip_chars": "工具结果截断字符",
}


def _override_path():
    d = config.pdir("data_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    return os.path.join(d, "limits_override.json")


def _clamp(key, val):
    try:
        v = int(val)
    except Exception:  # noqa: BLE001
        raise ValueError(f"{key} 需要整数，收到 {val!r}")
    lo = FLOORS.get(key, 0)
    hi = CAPS.get(key)
    return max(lo, min(hi, v))


def baseline():
    """config.json 里的 loop 基线（已按配置值 clamp 到硬上限内）。"""
    raw = config.get("loop") or {}
    out = {}
    for k in CAPS:
        if k in raw:
            try:
                out[k] = _clamp(k, raw[k])
            except ValueError:
                pass
    return out


def overrides():
    p = _override_path()
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        s = d.get("set") or {}
        return {k: _clamp(k, v) for k, v in s.items() if k in CAPS}
    except Exception:  # noqa: BLE001
        return {}


def override_meta():
    try:
        with open(_override_path(), "r", encoding="utf-8") as f:
            d = json.load(f)
        return {"updated": d.get("updated", ""), "by": d.get("by", ""), "note": d.get("note", "")}
    except Exception:  # noqa: BLE001
        return {}


def effective():
    """当前生效的 loop 配置：config 基线 + 覆盖（全部 clamp 到 CAPS/FLOORS）。"""
    raw = config.get("loop") or {}
    out = dict(raw)
    for k in CAPS:
        if k in raw:
            try:
                out[k] = _clamp(k, raw[k])
            except ValueError:
                out.pop(k, None)
    # 总闸：取 config 的 hard_max_rounds（默认 24，clamp 到 CAPS）
    try:
        out["hard_max_rounds"] = max(1, min(CAPS["hard_max_rounds"], int(raw.get("hard_max_rounds", 24))))
    except Exception:  # noqa: BLE001
        out["hard_max_rounds"] = 24
    # 覆盖层（已 clamp）可以改任何可调键，包括 hard_max_rounds（把总闸抬到 CAPS 内）
    out.update(overrides())
    return out


def set_limits(changes, note="", by=""):
    """写入覆盖值。返回 {applied, clamped, unchanged, effective, meta}。"""
    if isinstance(changes, dict):
        changes = {k: v for k, v in changes.items() if k not in ("note", "why", "reason")}
    if not isinstance(changes, dict) or not changes:
        raise ValueError("需要 set：{键: 值}，例如 {\"max_rounds\": 36, \"read_clip_chars\": 8000}")
    unknown = [k for k in changes if k not in CAPS]
    if unknown:
        raise ValueError("不可调的键：" + "、".join(unknown) + "；可调键：" + "、".join(CAPS.keys()))
    cur = overrides()
    applied, clamped = {}, {}
    for k, v in changes.items():
        want = int(v)
        got = _clamp(k, want)
        cur[k] = got
        applied[k] = got
        if got != want:
            clamped[k] = {"want": want, "got": got, "cap": CAPS[k], "floor": FLOORS.get(k, 0)}
    with _LOCK:
        p = _override_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        meta = {"set": cur, "note": str(note or "")[:300], "by": str(by or "aoa")[:80],
                "updated": time.strftime("%Y-%m-%d %H:%M:%S")}
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    return {"applied": applied, "clamped": clamped, "override": cur, "effective": effective(), "meta": meta}


def reset(by=""):
    p = _override_path()
    with _LOCK:
        try:
            if os.path.exists(p):
                os.remove(p)
        except OSError as e:
            raise RuntimeError(f"恢复基线失败：{e}")
    return {"reset": True, "effective": effective(), "by": by}


def describe():
    """给 AI 看的一段话：当前模型窗口 + 预算基线/覆盖/硬上限 + 怎么调。"""
    raw = config.get("llm.openai") or {}
    model = raw.get("model") or "?"
    label = raw.get("model_label") or ""
    ctx = int(raw.get("context_window") or 0)
    mo = int(raw.get("max_output_tokens") or 0)
    base = baseline()
    ov = overrides()
    eff = effective()
    meta = override_meta()

    def fmt(n):
        return f"{n/1000000:.1f}M" if n >= 1000000 else (f"{n/1000:.0f}K" if n >= 1000 else str(n))

    ml = f"{model}（{label}）" if label else str(model)
    if ctx:
        lines = [f"- 当前模型：{ml}；上下文窗口 {fmt(ctx)} tokens，单次输出上限 {fmt(mo) if mo else '未知'} tokens。"
                 f"**这也是你「一次能说多少」的硬边界：单轮输出超过它就必然被截断（finish=length）——"
                 f"写整页 HTML/长文件不要一次全塞，先骨架再 files.edit 分块；被截断时会收到 finish=length 提示，要当成失败而不是成功。**"]
    else:
        lines = [f"- 当前模型：{ml}；上下文窗口/输出上限未在配置里登记（按模型实际能力与运行表现判断，日志里有 finish=length 说明输出预算被截断）。"]
    if ov:
        lines.append(f"- 自主预算（当前生效；有 self.limits_set 覆盖，更新于 {meta.get('updated', '?')}：{meta.get('note', '') or '无备注'}）："
                     + "；".join(f"{LABELS.get(k, k)}={eff.get(k)}" for k in CAPS if k in eff))
        lines.append(f"- 预算基线（config loop）：" + "；".join(f"{LABELS.get(k, k)}={base.get(k)}" for k in CAPS if k in base))
    else:
        lines.append("- 自主预算（当前生效=config 基线）：" + "；".join(f"{LABELS.get(k, k)}={eff.get(k)}" for k in CAPS if k in eff))
    lines.append("- 可调键与程序硬上限：" + "；".join(f"{k}≤{CAPS[k]}" for k in CAPS))
    lines.append("- **轮次和上下文是预算，不是配额**——按当前用途和任务量自己判断够不够："
                 "简单问答不用调；写程序 / 做复杂页面 / 多文件改造这类明显需要更多轮次时，"
                 "用 self.limits_set 把 max_rounds 和 hard_max_rounds 一起抬高（总闸也能抬到 "
                 f"{CAPS['hard_max_rounds']}），并写清理由。\n"
                 "- 调整：self.limits_set {\"set\":{\"max_rounds\":48,\"hard_max_rounds\":60},\"note\":\"写程序需要更多轮\"}；"
                 "恢复基线：self.limits_set {\"reset\":true}。只在任务确实需要时按上限定，不要无故拉满；调高会增加每次调用的 token 消耗。")
    return "\n".join(lines)
