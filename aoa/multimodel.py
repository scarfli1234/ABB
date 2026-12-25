"""多模型讨论（模型↔模型）：让几个模型在同一个会话里就一个话题各说观点、互相回应。

定位（这是「群聊」的通用化变体）：
- 群聊是「人 + 助手」共享会话；这里是「模型 + 模型」共享会话——**参与者是模型，不是人**；
- 用途：模型间交流技能/观点（同一套提示词给不同模型，看差异）、让第二个模型复核第一个模型的结论、
  互相补盲区（各有所长）、把一个结论交给对手模型挑刺；
- 不替代主对话：这里是「讨论台」，产出的**结论/共识/分歧**再带回主对话用。

设计（与群聊同构，复用 conv 的思路但不耦合）：
- 一次讨论 = 一个话题（topic）+ 若干个模型（participants）+ 若干轮（就同一话题轮流发言，后发言者能看到前面所有人的话）
- 模型来源：config.llm.profiles[<name>]（name → {base,key,model,think,...}），不填 key 的用默认 llm.openai
- 硬性护栏：
  - 参与者只能是「已登记的名字」，不能任意 URL（防 SSRF/数据外泄）
  - 轮数上限（默认 3 轮）、每轮回合数上限、总字数上限
  - 每轮调用带超时；单个模型失败记一条错误并继续（不拖垮整场）
  - 结果只写本模块自己的 jsonl（data/discussions/），不写业务库、不动记忆
  - 每场讨论写一条 audit
- 开关：config.features.multi_model（默认关；开不开由人决定）
"""
import datetime as dt
import json
import os
import threading
import time

from . import config, llm, store

_LOCK = threading.Lock()
MAX_PARTICIPANTS = 4
MAX_ROUNDS = 4
MAX_MSG_CHARS = 800
HARD_TOTAL_CHARS = 12000


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _dir():
    d = os.path.join(store._data_dir(), "discussions")
    os.makedirs(d, exist_ok=True)
    return d


def profiles():
    """已登记的模型（名字 → 配置）。没登记任何 profile 时返回默认模型的占位。"""
    out = {}
    for name, cfg in (config.get("llm.profiles") or {}).items():
        if not isinstance(cfg, dict):
            continue
        if not cfg.get("base"):
            continue
        out[str(name)] = cfg
    return out


def _resolve_profile(name):
    """按名字取模型配置；空名/未登记 → 回退默认 llm.openai。"""
    name = str(name or "").strip()
    if not name:
        o = config.get("llm.openai") or {}
        return {"provider": "openai", "base": o.get("base"), "key": o.get("key"), "model": o.get("model"),
                "think": o.get("think", False), "timeout": o.get("timeout", 100)}
    p = _resolve_named(name)
    return p


def _resolve_named(name):
    for n, cfg in (config.get("llm.profiles") or {}).items():
        if str(n).lower() == name.lower() and isinstance(cfg, dict) and cfg.get("base"):
            p = dict(cfg)
            p.setdefault("provider", "openai")
            p.setdefault("think", False)
            p.setdefault("timeout", 100)
            return p
    raise ValueError(f"未登记的模型：{name}（先在 config.llm.profiles 里登记）")


def _audit(u, event, detail, ok=True):
    try:
        store.audit((u or {}).get("username", ""), (u or {}).get("name", ""), (u or {}).get("dept", ""),
                    "personal", (u or {}).get("scope", ""), "discussion", "", event, detail[:300], ok)
    except Exception:  # noqa: BLE001
        pass


