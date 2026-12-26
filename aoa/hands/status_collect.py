# -*- coding: utf-8 -*-
"""系统状态采集（结构化）：给 /api/self/status 与前端自研页（电脑状态工具）用。

和 status.snapshot（给模型看的文本）同源，但输出 JSON：CPU / 内存 / 磁盘 / 运行时间。
"""
import json
import os
import platform
import shutil
import socket


def _run(argv, timeout=12):
    from ..common import run_quiet
    return run_quiet(argv, timeout)


def _ps_json(cmd):
    """用 PowerShell 取一段 JSON（Windows）。失败返回 None。"""
    out = _run(["powershell", "-NoProfile", "-Command", cmd], 12)
    if not out:
        return None
    try:
        return json.loads(out)
    except Exception:  # noqa: BLE001
        return None


def collect():
    host = socket.gethostname()
    cores = os.cpu_count() or 0
    mem = {"total": 0, "available": 0}
    disk = {"total": 0, "free": 0, "used_percent": 0, "mount": ""}
    load = [0.0, 0.0, 0.0]
    try:
        l1, l5, l15 = os.getloadavg()
        load = [l1, l5, l15]
    except Exception:  # noqa: BLE001
        pass

    # 内存
    try:
        import psutil  # type: ignore
        vm = psutil.virtual_memory()
        mem = {"total": int(vm.total / 1024), "available": int(vm.available / 1024)}
    except Exception:  # noqa: BLE001
        if os.name == "nt":
            d = _ps_json("(Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize,FreePhysicalMemory | ConvertTo-Json -Compress)")
            if isinstance(d, dict) and d:
                mem = {"total": int(d.get("TotalVisibleMemorySize") or 0),
                       "available": int(d.get("FreePhysicalMemory") or 0)}

    # 磁盘
    try:
        root = os.path.abspath(os.sep)
        u = shutil.disk_usage(root)
        disk = {"total": int(u.total / 1024**2), "free": int(u.free / 1024**2),
                "used_percent": round(u.used / u.total * 100, 1) if u.total else 0, "mount": root}
    except Exception:  # noqa: BLE001
        pass

    # CPU 占用
    cpu = {"percent": None, "cores": cores}
    try:
        if os.name == "nt":
            d = _ps_json("(Get-CimInstance Win32_Processor | Select-Object LoadPercentage | ConvertTo-Json -Compress)")
            if isinstance(d, dict) and d.get("LoadPercentage") is not None:
                cpu["percent"] = int(d.get("LoadPercentage"))
        else:
            try:
                with open("/proc/stat") as f:
                    a = f.readline().split()[1:]
                total = sum(int(x) for x in a)
                idle = int(a[3]) + int(a[4]) if len(a) > 4 else 0
                cpu["percent"] = round((1 - idle / total) * 100, 1) if total else None
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass

    # 运行时间（秒）
    uptime = None
    try:
        if os.name == "nt":
            d = _ps_json("(Get-CimInstance Win32_OperatingSystem | Select-Object LastBootUpTime | ConvertTo-Json -Compress)")
            if isinstance(d, dict) and d.get("LastBootUpTime"):
                import datetime as _dt
                import re as _re
                m = _re.search(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})", str(d["LastBootUpTime"]))
                if m:
                    t = _dt.datetime(*[int(x) for x in m.groups()])
                    uptime = int((_dt.datetime.now() - t).total_seconds())
        else:
            with open("/proc/uptime") as f:
                uptime = int(float(f.read().split()[0]))
    except Exception:  # noqa: BLE001
        pass

    return {"hostname": host, "system": platform.system(), "release": platform.release(),
            "cores": cores, "cpu": cpu, "memory": mem, "disk": disk, "loadavg": load, "uptime": uptime}
