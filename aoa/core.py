"""有界自主循环（内核）：一次唤醒 = 多轮自主执行，直到办完或达到上限。

  唤醒 → 看（召回清单 → 选 ≤6 样读取）→ [判断（严格 JSON）→ 改（≤4 处动作）→ 回传结果] × ≤max_rounds → 记 → 停
  · 每轮动作结果自动回传下一轮，模型可连续「读代码→改代码→验证→重启」，不需要用户反复说继续
  · 需要查资料/看代码时直接把读动作放进 changes（下一轮就能看到输出），不许以「需要查看」为由停下问用户
  · 不需要改就明说并结束（need=stop）—— 正常结论，不是失败。
风险等级由 guard 按动作预设；模型只能建议加严，不能降级。审批策略由配置决定（开发期 dev_no_approval=true 直改留痕）。
"""
import datetime as dt
import json
import os
import re
import time

from . import config, guard, hands, impact, limits as limits_mod, llm, memory, protocol, rbac, restart, store, taskstate, tickets
from .hands import util as hand_util
from .core_prompt import *  # noqa: F401,F403  (提示词/文本判定从 core_prompt 回填，符号不变)

PAGE_LABEL = {"personal": "个人页面", "dept": "部门页面", "company": "公司页面"}

_TOOL_CONFIRM_RE = re.compile(
    r"^(好|好的|好吧|行|可以|要|对|嗯|嗯嗯|ok|okay|好呀|好啊|做吧|弄吧|来吧|"
    r"做成工具吧?|好[，, ]?做成工具吧?|可以[，, ]?做成工具吧?|帮我做成工具|那就做成工具吧?|就做成工具吧?)[。.!！~～]*$",
    re.I)


def _catalog_scope(catalog, conv_id="", group_chat=False, study=False):
    """按会话类型裁剪动作目录：
    - 群聊自动接话/后台学习：只留只读 + memory +（群聊）grp.*；
    - 非群聊会话：不挂 grp.*；
    - 群聊里 @ 它做事（conv_id 非空、非自动接话/学习）：去掉 page.*——群里做页面/看板只能用 grp.*
      改本群共享页签（全群可见）；page.* 改的是个人页面（默认发起人自己的，群里同事看不到），群里极易做错地方。
    """
    if group_chat or study:
        _GROUP_OK = {"memory.append", "memory.update", "memory.forget"}
        catalog = [a for a in catalog if (a["kind"] == "read" and not (study and a["id"].startswith("grp.")))
                   or a["id"] in _GROUP_OK or (bool(group_chat) and a["id"].startswith("grp."))]
    if not conv_id:
        catalog = [a for a in catalog if not a["id"].startswith("grp.")]
    elif not group_chat and not study:
        catalog = [a for a in catalog if not a["id"].startswith("page.")]
    return catalog


def _is_tool_confirm(text, last_asst):
    """员工这句是否在对上一条助手「要不要做成工具」的建议说“好”。"""
    t = " ".join(str(text or "").split()).strip()
    a = str(last_asst or "")
    if not t or len(t) > 18:
        return False
    if "工具" not in a or ("做成" not in a and "小工具" not in a):
        return False
    if _TOOL_CONFIRM_RE.match(t):
        return True
    tt = t.lower()
    return ("做成工具" in tt or "做个小工具" in tt or "做成小工具" in tt) and len(t) <= 18

_READ_ACTIONS = ("files.read", "files.search", "files.list")
_WRITE_PATH_RE = re.compile(r"^files\.(write|edit|revert)$")

def _norm_path(p):
    s = str(p or "").replace("\\", "/").strip()
    low = s.lower()
    for pre in (os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep,):
        if low.startswith(pre):
            s = s[len(pre):]
            break
    return s.lstrip("./").lower()


def _read_params(how):
    d = how if isinstance(how, dict) else hand_util.parse_args(how)
    return d if isinstance(d, dict) else {}


def _iv(d, *names):
    v = hand_util.pick_any(d, *names)
    if v is None or str(v).strip() == "":
        return 0
    try:
        return int(float(str(v).strip().lstrip("L线行").strip()))
    except Exception:  # noqa: BLE001
        return 0


def _dup_read(cache, aid, how, rnd):
    """检查是否在本次任务里重复读取同一范围/同一搜索；重复返回说明并计数，非重复返回 None（执行后再 _remember_read）。"""
    d = _read_params(how)
    if aid == "files.read":
        path = _norm_path(hand_util.pick_any(d, "path", "file", "文件", "路径") or "")
        if not path:
            return None
        sl = _iv(d, "start_line", "from_line", "line", "起始行", "行号")
        ln = _iv(d, "lines", "num_lines", "max_lines", "行数", "读几行")
        off = _iv(d, "offset", "start", "pos", "起始", "偏移")
        limit = _iv(d, "limit", "max_chars", "字符")
        if sl > 0 or ln > 0:
            bucket, s, take = "lines", max(1, sl or 1), max(1, ln or 400)
        else:
            bucket, s = "chars", max(0, off) + 1
            take = max(800, limit or int(config.get("hands.files.max_read_chars") or 12000))
        e = s + take - 1
        label = f"{path} " + (f"L{s}-{e}" if bucket == "lines" else f"字符{s}-{e}")
        for rs, re_, rr in cache[bucket].get(path, []):
            inter = min(e, re_) - max(s, rs) + 1
            if inter > 0 and inter / max(1, e - s + 1) >= 0.5:
                cache["dups"] += 1
                return {"label": label, "prev_round": rr}
        return None
    if aid == "files.search":
        pat = str(hand_util.pick_any(d, "pattern", "q", "query", "关键词", "搜索", "匹配") or "").strip().lower()
        path = _norm_path(hand_util.pick_any(d, "path", "dir", "目录") or "")
        key = f"search:{path}:{pat}"
        if key in cache["keys"]:
            cache["dups"] += 1
            return {"label": f"搜索「{pat}」", "prev_round": cache["keys"][key]}
        return None
    if aid == "files.list":
        key = "list:" + _norm_path(hand_util.pick_any(d, "path", "dir", "目录") or ".")
        if key in cache["keys"]:
            cache["dups"] += 1
            return {"label": f"列目录 {key[5:]}", "prev_round": cache["keys"][key]}
        return None
    return None


def _remember_read(cache, aid, how, rnd):
    d = _read_params(how)
    if aid == "files.read":
        path = _norm_path(hand_util.pick_any(d, "path", "file", "文件", "路径") or "")
        if not path:
            return ""
        sl = _iv(d, "start_line", "from_line", "line", "起始行", "行号")
        ln = _iv(d, "lines", "num_lines", "max_lines", "行数", "读几行")
        off = _iv(d, "offset", "start", "pos", "起始", "偏移")
        limit = _iv(d, "limit", "max_chars", "字符")
        if sl > 0 or ln > 0:
            bucket, s, take = "lines", max(1, sl or 1), max(1, ln or 400)
        else:
            bucket, s = "chars", max(0, off) + 1
            take = max(800, limit or int(config.get("hands.files.max_read_chars") or 12000))
        e = s + take - 1
        cache[bucket].setdefault(path, []).append((s, e, rnd))
        label = f"{path} " + (f"L{s}-{e}" if bucket == "lines" else f"字符{s}-{e}")
    elif aid == "files.search":
        pat = str(hand_util.pick_any(d, "pattern", "q", "query", "关键词", "搜索", "匹配") or "").strip().lower()
        path = _norm_path(hand_util.pick_any(d, "path", "dir", "目录") or "")
        cache["keys"][f"search:{path}:{pat}"] = rnd
        label = f"搜索「{pat}」"
    elif aid == "files.list":
        key = "list:" + _norm_path(hand_util.pick_any(d, "path", "dir", "目录") or ".")
        cache["keys"][key] = rnd
        label = f"列目录 {key[5:]}"
    else:
        return ""
    cache["displays"].append(label)
    if len(cache["displays"]) > 14:
        cache["displays"] = cache["displays"][-14:]
    return label


def _write_label(aid, how):
    d = _read_params(how)
    path = str(hand_util.pick_any(d, "path", "file", "文件", "路径") or "").strip()
    label = f"{aid} {path}".strip()
    return label[:60]


def _emit(emit, event, data):
    if emit:
        try:
            emit(event, data)
        except Exception:  # noqa: BLE001
            pass


def _page_snapshot(user, page):
    """实时读取当前页面现状（样式 + 标签页 + 组件及位置），让模型不必猜、也不会误报已生效。"""
    try:
        act = hands.resolve("page.get")
        us = str((user or {}).get("scope") or "self")
        if act and hands.allowed(act, us):
            return str(act["run"]({"user": user, "page": page}, {}))
    except Exception as e:  # noqa: BLE001
        return f"（页面现状读取失败：{e}）"
    return "（当前页面无权读取现状）"


def _llm_json(messages, max_tokens, temperature=0.1):
    """调模型并防"空 content"：思考把预算吃光时 content 为空，重试一次并要求直接给 JSON。"""
    res = llm.chat(messages, max_tokens=max_tokens, temperature=temperature)
    if not (res.get("content") or "").strip():
        retry = list(messages) + [{"role": "user", "content": "请直接输出 JSON 对象本身，不要任何思考过程或解释。"}]
        res = llm.chat(retry, max_tokens=max(max_tokens, 1200), temperature=0)
    return res


