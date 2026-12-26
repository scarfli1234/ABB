#!/usr/bin/env python3
"""核心包自检（不依赖真实模型）：导入 / 动作 / 记忆种子 / 一轮自主循环(mock 模型) / 本地 HTTP 服务。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

tmp = tempfile.mkdtemp(prefix="aoa_core_smoke_")
cfg = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
os.environ["AAO_CONFIG"] = os.path.join(ROOT, "config.json")
os.environ["AAO_DATA_DIR"] = os.path.join(tmp, "data")
os.environ["AAO_MEMORY_DIR"] = os.path.join(tmp, "memory")
os.environ["AAO_SNAPSHOT_DIR"] = os.path.join(tmp, "snapshots")
# 隔离本地覆盖配置：自检只测 config.json 基准，不混入本机 config.local.json
_blank_local = os.path.join(tmp, "blank_local.json")
open(_blank_local, "w", encoding="utf-8").write("{}\n")
os.environ["AAO_LOCAL_CONFIG"] = _blank_local

PASS = FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok " + name)
    else:
        FAIL += 1
        print("  FAIL " + name + ((" :: " + str(detail)[:300]) if detail else ""))


from aoa import config, core, hands, limits, llm, memory, org, rbac, store, chats, feedback, notices  # noqa: E402
store.init(); chats.init(); feedback.init(); notices.init()

print("== 1. 导入 / 配置 / 动作 ==")
check("配置体检无警告", config.check() == [], config.check())
hands.load_all()
check("动作已加载（≥60 个）", len(hands._ACTIONS) >= 60, len(hands._ACTIONS))
for k in ("files.read", "files.edit", "memory.append", "page.get", "grp.widget_add", "self.limits_set", "tool.run", "shell.exec", "sys.restart"):
    check("核心动作存在：" + k, hands.resolve(k) is not None)

print("== 2. 记忆种子（去公司化） ==")
memory.ensure()
seeds = {f: open(os.path.join(memory.root(), f), encoding="utf-8").read() for f in os.listdir(memory.root()) if f.startswith("p7_") and f.endswith(".md")}
alltxt = "\n".join(seeds.values())
for bad in ("<公司名>", "<内部域名>", "<业务系统A>", "<业务系统B>", "10.0.0.", "<测试账号>", "<敏感业务词>"):
    check("记忆种子不含公司词：" + bad, bad not in alltxt)
check("种子包含 self/map/model", any("我是谁" in v for v in seeds.values()) and any("能力地图" in v for v in seeds.values()) and any("模型特性" in v for v in seeds.values()))

print("== 3. 自主循环（mock 模型，免真实 LLM） ==")
real_chat = llm.chat


def mock_chat(messages, max_tokens=None, temperature=None):
    if "召回阶段" in messages[0]["content"]:
        return {"content": json.dumps({"read": ["self"], "judgement": "看自我认知"}, ensure_ascii=False), "model": "mock", "provider": "mock"}
    if "判断阶段" in messages[0]["content"]:
        return {"content": json.dumps({"need": "stop", "judgement": "已确认", "answer": "你好，我是 ABB（核心版）。"}, ensure_ascii=False), "model": "mock", "provider": "mock"}
    return {"content": "好的。", "model": "mock", "provider": "mock"}


llm.chat = mock_chat
admin = {"username": "admin", "name": "管理员", "dept": "", "job": "管理员", "scope": "all", "personId": "", "roles": ""}
res = core.run_round("你好，介绍一下你自己", admin, "personal", history=[])
llm.chat = real_chat
check("一轮唤醒正常结束并回答", res["stop_reason"] == "model_stop" and "ABB" in (res.get("answer") or ""), (res.get("stop_reason"), res.get("answer")))
check("运行环境块注入模型与预算（AOA 知道自己能力）", "我的模型与自主预算" in core._env_block())
check("预算自调：limits.effective 生效", limits.effective().get("max_rounds", 0) >= 1)

print("== 4. 页面/工具/审计基础能力 ==")
ctx = {"user": admin, "scope": "all", "page": "personal"}
out = hands.resolve("page.get")["run"](ctx, {})
check("page.get 可读个人页配置", isinstance(out, str) and ("widgets" in out or "页面" in out), str(out)[:100])

print("== 5. 本地 HTTP 服务 ==")
pcfg = dict(cfg)
pcfg["server"] = dict(cfg["server"], host="127.0.0.1", port=18099)
pcfg["paths"] = {"data_dir": os.path.join(tmp, "sdata"), "memory_dir": os.path.join(tmp, "smemory"), "snapshot_dir": os.path.join(tmp, "ssnap"), "assets_dir": os.path.join(ROOT, "assets")}
tcfg = os.path.join(tmp, "config.json")
json.dump(pcfg, open(tcfg, "w", encoding="utf-8"), ensure_ascii=False)
env = dict(os.environ, AAO_CONFIG=tcfg, AAO_DATA_DIR=pcfg["paths"]["data_dir"], AAO_MEMORY_DIR=pcfg["paths"]["memory_dir"], AAO_SNAPSHOT_DIR=pcfg["paths"]["snapshot_dir"])
proc = subprocess.Popen([sys.executable, "-m", "aoa.server"], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
ok = False
for _ in range(40):
    try:
        with urllib.request.urlopen("http://127.0.0.1:18099/api/health", timeout=1) as r:
            j = json.loads(r.read().decode())
            ok = bool(j.get("ok"))
            break
    except Exception:  # noqa: BLE001
        time.sleep(0.25)
check("服务启动 /api/health ok", ok)
if ok:
    with urllib.request.urlopen("http://127.0.0.1:18099/", timeout=3) as r:
        html = r.read().decode("utf-8", "replace")
    check("首页可打开且无公司品牌", r.status == 200 and "<公司名>" not in html and "ABB" in html)
proc.terminate()
try:
    proc.wait(timeout=5)
except Exception:  # noqa: BLE001
    proc.kill()
shutil.rmtree(tmp, ignore_errors=True)
print(f"\n结果：通过 {PASS}，失败 {FAIL}")
sys.exit(1 if FAIL else 0)
