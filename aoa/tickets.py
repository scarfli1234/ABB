"""审批流状态机：发起 → 审批通过/驳回 → 执行（执行前乐观锁再校验）。

  pending ──approve──▶ approved ──execute──▶ done / blocked(写执行开关关闭) / failed
     │  └─(危险级：先 confirm_stage=1 二次确认)
     └──reject──▶ rejected
  任一环节环境指纹变化（审批期间被改动）→ stale，退回重新走流程
"""
import datetime as dt
import json

from . import config, guard, hands, org, store


def noun():
    """按环境给这个机制起名：公司环境=审批单；个人/小环境=确认单（同一套状态机，只是叫法不同）。"""
    try:
        if (config.get("features") or {}).get("governance"):
            return "审批单"
    except Exception:  # noqa: BLE001
        pass
    return "确认单"


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _audit(user, page, kind, risk, event, detail="", ok=True):
    return store.audit((user or {}).get("username", ""), (user or {}).get("name", ""),
                       (user or {}).get("dept", ""), page, (user or {}).get("scope", ""),
                       kind, risk, event, detail, ok)


def can_approve(user, t):
    uname = (user or {}).get("username", "")
    admins = [str(a).lower() for a in (config.get("approval.company_approvers") or config.get("access.admins") or [])]
    if uname in admins:
        return True, "管理员/公司审批人"
    if t.get("approver_scope") == "dept" and t.get("risk") == "medium":
        if user.get("scope") in ("dept", "all") and user.get("dept") == t.get("dept"):
            return True, "部门负责人（本部门）"
        try:
            names = [a["username"] for a in org.approvers_for_dept(t.get("dept") or "")]
            if uname in names:
                return True, "部门负责人名单"
        except Exception:  # noqa: BLE001
            pass
    return False, "无审批权限（需部门负责人或公司审批人）"


def create_ticket(user, page, action, args, preset_risk, model_risk="", escalated=False, downgrade_attempt=False):
    """为需要审批的写动作建单（含影响面预览与回滚预案）。"""
    ctx = {"user": user, "page": page, "scope": user.get("scope", "self")}
    fn = action.get("preview")
    try:
        if fn:
            preview, rollback = fn(ctx, args)
        else:
            preview, rollback = action.get("desc", ""), "按标准变更流程准备回滚"
    except Exception as e:  # noqa: BLE001
        preview, rollback = f"预案生成失败：{e}", "预案生成失败，需人工补充"
    policy = guard.policy_for(page, preset_risk, action.get("kind", "write"), action_id=action["id"])
    fp, parts = guard.fingerprint()
    title = f"{action.get('label', action['id'])}"
    tid = store.ticket_create(
        requester=user.get("username", ""), requester_name=user.get("name", ""), dept=user.get("dept", ""),
        page=page, action=action["id"], title=title, risk=preset_risk,
        approver_scope=policy.get("approver_scope") or "company",
        second_confirm=policy.get("second_confirm", False), params=args,
        preview=preview, rollback_plan=rollback, fingerprint=fp,
    )
    t = store.ticket_get(tid)
    detail = {
        "ticket": tid, "action": action["id"], "risk": preset_risk, "approver_scope": policy.get("approver_scope"),
        "second_confirm": policy.get("second_confirm"), "escalated": escalated, "model_risk": model_risk,
        "downgrade_attempt": downgrade_attempt, "params": args, "preview": preview[:800],
    }
    _audit(user, page, "write", preset_risk, "ticket.create", json.dumps(detail, ensure_ascii=False))
    if downgrade_attempt:
        _audit(user, page, "guard", preset_risk, "guard.risk_downgrade_blocked",
               f"模型建议风险 {model_risk} 低于预设 {preset_risk}，已拒绝降级", ok=False)
    return t


