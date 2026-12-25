"""空闲小步自修（code_self_repair）：空闲时对 aoa 源码做确定性、可校验的小优化。

原则（度）：
- 只做「纯机械、不改语义」的修复：行尾空白、多余空行、保守的未用 import；
- 不碰函数逻辑、不重写算法、不碰 UI/安全/配置等敏感文件（敏感名单跳过）；
- 每轮最多改 N 个文件（默认 2），改完必须 py_compile + 跑 selftest 全通过才留存，否则回滚；
- 所有改动写 docs/code_map/self_repair.log（可追溯），备份在 data/self_repair/backup/；
- 只读审计/建议，不碰业务数据。
用法：python3 -m aoa.code_self_repair [--force] [--dry]
"""
import argparse
import datetime as dt
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys

ROOT = os.environ.get("AOA_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "aoa")
SKIP_FILES = {"config.py", "guard.py", "auth.py", "llm.py"}  # 安全/核心敏感，不做机械改
MAX_FILES_PER_RUN = 2
BACKUP_DIR = os.path.join(ROOT, "data", "self_repair", "backup")
LOG_FILE = os.path.join(ROOT, "docs", "code_map", "self_repair.log")


def _log(msg):
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    line = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "  " + msg
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)


def _is_idle():
    """与 code_scanner 同源的空闲判定：无近期聊天 + load<1。"""
    chat = os.path.join(ROOT, "data", "chat_history.json")
    if os.path.exists(chat):
        age = os.path.getmtime(chat)
        import time
        if time.time() - age < 600:
            return False, "chat activity"
    try:
        if hasattr(os, "getloadavg") and os.getloadavg()[0] >= 1.0:
            return False, "load"
    except OSError:
        pass
    return True, "idle"


def _fix_trailing_ws(text):
    """行尾空白清理：仅去掉行尾空白，不改变其它。"""
    out = []
    changed = False
    for ln in text.splitlines(keepends=True):
        body = ln.rstrip("\r\n")
        nl = ln[len(body):]
        b2 = body.rstrip(" \t")
        if b2 != body:
            changed = True
        out.append(b2 + nl)
    return "".join(out), changed


def _fix_blank_runs(text):
    """连续空行 >2 的行折成 2 行（不触碰字符串字面量内的空行较难，保守：只做连续 ≥3 的整行空白）。"""
    lines = text.splitlines(keepends=True)
    out = []
    blank = 0
    changed = False
    for ln in lines:
        if ln.strip() == "":
            blank += 1
            if blank > 2:
                changed = True
                continue
        else:
            blank = 0
        out.append(ln)
    return "".join(out), changed


def _fix_unused_imports(text):
    """保守删除未用 import：仅当 'import name' 或 'from x import name' 的 name 在文件其余部分一次都没出现。"""
    lines = text.splitlines(keepends=True)
    out = []
    changed = False
    for i, ln in enumerate(lines):
        m = re.match(r"^(\s*import\s+)([A-Za-z_][\w.]*)(\s*(?:as\s+(\w+))?)\s*$", ln)
        if m:
            name = m.group(4) or m.group(2).split(".")[0]
            rest = "".join(lines[:i] + lines[i + 1:])
            # 名字在别处作为标识符出现（含点访问）才认为有用
            if not re.search(r"\b" + re.escape(name) + r"\b", rest):
                changed = True
                continue
        out.append(ln)
    return "".join(out), changed


def _candidates():
    """扫 aoa/*.py 找可改项（仅机械规则）。"""
    cands = []
    for fn in sorted(os.listdir(SRC_DIR)):
        if not fn.endswith(".py") or fn in SKIP_FILES or fn.startswith("__"):
            continue
        fp = os.path.join(SRC_DIR, fn)
        try:
            text = open(fp, encoding="utf-8").read()
        except Exception:  # noqa: BLE001
            continue
        new = text
        n, c1 = _fix_trailing_ws(new)
        new = n
        n, c2 = _fix_blank_runs(new)
        new = n
        n, c3 = _fix_unused_imports(new)
        new = n
        if new != text:
            cands.append((fn, fp, text, new, {"trailing_ws": c1, "blank_runs": c2, "unused_import": c3}))
    return cands


def _selftest_ok():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "selftest.py")],
                       cwd=ROOT, capture_output=True, text=True, timeout=600,
                       env={**os.environ, "AAO_CONFIG": os.path.join(ROOT, "config.json")})
    if r.returncode != 0:
        return False, (r.stdout or "")[-400:] + (r.stderr or "")[-200:]
    return True, ""


def run(force=False, dry=False):
    if not force:
        idle, why = _is_idle()
        if not idle:
            return {"skipped": True, "reason": why}
    cands = _candidates()
    if dry:
        return {"dry": True, "candidates": [(c[0], c[4]) for c in cands]}
    if not cands:
        _log("NOOP: no mechanical candidates")
        return {"changed": 0}
    os.makedirs(BACKUP_DIR, exist_ok=True)
    done = []
    for fn, fp, old, new, kinds in cands[:MAX_FILES_PER_RUN]:
        bak = os.path.join(BACKUP_DIR, fn + ".bak")
        shutil.copy2(fp, bak)
        # 语法预检
        tmp = fp + ".tmpnew"
        open(tmp, "w", encoding="utf-8").write(new)
        try:
            py_compile.compile(tmp, doraise=True)
        except Exception as e:  # noqa: BLE001
            os.remove(tmp)
            _log(f"SKIP {fn}: 语法校验失败 {e}")
            continue
        os.replace(tmp, fp)
        done.append(fn)
    if not done:
        return {"changed": 0}
    ok, detail = _selftest_ok()
    if not ok:
        # 回滚
        for fn in done:
            shutil.copy2(os.path.join(BACKUP_DIR, fn + ".bak"), os.path.join(SRC_DIR, fn))
        _log(f"ROLLBACK {done}: selftest 失败 {detail[-200:]}")
        return {"changed": 0, "rolled_back": done}
    for fn in done:
        _log(f"REPAIRED {fn}")
    return {"changed": len(done), "files": done}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    r = run(force=a.force, dry=a.dry)
    print(json.dumps(r, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
