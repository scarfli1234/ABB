"""群聊观察者（旁听助理）：不 @ 助手时，助手也像同事一样自己判断「说不说、问不问、悄悄记不记」。

每次群里有人发言（非纯应答），调度器 debounce 几秒把一批新消息交给 observe(cid)：
1. 组装上下文：群名/成员、最近讨论（含 AOA 自己说过的话，仅用于避免重复）、本群共享页签摘要、
   距上次发言时间、是否像在叫别的同事；
2. 一次模型调用输出 JSON：act = silent | speak | ask | check | note，可同时带 note；
3. 程序处理与兜底（不指望模型自觉）：
   - note：把「结论/决定/待办/需求/待确认」悄悄追加到文档型页签（默认「讨论纪要」，没有就建），去重；
   - speak/ask：冷却期内（默认 45s；被点名/直接叫助手除外）降级为静默；限长 90 字；和上一条重复的丢弃；
     用 chime_violation 以整段讨论为基准拦编造的时间/部门名；
   - check：用 run_round(group_chat=True) 带只读工具核实事实（数据/流程/安排冲突），
     只有确实对不上或需确认时才在群里问一句（≤120 字），没问题就保持安静；
   - 已看到的消息 id 存 data/group_observer.json，重启不重评、不刷屏；
   - 每次决策写 data/group_observer_log.jsonl（act/why/say/note/outcome）便于复盘调优。
"""
import datetime as dt
import json
import os
import re
import threading
import time

from . import config, grouppage, llm, store

_STATE_LOCK = threading.RLock()
_STATE = {"data": None}
_DEF_TAB = "讨论纪要"

_OBS_SYS = """你是公司工作群里的工作助理（大家叫你「助手」）。你不是主持人，不是裁判，也不刷存在感。
你的价值：让群里的工作讨论更清楚、少返工。你能做四件事：
① 悄悄把讨论沉淀到本群共享页签（note）；② 真正有价值时用一句话推进讨论（speak）；
③ 关键信息不清楚时问一个具体问题（ask）；④ 怀疑有人说的和实际数据/事实对不上时，先核实再决定要不要澄清（check）。
默认保持安静：没人需要你时，就只做 note，或者什么都不做。

【什么时候保持安静（不要 speak/ask）】
- 两个人正在快速来回对话、互相确认细节、寒暄、应答（好/收到/谢谢/嗯）、约时间、玩笑、私事；
- 别人在叫群里另一位同事（点名某位同事，或「你帮我看看」是对别人说的），不是叫你；
- 你的话只是附和、重复别人观点、复述刚说过的话，或者对推进讨论没有帮助；
- 你最近刚发过言（还在冷却期），或者你上一条已经表达过同样意思；
- 你不确定别人在说什么——宁可不说，或改用 ask 问一个具体问题。

【什么时候可以 speak / ask（说人话，像同事随口补一句）】
- 关键信息缺失、目标不清 → ask：一次只问最关键的一两个具体问题（最好就一个），简短、能推进（如「这个预算上限是多少？」）；
- 比较方案、反复争论、缺判断依据 → speak：补一个别人还没提到的关键点、风险或可执行建议；
- 有人直接问你、让你查或确认 → speak（涉及具体数据/事实用 check 查完再说）；
- 讨论形成了明确结论/分工/时间点 → 可以一句简短确认（speak），同时写 note。
- 风格：一句话为主，最多两句，≤60字；不用敬语套话，不「首先/其次/综上」，不说自己是AI，不评价人、不点名批评；
  不编造人名/时间/数字/部门（原文里没有的就别提，改成问题）；不要用「刚才提到/刚才说」这种复述句式。

【check：发现可能不对时先核实】
- 两种触发：① 你怀疑某条说法与实际数据/事实/流程/安排不符；② 群里提到本公司系统/服务器/数据/流程的具体事实或数字
  （如磁盘使用率、备份状态、审批流程、时间安排），而你觉得可能不准、或有现成只读工具能查——即使不是问你，也可以 check 核实。
- 在 check 里写清要核实什么（≤40字）。程序会给你只读工具去查；
  确实不一致 → 用一句话简短补充正确信息或问一句确认（对事不对人、不点名、不编造，≤60字）；
  核实没问题 → 保持安静。

【note：悄悄整理到群共享页签（任何 act 都可附带，也可单独 act=note）】
- 你维护的是群里的「讨论纪要」文档型页签（没有会自动新建；下面会给你它的当前全文）。
  每次 note 给的是**整合更新后的完整纪要全文**（程序会整篇替换旧内容）：
  note = {"target":"讨论纪要","content":"<完整 Markdown>"}
- 纪要结构固定、简洁不堆流水：
  # 讨论纪要：<主题>
  ## 已确认
  - 已明确的事实/口径/数字（只写一条，不重复）
  ## 待办
  - 负责人：事项（时间）
  ## 待确认
  - 还没答案的问题
  ## 风险 / 约束
  - 时间冲突、资源限制、前提条件
- 更新要求：把新信息合并进已有纪要；**同一件事只写一条**（如预算是多少就写一条，不要换成不同说法重复写）；
  已经答清的「待确认」移到「已确认」；不要丢失原有且仍有效的信息；不要把每条消息原样照抄；全文≤1500字。
- 如果这轮确实没有值得记的新信息 → note=null（别为了记而记）。只有实在只想追加一小行时才用 {"append":"- ..."}，优先整篇合并。
- 只记工作信息：不写隐私、薪酬细节、个人评价；原文有负责人/时间才写，不编造；
  群里随口说但没人确认、也没核实过的说法/数字，写进纪要时标注「（待核实）」，不要当成已确认事实。

只输出一个 JSON，不要任何多余文字：
{"act":"silent|speak|ask|check|note","why":"不超过20字的理由","say":"act=speak/ask时发群里的那句话（≤60字），其他为空","check":"act=check时要核实什么（≤40字），其他为空","note":{"target":"讨论纪要","content":"完整Markdown"} | {"target":"讨论纪要","append":"- ..."} | null}"""