def approve(tid, user, note="", confirm_second=False):
    t = store.ticket_get(tid)
    if not t:
        return {"ok": False, "message": f"{noun()}不存在"}
    if t["status"] != "pending":
        return {"ok": False, "message": f"{noun()}当前状态为 {t['status']}，不能再确认"}
    ok, why = can_approve(user, t)
    if not ok:
        _audit(user, t["page"], "approval", t["risk"], "ticket.approve_denied", f"#{tid} {why}", ok=False)
        return {"ok": False, "message": why}

    # 乐观锁：审批期间环境发生变化 → 作废重走
    cur_fp, _ = guard.fingerprint()
    if t.get("fingerprint") and cur_fp != t["fingerprint"]:
        store.ticket_update(tid, status="stale", approver=user.get("username"), approver_name=user.get("name"),
                            decided_ts=_now(), note=f"环境指纹变化：{t['fingerprint']} → {cur_fp}，退回重走流程")
        _audit(user, t["page"], "approval", t["risk"], "ticket.stale", f"#{tid} 指纹 {t['fingerprint']}→{cur_fp}", ok=False)
        return {"ok": False, "stale": True, "message": "环境状态在审批期间发生变化，审批单已作废，请重新发起"}

    if t.get("second_confirm") and t.get("confirm_stage", 0) < 1:
        store.ticket_update(tid, confirm_stage=1, note=(note or "") + "（危险级：第一次确认已记录）")
        _audit(user, t["page"], "approval", t["risk"], "ticket.confirm1", f"#{tid} 第一次确认，待二次确认")
        return {"ok": True, "stage": 1, "message": "危险级操作：第一次确认已记录，请再次确认后才会通过", "ticket": store.ticket_get(tid)}
    if t.get("second_confirm") and not confirm_second:
        return {"ok": True, "stage": 1, "message": "危险级操作需要二次确认（请再点一次确认通过）", "ticket": store.ticket_get(tid)}

    store.ticket_update(tid, status="approved", approver=user.get("username"), approver_name=user.get("name"),
                        decided_ts=_now(), note=note or "")
    _audit(user, t["page"], "approval", t["risk"], "ticket.approve",
           json.dumps({"ticket": tid, "action": t["action"], "risk": t["risk"], "note": note}, ensure_ascii=False))
    ex = attempt_execute(tid, user)
    t2 = store.ticket_get(tid)
    return {"ok": True, "stage": 2, "message": ex.get("message", "已通过"), "exec": ex, "ticket": t2}


def reject(tid, user, note=""):
    t = store.ticket_get(tid)
    if not t:
        return {"ok": False, "message": f"{noun()}不存在"}
    if t["status"] != "pending":
        return {"ok": False, "message": f"{noun()}当前状态为 {t['status']}，不能驳回"}
    ok, why = can_approve(user, t)
    if not ok:
        _audit(user, t["page"], "approval", t["risk"], "ticket.reject_denied", f"#{tid} {why}", ok=False)
        return {"ok": False, "message": why}
    store.ticket_update(tid, status="rejected", approver=user.get("username"), approver_name=user.get("name"),
                        decided_ts=_now(), note=note or "")
    _audit(user, t["page"], "approval", t["risk"], "ticket.reject", json.dumps({"ticket": tid, "note": note}, ensure_ascii=False))
    return {"ok": True, "message": "已驳回并留痕", "ticket": store.ticket_get(tid)}


def attempt_execute(tid, user):
    t = store.ticket_get(tid)
    if not t:
        return {"ok": False, "message": f"{noun()}不存在"}
    if t["status"] != "approved":
        return {"ok": False, "message": f"仅已通过的{noun()}可尝试执行（当前 {t['status']}）"}
    if t.get("exec_state") == "done":
        return {"ok": True, "executed": True, "message": "已执行（无需重复）", "ticket": t}

    cur_fp, _ = guard.fingerprint()
    if t.get("fingerprint") and cur_fp != t["fingerprint"]:
        store.ticket_update(tid, status="stale", exec_state="stale", exec_ts=_now(),
                            exec_result=f"执行前校验失败：环境指纹 {t['fingerprint']} → {cur_fp}")
        _audit(user, t["page"], "execute", t["risk"], "ticket.execute_stale", f"#{tid} 指纹变化", ok=False)
        return {"ok": False, "stale": True, "executed": False, "message": "执行前状态校验不一致：环境已被改动，审批单作废，请重新走流程"}

    action = hands.resolve(t["action"])
    if not action:
        return {"ok": False, "message": f"未知动作 {t['action']}（程序拒绝执行）"}
    ctx = {"user": user, "page": t["page"], "scope": user.get("scope", "self")}
    try:
        res = action["run"](ctx, t.get("params") or {})
        blocked = "【未执行】" in str(res)
        state = "blocked" if blocked else "done"
        store.ticket_update(tid, exec_state=state, exec_ts=_now(), exec_result=str(res)[:3000])
        _audit(user, t["page"], "execute", t["risk"], "ticket.execute",
               json.dumps({"ticket": tid, "action": t["action"], "state": state, "result": str(res)[:600]}, ensure_ascii=False))
        msg = "执行完成" if state == "done" else str(res)[:200]
        return {"ok": True, "executed": state == "done", "blocked": blocked, "message": msg, "output": str(res), "ticket": store.ticket_get(tid)}
    except Exception as e:  # noqa: BLE001
        store.ticket_update(tid, exec_state="failed", exec_ts=_now(), exec_result=str(e)[:2000])
        _audit(user, t["page"], "execute", t["risk"], "ticket.execute_failed", f"#{tid} {e}", ok=False)
        return {"ok": False, "executed": False, "message": f"执行失败：{e}", "ticket": store.ticket_get(tid)}


def enrich(t, user):
    """给前端的补充字段。"""
    ok, why = can_approve(user, t) if t.get("status") == "pending" else (False, "")
    t = dict(t)
    t["can_approve"] = bool(ok and t.get("status") == "pending")
    t["approve_reason"] = why
    t["need_second"] = bool(t.get("second_confirm") and t.get("confirm_stage", 0) < 1)
    return t
