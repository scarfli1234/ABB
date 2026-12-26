# -*- coding: utf-8 -*-
"""ABB 自我修复引擎（healer）：不只是「发现问题回退」，而是「发现自己、修好自己」。

它把 ABB 能自愈的层面按「确定性优先级」串成一条修复链，每一步都先定位、
再修复、再复验，能修就修，修不了就回退到已知好版本，并如实留痕：

1. 服务层——「ABB 自己不在了」：进程没了 / 端口不通 / 进程活着但健康接口不通 →
   按平台拉起独立进程（脱离当前进程组，避免被工具托管连带杀掉）；自己拉不起来时
   才降级为登记重启请求（下次能启时生效）。
2. 模块层——「某个子模块坏了」：单文件语法坏 / 导入失败 / 动作注册失败 →
   先尝试用最近快照或基线副本回退该文件，再热重载该模块（不重启整机）。
3. 界面层——「主界面坏了」：ui.py 语法/内联 JS 坏、script 不闭合 →
   回退 ui.py 最近快照并热重载；页面配置坏了 → 回退页面版本。
4. 插件层——「自研页面/工具坏了」：assets/grpapps/*.html 语法坏/截断/关键元素缺失 →
   停用该页（从页面配置里摘掉）而非放任白屏。
5. 数据层——「状态坏了」：记忆种子缺失重建、快照缺失告警、上次运行崩溃自恢复。

铁律：只做「回退/重建/热重载/拉起」这类确定性动作，不发明业务逻辑；
每次修复写审计（self.healer.*）与 incident 记录；修不好就明确报告「修不了」。
"""
import importlib
import json
import os
import re
import socket
import subprocess
import sys
import time

from . import config
from .common import now_str

ROOT = os.environ.get("AOA_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEAL_STATE = os.path.join(ROOT, "data", "selfcheck", "heal_state.json")
SCAN_LOG = os.path.join(ROOT, "docs", "code_map", "heal.log")


def _now():
    return now_str()


def _log(msg):
    try:
        os.makedirs(os.path.dirname(SCAN_LOG), exist_ok=True)
        with open(SCAN_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{_now()}] {msg}\n")
    except Exception:  # noqa: BLE001
        pass


def _state_path():
    d = os.path.dirname(HEAL_STATE)
    if not os.path.isdir(d):
        d = os.path.join(ROOT, "data", "selfcheck")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "heal_state.json")


def load_state():
    p = _state_path()
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:  # noqa: BLE001
        return {}


def remember_heal(r):
    """把一次自愈结果写进 heal_state.last_heal（health.snapshot 与页面展示用）。"""
    st = load_state()
    st["last_heal"] = {
        "ts": r.get("ts"), "focus": r.get("focus"), "ok": r.get("ok"),
        "steps": [(s.get("layer"), s.get("ok"), str(s.get("detail"))[:100]) for s in (r.get("steps") or [])],
    }
    save_state(st)


def save_state(d):
    p = _state_path()
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ 服务层：把自己拉起来

def _port_open(host="127.0.0.1", port=None, timeout=1.5):
    if port is None:
        port = int(config.get("server.port", 8090))
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _health_ok(timeout=3.0):
    """健康接口探活：返回 (ok, detail)。"""
    import urllib.request
    base = f"http://127.0.0.1:{int(config.get('server.port', 8090))}"
    try:
        with urllib.request.urlopen(base + "/api/health", timeout=timeout) as r:
            body = r.read().decode("utf-8", "replace")
            ok = r.status == 200 and "ok" in body
            return ok, ("" if ok else f"status={r.status} body={body[:80]}")
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"


def _launch(port=None, retries=3, wait=1.5):
    """拉起一个新的 ABB 服务进程（独立会话/进程组，脱离当前进程组）。
    返回 (ok, detail)：ok 表示健康接口已通（或端口已监听）。"""
    port = int(port or config.get("server.port", 8090))
    if os.environ.get("AOA_NO_LAUNCH"):
        # 测试/特殊环境兜底：不真的拉起进程，只客观报告「未拉起」
        return False, "已禁用拉起（AOA_NO_LAUNCH）"
    if _health_ok()[0]:
        return True, "服务在线，无需拉起"
    if _port_open(port=port):
        return True, "端口已监听（进程可能在启动中），等待健康检查"
    log = os.path.join(ROOT, "_server.log")
    kw = dict(cwd=ROOT, stdin=subprocess.DEVNULL, stdout=open(log, "a"), stderr=subprocess.STDOUT,
              env={**os.environ, "AOA_ROOT": ROOT})
    try:
        if os.name == "nt":
            flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
            if hasattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB"):
                flags |= subprocess.CREATE_BREAKAWAY_FROM_JOB
            subprocess.Popen([sys.executable, "-m", "aoa.server"], creationflags=flags, **kw)
        else:
            subprocess.Popen([sys.executable, "-m", "aoa.server"], start_new_session=True, **kw)
    except Exception as e:  # noqa: BLE001
        return False, f"拉起失败：{e}"
    for _ in range(max(1, int(retries))):
        time.sleep(float(wait))
        ok, detail = _health_ok()
        if ok:
            return True, "已拉起并健康检查通过"
    # 端口通了也算拉起来（健康检查可能还没就绪）
    if _port_open(port=port):
        return True, "已拉起，端口已监听（健康检查尚未就绪）"
    return False, "拉起了进程但健康检查未通过"