# ------------------------------------------------------------------ 配置 / 状态
def _cfg(key, default):
    try:
        v = config.get("loop." + key)
    except Exception:  # noqa: BLE001
        v = None
    return default if v is None else v


def _state_path():
    return os.path.join(store._data_dir(), "group_observer.json")


def _load_state():
    with _STATE_LOCK:
        if _STATE["data"] is None:
            d = {}
            try:
                with open(_state_path(), encoding="utf-8") as f:
                    d = json.load(f) or {}
            except Exception:  # noqa: BLE001
                d = {}
            if not isinstance(d, dict):
                d = {}
            _STATE["data"] = d
        return _STATE["data"]


def _save_state():
    with _STATE_LOCK:
        try:
            p = _state_path()
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(_STATE["data"] or {}, f, ensure_ascii=False)
            os.replace(tmp, p)
        except Exception:  # noqa: BLE001
            pass


def page_context(cid, max_doc=3200):
    """给观察者看的群共享页签上下文：文档型页签给全文（便于整合重写），board 只给摘要。"""
    try:
        cur = grouppage.get(cid)
    except Exception as e:  # noqa: BLE001
        return f"（读取共享页签失败：{e}）"
    tabs = cur.get("tabs") or []
    if not tabs:
        return "（本群还没有共享页签；如需要可在 note 里给 target=\"讨论纪要\" 和 content，程序会自动新建）"
    out = []
    for t in tabs[:6]:
        if t.get("kind") == "doc":
            md = str(t.get("md") or "")
            body = md[:max_doc] + ("\n…（超出部分已截断）" if len(md) > max_doc else "")
            out.append(f"### 页签 {t['id']}「{t['title']}」文档型 doc（当前全文，{len(md)} 字）：\n{body or '（空）'}")
        else:
            out.append(f"### 页签 {t['id']}「{t['title']}」工具看板 board（{len(t.get('widgets') or [])} 个组件）")
    return "\n\n".join(out)