def _dynamic(key, user, page):
    """按召回 key 现算动态内容。"""
    if key == "design":
        return _DESIGN
    if key == "stat":
        try:
            return hands.resolve("status.snapshot")["run"]({}, {})
        except Exception as e:  # noqa: BLE001
            return f"（状态采集失败：{e}）"
    if key == "alerts":
        sigs = store.signals_open()
        if not sigs:
            return "当前没有未关闭的告警信号。"
        return "\n".join(f"- [{s['severity']}] {s['title']}（命中 {s['hits']} 次，{s['last_ts']}）" for s in sigs[:10])
    if key == "trace":
        evs = store.audit_list(user, page, 10)
        if not evs:
            return "暂无审计轨迹。"
        lines = []
        for e in evs[:10]:
            lines.append(f"- {e['ts']} [{e['event']}] risk={e['risk']} ok={e['ok']} {(e.get('detail') or '')[:100]}")
        return "\n".join(lines)
    return None


def _read_items(keys, user, page, max_reads, clip):
    out = []
    for k in keys[:max_reads]:
        if not memory.valid_key(k):
            continue
        try:
            item = memory.read(k, dynamic={k: _dynamic(k, user, page)}, clip=clip)
        except Exception as e:  # noqa: BLE001
            item = {"key": k, "title": k, "content": f"（读取失败：{e}）"}
        if item and (item.get("content") or "").strip():
            out.append(item)
    return out


def _risk_of(action, ctx, args):
    preset = action.get("risk", "low")
    fn = action.get("risk_fn")
    if callable(fn):
        preset = fn(ctx, args)
    return preset if preset in guard.RISK_ORDER else "high"


def _impact_of(aid, action, args):
    """写动作执行前推演影响面：只识别重大功能缺失/重大卡点，轻微改动不打扰。"""
    old_t = new_t = None
    if aid == "files.edit" and isinstance(args, dict):
        try:
            from .hands import files as _fh
            p, _ = _fh._resolve(str(args.get("path") or args.get("file") or ""))
            if os.path.isfile(p) and os.path.getsize(p) < 200000:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    old_t = f.read()
                o = args.get("old") or args.get("old_string") or args.get("find") or ""
                n = args.get("new") or args.get("new_string") or args.get("replace") or ""
                if o and str(o) in old_t:
                    new_t = old_t.replace(str(o), str(n), 1)
        except Exception:  # noqa: BLE001
            old_t = new_t = None
    return impact.analyze(aid, args, old_t, new_t)


def _apply_change(action, args, user, page, decision, max_changes, emit, rnd=1, conv_id=""):
    """执行/建单一个改动，返回结果记录。传入的 how 会先做一次宽容归一（坏格式自动修补成 dict）。"""
    aid = action["id"]
    if not isinstance(args, dict):
        try:
            from .hands.util import parse_args as _parse_args
            parsed = _parse_args(args)
            if parsed:
                args = parsed
        except Exception:  # noqa: BLE001
            pass
    # 目标页面：所有对话都在个人页面进行；要改部门页面/公司页面，在 page.* 的 how 里带 "page":"dept"/"company"
    # （或 target / target_page / 页面 / 目标页面），这里把生效页面切过去——权限仍由 pages.owner_of 强制校验，
    # 审批策略/审批单页归属也按生效页面算（公司页面低危也会走公司审批单）。
    eff_page = page
    if str(aid).startswith("page.") and isinstance(args, dict):
        _raw_tp = (args.get("page") if args.get("page") is not None else
                   (args.get("target") if args.get("target") is not None else
                    (args.get("target_page") if args.get("target_page") is not None else
                     (args.get("页面") if args.get("页面") is not None else args.get("目标页面")))))
        if _raw_tp:
            _pmap = {"personal": "personal", "个人": "personal", "个人页": "personal", "个人页面": "personal",
                     "dept": "dept", "部门": "dept", "部门页": "dept", "部门页面": "dept",
                     "company": "company", "公司": "company", "公司页": "company", "公司页面": "company", "全公司": "company"}
            _tp = _pmap.get(str(_raw_tp).strip().lower())
            if _tp:
                eff_page = _tp
    preset = _risk_of(action, {"user": user, "page": eff_page}, args)
    final_risk, escalated, downgrade = guard.escalate(preset, decision.get("risk_suggest") or "")
    if downgrade:
        store.audit(user.get("username", ""), user.get("name", ""), user.get("dept", ""), eff_page,
                    user.get("scope", ""), "guard", preset, "guard.risk_downgrade_blocked",
                    f"动作 {aid}：模型建议 {decision.get('risk_suggest')} 低于预设 {preset}，已忽略", True)
    policy = guard.policy_for(eff_page, final_risk, action.get("kind", "read"), action_id=aid)
    # dev_bypass 三态：True=开发期免审批直改；False=正常走审批策略；None=读动作（无需审批，无"绕过"一说）
    _dev = policy.get("dev_bypass")
    dev_bypass = _dev if _dev is None else bool(_dev)
    rec = {
        "what": aid, "label": action.get("label", aid), "kind": action.get("kind", "read"),
        "preset_risk": preset, "risk": final_risk, "escalated": escalated,
        "downgrade_blocked": downgrade, "why": decision.get("why", ""), "how": args,
        "dev_bypass": dev_bypass, "round": rnd,
    }
    if eff_page != page:
        rec["target_page"] = eff_page
    ctx = {"user": user, "page": eff_page, "scope": user.get("scope", "self"), "conv_id": str(conv_id or "")}
    rec["impact"] = _impact_of(aid, action, args) if action.get("kind") == "write" else None

    if action.get("admin_only") and str(user.get("scope") or "") != "all":
        rec.update(mode="rejected", status="error", error="该动作仅管理员（scope=all）可执行，程序拒绝")
        store.audit(user.get("username", ""), user.get("name", ""), user.get("dept", ""), eff_page,
                    user.get("scope", ""), "guard", final_risk, "guard.admin_denied",
                    f"动作 {aid} 需要管理员权限，程序拒绝", False)
        _emit(emit, "change", rec)
        return rec

    # 程序硬红线：标记为 external 的外部业务系统只允许只读查询，开发期免审批也不放开
    if not guard.external_write_allowed(action):
        rec.update(mode="rejected", status="error", error="程序硬拦截：外部系统仅允许只读，禁止 Agent 修改外部接口系统")
        store.audit(user.get("username", ""), user.get("name", ""), user.get("dept", ""), eff_page,
                    user.get("scope", ""), "guard", final_risk, "guard.external_write_denied",
                    f"动作 {aid} 属于外部系统写操作，程序拒绝执行", False)
        _emit(emit, "change", rec)
        return rec

    if policy["mode"] == "direct":
        try:
            out = action["run"](ctx, args)
            rec.update(mode="direct", status="executed", output=str(out))
            detail = {"action": aid, "risk": final_risk, "mode": "direct", "round": rnd,
                      "dev_bypass": dev_bypass, "output": str(out)[:500]}
            if eff_page != page:
                detail["target_page"] = eff_page
            store.audit(user.get("username", ""), user.get("name", ""), user.get("dept", ""), eff_page,
                        user.get("scope", ""), action.get("kind", "read"), final_risk, "action.exec",
                        json.dumps(detail, ensure_ascii=False), True)
        except Exception as e:  # noqa: BLE001
            rec.update(mode="direct", status="error", error=str(e), output=f"执行失败：{e}")
            store.audit(user.get("username", ""), user.get("name", ""), user.get("dept", ""), eff_page,
                        user.get("scope", ""), action.get("kind", "read"), final_risk, "action.error",
                        json.dumps({"action": aid, "error": str(e), "round": rnd}, ensure_ascii=False), False)
    else:
        if action.get("kind") != "write":
            rec.update(mode="rejected", status="error", error="读动作不应走审批（程序拒绝）")
        else:
            t = tickets.create_ticket(user, eff_page, action, args, final_risk,
                                      model_risk=decision.get("risk_suggest") or "",
                                      escalated=escalated, downgrade_attempt=downgrade)
            rec.update(mode="approval", status="ticket", ticket=t["id"],
                       approver_scope=t["approver_scope"], second_confirm=bool(t["second_confirm"]),
                       preview=t.get("preview", ""), output=f"已生成{tickets.noun()} #{t['id']}（{t['status']}），待处理。")
    _emit(emit, "change", rec)
    return rec


def _summary_of_changes(results):
    out = []
    for r in results:
        if r["status"] == "ticket":
            out.append(f"- 动作 {r['what']}（{r.get('label','')}）风险 {r['risk']}：已生成{tickets.noun()} #{r['ticket']}，状态 pending_approval，待处理。")
        elif r["status"] == "executed":
            out.append(f"- 动作 {r['what']}（{r.get('label','')}）已执行（{r['kind']}，风险 {r['risk']}{'，开发期直改' if r.get('dev_bypass') else ''}）。")
        elif r["status"] == "skipped":
            out.append(f"- 动作 {r.get('what')} 未执行（{r.get('error') or '程序跳过'}）。")
        else:
            out.append(f"- 动作 {r.get('what')} 失败/拒绝：{r.get('error')}")
    return "\n".join(out)


def _flow_step_detail(r):
    """把一次动作的执行结果压成一句人话，给前端流程线用。"""
    out = str(r.get("output") or "").strip().replace("\n", " ")
    if out:
        for sep in ("；", ";", "。", " | "):
            if sep in out:
                out = out.split(sep, 1)[0]
                break
        return out[:90] + ("…" if len(out) > 90 else "")
    return str(r.get("label") or r.get("what") or "")


