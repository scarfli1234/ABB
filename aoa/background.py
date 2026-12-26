# -*- coding: utf-8 -*-
"""后台自主学习调度（2026-12-24 加）：程序兜底「空闲即学、有人来即停、断点续读」。

机制（都是程序保证，不靠模型自觉）：
- 员工请求优先：/api/chat 处理中 human_begin() 计数；任何 POST 操作 human_touch() 并置抢占标志 _PREEMPT。
- 抢占：后台学习会话里 core.run_round(study=True, should_stop=...) 在每轮开始前检查 should_stop()
  （抢占标志或员工活跃）→ 立即停止，stop_reason=preempted；本轮损失没关系，进度都在状态/索引/记忆里。
- 空闲即学：后台线程每 poll_sec 秒看一次：enabled 且 无员工活跃 且 空闲 ≥ idle_gap_sec → 开一轮学习
  （同时只有一个后台会话 _RUNNING）；学完冷却 cooldown_sec 后若仍空闲继续下一轮。
- 它知道自己的计划与断点：每轮提示词注入（计划记忆全文 p7_card_selfstudy.md + 程序记录的上次停点/答复 + 数据进度），
  学习内容由 AOA 自己用只读动作（files.* / memory.* 等）去读、自己写记忆。
- 程序只做调度/状态/进度注入，不替它读、不替它总结。
"""
import json
import os
import threading
import time

from . import config

_LOCK = threading.Lock()
_HUMAN = {"active": 0, "last": 0.0}
_PREEMPT = threading.Event()
_RUNNING = threading.Event()
_THREAD = None
_SC_TS = {"ts": 0.0, "ok": True, "issues": [], "fail_streak": 0}
_HR_TS = {"ts": 0.0}          # 用户习惯自省的上次跑时间
_UPDATE_TS = {"ts": 0.0}      # 仓库更新检查的上次时间
_LAST_END = {"ts": 0.0}


def _cfg():
    return config.get("background") or {}


