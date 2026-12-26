"""安全护栏：风险分级（程序预设）、审批策略、快照 / 回滚、乐观锁指纹。

红线：风险等级由操作预设，不由模型裁量。模型只能建议"加严"，不能降级。
"""
import hashlib
import json
import os
import shutil
import socket
import subprocess
import threading

from . import config

RISK_ORDER = ["low", "medium", "high", "danger"]
RISK_LABEL = {"low": "低", "medium": "中", "high": "高", "danger": "危险"}
_RANK = {r: i for i, r in enumerate(RISK_ORDER)}

_LOCK = threading.Lock()


def escalate(preset, suggested=""):
    """返回 (最终风险, 是否被模型加严, 是否出现降级尝试)。只允许往上。"""
    preset = preset if preset in _RANK else "high"
    if not suggested or suggested not in _RANK:
        return preset, False, False
    if _RANK[suggested] > _RANK[preset]:
        return suggested, True, False
    if _RANK[suggested] < _RANK[preset]:
        return preset, False, True
    return preset, False, False


def external_write_allowed(meta):
    """外部系统只读硬护栏：带 external 标记的动作一律只允许 read。

    与 approval.dev_no_approval 无关——开发期免审批只作用于本系统内部动作，
    绝不放开对标记为 external 的外部业务系统的写操作。

    🔴 2026-12-22 用户显式授权的唯一窄例外：**安全库更新**（病毒库/漏洞库/特征库）。
    `external_write_allow == "lib_update"` 的动作允许执行（仅显式授权场景，
    `sec.library_update` 上标注，且该动作内部写死的库更新端点单一、无任意 URL/参数）。
    其余任何 external+写 动作仍一律拒绝。
    """
    m = meta or {}
    if bool(m.get("external")) and m.get("kind") != "read":
        return m.get("external_write_allow") == "lib_update"
    return True


def policy_for(page, risk, kind="read", external=False, action_id=""):
    """按 页面作用域 × 风险等级 × 读写 决定审批策略。

    页面              写操作门槛
    个人 personal     低危直改（留痕+可回滚）；中危起走审批
    部门 dept         低危直改；中危部门负责人审批；高危/危险 公司审批
    公司 company      默认任何写操作都必须审批单；高危公司审批；危险加二次确认
                      开发期可设 approval.company_requires_approval=false：低危写直改（仍留痕+可回滚）
    """
    if external and not external_write_allowed({"external": True, "kind": kind}):
        return {"mode": "blocked", "approver_scope": None, "second_confirm": False}
    if kind == "read":
        # 读动作无需审批，也没有「免审批」一说；dev_bypass 置 None，避免审计误记成 false（false 语义是"审批未绕过"，会误导）
        return {"mode": "direct", "approver_scope": None, "second_confirm": False, "dev_bypass": None}
    risk = risk if risk in _RANK else "high"
    if page not in ("personal", "dept", "company"):
        page = "personal"
    # 免审批直改白名单（approval.direct_actions）：AOA 自己的记忆、员工自己名下 PC 的远程协助、安全库更新——
    # 这些不是"改业务系统/改代码"，走审批会卡死自学习与本人授权，所以即使在正式审批模式下也直改（仍快照+留痕）。
    # 群聊共享页签（grp.*）：本群成员在群里让 AOA 维护的群工作区内容（有 rev 版本、可回滚，不是改业务系统/代码），直改不卡审批
    if action_id and action_id.startswith("grp."):
        return {"mode": "direct", "approver_scope": None, "second_confirm": False,
                "trace": True, "rollback_available": True, "group_page": True}
    if action_id and action_id in set(str(x) for x in (config.get("approval.direct_actions") or [])):
        return {"mode": "direct", "approver_scope": None, "second_confirm": False,
                "trace": True, "rollback_available": True, "direct_by_config": True}
    # 开发阶段：approval.dev_no_approval=true → 所有写操作直改（留痕 + 可回滚），不生成审批单、不卡二次确认
    if config.get("approval.dev_no_approval", False):
        return {"mode": "direct", "approver_scope": None, "second_confirm": False,
                "trace": True, "rollback_available": True, "dev_bypass": True}
    if risk == "low" and page != "company":
        return {"mode": "direct", "approver_scope": None, "second_confirm": False,
                "trace": True, "rollback_available": True}
    if page == "company" and risk == "low" and not config.get("approval.company_requires_approval", True):
        return {"mode": "direct", "approver_scope": None, "second_confirm": False,
                "trace": True, "rollback_available": True, "dev_direct": True}
    if risk in ("high", "danger") or page == "company":
        scope = "company"
    else:
        scope = "dept"
    return {"mode": "approval", "approver_scope": scope, "second_confirm": (risk == "danger")}