def _build_flow(result):
    """从真实运行数据派生「一路往下」的流程线：思考 → 查阅 → 动作 → 结果。

    不额外调用模型、不依赖模型输出格式；原始 steps/changes 仍完整保留供排障。
    """
    flow = []
    j = str(result.get("first_judgement") or result.get("judgement") or "").strip()
    j = re.sub(r"^need\s*=\s*\w+\s*[；;，,]\s*", "", j, flags=re.I)
    j = re.sub(r"\s+", " ", j)
    # 最后一轮的结论式判断（如「文件已成功写入…」）不是思考，避免和下面的动作节点重复
    if j and not re.match(r"^(文件已|已写入|已成功|已完成|已修改|已保存|任务已)", j):
        flow.append({"kind": "think", "title": "思考", "detail": j[:55] + ("…" if len(j) > 55 else "")})

    _always = {"self", "map", "lessons"}
    extra_reads = [k for k in (result.get("reads") or []) if k not in _always]
    if extra_reads:
        flow.append({"kind": "read", "title": "查阅", "detail": f"查阅记忆（{len(extra_reads)} 项）"})

    changes = result.get("changes") or []
    succeeded = {str(r.get("what")) for r in changes if r.get("status") == "executed"}
    for r in changes:
        st = r.get("status")
        if st == "skipped":
            continue
        what = str(r.get("what") or "")
        label = str(r.get("label") or what)
        err = str(r.get("error") or "").strip().replace("\n", " ")
        if st == "executed":
            flow.append({"kind": "act", "title": "写入" if r.get("kind") == "write" else "执行",
                         "detail": _flow_step_detail(r), "status": "ok"})
        elif st == "ticket":
            flow.append({"kind": "act", "title": "待确认",
                         "detail": f"{label} · 已生成{tickets.noun()} #{r.get('ticket')}", "status": "pending"})
        elif st == "error":
            if what in succeeded:
                continue
            for sep in ("；", ";", "（允许", "允许："):
                if sep in err:
                    err = err.split(sep, 1)[0]
                    break
            err = err.strip("。，, ")
            flow.append({"kind": "warn", "title": "受阻",
                         "detail": (err[:50] + ("…" if len(err) > 50 else "")) if err else label, "status": "warn"})

    reason = result.get("stop_reason") or ""
    elapsed = result.get("elapsed")
    if reason == "cancelled":
        flow.append({"kind": "done", "title": "已停止", "detail": "按你的要求中止本轮", "status": "warn"})
    elif reason in ("ticket", "pending_approval"):
        flow.append({"kind": "done", "title": "待确认", "detail": "等待审批后继续", "status": "pending"})
    else:
        flow.append({"kind": "done", "title": "完成",
                     "detail": f"用时 {elapsed} 秒" if elapsed else "本轮结束", "status": "ok"})
    return flow[:8]


def _cont_block(prev, verify_only):
    """把上轮未完成任务的程序记录（任务/动作/已写/上轮答复里的计划）注入本轮，支持「开始/继续」续作。"""
    task = str(prev.get("task") or "").strip()[:500]
    writes = "、".join((prev.get("writes") or [])[-8:]) or "无"
    reads = "、".join((prev.get("reads") or [])[-10:]) or "无"
    last_ans = str(prev.get("last_answer") or "").strip()[:1400]
    head = ("【上轮已改完并重启（待验证续作，程序记录）】\n" if verify_only
            else "【上轮未完成续作（程序记录，真实）】\n")
    if verify_only:
        tail = ("续作要求：用户说继续/开始 = 先验证上轮改动是否生效（files.read 读回 / 调动作 / shell curl 等）；"
                "验证通过就 need=stop 给最终结论，不要重做上轮修改；验证失败再继续改。\n")
    else:
        tail = ("续作要求：用户这条是「继续/开始」的续作，不是新任务。直接按上轮计划动手："
                "最多再读 1-2 个要改的精确片段（≤2 轮）就 files.edit/files.write 写代码，"
                "不要重新全局调研、不要重复上轮已确认的结论；程序会限制只读轮数并在超时后强制实施。\n")
    return (head
            + f"- 原任务：{task or '（未记录）'}\n"
            + f"- 上轮状态：{prev.get('status')}（stop_reason={prev.get('stop_reason')}，{prev.get('rounds', 0)} 轮）\n"
            + f"- 上轮已成功写入：{writes}\n"
            + f"- 上轮已读范围：{reads}\n"
            + f"- 上轮最终答复（含计划）：\n{last_ans or '（无）'}\n"
            + tail)


def _compute_budget(loop, caps, group_chat, study, conv_id, signal_text):
    """按会话类型把「预算」从配置基线 clamp 到硬上限，并处理大写入的动态抬升。
    返回预算 dict，键名与 run_round 里同名局部变量一致，不依赖 run_round 的其它状态。"""
    max_reads = int(loop.get("max_reads", 6))
    max_changes = int(loop.get("max_changes", 4))
    hard_cap = max(1, min(caps["max_rounds"], int(loop.get("hard_max_rounds", 60))))
    max_rounds = max(1, min(hard_cap, int(loop.get("max_rounds", 8))))
    if group_chat:
        max_rounds = min(max_rounds, max(1, min(hard_cap, int(loop.get("group_max_rounds", 5)))))
    if study:
        max_rounds = max(1, min(hard_cap, int(config.get("background.max_rounds") or 4)))
    if conv_id and not group_chat and not study:
        max_rounds = min(max_rounds, max(1, min(hard_cap, int(loop.get("conv_max_rounds", 10)))))
    read_clip = int(loop.get("read_clip_chars", 2200))
    tool_clip = int(loop.get("tool_clip_chars", 2600))
    explore_rounds = max(1, min(caps["explore_rounds"], int(loop.get("explore_rounds", 3))))
    resume_explore = max(1, min(caps["resume_explore_rounds"], int(loop.get("resume_explore_rounds", 2))))
    max_stop_pushes = max(0, min(caps["max_stop_pushes"], int(loop.get("max_stop_pushes", 2))))
    decision_tokens = max(600, min(caps["decision_max_tokens"], int(loop.get("decision_max_tokens", 2400))))
    _big_write_hint = (
        ("游戏" in signal_text or "整页" in signal_text or "小游戏" in signal_text or "3d" in signal_text.lower()
         or "3D" in signal_text or "页面" in signal_text or "html" in signal_text.lower() or "HTML" in signal_text)
        and any(k in signal_text for k in ("写", "做", "变", "生成", "创建", "改", "把", "整", "全屏", "app"))
    )
    if _big_write_hint:
        decision_tokens = max(decision_tokens, min(caps["decision_max_tokens"], 6000))
    obs_rounds = max(1, min(caps["obs_rounds"], int(loop.get("obs_rounds", 2))))
    obs_max_chars = max(1500, min(caps["obs_max_chars"], int(loop.get("obs_max_chars", 12000))))
    history_chars = max(120, min(caps["history_chars"], int(loop.get("history_chars", 700))))
    return {
        "max_reads": max_reads, "max_changes": max_changes, "max_rounds": max_rounds,
        "read_clip": read_clip, "tool_clip": tool_clip, "explore_rounds": explore_rounds,
        "resume_explore": resume_explore, "max_stop_pushes": max_stop_pushes,
        "decision_tokens": decision_tokens, "obs_rounds": obs_rounds,
        "obs_max_chars": obs_max_chars, "history_chars": history_chars,
    }


def _stop_should_push(*, results, answer0, judgement, task_text, guard_active, wrote_attempt_any, pushes, max_stop_pushes, rnd, max_rounds, changes):
    """need=stop 时判断：是否该督促模型继续（而不是就此收尾）。
    返回 (need_push, detail) —— detail 供调用方拼提示用；不修改任何外部状态。"""
    writes_ok = any(r.get("status") in ("executed", "ticket") and r.get("kind") == "write"
                    and r.get("what") != "sys.restart" for r in results)
    errs = [r for r in results if r.get("status") == "error"]
    ans_probe = (answer0 or judgement or "").strip()
    suspicious = _looks_incomplete(ans_probe) or _looks_internal(ans_probe) or bool(_TOOL_XML_RE.search(answer0 or ""))
    wants = _wants_action(task_text) and len(task_text) >= 8 and task_text not in ("你好", "hi", "hello", "在吗")
    err_unexplained = bool(errs) and not re.search(r"(失败|错误|被拒|拒绝|未|无法|不能|没有|不可)", ans_probe)
    blocker = _is_blocker(ans_probe)
    premature = bool(guard_active and (not wrote_attempt_any) and (not blocker))
    need_push = ((not writes_ok) and (suspicious or err_unexplained or premature or (wants and not ans_probe)))
    want = bool((not changes) and need_push and not (guard_active and (not wrote_attempt_any) and blocker)
                and pushes < max_stop_pushes and rnd < max_rounds)
    return want, {"writes_ok": writes_ok, "errs": errs, "blocker": blocker}


def _obs_block(round_results, rnd, tool_clip, last_trunc):
    """把一轮动作结果拼成喂给下一轮的观察文本（固定格式，纯函数）。"""
    obs_lines = [f"第{rnd}轮动作结果：", _summary_of_changes(round_results)]
    for _r in round_results:
        _imp = _r.get("impact") or {}
        if _imp.get("level") == "critical" and _r.get("status") in ("executed", "ticket"):
            obs_lines.append("[重大改动提醒·把下面这段 :::danger 警示原样带进最终 answer]\n" + _imp["text"])
    for r in round_results:
        if r.get("status") == "executed" and r.get("output"):
            obs_lines.append(f"[{r['what']} 返回]\n{str(r['output'])[:tool_clip]}")
        if r.get("status") == "error":
            obs_lines.append(f"[{r.get('what')} 错误] {r.get('error')}")
        if r.get("status") == "skipped":
            obs_lines.append(f"[{r.get('what')} 跳过] {r.get('error')}")
    if last_trunc:
        obs_lines.append("系统提醒：上一轮模型输出达到长度上限被截断（finish=length），大段改动可能没写完；"
                         "本轮拆小：一次只改 1 个文件/1-2 处 files.edit 小块，新建小文件才 files.write，不要整文件重写大文件。")
    return "\n".join(obs_lines)