def _data_dir():
    d = config.pdir("data_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    os.makedirs(d, exist_ok=True)
    return d


def state_path():
    return os.path.join(_data_dir(), "background_state.json")


def load_state():
    try:
        with open(state_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def save_state(st):
    p = state_path()
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    except Exception:  # noqa: BLE001
        pass


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ 人类活动 / 抢占

def human_begin():
    with _LOCK:
        _HUMAN["active"] += 1
        _HUMAN["last"] = time.time()
    _PREEMPT.set()


def human_end():
    with _LOCK:
        _HUMAN["active"] = max(0, _HUMAN["active"] - 1)
        _HUMAN["last"] = time.time()


def human_touch(preempt=True):
    """记录有过员工操作（POST）；默认同时置抢占，让后台会话在下一轮前停。"""
    with _LOCK:
        _HUMAN["last"] = time.time()
    if preempt:
        _PREEMPT.set()


def human_busy():
    with _LOCK:
        return _HUMAN["active"] > 0


def idle_seconds():
    with _LOCK:
        last = _HUMAN["last"]
    if not last:
        return 1e9
    return max(0.0, time.time() - last)


def is_preempted():
    return _PREEMPT.is_set() or human_busy()


def is_running():
    return _RUNNING.is_set()


def is_idle_enough():
    gap = float(_cfg().get("idle_gap_sec") or 60)
    return (not human_busy()) and idle_seconds() >= gap


# ------------------------------------------------------------------ 计划 / 断点注入

def _read_plan_memory():
    try:
        from . import memory
        name = str(_cfg().get("plan_memory") or "p7_card_selfstudy.md")
        p = os.path.join(memory.root(), name)
        if os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                txt = f.read()
            # 计划记忆会越写越长：头尾都保留（头=目标/规则，尾=最新进度/下次从哪继续），中间过长时折叠
            if len(txt) > 6000:
                txt = txt[:2200] + "\n…（中间部分已折叠；需要全文可用 files.read 读 memory/" + name + "）…\n" + txt[-3200:]
            return txt, name
    except Exception:  # noqa: BLE001
        pass
    return "（还没有计划记忆文件，先用 memory.append 建立你自己的学习计划与进度）", "p7_card_selfstudy.md"


def data_progress_text():
    lines = []
    try:
        from . import memory
        h = memory.health()
        lines.append(f"分层记忆：p7 记忆文件 {len(h.get('files') or [])} 个")
    except Exception as e:  # noqa: BLE001
        lines.append(f"记忆状态不可用：{type(e).__name__}: {str(e)[:80]}")
    lines.append("（核心版未绑定具体业务数据源；扩展数据接入后可在此补充数据进度）")
    return "\n".join(lines)


def _mem_health_hint():
    """程序体检：只给模型提示（体积/条目/缺日期），不替它改记忆；由它自己决定怎么合并精简。"""
    try:
        from . import memory
        return memory.health_text(limit=8)
    except Exception as e:  # noqa: BLE001
        return f"（记忆体检暂不可用：{e}）"


def build_prompt(st):
    plan_txt, plan_name = _read_plan_memory()
    last = ""
    if st.get("sessions"):
        last = (f"程序记录：已完成 {st.get('sessions')} 次后台学习；上次 {st.get('last_end', '—')} 结束"
                f"（stop_reason={st.get('last_stop_reason', '—')}，{st.get('last_rounds', 0)} 轮）。\n"
                f"上次你的结束语：\n{(st.get('last_answer') or '')[:900]}\n")
    return (
        "【后台自主学习会话 · 不是员工请求】\n"
        "现在没有员工在用你，这是你的长期学习时间：按你自己的计划，用只读动作（files.read/files.list/memory.* 等，动作目录里只放行只读与记忆动作）慢慢了解你能接触到的资料与业务知识，为以后更快上手处理需求做准备。\n"
        "🔴 员工优先：系统一旦检测到员工发起请求，会立刻置抢占标志，程序会在下一轮开始前强制停止本轮（stop_reason=preempted）。"
        "本轮没做完完全没关系，损失一轮不要紧——只要把「读到哪、学到什么、下次从哪继续」写清楚，下次从断点继续。\n"
        "🔴 本会话限制：只能用只读动作 + 自己的记忆动作（目录里已无写系统/改代码/重启/改页面动作），不得修改任何业务数据。\n\n"
        "【你的长期学习计划与进度记忆（" + plan_name + "，你自己维护）】\n" + plan_txt + "\n\n"
        f"{last}"
        "【程序实时进度（真实）】\n" + data_progress_text() + "\n\n"
        "【不重复 / 断点续读规则（程序已兜底）】\n"
        "- 每轮先看上面的进度和上次结束语，直接从断点继续；**不要重新从头全量扫描/重读已读文件**。\n"
        "- 文件有更新时只补读变化，不用全量重来；重复读同一范围会被程序跳过并计数。\n\n"
        "【程序·记忆体检提示（只提示，不改你的内容）】\n" + _mem_health_hint() + "\n\n"
        "【本轮怎么做（小小一步即可）】\n"
        "1) 先看计划记忆，决定本轮做哪一小步：例如 files.list/files.read 读一份资料 → 把理解写进记忆（memory.append / memory.update，每条带来源+日期）；\n"
        "2) 把新认识写进分层记忆卡（p7_card_* / 可选 p7_kb_* 业务档案）：按对象分卡（人/部门/流程/项目/技术），同一件事只在一张卡写细节，跨卡引用即可；\n"
        "3) 结束时 answer 说清：本轮读了什么、学到什么、下次从哪继续。\n"
        "4) 不要编造：只写你真的读到的内容；没读到/失败如实记下。\n"
        "5) 隐私与内容边界：只记工作职责与流程要点；不写薪酬/证件/家庭等敏感个人细节；不写对个人的评价（绩效/态度/性格/能力判断）；听说的不确定的事不写。\n"
        "6) 记忆归属与核实：写事实带来源与日期；引用可能变化的现状数字前先用只读动作核实；发现旧记录与事实不符，自己去更正并写一条「为什么会错」的教训，不留新旧矛盾。\n"
        "7) 若记忆体检提示卡片接近上限/缺来源，本轮先按提示自己用 memory.update 合并精简或补来源，改完可 memory.health 复查；"
        "只有你自己反复维护不好、或确实需要人手纠正时，才会由人在对话里指导、最后才直接协助更正你的记忆。\n"
        f"时间：{_now()}\n"
    )


# ------------------------------------------------------------------ 一轮学习

def _log(rec):
    try:
        p = os.path.join(_data_dir(), "background_log.jsonl")
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False)[:4000] + "\n")
    except Exception:  # noqa: BLE001
        pass


