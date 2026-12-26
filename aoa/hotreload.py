# -*- coding: utf-8 -*-
"""热更新：改完代码/页面不用重启、不用刷新网页 —— 原地换代码 + 告知前端自动重绘。

设计：
- reload_modules(names)：把指定模块（aoa.ui / aoa.hands.* 等）重新 import 进当前进程，
  换掉各自的模块级全局；调用方持有的旧引用保留旧函数，所以正在跑的会话不受影响，
  新请求立刻用新代码。
- bump()/rev()：维护一个自增「热更版本号」与时间戳。前端每 2 秒轮询 /api/live?since=，
  发现版本变了就：重拉 /api/page（页面配置/标签页/组件）并重绘当前视图；若前端脚本
  本身也变了（ui.SHA 变化）才提示整页刷新 —— 平时不刷新页面。
- 常见「必须重启」其实只是模块没重载：files.write / files.edit / shell 写入后自动调
  try_reload() 热换；只有改动涉及进程启动阶段的东西（新后台线程、新的路由注册以外的
  基础设施）才需要真正重启，此时 hot reload 会如实返回 False，前端提示「点一下重启」。
"""
import hashlib
import importlib
import sys
import threading
import time

_LOCK = threading.RLock()
_STATE = {"rev": 1, "ts": time.time(), "ui_sha": "", "last": []}


def _ui_sha():
    try:
        from . import ui
        return hashlib.sha1((ui.HTML or "").encode("utf-8", "replace")).hexdigest()[:12]
    except Exception:  # noqa: BLE001
        return ""


def rev():
    with _LOCK:
        return dict(_STATE)


def bump_ui_sha():
    with _LOCK:
        _STATE["ui_sha"] = _ui_sha()
        return _STATE["ui_sha"]


def bump(what=""):
    """标记一次热更新：版本号 +1，时间戳刷新。前端轮询会发现并自动重绘。"""
    with _LOCK:
        _STATE["rev"] = int(_STATE.get("rev") or 1) + 1
        _STATE["ts"] = time.time()
        sha = _ui_sha()
        if sha:
            _STATE["ui_sha"] = sha
        if what:
            _STATE["last"] = (list(_STATE.get("last") or []) + [str(what)[:120]])[-5:]
        return _STATE["rev"]


def _snapshot_module(mod):
    """记录模块级全局变量，重载失败时回滚，避免半截状态。"""
    try:
        return {k: v for k, v in vars(mod).items()
                if not k.startswith("__") and not callable(v) and not isinstance(v, type(sys))}
    except Exception:  # noqa: BLE001
        return {}


def _restore_module(mod, snap):
    for k, v in snap.items():
        try:
            setattr(mod, k, v)
        except Exception:  # noqa: BLE001
            pass


def reload_module(name):
    """原地重载单个模块：返回 (ok, message)。只换模块全局，不改已有对象引用。"""
    with _LOCK:
        mod = sys.modules.get(name)
        if mod is None:
            return False, f"{name} 未加载"
        snap = _snapshot_module(mod)
        try:
            new = importlib.reload(mod)
            return True, f"{name} 已热更新"
        except Exception as e:  # noqa: BLE001
            _restore_module(mod, snap)
            return False, f"{name} 热重载失败：{type(e).__name__}: {e}"


# 热重载顺序：被依赖的在前
_CORE_ORDER = [
    "aoa.ui",
    "aoa.hands",
    "aoa.hands.util", "aoa.hands.pages", "aoa.hands.files", "aoa.hands.host",
    "aoa.hands.selfcfg", "aoa.hands.ask", "aoa.hands.pc_clean", "aoa.hands.status_collect",
]


def _all_hand_modules():
    try:
        from . import hands
        names = []
        for n in hands._discover():
            names.append(f"aoa.hands.{n}")
        return names
    except Exception:  # noqa: BLE001
        return []


def try_reload(what=""):
    """尽量热更新：重载 ui + 所有手模块；返回 {ok, errors, rev}。"""
    errors = []
    targets = []
    for n in _CORE_ORDER + _all_hand_modules():
        if n in sys.modules and n not in targets:
            targets.append(n)
    for n in targets:
        ok, msg = reload_module(n)
        if not ok:
            errors.append(msg)
    # 重载里 importlib.reload 会把模块的依赖重新赋值 → 调用方旧引用仍有效
    try:
        bump(what or "hot-reload")
    except Exception:  # noqa: BLE001
        errors.append("bump failed")
    return {"ok": not errors, "errors": errors, "rev": rev()["rev"], "targets": len(targets)}


def check_frontend_change():
    """前端脚本（ui.HTML）是否相对上次热更发生了变化；用于决定「重绘」还是「整页刷新」。"""
    with _LOCK:
        cur = _ui_sha()
        if not _STATE.get("ui_sha"):
            _STATE["ui_sha"] = cur
            return False
        return cur != _STATE["ui_sha"]


# --- 代码变化检测：每轮答复后自动热换（不需要模型记得调用 sys.restart） ---
_MTIME = {}


def _py_files():
    import os
    root = os.path.dirname(os.path.abspath(__file__))
    out = []
    for dp, _, fs in os.walk(root):
        if "__pycache__" in dp:
            continue
        for f in fs:
            if f.endswith(".py"):
                out.append(os.path.join(dp, f))
    return out


def _sig():
    import os
    out = {}
    for fp in _py_files():
        try:
            out[fp] = os.stat(fp).st_mtime_ns
        except Exception:  # noqa: BLE001
            pass
    return out


_LAST_SCAN = 0.0


def refresh_if_needed(force=False):
    """若 aoa/*.py 有文件发生变化 → 原地热更新相关模块并 bump 版本（前端自动重绘）。返回是否更新。"""
    global _LAST_SCAN
    now = time.time()
    if not force and now - _LAST_SCAN < 1.5:
        return False
    _LAST_SCAN = now
    with _LOCK:
        cur = _sig()
        if not _MTIME:
            _MTIME.update(cur)
            return False
        changed = [fp for fp, v in cur.items() if _MTIME.get(fp) != v]
        added = [fp for fp in cur if fp not in _MTIME]
        if not changed and not added:
            _MTIME.clear(); _MTIME.update(cur)
            return False
        _MTIME.clear(); _MTIME.update(cur)
    # 找出变化的模块名（只热换已加载的）
    import os
    names = []
    root = os.path.dirname(os.path.abspath(__file__))
    for fp in changed + added:
        rel = os.path.relpath(fp, root).replace("\\", "/")[:-3].replace("/", ".")
        n = "aoa." + rel
        if n in sys.modules and n not in names:
            names.append(n)
    if not names:
        return False
    # 依赖顺序：ui 最后（它引用面最广，但其实最安全）
    for n in sorted(names, key=lambda x: (0 if x == "aoa.ui" else 1, x)):
        reload_module(n)
    bump("auto-reload: " + ",".join(n.split(".")[-1] for n in names)[:80])
    return True