# ------------------------------------------------------------------ 乐观锁指纹

def _svc_state(unit):
    try:
        r = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=4)
        return (r.stdout or "").strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "n/a"


def fingerprint():
    """环境指纹：配置内容 + 关键服务状态 + 主机名。审批通过到执行前重算，不一致即作废重走。"""
    try:
        with open(config.path(), "rb") as f:
            conf_sha = hashlib.sha256(f.read()).hexdigest()[:16]
    except OSError:
        conf_sha = "noconf"
    parts = {"host": socket.gethostname(), "conf": conf_sha}
    for u in (config.get("hands.procs.watch_units") or []):
        parts["svc:" + str(u)] = _svc_state(str(u))
    raw = json.dumps(parts, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16], parts


# ------------------------------------------------------------------ 快照 / 回滚

def snap_dir():
    d = config.pdir("snapshot_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "snapshots")
    os.makedirs(d, exist_ok=True)
    return d


NEW_FILE_MARK = b"AOA_NEW_FILE_SNAPSHOT\n"


def path_hash(src):
    """快照按「绝对路径」区分：不同目录同名文件（如两个 __init__.py）不会串。"""
    p = os.path.abspath(src).replace("\\", "/")
    return hashlib.sha1(p.encode("utf-8")).hexdigest()[:8]


def snapshot_file(src, new_file=False):
    """落盘前先拍快照。返回快照 id（文件名）；失败抛错，绝不"没快照就写"。

    new_file=True 时记录「新建标记」快照（回退=删除该新建文件）。
    """
    if not new_file and not os.path.isfile(src):
        raise FileNotFoundError(f"快照源不存在: {src}")
    import datetime as dt
    with _LOCK:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        base = os.path.basename(src)
        sid = f"{stamp}_{path_hash(src)}_{base}"
        dst = os.path.join(snap_dir(), sid)
        if new_file:
            with open(dst, "wb") as f:
                f.write(NEW_FILE_MARK)
        else:
            shutil.copy2(src, dst)
    return sid


def snapshots_for(src):
    """某文件的历史快照 id 列表（新→旧）。兼容旧命名（无路径 hash）。"""
    base = os.path.basename(src)
    h = path_hash(src)
    sd = snap_dir()
    out = []
    for n in os.listdir(sd):
        if n.endswith(f"_{h}_{base}"):
            out.append(n)
        elif n.endswith("_" + base):
            head = n[: -(len(base) + 1)]
            if "_" not in head and head[:8].isdigit():
                out.append(n)
    return sorted(out, reverse=True)


def rollback_file(snapshot_id, target):
    """把快照回滚到目标文件。目标必须位于记忆目录（p7_ 前缀文件）内。"""
    if "/" in snapshot_id or "\\" in snapshot_id or ".." in snapshot_id:
        raise ValueError("非法快照 id")
    src = os.path.join(snap_dir(), snapshot_id)
    if not os.path.isfile(src):
        raise FileNotFoundError("快照不存在")
    mem_root = os.path.abspath(
        config.pdir("memory_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "memory"))
    tgt = os.path.abspath(target)
    if os.path.commonpath([mem_root, tgt]) != mem_root or not os.path.basename(tgt).startswith("p7_"):
        raise ValueError("只允许回滚记忆目录内的 p7_ 文件")
    shutil.copy2(src, tgt)
    return True
