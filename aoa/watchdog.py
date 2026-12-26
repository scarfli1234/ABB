# -*- coding: utf-8 -*-
"""外部看门狗（watchdog）：ABB 起不来了，谁把它拉起来？

healer 只能在「ABB 自己还活着」时修自己；如果 ABB 进程整个不在了/端口不通，
必须有一个「ABB 之外的小进程」守着它——这就是本模块。

- `python -m aoa.watchdog --interval 30`：常驻守护，每 N 秒探一次 /api/health；
  不通就拉起 `python -m aoa.server`（AOA_HEALER_LAUNCHED=1 标记是拉起的，防循环）；
  连续失败记录、拉起成功写 heal_state。
- 不依赖 ABB 的任何业务代码，只用标准库。

铁律：只做「探活 + 拉起」，不碰业务数据、不改配置；每次动作写 docs/code_map/watchdog.log。
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.environ.get("AOA_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "docs", "code_map", "watchdog.log")
STATE = os.path.join(ROOT, "data", "watchdog_state.json")


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"[{_now()}] {msg}\n")
    except Exception:  # noqa: BLE001
        pass


def _port():
    return int(os.environ.get("AOA_PORT") or 8913)


def alive(timeout=3.0):
    if os.environ.get("AOA_WATCHDOG_ALIVE") == "1":
        # 包装脚本/测试用：外部已确认服务在线，可跳过 HTTP 探活
        return True
    base = f"http://127.0.0.1:{_port()}"
    try:
        with urllib.request.urlopen(base + "/api/health", timeout=timeout) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def start_server():
    """拉起 ABB（独立进程组，脱离看门狗自身）。返回 (ok, detail)。"""
    if os.environ.get("AOA_WATCHDOG_NO_LAUNCH"):
        return False, "已禁用拉起（AOA_WATCHDOG_NO_LAUNCH）"
    log = os.path.join(ROOT, "_server.log")
    try:
        kw = dict(cwd=ROOT, stdin=subprocess.DEVNULL, stdout=open(log, "a"), stderr=subprocess.STDOUT,
                  env={**os.environ, "AOA_HEALER_LAUNCHED": "1"})
        if os.name == "nt":
            flags = 0x00000008 | 0x00000200 | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
            subprocess.Popen([sys.executable, "-m", "aoa.server"], creationflags=flags, **kw)
        else:
            subprocess.Popen([sys.executable, "-m", "aoa.server"], start_new_session=True, **kw)
        return True, "已拉起 python -m aoa.server"
    except Exception as e:  # noqa: BLE001
        return False, f"拉起失败：{e}"


def _write_state(d):
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        pass


def run_once():
    """探活一次；不通就拉起。返回结果 dict。"""
    st = {}
    try:
        with open(STATE, encoding="utf-8") as f:
            st = json.load(f)
    except Exception:  # noqa: BLE001
        st = {}
    if alive():
        st.update({"ts": _now(), "ok": True, "restarts": int(st.get("restarts") or 0)})
        _write_state(st)
        return {"ok": True, "action": "none"}
    ok, detail = start_server()
    # 拉起后等一等再探一次
    if ok:
        for _ in range(6):
            time.sleep(1.0)
            if alive():
                break
        ok = alive()
    st.update({"ts": _now(), "ok": bool(ok), "restarts": int(st.get("restarts") or 0) + (1 if ok else 0),
               "last_detail": detail})
    _write_state(st)
    _log(f"watchdog: {'已拉起' if ok else '拉起失败'} — {detail}")
    return {"ok": bool(ok), "action": "launch" if ok else "launch_failed", "detail": detail}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=int, default=30, help="探活间隔秒数（默认 30）")
    ap.add_argument("--once", action="store_true", help="只探一次就退出")
    a = ap.parse_args(argv)
    if a.once:
        r = run_once()
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r.get("ok") else 1
    _log(f"watchdog started (interval={a.interval}s, port={_port()})")
    while True:
        try:
            run_once()
        except Exception as e:  # noqa: BLE001
            _log(f"watchdog error: {e}")
        time.sleep(max(5, int(a.interval)))


if __name__ == "__main__":
    sys.exit(main())