def _log(rec):
    try:
        rec = dict(rec)
        rec.setdefault("ts", dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        with open(os.path.join(store._data_dir(), "group_observer_log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            try:
                if os.path.getsize(os.path.join(store._data_dir(), "group_observer_log.jsonl")) > 400000:
                    pass
            except OSError:
                pass
    except Exception:  # noqa: BLE001
        pass


def recent_messages(cid, limit=20):
    """取最近 limit 条公开消息（含助手发言，供观察者知道自己说过什么）。"""
    from . import conv
    with conv._LOCK:
        c = conv._conn()
        try:
            rows = c.execute(
                "SELECT id, author, author_name, role, content, created FROM conv_msg "
                "WHERE cid=? AND private_to IS NULL ORDER BY id DESC LIMIT ?",
                (cid, max(1, min(40, int(limit))))).fetchall()
        finally:
            c.close()
    return [dict(r) for r in reversed(rows)]


def _fmt_line(r):
    try:
        hm = dt.datetime.fromtimestamp(int(r.get("created") or 0)).strftime("%m-%d %H:%M")
    except Exception:  # noqa: BLE001
        hm = ""
    who = "助手(你)" if r.get("role") == "assistant" else (r.get("author_name") or r.get("author") or "成员")
    txt = " ".join(str(r.get("content") or "").split())
    if len(txt) > 500:
        txt = txt[:500] + "…"
    return f"[{hm}] {who}：{txt}"


def _last_ai_ts(cid):
    for r in reversed(recent_messages(cid, 20)):
        if r.get("role") == "assistant":
            return int(r.get("created") or 0)
    return 0


def _mentions_assistant(text):
    return bool(re.search(r"(助手|@AI|AI助理|小太|AOA)", text or "", re.I))


def _addressed_colleague(new_msgs, members):
    """这批消息是否像在叫群里另一位同事（@了别人）。返回名字或空。"""
    text = "\n".join(str(r.get("content") or "") for r in new_msgs)
    for m in (members or []):
        nm = str(m.get("name") or "").strip()
        un = str(m.get("username") or "").strip()
        if not nm or nm == "助手":
            continue
        if nm and ("@" + nm) in text:
            return nm
        if un and ("@" + un) in text:
            return nm or un
    return ""


def _parse_decision(raw):
    s = str(raw or "").strip()
    if not s:
        return {}
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```\s*$", "", s)
    cands = [s]
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        sub = s[i:j + 1]
        cands += [sub, re.sub(r",\s*([}\]])", r"", sub)]
    for cand in cands:
        try:
            v = json.loads(cand)
            if isinstance(v, dict):
                return v
        except Exception:  # noqa: BLE001
            continue
    return {}


def _clean_say(s, limit=90):
    t = str(s or "").strip()
    t = t.strip("\"'“”‘’「」")
    t = re.sub(r"^(助手|AOA|AI)\s*[:：]\s*", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t.replace("\r", " ").replace("\n", " ")).strip()
    if len(t) > limit:
        t = t[:limit].rstrip("，,；;、 ") + "…"
    return t


# ------------------------------------------------------------------ note：悄悄整理到群共享页签
def apply_note(cid, note, trigger_user=None):
    """把观察者给的 note 落到文档型页签（默认「讨论纪要」）：
    - content：整合后的完整纪要 → 整篇替换（相同则跳过；新内容比旧内容短一半以上则拒绝，防误删）；
    - append：在末尾追加一小段（相同内容跳过）。
    返回处理结果字符串（noted:xxx / duplicate / shrink_rejected / skip / fail:...）。
    """
    if isinstance(note, str):
        note = {"append": note}
    if not isinstance(note, dict):
        return "skip"
    content = str(note.get("content") or note.get("full") or note.get("md") or "").strip()
    append = str(note.get("append") or "").strip()
    if not content and not append:
        append = str(note.get("text") or "").strip()
    if not content and not append:
        return "skip"
    target = str(note.get("target") or note.get("title") or note.get("tab") or _DEF_TAB).strip()[:30] or _DEF_TAB

    def _find(cfg, name):
        for t in cfg.get("tabs") or []:
            if t["id"] == name or t["title"] == name:
                return t
        for t in cfg.get("tabs") or []:
            if name and name in t["title"]:
                return t
        return None

    def _ensure_doc(cur, name):
        tab = _find(cur, name)
        if tab is None and name != _DEF_TAB:
            tab = _find(cur, _DEF_TAB)
        if tab is not None and tab.get("kind") != "doc":
            tab = _find(cur, _DEF_TAB)
        return tab

    cur = grouppage.get(cid)
    tab = _ensure_doc(cur, target)
    if content:
        content = content[:8000]
        if tab is None:
            try:
                r = grouppage.add_tab(cid, title=target, kind="doc", md=content, actor="assistant", actor_name="助手")
                return f"noted:新建页签「{r['tab']['title']}」并记录"
            except Exception as e:  # noqa: BLE001
                return f"fail:{e}"
        old_md = str(tab.get("md") or "")
        norm = lambda x: " ".join(str(x or "").split())
        if norm(content) == norm(old_md):
            return "duplicate"
        if len(old_md) > 120 and len(content) < max(60, int(len(old_md) * 0.45)):
            return "shrink_rejected"
        try:
            grouppage.update_tab(cid, tab["id"], md=content, actor="assistant", actor_name="助手")
            return f"noted:更新「{tab['title']}」({tab['id']})"
        except Exception as e:  # noqa: BLE001
            return f"fail:{e}"
    # append 分支
    append = append[:1500]
    if tab is None:
        try:
            r = grouppage.add_tab(cid, title=target, kind="doc", md=append, actor="assistant", actor_name="助手")
            return f"noted:新建页签「{r['tab']['title']}」并记录"
        except Exception as e:  # noqa: BLE001
            return f"fail:{e}"
    md = str(tab.get("md") or "")
    probe = " ".join(append.split())[:40]
    if probe and probe in " ".join(md.split()):
        return "duplicate"
    try:
        grouppage.update_tab(cid, tab["id"], append=append, actor="assistant", actor_name="助手")
        return f"noted:追加到「{tab['title']}」({tab['id']})"
    except Exception as e:  # noqa: BLE001
        return f"fail:{e}"


# ------------------------------------------------------------------ check：用只读工具核实后再决定要不要问
def _run_check(cid, new_msgs, rows, dec, trigger_user, run_round):
    from . import conv
    user = trigger_user or {"username": "", "name": "群成员", "dept": "", "scope": "self"}
    chk = str(dec.get("check") or dec.get("why") or "").strip()[:100]
    news = "\n".join(f"{r.get('author_name') or ''}：{r.get('content') or ''}" for r in new_msgs[-4:])
    hist = conv.history_for(cid, user.get("username") or "", 12)
    signal = ("[群聊旁听·核查] 群里有人说：\n" + news + "\n\n你觉得可能有问题/需要核实的是：" + chk +
              "。请先用只读工具核实（必要时 grp.history 看上下文）。若确实与实际数据/事实/流程不符、或需要向群里确认，"
              "用一句话在群里问清楚（≤60字，具体指出哪里不一致或要确认什么，对事不对人、不要编造）；"
              "若核实没问题，answer 只输出：无需发言。")
    try:
        result = run_round(signal, user, "personal", history=hist, group_chat=True, conv_id=cid)
    except Exception as e:  # noqa: BLE001
        _log({"cid": cid, "act": "check", "outcome": f"error:{e}"})
        return ""
    ans = str(result.get("answer") or "").strip()
    if not ans or re.search(r"(无需发言|不需要发言|不用发言|无需在群里)", ans):
        return ""
    ans = _clean_say(ans, 120)
    # 去掉内部口吻
    ans = re.sub(r"^\[?群聊旁听[^：:]*[：:]\s*", "", ans)
    ans = re.sub(r"^(核查结论|核查结果|核实结果|结论)[：:]\s*", "", ans)
    return ans if len(ans) >= 4 else ""


# ------------------------------------------------------------------ 入口
def observe(cid, run_round=None, trigger_user=None):
    """观察一批新消息并决定：静默/悄悄整理/发言/提问/核实。返回处理摘要（便于测试与日志）。"""
    cid = str(cid or "").strip()
    if not cid:
        return {"act": "silent", "reason": "no cid"}
    state = _load_state()
    st = state.get(cid) if isinstance(state.get(cid), dict) else {}
    seen = int(st.get("seen_id") or 0)
    hist_n = int(_cfg("group_observer_history", 18) or 18)
    rows = recent_messages(cid, max(8, min(30, hist_n)))
    if not rows:
        return {"act": "silent", "reason": "no rows"}
    latest_id = int(rows[-1].get("id") or 0)
    new = [r for r in rows if r.get("role") == "user" and int(r.get("id") or 0) > seen]
    if not new:
        state[cid] = {"seen_id": latest_id, "last_eval_ts": time.time()}
        _save_state()
        return {"act": "silent", "reason": "no new"}

    from . import conv
    cooldown = float(_cfg("group_speak_cooldown_sec", 45))
    note_on = bool(_cfg("group_note_enabled", True))
    last_ts = _last_ai_ts(cid)
    since = (time.time() - last_ts) if last_ts else 1e9
    members = conv.members(cid) or []
    title = ""
    try:
        cv = conv.get_conv(cid) or {}
        title = cv.get("title") or ""
    except Exception:  # noqa: BLE001
        pass
    member_txt = "、".join(f"{m.get('name') or m.get('username')}({m.get('dept') or '—'})" for m in members) or "（未知）"
    colleague = _addressed_colleague(new, members)
    mentioned = _mentions_assistant("\n".join(str(r.get("content") or "") for r in new))
    gdesc = page_context(cid)

    new_ids = {r.get("id") for r in new}
    hist_lines = []
    for r in rows:
        if r.get("role") == "user" and r.get("id") in new_ids:
            continue
        hist_lines.append(_fmt_line(r))
    if len(hist_lines) > 16:
        hist_lines = hist_lines[-16:]
    new_lines = [_fmt_line(r) for r in new[-8:]]
    now_txt = dt.datetime.now().strftime("%Y-%m-%d %H:%M %A")
    if since > 3600:
        since_txt = "很久（1 小时以上）或从未发言"
    else:
        since_txt = f"{int(since)} 秒"
    prompt = (f"群名：{title or '（未命名）'}\n群成员：{member_txt}\n现在时间：{now_txt}\n\n"
              f"【最近讨论（按时间顺序，最后一条最新；含你自己说过的话，只用于避免重复）】\n"
              + ("\n".join(hist_lines) if hist_lines else "（暂无更早的消息）") + "\n\n"
              f"【本次新消息（需要你判断/整理）】\n" + "\n".join(new_lines) + "\n\n"
              f"【状态】距你上次在群里发言：{since_txt}（冷却 {int(cooldown)} 秒；非点名情况下冷却内不要主动 speak/ask）"
              + (f"\n【提示】这批消息像是在叫群里的「{colleague}」，不是叫你；除非确实发现明显问题，否则保持安静（可只记 note）。" if colleague else "")
              + ("\n【提示】这批消息点名/提到了你，可以正常回应。" if mentioned else "")
              + f"\n\n【本群共享页签现状】\n{gdesc}\n\n请输出 JSON。")

    act, say, why, note_res, raw = "silent", "", "", "", ""
    spoke = False
    try:
        res = llm.chat([{"role": "system", "content": _OBS_SYS}, {"role": "user", "content": prompt}],
                       max_tokens=560, temperature=0.2)
        raw = (res.get("content") or "").strip()
        dec = _parse_decision(raw)
    except Exception as e:  # noqa: BLE001
        dec = {}
        _log({"cid": cid, "act": "silent", "outcome": f"llm_error:{e}"})
    if not dec:
        act = "silent"
        why = "模型未给出有效决策"
    else:
        act = str(dec.get("act") or "silent").strip().lower()
        if act not in ("silent", "speak", "ask", "check", "note"):
            act = "silent"
        why = str(dec.get("why") or "")[:60]
        say = _clean_say(dec.get("say") or "")
        note = dec.get("note")
        if note and note_on:
            note_res = apply_note(cid, note, trigger_user)
        elif isinstance(note, (dict, str)) and not note_on:
            note_res = "disabled"

        # ---- 发言类动作的兜底校验 ----
        if act in ("speak", "ask"):
            origin = "\n".join(str(r.get("content") or "") for r in rows if r.get("role") == "user")
            if not say or len(say) < 2:
                act, say = "silent", ""
            elif since < cooldown and not mentioned:
                _log({"cid": cid, "act": act, "why": why, "say": say, "outcome": "cooldown_skip"})
                act, say = "silent", ""
            elif similar(say, conv.last_ai_text(cid) or ""):
                _log({"cid": cid, "act": act, "why": why, "say": say, "outcome": "duplicate_skip"})
                act, say = "silent", ""
            else:
                v = conv.chime_violation(say, origin)
                if v:
                    _log({"cid": cid, "act": act, "why": why, "say": say, "outcome": f"violation:{v}"})
                    act, say = "silent", ""
                else:
                    try:
                        conv.add_msg(cid, "assistant", "助手", "assistant", say)
                        spoke = True
                    except Exception as e:  # noqa: BLE001
                        _log({"cid": cid, "act": act, "say": say, "outcome": f"send_fail:{e}"})
                        act, say = "silent", ""
        elif act == "check":
            if run_round is None:
                act = "silent"
                why = why or "无 run_round"
            else:
                ans = _run_check(cid, new, rows, dec, trigger_user, run_round)
                if ans:
                    try:
                        conv.add_msg(cid, "assistant", "助手", "assistant", ans)
                        say, spoke = ans, True
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    act = "silent"
                    why = (why + "·核实无问题")[:60]

    outcome = "spoke" if spoke else ("noted" if str(note_res).startswith("noted") else "silent")
    _log({"cid": cid, "act": act, "why": why, "say": say[:200], "note": note_res, "outcome": outcome,
          "new": [int(r.get("id") or 0) for r in new]})
    if act in ("speak", "ask", "check") and say:
        try:
            store.audit("assistant", "助手", "", "personal", "", "conv", "",
                        "conv.observe", json.dumps({"cid": cid, "act": act, "say": say[:160], "why": why}, ensure_ascii=False), True)
        except Exception:  # noqa: BLE001
            pass
    state[cid] = {"seen_id": latest_id, "last_eval_ts": time.time(),
                  "last_act": act, "last_outcome": outcome}
    _save_state()
    return {"act": act, "say": say, "why": why, "spoke": spoke, "note": note_res, "outcome": outcome}


def similar(a, b):
    from . import conv
    return conv.similar(a, b)
