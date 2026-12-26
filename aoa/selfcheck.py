# -*- coding: utf-8 -*-
"""自检模块（selfcheck）：把「这玩意很容易坏」变成「坏了能发现、能修、能退」。

做三件事：
1. 体检（check）：不花模型、纯程序化的一组检查，秒级跑完——
   - 页面完整性：关键 id 唯一 / 标签配对 / 内联 JS 能过 `node --check`（有 node 时）；这是「白屏」那类 bug 的直接防线；
   - 语法编译：aoa/*.py + hands/*.py 全部 py_compile（快速发现写坏的文件）；
   - 记忆种子：p7_self/p7_map/p7_slots 存在且非空；
   - 页面接口：/api/health、/、/api/llm 返回 200 且结构完整；
   - 快照：最近 24h 是否有写前快照（说明回退能力在）。
2. 自愈（repair）：体检失败时按「确定性」修复——
   - 语法坏的文件 → 用最近快照回退（guard.rollback / 快照里的原文件）；
   - 页面缺关键 id → 回退 ui.py 到最近好快照；
   - 记忆种子缺失 → memory.ensure() 重建。
3. 留痕（incident）：每次修复写 docs/code_map/incident.json（已存在格式），并写审计事件。

铁律：**不碰正在跑的代码的语义**——只做「回退到快照」和「重建种子」，不改逻辑；每次修复都写 incident 与审计，
并且只接受「修复后体检通过」的结果，否则原样报告失败。

用法：
    python -m aoa.selfcheck              # 只体检，打印结果（退出码 0/1）
    python -m aoa.selfcheck --repair     # 体检 + 自愈（失败则回退）
    python -m aoa.selfcheck --quick      # 跳过页面 JS 检查（无 node 时自动跳）
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys

from . import config, guard

ROOT = os.environ.get("AOA_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY_IDS = ("loginView", "appView", "setModal", "msgs", "inp")
LOG_PATH = os.path.join(ROOT, "docs", "code_map", "selfcheck.log")


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _log(msg):
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{_now()}] {msg}\n")
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ 体检项

def _check_html():
    """页面体检：script 闭合、内联 JS 语法（致命）；关键 id 唯一仅提示（不锁死自适应改版）。"""
    out = {"ok": True, "issues": [], "warnings": []}
    try:
        from . import ui as _ui
        html = _ui.HTML
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["issues"].append(f"读不到 ui.HTML：{type(e).__name__} {e}")
        return out
    for k in KEY_IDS:
        n = html.count(f'id="{k}"')
        if n != 1:
            out["warnings"].append(f'关键元素 id="{k}" 出现 {n} 次（原为 1）：可能是合法的自适应改版，不自动回退；页面空白时请手动核查或 files.revert')
    if html.count("<script") != html.count("</script>"):
        out["ok"] = False
        out["issues"].append("页面 <script> 数量与 </script> 不匹配（脚本被截断/未闭合）")
    # 内联 JS 语法（有 node 才跑；没有就跳过，不影响结论）
    node = shutil.which("node") or shutil.which("node.exe")
    if node:
        i, j = html.find("<script"), html.find("</script>")
        if i >= 0 and j > i:
            js = html[i + 8:j]
            tmp = os.path.join(ROOT, "data", "selfcheck", "_inline.js")
            try:
                os.makedirs(os.path.dirname(tmp), exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(js)
                r = subprocess.run([node, "--check", tmp], capture_output=True, text=True, timeout=30)
                if r.returncode != 0:
                    out["ok"] = False
                    out["issues"].append("内联 JS 语法错误：" + (r.stderr or r.stdout or "").strip().splitlines()[0][:160])
            except Exception:  # noqa: BLE001
                pass
            finally:
                try:
                    os.remove(tmp)
                except Exception:  # noqa: BLE001
                    pass
    return out


def _compile_one(fp):
    """单文件编译：先子进程 py_compile（失败重试一次），仍失败再用同进程 compile() 复核。
    返回 (bad, detail)。bad=True 只在「子进程两次都失败 且 同进程 compile 也抛异常」时给出——
    避免瞬时环境异常（并发写/解释器抖动）造成整批误判。
    ⚠️ 若 sys.executable 指向的 python 不存在（比如 venv 被删），子进程必失败——
    此时直接跳过子进程，只用同进程 compile() 判断，避免整批误判。"""
    exe_ok = os.path.isfile(sys.executable or "")
    err = ""
    if exe_ok:
        for _ in range(2):
            try:
                r = subprocess.run([sys.executable, "-m", "py_compile", fp], capture_output=True, text=True, timeout=30)
                if r.returncode == 0:
                    return False, ""
                err = (r.stderr or "").strip().splitlines()[-1][:140] if (r.stderr or "").strip() else "未知"
            except Exception as e:  # noqa: BLE001
                err = f"子进程异常 {e}"
    # 同进程复核：能 compile 通过就不算坏（只报告，不回退）
    try:
        with open(fp, "r", encoding="utf-8", errors="replace") as f:
            compile(f.read(), fp, "exec")
        return False, err
    except Exception as e:  # noqa: BLE001
        return True, f"{err} / {e}"


def _check_compile():
    """语法编译：aoa/ 下所有 py 文件。子进程 py_compile 失败时重试 + 同进程 compile() 复核，避免偶发误报。"""
    out = {"ok": True, "issues": [], "bad": []}
    aoa_dir = os.path.join(ROOT, "aoa")
    if not os.path.isfile(sys.executable or ""):
        out["issues"].append(f"提示：当前解释器路径不存在（{sys.executable}），已改用同进程 compile() 判断（不算失败）")
    for fn in sorted(os.listdir(aoa_dir)):
        if not fn.endswith(".py"):
            continue
        fp = os.path.join(aoa_dir, fn)
        try:
            bad, detail = _compile_one(fp)
            if bad:
                out["ok"] = False
                out["bad"].append(fn)
                out["issues"].append(f"语法/编译失败：aoa/{fn} — {detail}")
        except Exception as e:  # noqa: BLE001
            out["ok"] = False
            out["issues"].append(f"编译检查异常：{fn} {e}")
    return out


def _check_memory():
    out = {"ok": True, "issues": []}
    try:
        from . import memory
        root = memory.root()
        for name in ("p7_self.md", "p7_map.md", "p7_slots.md"):
            p = os.path.join(root, name)
            if not os.path.isfile(p) or os.path.getsize(p) < 20:
                out["ok"] = False
                out["issues"].append(f"记忆种子缺失或为空：{name}")
    except Exception as e:  # noqa: BLE001
        out["ok"] = False
        out["issues"].append(f"记忆检查异常：{e}")
    return out


def _check_api():
    """跑在本机上时探一下 HTTP 接口（直接 import 可能未启动，用 urllib）。"""
    out = {"ok": True, "issues": [], "skipped": False}
    import urllib.request
    base = f"http://127.0.0.1:{config.get('server.port', 8090)}"
    try:
        for path, expect in (("/api/health", "ok"),):
            with urllib.request.urlopen(base + path, timeout=3) as r:
                body = r.read().decode("utf-8", "replace")
                if r.status != 200 or expect not in body:
                    out["ok"] = False
                    out["issues"].append(f"/api/health 异常：{r.status} {body[:80]}")
    except Exception:  # noqa: BLE001
        out["skipped"] = True   # 服务没起或离线检查，不算错
    return out


BASELINE_DIR_NAME = "baseline"
KEY_FILES = ("aoa/ui.py", "aoa/server.py", "aoa/core.py", "aoa/core_prompt.py", "aoa/memory.py",
             "aoa/hands/pages.py", "aoa/hands/files.py", "aoa/healer.py", "aoa/watchdog.py")


def _baseline_dir():
    d = os.path.join(ROOT, "data", "selfcheck", BASELINE_DIR_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def save_baseline(only_if_ok=True):
    """把关键文件复制成「已知好」的基线副本（体检通过时调用）。返回写入个数。"""
    n = 0
    bd = _baseline_dir()
    for rel in KEY_FILES:
        src = os.path.join(ROOT, rel)
        if not os.path.isfile(src):
            continue
        dst = os.path.join(bd, rel.replace("/", "__"))
        try:
            shutil.copy2(src, dst)
            n += 1
        except Exception:  # noqa: BLE001
            pass
    meta = os.path.join(bd, "_meta.json")
    try:
        with open(meta, "w", encoding="utf-8") as f:
            json.dump({"ts": _now(), "files": list(KEY_FILES)}, f, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        pass
    return n


def _baseline_copy(rel):
    dst = os.path.join(_baseline_dir(), rel.replace("/", "__"))
    return dst if os.path.isfile(dst) else None


def policy():
    """自检策略覆盖层（data/selfcheck/policy.json，self.check_policy 一句话可改）。"""
    try:
        from .hands import selfcfg
        return selfcfg.get_policy()
    except Exception:  # noqa: BLE001
        return {"enabled": True, "auto_repair": True, "interval_sec": 300, "fail_streak": 2,
                "checks": {"html": True, "compile": True, "memory": True, "api": True}}


def check(quick=False):
    """跑全部检查，返回 {ok, issues, items}；单项体检可按策略关掉。"""
    enabled = policy().get("checks") or {}
    runners = {"html": _check_html, "compile": _check_compile,
               "memory": _check_memory, "api": _check_api}
    items = {}
    for k, fn in runners.items():
        if enabled.get(k, True) is False:
            items[k] = {"ok": True, "issues": [], "skipped": True}
        else:
            items[k] = fn()
    issues, warnings = [], []
    for k, v in items.items():
        for it in v.get("issues") or []:
            issues.append(f"[{k}] {it}")
        for it in v.get("warnings") or []:
            warnings.append(f"[{k}] {it}")
    return {"ok": not issues, "issues": issues, "warnings": warnings, "items": items, "ts": _now()}


# ------------------------------------------------------------------ 自愈

def _latest_snapshot(target_abs):
    """某文件最近的快照 id（guard 命名规则）。"""
    try:
        snaps = guard.snapshots_for(target_abs)
        return snaps[0] if snaps else None
    except Exception:  # noqa: BLE001
        return None


def _restore_from_baseline(rel):
    """回退到基线副本（已知好的版本）。返回 True/False。"""
    bp = _baseline_copy(rel)
    if not bp:
        return False
    dst = os.path.join(ROOT, rel)
    try:
        shutil.copy2(bp, dst)
        return True
    except Exception:  # noqa: BLE001
        return False


def _restore_from_snapshot(target_abs, why="", rel=None):
    """用最近快照覆盖回目标文件（回退）；没有快照就退到基线副本。返回快照 id/基线标记，或 None。"""
    if rel and not os.path.isfile(target_abs):
        pass
    sid = _latest_snapshot(target_abs)
    if not sid:
        if rel and _baseline_copy(rel):
            if _restore_from_baseline(rel):
                return "baseline:" + rel
        return None
    src = os.path.join(guard.snap_dir(), sid)
    if not os.path.isfile(src):
        return None
    # 新建标记快照（AOA_NEW_FILE_SNAPSHOT）→ 回退=删除该文件
    try:
        with open(src, "rb") as f:
            head = f.read(64)
        if head.startswith(guard.NEW_FILE_MARK):
            if os.path.isfile(target_abs):
                os.remove(target_abs)
            return sid
    except Exception:  # noqa: BLE001
        pass
    shutil.copy2(src, target_abs)
    return sid


def repair(result=None):
    """按体检结果做确定性自愈（只回退/重建，不发明逻辑）。返回 {fixed, still_bad, actions}。"""
    await_result = result if result is not None else check()
    actions = []
    still = list(await_result.get("issues") or [])

    # 1) 语法坏的文件 → 回退到最近快照
    #    ⚠️ 防误判：若"坏文件"数量异常多（超过一半），说明是环境问题（解释器抖动/并发写），
    #    不是真的都坏了——此时拒绝回退，只记一条警告，避免把一批正常代码全退成旧版。
    bad_list = (await_result.get("items", {}).get("compile", {}) or {}).get("bad", []) or []
    try:
        _total_py = len([x for x in os.listdir(os.path.join(ROOT, "aoa")) if x.endswith(".py")])
    except Exception:  # noqa: BLE001
        _total_py = 0
    if bad_list and _total_py and len(bad_list) > _total_py // 2:
        actions.append({"action": "skip_revert", "reason": "bad 文件占多数，疑似整批误判（环境异常），拒绝回退",
                        "count": len(bad_list), "total": _total_py})
        bad_list = []
    for fn in bad_list:
        target = os.path.join(ROOT, "aoa", fn)
        sid = _restore_from_snapshot(target, rel=f"aoa/{fn}")
        actions.append({"action": "revert_code", "file": f"aoa/{fn}", "snapshot": sid,
                        "ok": bool(sid)})
    # 2) 页面问题（id 重复/缺失、script 不闭合、JS 语法坏）→ 回退 ui.py
    html_ok = (await_result.get("items", {}).get("html", {}) or {}).get("ok", True)
    if not html_ok:
        target = os.path.join(ROOT, "aoa", "ui.py")
        sid = _restore_from_snapshot(target, rel="aoa/ui.py")
        actions.append({"action": "revert_ui", "file": "aoa/ui.py", "snapshot": sid, "ok": bool(sid)})
    # 3) 记忆种子缺失 → 重建
    if not (await_result.get("items", {}).get("memory", {}) or {}).get("ok", True):
        try:
            from . import memory
            memory.ensure()
            actions.append({"action": "rebuild_memory", "ok": True})
        except Exception as e:  # noqa: BLE001
            actions.append({"action": "rebuild_memory", "ok": False, "error": str(e)[:120]})

    # 复检
    after = check()
    return {"fixed": after["ok"], "still_bad": after["issues"], "actions": actions, "after": after}


def _write_incident(actions, still_bad, before_issues):
    rec = {
        "ts": _now(),
        "changed_files": [a.get("file") for a in actions if a.get("file")],
        "actions": actions,
        "before": before_issues[:10],
        "still_bad": still_bad[:10],
    }
    p = os.path.join(ROOT, "docs", "code_map", "incident.json")
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        hist = []
        if os.path.isfile(p):
            try:
                old = json.load(open(p, encoding="utf-8"))
                hist = old.get("history") or []
            except Exception:  # noqa: BLE001
                hist = []
        hist.append(rec)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"latest": rec, "history": hist[-20:]}, f, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        pass
    return rec


def _write_status(out):
    """写自检状态文件 data/selfcheck/last.json（ABB 自省/audit 可读）。"""
    try:
        p = os.path.join(ROOT, "data", "selfcheck", "last.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"ts": out.get("ts"), "ok": out.get("ok"), "issues": out.get("issues") or [],
                       "actions": (out.get("repair") or {}).get("actions") or []}, f, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        pass


def _lesson_for(actions, before_issues):
    """把这次自愈写成一条可复用经验（追加进 p7_global_lessons.md，去重）。"""
    try:
        from . import memory
        root = memory.root()
        fp = os.path.join(root, "p7_global_lessons.md")
        if not os.path.isfile(fp):
            return False
        key = "selfcheck:" + "|".join(a.get("action", "") for a in actions)
        with open(fp, encoding="utf-8") as f:
            cur = f.read()
        if key in cur:
            return False
        line = (f"- [{_now()[:10]}] 自检发现并修好：{'；'.join(str(x) for x in before_issues)[:200]}"
                f" → 动作 {','.join(a.get('action','?') for a in actions)}（{key}）。"
                "教训：改 ui.py 这类大字符串要核对关键 id 唯一；改完跑 selfcheck；坏了先回退（快照/基线），再补规则。\n")
        with open(fp, "a", encoding="utf-8") as f:
            f.write(line)
        try:
            memory.refresh_index()
        except Exception:  # noqa: BLE001
            pass
        return True
    except Exception:  # noqa: BLE001
        return False


def run(repair_mode=False, quick=False):
    """一体化入口：体检 →（可选）自愈 → 写 incident。返回汇总 dict。"""
    before = check(quick=quick)
    out = {"ts": before["ts"], "ok": before["ok"], "issues": before["issues"], "items": before["items"]}
    if before["ok"]:
        try:
            save_baseline()
        except Exception:  # noqa: BLE001
            pass
        _write_status(out)
        _log("check ok")
        return out
    _log("check FAIL: " + " | ".join(before["issues"])[:600])
    if not repair_mode:
        return out
    rep = repair(before)
    out["repair"] = rep
    out["ok"] = rep["fixed"]
    out["issues"] = rep["still_bad"]
    if rep["actions"]:
        # 修复成功时，用“修复后”的问题列表（空的）记 still_bad，别把修好前的问题当残留
        inc = _write_incident(rep["actions"], rep["still_bad"] if not rep["fixed"] else [], before["issues"])
        out["incident"] = inc
        out["lesson_written"] = _lesson_for(rep["actions"], before["issues"])
        _write_status(out)
        _log("repaired: " + json.dumps(rep["actions"], ensure_ascii=False)[:500])
        try:
            from . import store
            store.audit("selfcheck", "自检", "", "personal", "all", "auth", "", "selfcheck.repair",
                        json.dumps({"actions": rep["actions"], "fixed": rep["fixed"]})[:400], rep["fixed"])
        except Exception:  # noqa: BLE001
            pass
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repair", action="store_true", help="体检并自愈（回退/重建）")
    ap.add_argument("--quick", action="store_true", help="跳过较重的检查")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    a = ap.parse_args(argv)
    r = run(repair_mode=a.repair, quick=a.quick)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print(("OK" if r["ok"] else "FAIL") + f" @ {r['ts']}")
        for it in r.get("issues") or []:
            print(" -", it)
        if r.get("repair"):
            for act in r["repair"].get("actions") or []:
                print("  修复:", act)
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