def run_session_once(trigger="idle"):
    """跑一轮后台学习。返回摘要 dict；不满足空闲/已在跑则返回 None。"""
    if _RUNNING.is_set():
        return None
    if not _cfg().get("enabled"):
        return None
    if human_busy():
        return None
    _RUNNING.set()
    _PREEMPT.clear()
    st = load_state()
    st.setdefault("sessions", 0)
    t0 = time.time()
    start = _now()
    out = {"ok": True, "trigger": trigger, "start": start}
    try:
        from . import core
        user = dict(_cfg().get("bg_user") or {"username": "aoa_bg", "name": "后台学习", "dept": "", "scope": "all"})
        user.setdefault("scope", "all")
        user.setdefault("username", "aoa_bg")
        user.setdefault("name", "后台学习")
        res = core.run_round(build_prompt(st), user, "personal", history=[], study=True,
                             should_stop=lambda: _PREEMPT.is_set() or human_busy())
        st["sessions"] = int(st.get("sessions") or 0) + 1
        st["last_start"] = start
        st["last_end"] = _now()
        st["last_rounds"] = res.get("rounds")
        st["last_stop_reason"] = res.get("stop_reason")
        st["last_answer"] = (res.get("answer") or "")[:1500]
        st["last_actions"] = [c.get("what") for c in (res.get("changes") or [])][:10]
        out.update({"ok": True, "rounds": res.get("rounds"), "stop_reason": res.get("stop_reason"),
                    "answer": (res.get("answer") or "")[:600], "actions": st["last_actions"],
                    "elapsed": round(time.time() - t0, 1)})
    except Exception as e:  # noqa: BLE001
        st["last_start"] = start
        st["last_end"] = _now()
        st["last_stop_reason"] = "error"
        st["last_answer"] = f"{type(e).__name__}: {str(e)[:300]}"
        out.update({"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"})
    finally:
        _RUNNING.clear()
        _LAST_END["ts"] = time.time()
        save_state(st)
        _log(out)
    return out


# ------------------------------------------------------------------ 常驻循环

def _selfcheck_tick():
    """自检调度：按 self.check_policy 的策略跑 selfcheck（含自愈）。独立于学习开关。"""
    try:
        import time as _t
        from . import selfcheck
        pol = selfcheck.policy()
        if not pol.get("enabled", True):
            return
        now = _t.time()
        last = float(_SC_TS["ts"] or 0)
        if now - last < int(pol.get("interval_sec", 300)):
            return
        _SC_TS["ts"] = now
        # 单次偶发失败不立刻修：连续 N 次失败才带 repair（N 与 auto_repair 均可一句话改）
        _fail = int(_SC_TS.get("fail_streak") or 0)
        need_repair = bool(pol.get("auto_repair", True)) and (_fail + 1 >= int(pol.get("fail_streak", 2)))
        r = selfcheck.run(repair_mode=need_repair)
        if r.get("ok"):
            _SC_TS["fail_streak"] = 0
        else:
            _SC_TS["fail_streak"] = _fail + 1
            # 自愈兜底：自己体检能定位到的层面（模块加载失败/页面/自研页）主动修一轮。
            # 仅当失败持续（与 auto_repair 同门槛）且本次修复没让体检通过时触发，避免噪声。
            if (bool(pol.get("auto_repair", True))
                    and (_fail + 1 >= int(pol.get("fail_streak", 2)))):
                try:
                    from . import healer
                    hr = healer.self_heal("all")
                    if hr.get("ok"):
                        r = selfcheck.run(repair_mode=False)
                        if r.get("ok"):
                            _SC_TS["fail_streak"] = 0
                except Exception:  # noqa: BLE001
                    pass
        _SC_TS["ok"] = bool(r.get("ok"))
        _SC_TS["issues"] = (r.get("issues") or [])[:3]
        _SC_TS["ts"] = now
        try:
            from . import store
            store.audit("selfcheck", "自检", "", "personal", "all", "auth", "", "selfcheck.tick",
                        json.dumps({"ok": r.get("ok"), "issues": (r.get("issues") or [])[:3]})[:300], bool(r.get("ok")))
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def _habit_review_tick():
    """用户习惯自省调度：每 30 分钟跑一次（固定间隔，不是每个用户每轮都 LLM）。
    只在空闲时跑；给当前管理员/最近活跃用户做一次习惯自省（产出建议，不改任何东西）。"""
    try:
        now = time.time()
        if now - float(_HR_TS["ts"] or 0) < 1800:
            return
        _HR_TS["ts"] = now
        if human_busy():
            return
        from . import habit_review
        # 跑最近活跃的用户（默认 admin）；失败不影响主循环
        r = habit_review.run(_cfg().get("habit_review_user") or "admin")
        if r.get("ok"):
            try:
                from . import store
                store.audit("habit_review", "习惯自省", "", "personal", "all", "auth", "",
                            "habit_review.tick", json.dumps({"note": r.get("note"), "n": len(r.get("habits") or [])})[:300], True)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