def _filter_lesson_todo(lesson_all, todo_all, stop_reason, has_err_all, wrote_ok_all):
    """lesson/todo 的过滤规则（纯函数）：有错不写；无成功写入时剔除「已完成」类断言；取消时不写。"""
    lesson = "\n".join(lesson_all).strip()
    if lesson and has_err_all:
        lesson = ""
    if lesson and not wrote_ok_all:
        kept = [ln for ln in lesson.splitlines()
                if not re.search(r"(已完成|已生效|已禁用|已注册|已修改|已写入|已成功)", ln)]
        lesson = "\n".join(kept).strip()
    todo = "\n".join(todo_all).strip()
    if stop_reason == "cancelled":
        lesson = ""
        todo = ""
    return lesson, todo


def _has_write_ok(results):
    """本轮是否有成功的写动作（排除 sys.restart）。"""
    return any(r.get("status") in ("executed", "ticket") and r.get("kind") == "write"
               and r.get("what") != "sys.restart" for r in results)


def _catalog_lines(catalog):
    """把动作目录渲染成提示词里的文本行（两处调用点共用一份格式）。"""
    return [
        f"{a['id']} | {a['label']} | {a['kind']} | 风险预设 {a['risk']} | 参数：{a['params']} | {a['desc']}"
        for a in catalog
    ]


