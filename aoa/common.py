# -*- coding: utf-8 -*-
"""ABB 公共小工具（common）：全仓库共用的小函数，避免各模块各写一份。

只放「到处都在重复、且语义确定」的东西——时间格式、原子写 JSON、带锁读 JSON。
不在这里放业务逻辑，避免变成第二个 util 垃圾堆。
"""
import datetime as dt
import json
import os


def now_str():
    """统一的时间戳格式：YYYY-MM-DD HH:MM:SS。"""
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def atomic_write_json(path, data, indent=1):
    """原子写 JSON：写临时文件再 os.replace，避免半截文件。返回是否成功。"""
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
        os.replace(tmp, path)
        return True
    except Exception:  # noqa: BLE001
        try:
            os.remove(tmp)
        except Exception:  # noqa: BLE001
            pass
        return False


def one_line(v, limit=80):
    """把任意值压成单行短文本（去多余空白、截断）。"""
    return " ".join(str(v if v is not None else "").split())[:limit]


def run_quiet(argv, timeout=6):
    """安静跑子进程，返回 stdout（失败返回空串，不抛异常）。"""
    import subprocess
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def read_json(path, default=None):
    """读 JSON 文件；不存在/解析失败返回 default（不抛异常、不泄露句柄）。"""
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return v if v is not None else default
    except Exception:  # noqa: BLE001
        return default