def _updates_tick():
    """更新检查：每 6 小时去仓库读一次 updates.md，发现「新能力」就记一条通知（不自动加）。"""
    try:
        now = time.time()
        if now - float(_UPDATE_TS["ts"] or 0) < 6 * 3600:
            return
        _UPDATE_TS["ts"] = now
        from . import updates
        r = updates.check(force=True)
        if r.get("ok") and r.get("new"):
            try:
                from . import store
                store.audit("updates", "更新", "", "personal", "all", "auth", "",
                            "updates.found", json.dumps({"n": len(r["new"])})[:200], True)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


def _loop():
    while True:
        try:
            cfg = _cfg()
            poll = max(3, min(60, int(cfg.get("poll_sec") or 10)))
            time.sleep(poll)
            _selfcheck_tick()
            _habit_review_tick()
            _updates_tick()
            if not cfg.get("enabled"):
                continue
            if _RUNNING.is_set() or human_busy():
                continue
            if idle_seconds() < float(cfg.get("idle_gap_sec") or 60):
                continue
            cool = float(cfg.get("cooldown_sec") or 5)
            if _LAST_END["ts"] and (time.time() - _LAST_END["ts"]) < cool:
                continue
            run_session_once(trigger="idle")
        except Exception:  # noqa: BLE001
            time.sleep(5)


def start():
    """在 server.main() 里启动常驻后台线（幂等）。"""
    global _THREAD
    if _THREAD is not None and _THREAD.is_alive():
        return
    _THREAD = threading.Thread(target=_loop, name="aoa-bg-study", daemon=True)
    _THREAD.start()


def status_text():
    st = load_state()
    plan_txt, plan_name = _read_plan_memory()
    lines = [
        "后台自主学习状态（程序兜底：空闲即学 / 有人来即停 / 断点续读）",
        f"开关 enabled={bool(_cfg().get('enabled'))}｜空闲阈值 {_cfg().get('idle_gap_sec', 60)}s｜一轮最多 {_cfg().get('max_rounds', 4)} 轮｜轮间冷却 {_cfg().get('cooldown_sec', 5)}s",
        f"员工活跃={human_busy()}（进行中请求 {_HUMAN['active']}）｜抢占标志={_PREEMPT.is_set()}｜后台会话运行中={_RUNNING.is_set()}｜已空闲 {int(idle_seconds()) if idle_seconds() < 1e8 else '∞'}s",
        f"累计学习 {st.get('sessions', 0)} 轮｜上次 {st.get('last_end', '—')} 结束（{st.get('last_stop_reason', '—')}，{st.get('last_rounds', 0)} 轮）"
        + (f"｜动作 {','.join(st.get('last_actions') or [])}" if st.get("last_actions") else ""),
        "上次结束语：" + ((st.get("last_answer") or "（无）")[:400]).replace("\n", " "),
        "计划记忆（" + plan_name + "）：" + plan_txt[:600].replace("\n", " "),
        "数据进度：\n" + data_progress_text(),
    ]
    return "\n".join(lines)
