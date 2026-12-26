# -*- coding: utf-8 -*-
"""ABB 自我体检（chk）：把「自己能不能看见自己坏了」变成可查的状态与可一键修的入口。

不是只查编译：还要查「自己能不能跑起来」——
- 进程：PID / 启动时间 / 端口是否监听
- 模块加载：hands 注册表里有没有加载失败的模块（load_all 会把失败模块记到 _LOAD_ERRORS）
- 动作注册：期望的关键动作是否都在（少了说明有模块没加载）
- 体检结果：最近一次 selfcheck 的状态与问题列表
- 自愈记录：最近一次自愈动作、上次崩溃时间

用法：
    python -m aoa.health        # 打印 JSON（供人/脚本看）
"""
import dataclasses
import json
import os
import sys
import time

from . import config, hands, selfcheck

ROOT = os.environ.get("AOA_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_START_TS = time.time()

EXPECTED_ACTIONS = (
    "files.read", "files.write", "files.edit", "page.ui_flag", "page.fullscreen",
    "self.check", "self.check_policy", "self.config_set", "self.impact", "sys.restart",
    "health.self", "self.heal", "page.app_health",
)


def snapshot():
    """返回当前「我自己的健康状态」字典。"""
    out = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "pid": os.getpid(),
           "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(_START_TS)),
           "uptime_sec": int(time.time() - _START_TS)}
    # 1) 端口/进程
    try:
        port = int(config.get("server.port", 8090))
        out["port"] = port
        out["port_open"] = _port_open(port)
    except Exception:  # noqa: BLE001
        out["port_open"] = None
    # 2) 模块加载失败（hands.load_all 会记录）
    try:
        hands.load_all()
        errs = list(getattr(hands, "_LOAD_ERRORS", {}) or {})
        out["module_load_errors"] = errs
        out["modules_loaded"] = len(hands._ACTIONS)
    except Exception as e:  # noqa: BLE001
        out["module_load_errors"] = [f"加载注册表异常：{e}"]
        out["modules_loaded"] = 0
    # 3) 关键动作是否都在（缺了 = 某个模块没加载成功）
    missing = []
    for aid in EXPECTED_ACTIONS:
        try:
            if hands.resolve(aid) is None:
                missing.append(aid)
        except Exception:  # noqa: BLE001
            missing.append(aid)
    out["missing_actions"] = missing
    # 4) 体检结果（最近一次 selfcheck）
    try:
        p = os.path.join(ROOT, "data", "selfcheck", "last.json")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                out["selfcheck"] = json.load(f)
    except Exception:  # noqa: BLE001
        pass
    # 5) 自愈状态
    try:
        from . import healer
        hs = healer.load_state()
        out["last_heal"] = hs.get("last_heal") or {}
    except Exception:  # noqa: BLE001
        pass
    # 6) 结论：能不能说「我自己是健康的」
    problems = []
    if out.get("module_load_errors"):
        problems.append("有模块加载失败：" + "、".join(out["module_load_errors"][:4]))
    if missing:
        problems.append("关键动作缺失：" + "、".join(missing[:5]))
    sc = out.get("selfcheck") or {}
    if sc and sc.get("ok") is False:
        problems.append("自检未通过：" + "；".join((sc.get("issues") or [])[:3]))
    out["problems"] = problems
    out["ok"] = not problems
    return out


def _port_open(port, host="127.0.0.1", timeout=1.0):
    import socket
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def main(_argv=None):
    print(json.dumps(snapshot(), ensure_ascii=False, indent=1))
    return 0 if snapshot().get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
