"""跨轮任务续作状态：按 用户|页面 记录未完成的改代码任务（计划/已完成写入/停止原因），
让用户回「继续/开始」时模型直接接着做，而不是从头重新通读代码。

只存 data 目录（不暴露给 files.*），纯 JSON，原子替换写入。
"""
import json
import os
import threading
import time

from . import config

_LOCK = threading.Lock()


def _path():
    d = config.pdir("data_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "task_state.json")


def _key(user, page):
    return f"{str((user or {}).get('username') or '')}|{page}"


def _load_all():
    try:
        with open(_path(), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _save_all(d):
    p = _path()
    tmp = p + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    except Exception:  # noqa: BLE001
        try:
            os.remove(tmp)
        except OSError:
            pass


def get(user, page):
    with _LOCK:
        return _load_all().get(_key(user, page))


def save(user, page, state):
    st = dict(state or {})
    st["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with _LOCK:
        d = _load_all()
        d[_key(user, page)] = st
        # 只保留最近 80 条，避免无限增长
        if len(d) > 80:
            keys = sorted(d.keys(), key=lambda k: str(d[k].get("ts") or ""))[-80:]
            d = {k: d[k] for k in keys}
        _save_all(d)
    return st


def clear(user, page):
    with _LOCK:
        d = _load_all()
        if _key(user, page) in d:
            del d[_key(user, page)]
            _save_all(d)