def run_round(signal_text, user, page, history=None, emit=None, group_chat=False, study=False, should_stop=None,
              should_cancel=None, conv_id=""):
    """group_chat=True：群聊自动接话走同一套自适应内核，但收紧边界——
    只放行只读查询与记忆读写（可查真实数据、可自优化记忆），拦截改代码/重启/页面写入，
    轮次用独立上限，且不占用个人续作任务。
    study=True：后台自主学习会话（非员工请求）——同样只读+记忆动作，每轮开始前检查 should_stop()
    （员工请求抢占标志），一旦有员工请求立刻停止本轮（stop_reason=preempted），不接管个人续作任务。
    should_stop: 可选 callable，返回 True 时在下一轮前停止（用于人工请求抢占后台学习）。
    should_cancel: 可选 callable，返回 True 时说明用户点了「停止」（/api/chat/stop）——在每轮开始前与每个动作执行前检查，
    命中就 stop_reason=cancelled 尽快收尾（正在进行的模型调用无法中途打断，最多等本次返回）。"""
    t0 = time.time()
    page = page if page in PAGE_LABEL else "personal"
    if not rbac.can_page(user, page):
        raise PermissionError(f"当前账号无权进入{PAGE_LABEL.get(page, page)}")
    # 话题边界（信任守卫）：员工问「是否记录/监控/分析/评价我、是否替代、看内部记忆」等，
    # 程序直接返回固定边界话术，不调用模型、不解释不辩论（后台学习/群聊自动接话不适用）
    if not group_chat and not study:
        from . import trustguard
        _topic = trustguard.matched_topic(signal_text)
        if _topic:
            _res = trustguard.blocked_result(user, page, signal_text, _topic, t0)
            _emit(emit, "stage", {"stage": "边界", "detail": _res["steps"][0]["detail"]})
            _emit(emit, "done", _res)
            return _res
    # 生效预算：config 基线 + AOA 自己用 self.limits_set 写的覆盖层，全部 clamp 到 aoa/limits.py 的硬上限
    loop = limits_mod.effective()
    _budget = _compute_budget(loop, limits_mod.CAPS, group_chat, study, conv_id, signal_text)
    max_reads = _budget["max_reads"]
    max_changes = _budget["max_changes"]
    max_rounds = _budget["max_rounds"]
    read_clip = _budget["read_clip"]
    tool_clip = _budget["tool_clip"]
    explore_rounds = _budget["explore_rounds"]
    resume_explore = _budget["resume_explore"]
    max_stop_pushes = _budget["max_stop_pushes"]
    decision_tokens = _budget["decision_tokens"]
    obs_rounds = _budget["obs_rounds"]
    obs_max_chars = _budget["obs_max_chars"]
    history_chars = _budget["history_chars"]
    ps_scope = _page_scope(page)
    user_scope = str(user.get("scope") or "self")
    model_used = {"model": "", "provider": ""}
    steps = []

    def step(stage, detail):
        steps.append({"stage": stage, "detail": detail})
        _emit(emit, "stage", {"stage": stage, "detail": detail})

    def _audit(event, kind, risk, detail, ok=False):
        store.audit(user.get("username", ""), user.get("name", ""), user.get("dept", ""), page,
                    user.get("scope", ""), kind, risk, event, detail, ok)

    signal_text = (signal_text or "").strip()
    if not signal_text:
        raise ValueError("消息为空")

    # 续作判定：上轮未完成/待验证 + 用户说「继续/开始」→ 沿用原任务并注入上轮计划与进度
    prev = taskstate.get(user, page)
    is_cont = _is_cont(signal_text)
    prev_pending = bool(prev and prev.get("status") in ("unfinished", "restarting"))
    use_prev = bool(is_cont and prev_pending)
    task_text = str(prev.get("task") or signal_text).strip() if use_prev else signal_text
    verify_only = bool(use_prev and prev.get("status") == "restarting")
    # 群聊接话/后台学习：不接管个人续作任务，也不进入"改代码实施"阶段（写动作已在目录层拦掉）
    if group_chat or study:
        use_prev = False
        verify_only = False
    change_intent = (not verify_only and not group_chat and not study) and _wants_change(task_text)
    guard_active = bool(change_intent and not verify_only)
    if guard_active and use_prev:
        explore_rounds = min(explore_rounds, resume_explore)
    cont_block = _cont_block(prev, verify_only) if use_prev else ""

    _emit(emit, "stage", {"stage": "唤醒", "detail": f"{PAGE_LABEL[page]} · 数据范围 {rbac.describe(user)['label']} · 最多自主 {max_rounds} 轮" + (" · 续作上轮未完成任务" if use_prev else "")})

    # ---------- 看：召回清单 → 模型选读（只做一次） ----------
    recall = memory.recall_items(user)
    recall_text = "\n".join(f"- {i['key']}：{i['label']} —— {i['hint']}" for i in recall)
    _emit(emit, "recall", {"items": recall})
    _sig_for_model = (signal_text + ("\n续作任务（上轮未完成，用户说继续/开始）：" + task_text if use_prev else ""))
    a_msgs = [
        {"role": "system", "content": _sys_a(max_reads)},
        {"role": "user", "content": f"页面：{PAGE_LABEL[page]}（数据范围 {rbac.describe(user)['label']}）\n用户信号：{_sig_for_model}\n\n召回清单：\n{recall_text}\n\n请输出 JSON。"},
    ]
    if should_cancel is not None and should_cancel():
        _res_c = {"answer": "（已按你的要求停止本轮，尚未开始处理。）", "need": "stop", "judgement": "", "reads": [],
                  "changes": [], "memories": [], "lesson": "", "todo": "", "fallback": False, "rounds": 0,
                  "stop_reason": "cancelled", "model": "", "provider": "", "elapsed": round(time.time() - t0, 2),
                  "steps": steps + [{"stage": "停·取消", "detail": "用户已点停止，本轮未开始"}],
                  "ts": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        _res_c["flow"] = _build_flow(_res_c)
        _emit(emit, "done", _res_c)
        return _res_c
    try:
        res_a = _llm_json(a_msgs, 400, 0.1)
        model_used = {"model": res_a.get("model", ""), "provider": res_a.get("provider", "")}
        pa = protocol.tolerant_parse(res_a.get("content", ""))
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"模型调用失败（召回阶段）：{e}") from None
    valid_keys = {i["key"] for i in recall}
    read_keys = []
    for k in (pa.get("read") or []):
        if k in valid_keys and k not in read_keys:
            read_keys.append(k)
        elif k.startswith("card:") and memory.valid_key(k) and k not in read_keys:
            read_keys.append(k)
    read_keys = read_keys[:max_reads]
    step("看·召回", f"选择读取：{', '.join(read_keys) if read_keys else '（不读取）'}")
    items = _read_items(read_keys, user, page, max_reads, read_clip)
    _emit(emit, "read", {"items": [{"key": i["key"], "title": i.get("title", ""), "chars": len(i.get("content") or "")} for i in items]})

    catalog = _catalog_scope(hands.catalog(user_scope, user), conv_id=conv_id,
                             group_chat=group_chat, study=study)
    # 群聊里 @ 它做事（conv 直答）：先看这个群有没有「群目标」；没有→本轮只允许只读 + grp.goal_set，
    # 逼它先想清楚「给谁用/解决什么/口径」再动手（用户反馈：目的没搞清就动手会做偏）。
    _conv_goal = ""
    if conv_id and not group_chat and not study:
        try:
            from . import grouppage as _gp0
            _conv_goal = _gp0.goal_text(conv_id)
        except Exception:  # noqa: BLE001
            _conv_goal = ""
        if not _conv_goal:
            catalog = [a for a in catalog if a["kind"] == "read" or a["id"] == "grp.goal_set"]
    # 员工是在确认「把上一条建议的工具做出来」→ 程序收紧动作目录，只留工具动作，
    # 避免模型在这句短确认上跑偏去查无关动作/审批单/别的系统（实测会发生）。
    _last_asst = ""
    for _m in reversed(history or []):
        if _m.get("role") == "assistant":
            _last_asst = str(_m.get("content") or "")
            break
    if not _last_asst and not study and not group_chat:
        # 员工可能在新会话里回「好，做成工具吧」：回退到该账号最近一条助手回复（30 分钟内）
        try:
            from . import chats as _ch0
            _last_asst = _ch0.last_assistant((user or {}).get("username"), 30)
        except Exception:  # noqa: BLE001
            _last_asst = ""
    _confirm_tool = (not study and not group_chat) and _is_tool_confirm(task_text, _last_asst)
    if _confirm_tool:
        _keep_tool = {"tool.make", "tool.list", "tool.run", "tool.remove"}
        catalog = [a for a in catalog if a["id"] in _keep_tool]
    cat_lines = _catalog_lines(catalog)
    # 我的工具（员工自己沉淀的可执行工具）：直接摆进上下文，不用模型再去找/再推流程
    my_tools_block = ""
    if not study:
        try:
            from . import mytools as _mt
            my_tools_block = _mt.prompt_text(user) or ""
        except Exception:  # noqa: BLE001
            my_tools_block = ""
    # 重复痕迹（程序统计）：同类问法历史上出现过 N 次 → 提示可直接 tool.run 或建议沉淀工具
    sim_hint = ""
    if not study and not group_chat:
        try:
            from . import chats as _ch
            _hits, _smp = _ch.similar_count((user or {}).get("username"), task_text)
            if _hits >= 1:
                sim_hint = ("【重复痕迹（程序统计）】这类问题在历史对话里出现过 %d 次，加上这次是第 %d 次（例：%s）。"
                            "「我的工具」里有对应的就直接 tool.run；没有的话，这次办完可问员工要不要 tool.make 做成工具。"
                            % (_hits, _hits + 1, "；".join(_smp)[:120]))
        except Exception:  # noqa: BLE001
            sim_hint = ""

    reads_text = "\n\n".join(f"### [{i['key']}] {i.get('title','')}\n{i.get('content','')}" for i in items) or "（本轮未读取任何召回内容）"
    hist_lines = []
    for m in (history or [])[-6:]:
        role = "用户" if m.get("role") == "user" else "助手"
        hist_lines.append(f"{role}：{str(m.get('content',''))[:history_chars]}")
    hist_text = "\n".join(hist_lines) or "（无）"

    results = []
    observations = []
    lesson_all, todo_all, choices_all = [], [], []
    ask_all = []
    final_answer = ""
    last_judgement = ""
    first_judgement = ""
    last_need = "stop"
    fallback_any = False
    rounds = 0
    stop_reason = "model_stop"
    pushes = 0
    no_write_rounds = 0
    blocked_rounds = 0
    wrote_real_any = False
    wrote_attempt_any = False
    last_finish = ""
    last_trunc = False
    trunc_streak = 0
    read_cache = {"lines": {}, "chars": {}, "keys": {}, "dups": 0, "displays": [],
                  "edit_failed_paths": set(), "dup_streak": 0}
    writes_ok_list = []
    failed_list = []
    blocked_any = False
    impact_alerts = []

    # ---------- 多轮自主：判断 → 改 → 回传 → 再判断 … ----------
    rounds = 0
    preempted_mid = False
    cancelled_mid = False
    for rnd in range(1, max_rounds + 1):
        if should_stop is not None and should_stop():
            stop_reason = "preempted"
            final_answer = "（后台学习被员工请求抢占，本轮先停；已做的读取和记忆保留，下次从断点继续。）"
            step("停·抢占", "检测到员工请求，立即暂停本轮后台学习")
            break
        if should_cancel is not None and should_cancel():
            cancelled_mid = True
            stop_reason = "cancelled"
            final_answer = "（已按你的要求停止本轮。此前已完成的读取/动作保留，需要继续时直接说「继续」。）"
            step("停·取消", "用户点击了停止，本轮不再继续")
            break
        rounds = rnd
        snap = _page_snapshot(user, page)
        phase_implement = bool(guard_active and no_write_rounds >= explore_rounds)
        phase_block = _phase_block(guard_active, phase_implement, no_write_rounds, explore_rounds, verify_only)
        ledger = _ledger_text(guard_active, phase_implement, no_write_rounds, read_cache, writes_ok_list, failed_list)
        obs_text = _obs_window(observations, obs_rounds, obs_max_chars)
        group_block = ""
        goal_block = ""
        if conv_id and not group_chat and not study and not _conv_goal:
            # 目标门禁：本轮内刚用 grp.goal_set 写入目标后，同一轮后续重新放开动作目录与提示
            try:
                from . import grouppage as _gpr
                _gnow = _gpr.goal_text(conv_id)
            except Exception:  # noqa: BLE001
                _gnow = ""
            if _gnow:
                _conv_goal = _gnow
                catalog = _catalog_scope(hands.catalog(user_scope, user), conv_id=conv_id,
                                         group_chat=group_chat, study=study)
                cat_lines = _catalog_lines(catalog)
        if conv_id and not group_chat and not study:
            if _conv_goal:
                goal_block = ("【本群目标（必须遵循，程序实时读取的群目标卡）】" + _conv_goal + "\n"
                              "动手前先对照目标：给谁用、要解决什么、口径是什么；与目标无关的不做；发现目标过时/要改，先 grp.goal_set 更新并说清。\n\n")
            else:
                goal_block = ("【先定目标·必须】本群还没有写「群目标」。本轮只做一件事：用 grp.goal_set 写下目标"
                              "（who 给谁用 / what 这个群或页面要解决什么 / rules 口径与约束）；可从群名、成员、最近讨论提炼，"
                              "拿不准的关键点用一句话问清，不要编。写 grp.goal_set 之前不要建/改任何页面、看板或工具"
                              "（本轮动作目录已只放行只读 + grp.goal_set）；写完下一轮再动手。\n\n")
        if conv_id:
            try:
                from . import grouppage as _gp
                _gdesc = _gp.describe(conv_id)
            except Exception as _ge:  # noqa: BLE001
                _gdesc = f"（读取本群共享页签失败：{_ge}）"
            group_block = ("【群聊工作区（本群共享页签，所有群成员都能看到，程序实时读取）】\n" + _gdesc + "\n"
                           "有人要求整理讨论/出纪要/列方案/做小工具/做工具看板，或在群里说页签、工具哪里不满意时：用 grp.tab_add / grp.tab_update / "
                           "grp.widget_add / grp.widget_update / grp.widget_remove 直接改（低危直接生效、有版本可回滚）；"
                           "上下文看不全讨论时先 grp.history 读最近消息；小步改，改完在 answer 里用 1~3 行说清改了什么、点哪个页签能看到、还缺什么。"
                           "★ 群聊里做页面/看板只能建到本群共享页签（grp.*）；不要用 page.* 建到个人页面——个人页面只有发起人自己看得到，群里同事看不到（本会话已不提供 page.* 动作）。"
                           "★ 做的是给业务部门同事用的页面：先想「谁用、看什么业务、异常怎么处理」，不要把端口/进程/systemd/部署路径/代码结构/API 路由这类 IT 运维信息堆上去；不确定就先问 1 个关键问题（给谁看、看什么、时间范围）。"
                           "★ 汇报简短：不复述轮数、审批单号、探查过程，不贴大段技术说明。\n\n")
        _pg_label = ("群聊（本群共享页签，全群可见）" if conv_id else PAGE_LABEL[page])
        b_prompt = (
            f"页面：{_pg_label}（账号数据范围：{rbac.describe(user)['label']} / scope={user_scope}；页面归属与权限规则见提示词第6条）\n"
            f"用户：{user.get('name', '')}（{user.get('dept', '')} {user.get('job', '')}）\n"
            f"自主轮次：第 {rnd}/{max_rounds} 轮（每轮最多 {max_changes} 个动作，执行结果自动回传下一轮）\n"
            + (phase_block + "\n\n" if phase_block else "")
            + (cont_block + "\n\n" if cont_block else "")
            + f"{_env_block()}\n\n"
            f"当前页面现状（程序实时读取，以此为准）：\n{snap}\n\n"
            + ("【群聊接话】这是工作群里刚说的话，你在群里有分寸地接一句：补一个要点或问一个能推进的问题。"
               "本轮只能用只读查询、记忆动作，以及 grp.* 本群共享页签动作核实/记录事实；绝不能改代码/改配置/重启/改个人页面（目录里已无这些动作）。"
               "若讨论已形成清晰结论、方案或明确需求（如「做个 XX 工具」「整理一下」），可用 grp.* 建/更新本群共享页签（没把握就别动）。"
               "最终 answer 就是你要发到群里的话：一句话为主、不超过 60 字，不要客套、不要复读别人、不要编造时间人名数字。\n\n"
               if group_chat else "")
            + (group_block if group_block else "")
            + (goal_block if goal_block else "")
            + ("【后台自主学习】这是你在空闲时的自主学习会话，不是员工请求：本轮只能用只读动作和自己的记忆动作（目录里已无写系统/改代码/重启/改页面动作）。"
               "每轮只做一小步（爬一点索引 / 读 1-2 份资料 / 扫几条单据 / 写一段体会），结束时 answer 说清：本轮读了什么、学到什么、下次从哪继续。"
               "若检测到员工请求，程序会在下一轮前让你停下，不要有负担。\n\n"
               if study else "")
            + f"用户信号：{signal_text}\n"
            + (f"续作任务：{task_text}\n" if use_prev else "")
            + f"最近对话：\n{hist_text}\n\n"
            + (("【程序判定·确认沉淀工具】员工这句是同意把你上一条建议的工具做出来（你上一条说的是：「"
                + _last_asst[:140].replace("\n", " ") + "」）。只根据最近对话里那件事直接 tool.make（优先 calc：给 fields + formula；"
                "查固定数据的用 action 绑只读动作），这一轮就完成；不要调其他动作、不要查别的业务系统。"
                "如确实缺关键信息，直接问员工一个具体问题。\n\n") if _confirm_tool else "")
            + (my_tools_block + "\n\n" if my_tools_block else "")
            + (sim_hint + "\n\n" if sim_hint else "")
            + f"召回内容：\n{reads_text}\n\n"
            f"本任务进度账本（程序统计，真实）：\n{ledger}\n\n"
            f"前几轮动作结果（事实，越靠下越新）：\n{obs_text}\n\n"
            f"可用动作目录（账号数据范围 {user_scope}）：\n" + "\n".join(cat_lines) + "\n\n请输出 JSON。"
        )
        try:
            res_b = _llm_json([{"role": "system", "content": _sys_b(max_changes, max_rounds, rnd, explore_rounds=explore_rounds)}, {"role": "user", "content": b_prompt}],
                              decision_tokens, 0.1)
            model_used = {"model": res_b.get("model", model_used["model"]), "provider": res_b.get("provider", model_used["provider"])}
            last_finish = str(res_b.get("finish") or "")
            last_trunc = (last_finish == "length")
            decision = protocol.tolerant_parse(res_b.get("content", ""))
            if last_trunc:
                # 输出撞到长度上限时，tolerant_parse 可能从半截 JSON 里「尽力」抽出半截动作参数，
                # 甚至把后续的 {"what":"shell.exec"...} 混进 files.write 的 content（实测 video2/cyber3）。
                # 这类参数一律作废，绝不落盘；强制下一轮拆小块。
                trunc_streak += 1
                step(f"护栏·第{rnd}轮", "输出达到长度上限（finish=length）→ 本轮动作全部作废，防止半截代码落盘")
                _audit("guard.trunc_blocked", "guard", "low", f"第{rnd}轮 输出被截断，作废 {len(decision.get('changes') or [])} 项动作", False)
                if trunc_streak >= 3:
                    stop_reason = "output_truncated"
                    final_answer = ("连续 3 次输出达到长度上限，为避免把半截代码写进文件，程序已中止本轮写入。"
                                    "请把需求拆成更小的步骤逐条发我（例如「先写页面骨架」「再补登录弹窗」「最后补支付弹窗」），"
                                    "或调大模型单次输出上限后再试。")
                    break
                observations.append(
                    "系统（硬拦截）：上一轮输出达到长度上限被截断，本轮所有动作已被程序作废，未写入任何文件。"
                    "不要把整页代码/大段脚本一次塞完：本轮只做 1 个 files.edit 小块（old/new 合计不超过 ~1200 字符），"
                    "新建文件先 files.write 写骨架（含闭合 </html>），再用 files.edit 分块补齐；"
                    "也不要在一次输出里继续写后续动作 JSON。")
                continue
            trunc_streak = 0
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"模型调用失败（判断阶段第{rnd}轮）：{e}") from None

        need = str(decision.get("need") or "").strip().lower()
        _ch_raw = decision.get("choices")
        if isinstance(_ch_raw, list):
            for _c in _ch_raw:
                _cs = str(_c or "").strip()
                if _cs and _cs not in choices_all:
                    choices_all.append(_cs[:40])
                if len(choices_all) >= 8:
                    break
        judgement = _sanitize_answer(decision.get("judgement", ""))
        answer0 = _sanitize_answer(decision.get("answer", ""))
        fallback_any = bool(decision.get("fallback"))
        changes = decision.get("changes") or []
        if fallback_any:
            judgement = judgement or "(模型输出不是合法 JSON，已按判断处理)"
            need = "stop"
            changes = []
        if need == "stop" and changes:
            need = "act"
            step(f"护栏·第{rnd}轮", f"模型给了 {len(changes)} 项 changes 但 need=stop，按 act 处理")
        elif need != "act" and rnd == 1 and not results and not fallback_any and (_wants_action(task_text) or change_intent) and not changes:
            # 模型有时把「意图明确、直接执行即可」写成 need=stop 且不给动作：修复重试一次
            try:
                res_fix = _llm_json([
                    {"role": "system", "content": _sys_b(max_changes, max_rounds, rnd, explore_rounds=explore_rounds)},
                    {"role": "user", "content": b_prompt + "\n\n注意：你上一版输出 need=stop 且 changes 为空，但用户明确要求执行操作。"
                     "需要动作时 need 必须是 \"act\" 并在 changes 填动作；确实无需动作才 stop。请重新只输出 JSON。"},
                ], decision_tokens, 0.1)
                dfix = protocol.tolerant_parse(res_fix.get("content", ""))
                if not dfix.get("fallback") and (dfix.get("changes") or []):
                    decision = dfix
                    need = "act"
                    judgement = dfix.get("judgement") or judgement
                    answer0 = dfix.get("answer") or answer0
                    changes = dfix.get("changes") or []
                    step(f"判断·重试·第{rnd}轮", f"need=act；{judgement[:160]}")
            except Exception:  # noqa: BLE001
                pass
        if need != "act":
            need = "stop"
        last_need = need
        last_judgement = judgement or last_judgement
        if rnd == 1 and judgement:
            first_judgement = judgement
        step(f"判断·第{rnd}轮", f"need={need}；{judgement[:160]}")
        _emit(emit, "decision", {"need": need, "judgement": judgement,
                                 "risk_suggest": decision.get("risk_suggest", ""), "round": rnd})

        if need == "stop":
            _push_want, _push_info = _stop_should_push(
                results=results, answer0=answer0, judgement=judgement, task_text=task_text,
                guard_active=guard_active, wrote_attempt_any=wrote_attempt_any, pushes=pushes,
                max_stop_pushes=max_stop_pushes, rnd=rnd, max_rounds=max_rounds, changes=changes)
            errs = _push_info["errs"]
            blocker = _push_info["blocker"]
            if _push_want:
                pushes += 1
                if guard_active and not wrote_attempt_any:
                    no_write_rounds += 1
                if guard_active and no_write_rounds >= explore_rounds and not wrote_attempt_any:
                    tip = ("系统（第{0}轮提醒）：你输出 need=stop 但没有写动作，而且调研已经够久。不要再输出「准备动手/计划如下/下一步」——"
                           "本轮 changes 必须直接给写动作：files.edit（小块 old_string→new_string，一次 1-2 处）或新建文件 files.write；"
                           "只读动作会被程序跳过。确实做不了才在 answer 里明确说缺什么具体条件。").format(rnd)
                else:
                    tip = ("系统（第{0}轮提醒）：你输出 need=stop 但看起来还没做完（或还在复述内部思路/只给半截话），且尚未有成功的写动作。"
                           "不要停下来问用户：请直接在本轮 changes 里调用动作继续推进；改代码任务读够关键片段就立刻 files.edit/files.write 动手，"
                           "不要只给计划/准备动手。上一步失败就按错误原文改参数换个做法；确实已办完或无能为力，请用简洁中文给出完整结论。").format(rnd)
                if errs:
                    tip += "\n本轮失败动作：" + "、".join(f"{e.get('what')}（{str(e.get('error', ''))[:140]}）" for e in errs[-2:])
                observations.append(tip)
                step(f"继续·第{rnd}轮", "模型想停但还没写成（只给计划/没写动作/像内部独白）→ 督促继续")
                continue
            if guard_active and (not wrote_attempt_any) and (not blocker):
                stop_reason = "stalled_plan"
            else:
                stop_reason = "model_stop"
            final_answer = answer0 or judgement or ""
            if _looks_internal(final_answer):
                # 模型把内部动作汇报当成给用户的答复：换成真实结论，别把过程日志堆给用户
                step(f"答复兜底·第{rnd}轮", "答复命中内部动作日志格式 → 改用结论式回答")
                _clean = (judgement or last_judgement or "").strip()
                if _clean and not _looks_internal(_clean):
                    final_answer = _clean
                else:
                    _done_w = [r for r in results if r.get("status") == "executed" and r.get("kind") == "write"]
                    final_answer = (f"已完成 {len(_done_w)} 项改动"
                                    + ("（" + "、".join(str(r.get("what")) for r in _done_w[-5:]) + "）" if _done_w else "")
                                    + "。刷新页面即可查看；若还有不对的地方，把具体现象发我继续改。")
            break

        # need == act
        if not changes:
            observations.append(f"系统（第{rnd}轮）：need=act 但 changes 为空。请给出具体动作（what+how）或直接 need=stop 给最终答复。")
            step(f"护栏·第{rnd}轮", "need=act 但没给动作，要求下一轮补上")
            if guard_active and not wrote_attempt_any:
                no_write_rounds += 1
                if phase_implement:
                    blocked_rounds += 1
                    if blocked_rounds >= 2:
                        stop_reason = "stalled_readonly"
                        step(f"停·第{rnd}轮", "实施阶段连续 2 轮仍无写动作，提前停止（不再空转）")
                        break
            continue

        round_results = []
        round_write_attempt = False
        planned = [ch for ch in changes[:max_changes] if isinstance(ch, dict)]
        round_has_write_candidate = any(
            (hands.resolve(str(ch.get("what") or "").strip()) or {}).get("kind") == "write" for ch in planned)
        for ch in planned:
            if should_stop is not None and should_stop():
                preempted_mid = True
                stop_reason = "preempted"
                final_answer = "（后台学习被员工请求抢占，本轮先停；已做的读取和记忆保留，下次从断点继续。）"
                step("停·抢占", f"第{rnd}轮执行动作前检测到员工请求，本轮剩余动作不再执行")
                break
            if should_cancel is not None and should_cancel():
                cancelled_mid = True
                stop_reason = "cancelled"
                final_answer = "（已按你的要求停止本轮。尚未执行的动作已取消，已完成的步骤保留；需要继续时直接说「继续」。）"
                step("停·取消", f"第{rnd}轮执行动作前检测到用户停止，本轮剩余动作不再执行")
                break
            what = str(ch.get("what") or "").strip()
            how = ch.get("how") or ""
            action = hands.resolve(what)
            if not action:
                rec = {"what": what or "(空)", "label": "未知动作", "kind": "?", "risk": "high", "mode": "rejected",
                       "status": "error", "error": "动作不在白名单内，程序拒绝", "why": ch.get("why", ""), "how": how, "round": rnd}
                round_results.append(rec)
                failed_list.append(f"{what or '(空)'} 未知动作")
                _emit(emit, "change", rec)
                _audit("guard.action_denied", "guard", "high", f"未知动作 {what}，程序拒绝执行", False)
                continue
            if not hands.allowed(action, user_scope) or action["id"] not in {a["id"] for a in catalog}:
                rec = {"what": action["id"], "label": action.get("label", ""), "kind": action.get("kind", "read"),
                       "risk": action.get("risk", "high"), "mode": "rejected", "status": "error",
                       "error": f"动作 {action['id']} 超出当前账号数据范围（scope={user_scope}）或仅管理员可用，程序拒绝",
                       "why": ch.get("why", ""), "how": how, "round": rnd}
                round_results.append(rec)
                failed_list.append(f"{action['id']} 越权拒绝")
                _emit(emit, "change", rec)
                _audit("guard.scope_denied", "guard", "high", f"动作 {action['id']} 超出账号范围 {user_scope}，程序拒绝", False)
                continue

            # ---- 防只读空转：调研预算用完后拦截只读；重复读同一范围跳过 ----
            if guard_active and action.get("kind") != "write":
                if phase_implement and not round_has_write_candidate:
                    error = (f"实施阶段已开始（已连续只读 {no_write_rounds} 轮，调研预算用完）：程序跳过只读动作 {action['id']}。"
                             "不要再调研，请直接 files.edit/files.write 写代码，或 need=stop 明确说明缺什么。")
                    rec = {"what": action["id"], "label": action.get("label", ""), "kind": action.get("kind", "read"),
                           "risk": action.get("risk", "low"), "mode": "skipped", "status": "skipped", "error": error,
                           "why": ch.get("why", ""), "how": how, "round": rnd}
                    round_results.append(rec)
                    failed_list.append(f"{action['id']} 被跳过(实施阶段)")
                    blocked_any = True
                    _emit(emit, "change", rec)
                    _audit("guard.read_blocked", "guard", "low", f"第{rnd}轮 实施阶段跳过只读 {action['id']}（连续只读 {no_write_rounds} 轮）", False)
                    continue
                if action["id"] in _READ_ACTIONS:
                    dup = _dup_read(read_cache, action["id"], how, rnd)
                    if dup:
                        # 防「读-改」死锁：files.edit 刚失败后，模型确实需要回看原文才能给准 old 片段；
                        # 连续跳过 3 次也放行一次，避免护栏互相打架把自主循环锁死（实测 video3/cyber3）。
                        _rp = _norm_path(hand_util.pick_any(_read_params(how), "path", "file", "文件", "路径") or "")
                        read_cache["dup_streak"] = int(read_cache.get("dup_streak") or 0) + 1
                        _exempt = (action["id"] == "files.read" and _rp in read_cache["edit_failed_paths"])
                        if _exempt or read_cache["dup_streak"] >= 3:
                            if action["id"] == "files.read":
                                read_cache["edit_failed_paths"].discard(_rp)
                            read_cache["dup_streak"] = 0
                            step(f"护栏·第{rnd}轮", f"解除重复读拦截：{dup['label']}（{'edit 失败需核对原文' if _exempt else '连续跳过达 3 次'}）")
                            _audit("guard.read_dup_exempt", "guard", "low", f"第{rnd}轮 放行核对读：{dup['label']}", False)
                            dup = None
                    if dup:
                        error = (f"重复读取已跳过：{dup['label']} 已在第{dup['prev_round']}轮读过且文件未改。"
                                 "直接用已读内容改代码（files.edit/files.write）；若刚改失败需核对原文，"
                                 "程序会在下一次读自动放行，不要反复换行号重试。")
                        rec = {"what": action["id"], "label": action.get("label", ""), "kind": "read",
                               "risk": action.get("risk", "low"), "mode": "skipped", "status": "skipped", "error": error,
                               "why": ch.get("why", ""), "how": how, "round": rnd}
                        round_results.append(rec)
                        failed_list.append(f"{action['id']} 重复读取跳过")
                        blocked_any = True
                        _emit(emit, "change", rec)
                        _audit("guard.read_dup_skipped", "guard", "low", f"第{rnd}轮 重复读取跳过：{dup['label']}（首次第{dup['prev_round']}轮）", False)
                        continue

            dec = dict(decision)
            dec["why"] = ch.get("why", "")
            rec = _apply_change(action, how, user, page, dec, max_changes, emit, rnd, conv_id=conv_id)
            round_results.append(rec)
            _imp = rec.get("impact") or {}
            if _imp.get("level") == "critical" and rec.get("status") in ("executed", "ticket"):
                impact_alerts.append(_imp)
                step(f"影响·第{rnd}轮", f"重大改动提醒：{_imp.get('title','')}（{rec.get('what')}）")

            if rec.get("status") == "executed":
                if action["id"] == "ask.user":
                    _ad = hand_util.parse_args(how)
                    _aq = str(hand_util.pick_any(_ad, "question", "q", "prompt", "问题", "问") or "").strip()
                    if _aq:
                        _opts_raw = hand_util.pick_any(_ad, "options", "choices", "items", "选项") or []
                        if isinstance(_opts_raw, str):
                            _opts_raw = [x.strip() for x in _opts_raw.split("\n") if x.strip()]
                        _opts = []
                        for _o in (_opts_raw if isinstance(_opts_raw, list) else []):
                            if isinstance(_o, dict):
                                _o = hand_util.pick_any(_o, "label", "text", "name", "value", "文本") or ""
                            _os = str(_o or "").strip()
                            if _os and _os not in _opts:
                                _opts.append(_os[:40])
                            if len(_opts) >= 6:
                                break
                        _allow = str(hand_util.pick_any(_ad, "allow_free", "free", "自由输入", "自己填") if hand_util.pick_any(_ad, "allow_free", "free", "自由输入", "自己填") is not None else "1").strip().lower() not in ("0", "false", "off", "否", "不要")
                        ask_all.append({"question": _aq[:200], "title": str(hand_util.pick_any(_ad, "title", "标题", "name") or "").strip()[:60],
                                        "options": _opts, "allow_free": bool(_allow)})
                read_cache["dup_streak"] = 0
                if action["id"] in _READ_ACTIONS:
                    _remember_read(read_cache, action["id"], how, rnd)
                if action.get("kind") == "write" and action["id"] != "sys.restart":
                    wrote_real_any = True
                    writes_ok_list.append(_write_label(action["id"], how))
                    if action["id"] in ("files.write", "files.edit", "files.revert"):
                        # 文件已改，后续验证读不算重复；清空范围缓存
                        read_cache["lines"].clear()
                        read_cache["chars"].clear()
                        read_cache["keys"].clear()
            if action.get("kind") == "write" and action["id"] != "sys.restart" and rec.get("status") in ("executed", "error", "ticket"):
                round_write_attempt = True
                wrote_attempt_any = True
            if rec.get("status") == "error":
                if action["id"] == "files.edit":
                    _ep = _norm_path(hand_util.pick_any(_read_params(how), "path", "file", "文件", "路径") or "")
                    if _ep:
                        read_cache["edit_failed_paths"].add(_ep)
                # 记失败「原因」而不仅是「失败」，让模型下一轮知道为什么、怎么改（避免同一错误反复重试）。
                _err = str(rec.get("error") or "").strip().replace("\n", " ")
                _why = str(rec.get("why") or "").strip().replace("\n", " ")
                _reason = (_err or _why or "未知原因")[:90]
                failed_list.append(f"{action['id']} 失败：{_reason}")
        results.extend(round_results)

        if cancelled_mid:
            break
        if preempted_mid:
            break
        if guard_active:
            if round_write_attempt:
                no_write_rounds = 0
                blocked_rounds = 0
            else:
                no_write_rounds += 1
                if phase_implement:
                    blocked_rounds += 1

        lsn = str(decision.get("lesson") or "").strip()
        td = str(decision.get("todo") or "").strip()
        if lsn and lsn not in lesson_all:
            lesson_all.append(lsn)
        if td and td not in todo_all:
            todo_all.append(td)

        observations.append(_obs_block(round_results, rnd, tool_clip, last_trunc))

        if guard_active and phase_implement and blocked_rounds >= 2 and not wrote_attempt_any:
            stop_reason = "stalled_readonly"
            step(f"停·第{rnd}轮", "实施阶段连续 2 轮仍无写动作，提前停止（不再空转）")
            break
        if ask_all and not wrote_attempt_any:
            # 本轮已经向用户抛出问题（选项框）：就此停住等用户回答，不要继续逼它写代码
            stop_reason = "asked_user"
            final_answer = answer0 or "我有一个问题需要先跟你确认，请看上面的选项框。"
            step(f"停·第{rnd}轮", "已向用户提问（ask.user），等待用户在选项框里回答")
            break
        if restart.pending():
            stop_reason = "restart"
            final_answer = answer0 or ""
            step(f"停·第{rnd}轮", "已登记重启自身（sys.restart），本轮答复后自动重启生效")
            break
        if rnd == max_rounds:
            stop_reason = "max_rounds"
            final_answer = answer0 or ""
            step(f"停·第{rnd}轮", f"已达最大轮次 {max_rounds}，收尾")
    else:
        stop_reason = "max_rounds"

    # ---------- 记：lesson / todo 自动入分层记忆（写前先快照） ----------
    has_err_all = any(r.get("status") == "error" for r in results)
    wrote_ok_all = _has_write_ok(results)
    _had_lesson = "\n".join(lesson_all).strip()
    lesson, todo = _filter_lesson_todo(lesson_all, todo_all, stop_reason, has_err_all, wrote_ok_all)
    if _had_lesson and has_err_all:
        step("记·护栏", "本轮有动作失败：不自动把 lesson 写入记忆（避免未生效经验污染）")
    memories = []
    if lesson:
        name = "p7_global_lessons.md" if page in ("dept", "company") else f"p7_card_{memory.safe_obj(user.get('username'))}_lessons.md"
        r = memory.append(name, lesson, actor=user.get("username", ""))
        memories.append({"type": "lesson", **r})
    if todo:
        obj = "33" if page in ("dept", "company") else memory.safe_obj(user.get("username"))
        r = memory.append(f"p7_card_{obj}_todo.md", todo, actor=user.get("username", ""))
        memories.append({"type": "todo", **r})
    if memories:
        step("记", f"lesson={'有' if lesson else '无'}，todo={'有' if todo else '无'}（写前已快照）")
        _emit(emit, "memory", {"items": memories})

    # ---------- 回复 ----------
    final_answer = (final_answer or "").strip()
    executed_or_ticket = [r for r in results if r["status"] in ("executed", "ticket")]
    has_err = any(r["status"] == "error" for r in results)
    if stop_reason == "max_rounds":
        writes_done = [r for r in executed_or_ticket if r.get("kind") == "write"]
        if not writes_done:
            final_answer = ((f"还没做完：已达单条消息最大自主轮次（{max_rounds} 轮），期间未执行任何写操作。\n"
                             + (_summary_of_changes(results) if results else "（未执行动作）")
                             + "\n可以回复「继续」，我会接着做。").
                            strip())
    if stop_reason in ("stalled_readonly", "stalled_plan"):
        if stop_reason == "stalled_plan":
            why = "连续多轮只做调研/只给计划，没有实际写代码（程序督促后仍未动手）"
        else:
            why = (f"调研超时后程序已强制进入实施阶段并禁止只读，但连续 {blocked_rounds} 轮仍没有写动作")
        final_answer = ("还没做完：" + why + "，已提前停止避免空转。\n"
                        + (_summary_of_changes(results) if results else "（未执行动作）")
                        + "\n（以上失败/被拒绝的动作均未生效。）"
                        + "\n已读过的范围/计划已记录；可以回复「继续」，我会按上轮进度直接动手改（续作会限制只读轮数）。")
    if stop_reason == "restart":
        if (not wrote_ok_all) and has_err_all:
            restart.reset()
            stop_reason = "restart_cancelled"
            final_answer = ("本轮有动作失败且没有任何成功写入，已取消自动重启（避免无效/带病重启）。\n"
                            + _summary_of_changes(results))
        elif len(final_answer) < 6:
            head = f"已登记重启：本轮答复写完后{restart.how_text()}，让改动生效。"
            body = _summary_of_changes(results) if results else ""
            final_answer = head + ("\n" + body if body else "")
        if re.search(r"已登记重启|本轮答复写完后", final_answer) and "程序核对" not in final_answer:
            writes = [r for r in results if r.get("status") == "executed" and r.get("kind") == "write"
                      and r.get("what") != "sys.restart"]
            digest = "、".join(str(r.get("what")) for r in writes[-4:]) or "无代码改动"
            final_answer += (f"\n程序核对：本轮成功写入 {len(writes)} 项（{digest}）。"
                             "重启后请刷新页面验证；若仍有问题，把现象发我继续改。")
    elif (executed_or_ticket or has_err) and len(final_answer) < 8:
        payload_lines = [
            f"用户信号：{signal_text}",
            f"判断：{last_judgement}",
            f"共自主执行 {rounds} 轮；动作执行情况：\n{_summary_of_changes(results)}",
        ]
        if last_trunc:
            payload_lines.append(
                "重要：上一轮你的输出达到长度上限被截断了（可能动作参数不完整、没写完）。"
                "在答复里要如实说：这次可能不完整/被截断，别声称已完成。")
        for r in results:
            if r["status"] == "executed" and r.get("output"):
                payload_lines.append(f"\n[{r['what']} 返回]\n{str(r['output'])[:tool_clip]}")
            if r["status"] == "ticket" and r.get("preview"):
                payload_lines.append(f"\n[{tickets.noun()} #{r['ticket']} 预案]\n{r['preview'][:900]}")
        try:
            res_c = _llm_json([{"role": "system", "content": _COMPOSE_SYS},
                               {"role": "user", "content": "\n".join(payload_lines)}], 900, 0.2)
            ans_c = _answer_from(res_c.get("content", ""))
            if ans_c:
                final_answer = ans_c
        except Exception:  # noqa: BLE001
            pass
        if len(final_answer) < 4:
            final_answer = (last_judgement or "") + ("\n\n" + _summary_of_changes(results) if results else "")
    if not final_answer:
        final_answer = last_judgement or ("本轮未产生有效结论，也未执行动作。")
    # 重大改动提醒：程序兜底贴出，避免模型漏报（已含 :::danger 则不重复）
    if impact_alerts and ":::danger" not in final_answer:
        seen_titles = set()
        blocks = []
        for _imp in impact_alerts:
            if _imp.get("title") in seen_titles:
                continue
            seen_titles.add(_imp.get("title"))
            blocks.append(_imp["text"])
        final_answer = final_answer.rstrip() + "\n\n" + "\n\n".join(blocks)
    if has_err_all and final_answer:
        errs_now = [r for r in results if r.get("status") == "error"]
        claims_ok = re.search(r"(已完成|已全部|全部完成|已生效|已修改|修改成功|写入成功|已修好)", final_answer)
        admits_bad = re.search(r"(失败|错误|未生效|未能|未修改|未写入|未成功|取消)", final_answer)
        if claims_ok and not admits_bad and errs_now:
            final_answer = (final_answer.rstrip() + "\n\n注意：本轮有动作失败（"
                            + "；".join(f"{e.get('what')}：{str(e.get('error', ''))[:140]}" for e in errs_now[:3])
                            + "），上述失败项并未生效。")

    # ---------- 续作状态：记录未完成改代码任务（不污染 p7 记忆；done 时清除） ----------
    if (change_intent or use_prev) and stop_reason != "cancelled":
        prev_writes = list(prev.get("writes") or []) if (use_prev and prev) else []
        prev_reads = list(prev.get("reads") or []) if (use_prev and prev) else []
        all_writes = list(dict.fromkeys(prev_writes + writes_ok_list))[-10:]
        all_reads = list(dict.fromkeys(prev_reads + read_cache["displays"]))[-14:]
        blocker_end = bool(_is_blocker(final_answer or "")) and not wrote_real_any
        if stop_reason == "restart":
            st = "restarting" if (wrote_real_any or prev_writes) else "unfinished"
        elif stop_reason in ("stalled_readonly", "stalled_plan", "max_rounds", "restart_cancelled"):
            st = "unfinished"
        elif stop_reason == "model_stop":
            if verify_only:
                st = "unfinished" if has_err_all else "done"
            elif wrote_real_any or blocker_end:
                st = "done"
            else:
                st = "unfinished"
        else:
            st = "unfinished"
        asks_continue = bool(re.search(
            r"(回复.{0,6}继续|请.{0,10}继续|继续.{0,6}(验证|重启|完成|做)|需要重启.{0,16}生效|重启.{0,10}生效|待重启|重启后回复)",
            final_answer or ""))
        if st == "done" and asks_continue:
            st = "unfinished"
        if st == "done":
            taskstate.clear(user, page)
        else:
            taskstate.save(user, page, {
                "task": task_text, "status": st, "stop_reason": stop_reason, "rounds": rounds,
                "last_answer": final_answer[:1500], "reads": all_reads, "writes": all_writes,
            })

    step(f"停·共{rounds}轮", f"stop_reason={stop_reason}")
    elapsed = round(time.time() - t0, 2)
    summary = {
        "need": last_need, "judgement": last_judgement[:300], "reads": read_keys, "rounds": rounds,
        "stop_reason": stop_reason,
        "changes": [{k: r.get(k) for k in ("what", "kind", "risk", "mode", "status", "ticket", "error", "dev_bypass", "round")} for r in results],
        "lesson": bool(lesson), "todo": bool(todo), "fallback": fallback_any,
        "model": model_used.get("model", ""), "provider": model_used.get("provider", ""), "elapsed": elapsed,
    }
    store.audit(user.get("username", ""), user.get("name", ""), user.get("dept", ""), page,
                user.get("scope", ""), "loop", "", "loop.round",
                json.dumps(summary, ensure_ascii=False), True)

    final_answer = _sanitize_answer(final_answer) or _sanitize_answer(last_judgement)
    if not final_answer:
        final_answer = ("本轮未产生有效结论。\n" + _summary_of_changes(results)) if results else "本轮未产生有效结论，也未执行动作。"
    if last_trunc:
        final_answer = final_answer + ("\n\n（注：我上一轮的输出达到长度上限被截断了，可能没写完——"
                                       "这次结果是按被截断的内容做的，可能不完整。）")
    result = {
        "truncated": bool(last_trunc),
        "answer": final_answer,
        "need": last_need,
        "judgement": last_judgement,
        "reads": read_keys,
        "changes": results,
        "memories": memories,
        "lesson": lesson,
        "todo": todo,
        "fallback": fallback_any,
        "rounds": rounds,
        "stop_reason": stop_reason,
        "model": model_used.get("model", ""),
        "provider": model_used.get("provider", ""),
        "elapsed": elapsed,
        "steps": steps,
        "ts": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    result["first_judgement"] = first_judgement
    result["choices"] = list(dict.fromkeys(choices_all))[:8]
    result["ask"] = ask_all[-1] if ask_all else None
    result["flow"] = _build_flow(result)
    _emit(emit, "done", result)
    return result