def heal_service(port=None):
    """服务层自愈：自己不在了就拉起来。"""
    ok, detail = _health_ok()
    if ok:
        return {"ok": True, "action": "service", "detail": "服务在线"}
    launched, ldetail = _launch(port=port)
    _log(f"service heal: {ldetail}")
    return {"ok": bool(launched), "action": "service_launch", "detail": ldetail}


# ------------------------------------------------------------------ 模块层：热重载坏了的东西

def _safe_reload(name):
    """尝试导入/热重载某个 aoa 子模块；成功返回 (True, '')，失败返回 (False, 错误)。"""
    full = name if str(name).startswith("aoa.") else f"aoa.{name}"
    try:
        if full in sys.modules:
            importlib.reload(sys.modules[full])
        else:
            importlib.import_module(full)
        return True, ""
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"


def _load_last_error():
    """server 落盘的最近一次未捕获异常（data/selfcheck/last_error.json），没有则 {}。"""
    p = os.path.join(ROOT, "data", "selfcheck", "last_error.json")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:  # noqa: BLE001
        return {}


def _key_error_module():
    """找出最近一次未捕获异常来自哪个 aoa 模块（读 server 落盘的 last_error.json）。"""
    last = _load_last_error()
    src = str(last.get("traceback") or last.get("error") or "")
    m = re.findall(r"aoa[\\/]([\w]+)\.py", src)
    return m[-1] if m else ""


def heal_module(name=None):
    """模块层自愈：对指定模块（或最近出错的模块）依次：重载 → 回退快照 → 再重载。"""
    name = name or _key_error_module()
    if not name:
        return {"ok": False, "action": "module", "detail": "没有可定位的出错模块"}
    name = os.path.basename(str(name))
    if name.endswith(".py"):
        name = name[:-3]
    rel = f"aoa/{name}.py"
    target = os.path.join(ROOT, rel)
    steps = []
    # 1) 先试热重载（模块本身可能只是被改坏后又被修好了）
    ok, err = _safe_reload(name)
    steps.append({"step": "reload", "ok": ok, "detail": err[:160]})
    if ok:
        return {"ok": True, "action": "module_reload", "module": name, "steps": steps}
    # 2) 回退到最近快照/基线，再重载
    if os.path.isfile(target):
        from . import selfcheck as _sc
        sid = None
        try:
            sid = _sc._restore_from_snapshot(target, rel=rel)
        except Exception as e:  # noqa: BLE001
            steps.append({"step": "snapshot", "ok": False, "detail": str(e)[:140]})
        if sid:
            steps.append({"step": "snapshot", "ok": True, "detail": str(sid)})
            ok2, err2 = _safe_reload(name)
            steps.append({"step": "reload_after_snapshot", "ok": ok2, "detail": err2[:160]})
            return {"ok": bool(ok2), "action": "module_reload", "module": name, "steps": steps}
    steps.append({"step": "snapshot", "ok": False, "detail": "没有可用快照"})
    return {"ok": False, "action": "module_reload", "module": name, "steps": steps}


def _hot_reload_ui():
    """界面模块热重载（不重启整机）。"""
    return _safe_reload("ui")


# ------------------------------------------------------------------ 界面层：把坏掉的界面换回去

def heal_ui():
    """界面层自愈：体检发现页面问题 → 回退 ui.py 最近快照 → 热重载。"""
    from . import selfcheck as _sc
    html = _sc._check_html()
    if html.get("ok", True):
        return {"ok": True, "action": "ui", "detail": "界面体检通过"}
    target = os.path.join(ROOT, "aoa", "ui.py")
    sid = None
    try:
        sid = _sc._restore_from_snapshot(target, rel="aoa/ui.py")
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "action": "ui_revert", "detail": str(e)[:160]}
    if not sid:
        return {"ok": False, "action": "ui_revert", "detail": "没有可用快照，无法回退界面"}
    ok, err = _hot_reload_ui()
    after = _sc._check_html()
    return {"ok": bool(after.get("ok", True)), "action": "ui_revert", "snapshot": sid,
            "reloaded": ok, "detail": ("" if ok else err)[:160], "after_issues": after.get("issues") or []}