def run_discussion(topic, participants, rounds=2, user=None, max_chars=MAX_MSG_CHARS):
    """跑一场多模型讨论。

    topic: 讨论题目（字符串）
    participants: [{"name": 显示名, "profile": 登记名或空=默认模型, "role": 可选角色说明}]
    rounds: 轮数（每轮：所有参与者依次发言，后发言者能看到前面的话）
    返回 {ok, id, topic, rounds, participants, transcript:[{round, speaker, model, content, error}], consensus?, error?}
    """
    topic = str(topic or "").strip()
    if not topic:
        raise ValueError("讨论题目不能为空")
    if len(topic) > 500:
        topic = topic[:500]
    ps = list(participants or [])
    if not ps:
        raise ValueError("至少要有 1 个参与者")
    if len(ps) > MAX_PARTICIPANTS:
        raise ValueError(f"参与者最多 {MAX_PARTICIPANTS} 个")
    rounds = max(1, min(int(rounds or 2), MAX_ROUNDS))

    # 先解析全部参与者（不合法就早失败，不浪费时间）
    resolved = []
    for p in ps:
        nm = str((p or {}).get("name") or (p or {}).get("profile") or "模型").strip()[:20]
        cfg = _resolve_profile((p or {}).get("profile"))
        if not cfg.get("base") or not cfg.get("model"):
            raise ValueError(f"参与者「{nm}」的模型配置不完整（需要 base 与 model）")
        resolved.append({"name": nm, "profile": str((p or {}).get("profile") or ""),
                         "role": str((p or {}).get("role") or "").strip()[:100], "cfg": cfg})

    did = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + str(int(time.time() * 1000) % 1000)
    transcript = []
    total_chars = 0
    _audit(user, "discussion.start", f"{topic[:60]} · 参与者 {[r['name'] for r in resolved]} · {rounds} 轮")

    for rnd in range(1, rounds + 1):
        for idx, part in enumerate(resolved):
            if total_chars >= HARD_TOTAL_CHARS:
                transcript.append({"round": rnd, "speaker": part["name"], "error": "总字数达上限，讨论提前结束"})
                break
            # 给这个模型看：题目 + 前面所有人的发言（越后面说的看到越多）
            lines = [f"【讨论题目】{topic}", ""]
            if part.get("role"):
                lines.append(f"【你的角色】{part['role']}")
            lines.append("【你是参与讨论的模型之一；请就题目给出你的观点，简短、有信息量，必要时回应/反驳其他模型的话】")
            lines.append("")
            if transcript:
                lines.append("【到目前为止的发言】")
                for t in transcript:
                    if t.get("content"):
                        lines.append(f"- {t['speaker']}：{t['content'][:400]}")
                lines.append("")
            lines.append(f"（第 {rnd} 轮，你是第 {idx + 1} 位发言。只输出你的发言正文，不要写角色名。）")
            prompt = [{"role": "user", "content": "\n".join(lines)}]
            try:
                res = llm.chat(prompt, max_tokens=max(200, min(600, max_chars // 2)), temperature=0.7,
                               profile=part["cfg"])
                content = (res.get("content") or "").strip()
                if len(content) > max_chars:
                    content = content[:max_chars]
                total_chars += len(content)
                transcript.append({"round": rnd, "speaker": part["name"], "model": res.get("model") or part["cfg"].get("model"),
                                   "content": content, "error": ""})
            except Exception as e:  # noqa: BLE001
                transcript.append({"round": rnd, "speaker": part["name"], "model": part["cfg"].get("model"),
                                   "content": "", "error": f"{type(e).__name__}: {str(e)[:200]}"})

    result = {"ok": True, "id": did, "topic": topic, "rounds": rounds,
              "participants": [{"name": r["name"], "profile": r["profile"], "role": r["role"],
                                "model": r["cfg"].get("model")} for r in resolved],
              "ts": _now(), "transcript": transcript}
    try:
        with open(os.path.join(_dir(), did + ".json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        with open(os.path.join(_dir(), "index.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"id": did, "topic": topic, "ts": result["ts"],
                                "participants": [p["name"] for p in result["participants"]]}, ensure_ascii=False) + "\n")
    except Exception as e:  # noqa: BLE001
        result["save_error"] = str(e)[:200]
    _audit(user, "discussion.done", f"#{did} {topic[:60]} 发言 {len(transcript)} 条")
    return result


def list_discussions(limit=20):
    p = os.path.join(_dir(), "index.jsonl")
    out = []
    try:
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except Exception:  # noqa: BLE001
                    continue
    except FileNotFoundError:
        return []
    return out[-max(1, min(int(limit or 20), 100)):][::-1]


def get_discussion(did):
    did = str(did or "").strip()
    if not did or "/" in did or "\\" in did or ".." in did:
        return None
    fp = os.path.join(_dir(), did + ".json")
    if not os.path.isfile(fp):
        return None
    try:
        with open(fp, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def status():
    return {"enabled": bool(config.get("features.multi_model", False)),
            "profiles": {name: {"model": (c or {}).get("model", "")} for name, c in profiles().items()},
            "default_model": (config.get("llm.openai") or {}).get("model", "")}