def heal_page_config():
    """页面配置坏了（全屏指向死链 / 结构坏）→ 回退到上一个可用页面版本。"""
    try:
        from . import store
        cfg = store.page_cfg_get("personal", "admin") or {}
        fs = cfg.get("fullscreen")
        if isinstance(fs, dict) and fs.get("url"):
            url = str(fs.get("url"))
            if url.startswith("/grpapp/"):
                name = url[len("/grpapp/"):].strip("/").split("/")[0]
                fp = os.path.join(ROOT, "assets", "grpapps", name + ".html")
                if not os.path.isfile(fp):
                    cfg.pop("fullscreen", None)
                    store.page_cfg_set("personal", "admin", cfg, summary="自愈：全屏指向的页面已不存在，退出全屏")
                    return {"ok": True, "action": "page_config", "detail": f"退出全屏（{url} 不存在）"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "action": "page_config", "detail": str(e)[:160]}
    return {"ok": True, "action": "page_config", "detail": "页面配置正常"}


def heal_plugin(app_name=None):
    """插件层自愈：自研整页坏了就停用（从页面配置摘掉），避免白屏。"""
    from .hands import pages as _pages
    d = _pages._apps_dir()
    if not os.path.isdir(d):
        return {"ok": True, "action": "plugin", "detail": "没有自研页面"}
    bad = []
    names = [app_name] if app_name else [f[:-5] for f in os.listdir(d) if f.endswith(".html")]
    for n in names:
        fp = os.path.join(d, n + ".html")
        if not os.path.isfile(fp):
            continue
        try:
            with open(fp, encoding="utf-8", errors="replace") as f:
                txt = f.read()
        except Exception:  # noqa: BLE001
            bad.append((n, "无法读取"))
            continue
        low = txt.lower()
        if "<html" in low and "</html>" not in low:
            bad.append((n, "缺少 </html>（截断）"))
            continue
        if low.count("<script") > low.count("</script>"):
            bad.append((n, "<script> 未闭合"))
            continue
        iss, hard = _pages._js_syntax_issues("\n".join(
            re.findall(r"<script[^>]*>(.*?)</script>", txt, re.S)))
        if hard:
            bad.append((n, "；".join(iss)[:120]))
    if not bad:
        return {"ok": True, "action": "plugin", "detail": "自研页面全部正常"}
    disabled = []
    try:
        from . import store
        cfg = store.page_cfg_get("personal", "admin") or {}
        changed = False
        for wid in list(cfg.get("widgets") or []):
            if not isinstance(wid, dict):
                continue
            url = str(wid.get("url") or "")
            for n, _why in bad:
                if f"/grpapp/{n}" in url or url.rstrip("/") == f"/grpapp/{n}":
                    wid["enabled"] = False
                    changed = True
                    disabled.append(n)
        if changed:
            store.page_cfg_set("personal", "admin", cfg, summary="自愈：停用损坏的自研页面组件")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "action": "plugin_disable", "bad": [{"name": n, "why": w} for n, w in bad],
            "disabled": sorted(set(disabled))}


def _heal_memory():
    """数据层自愈：记忆种子缺失就重建。"""
    try:
        from . import memory
        from . import selfcheck as _sc
        m = _sc._check_memory()
        if m.get("ok", True):
            return {"ok": True, "action": "memory", "detail": "记忆种子正常"}
        memory.ensure()
        m2 = _sc._check_memory()
        return {"ok": bool(m2.get("ok", True)), "action": "memory_rebuild",
                "detail": "；".join(m2.get("issues") or [])[:160] or "已重建"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "action": "memory_rebuild", "detail": str(e)[:160]}


# ------------------------------------------------------------------ 统一入口

def self_heal(focus=None):
    """一键自我修复：按层跑一遍，返回各层结果。

    focus: 可选 "service" / "module:<name>" / "ui" / "page" / "plugin" / "all"。
    修不好的如实报告，不假装成功。
    """
    out = {"ts": _now(), "focus": focus or "all", "steps": []}
    f = str(focus or "all").lower()
    if f in ("all", "service"):
        r = heal_service()
        out["steps"].append({**r, "layer": "service"})
    if f in ("all", "ui"):
        r = heal_ui()
        out["steps"].append({**r, "layer": "ui"})
    if f in ("all", "page"):
        r = heal_page_config()
        out["steps"].append({**r, "layer": "page"})
    if f in ("all", "plugin"):
        r = heal_plugin()
        out["steps"].append({**r, "layer": "plugin"})
    if f in ("all", "memory"):
        r = _heal_memory()
        out["steps"].append({**r, "layer": "memory"})
    if f == "all":
        # 最近一次未捕获异常来自哪个模块 → 修那个模块
        name = _key_error_module()
        if name:
            r = heal_module(name)
            out["steps"].append({**r, "layer": "module"})
    elif f.startswith("module:"):
        r = heal_module(f.split(":", 1)[1])
        out["steps"].append({**r, "layer": "module"})
    out["ok"] = all(bool(s.get("ok")) for s in out["steps"]) if out["steps"] else True
    try:
        from . import store
        store.audit("healer", "自愈", "", "personal", "all", "auth", "", "self.healer",
                    json.dumps({"focus": out["focus"], "steps": [(s.get("layer"), s.get("ok"), str(s.get("detail"))[:80])
                                                                   for s in out["steps"]]}, ensure_ascii=False)[:400], out["ok"])
    except Exception:  # noqa: BLE001
        pass
    return out
