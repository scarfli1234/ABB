"""自建探针：周期性把"实时状态"变成告警「信号」喂给内核（告警去重、恢复自动关闭）。"""
import os
import shutil
import subprocess
import threading
import time

from . import config, guard, store


def _sh(argv, timeout=5):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or r.stderr or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _mem_avail_pct():
    try:
        kv = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                k, v = line.split(":", 1)
                kv[k] = int(v.strip().split()[0])
        total = kv.get("MemTotal") or 0
        avail = kv.get("MemAvailable") or 0
        return (avail / total * 100) if total else None
    except Exception:  # noqa: BLE001
        return None


def scan():
    """执行一轮探针巡检。返回新增信号列表。enabled=false 时直接跳过。"""
    cfg = config.get("hands.signals") or {}
    if cfg.get("enabled", True) is False:
        return []
    disk_warn = float(cfg.get("disk_warn_pct", 85))
    mem_warn = float(cfg.get("mem_avail_warn_pct", 8))
    load_factor = float(cfg.get("load_warn_factor", 1.5))
    new = []

    # 磁盘
    for p in ("/", "/opt"):
        try:
            if not os.path.exists(p):
                continue
            u = shutil.disk_usage(p)
            pct = u.used / u.total * 100
            kind = f"disk:{p}"
        except Exception:  # noqa: BLE001
            continue
        if pct >= disk_warn:
            _, is_new = store.signal_upsert(kind, "high", f"磁盘 {p} 使用率 {pct:.1f}%（阈值 {disk_warn:.0f}%）",
                                            f"已用 {u.used/1024**3:.1f} GiB / 总 {u.total/1024**3:.1f} GiB")
            if is_new:
                new.append(kind)
        else:
            store.signal_close(kind, "已恢复")

    # 内存
    mp = _mem_avail_pct()
    if mp is not None:
        if mp < mem_warn:
            _, is_new = store.signal_upsert("mem", "high", f"可用内存仅 {mp:.1f}%（阈值 {mem_warn:.0f}%）", "MemAvailable / MemTotal")
            if is_new:
                new.append("mem")
        else:
            store.signal_close("mem", "已恢复")

    # 负载
    try:
        l1 = os.getloadavg()[0]
        cores = os.cpu_count() or 1
        if l1 > cores * load_factor:
            _, is_new = store.signal_upsert("load", "medium", f"1 分钟负载 {l1:.2f} 超过 {cores} 核 × {load_factor}",
                                            f"阈值 {cores * load_factor:.1f}")
            if is_new:
                new.append("load")
        else:
            store.signal_close("load", "已恢复")
    except Exception:  # noqa: BLE001
        pass

    # systemd 相关探针只在有 systemctl 的机器上跑
    if shutil.which("systemctl"):
        failed = _sh(["systemctl", "--failed", "--no-legend", "--no-pager"])
        failed_names = set()
        for line in failed.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].endswith(".service"):
                unit = parts[0].replace(".service", "")
                failed_names.add(unit)
                _, is_new = store.signal_upsert(f"failed:{unit}", "high", f"systemd 单元失败：{unit}", line.strip()[:200])
                if is_new:
                    new.append(f"failed:{unit}")
        for s in store.signals_open():
            if s["kind"].startswith("failed:") and s["kind"].split(":", 1)[1] not in failed_names:
                store.signal_close(s["kind"], "已恢复")

        for u in (config.get("hands.procs.watch_units") or []):
            st = _sh(["systemctl", "is-active", str(u)], 4)
            kind = f"svc:{u}"
            if st and st not in ("active", "activating", "reloading"):
                _, is_new = store.signal_upsert(kind, "high", f"关键服务未运行：{u}", f"systemctl is-active = {st}")
                if is_new:
                    new.append(kind)
            else:
                store.signal_close(kind, "已恢复")

    if new:
        _, parts = guard.fingerprint()
        store.audit("probe", "自建探针", "", "company", "all", "signal", "low", "signal.new",
                    f"新增 {len(new)} 条信号：{', '.join(new)}", True)
    return new


def start_background():
    def loop():
        while True:
            cfg = config.get("hands.signals") or {}
            interval = max(20, int(cfg.get("interval_sec", 90)))
            try:
                if cfg.get("enabled", True) is not False:
                    scan()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(interval)

    t = threading.Thread(target=loop, name="aoa-signals", daemon=True)
    t.start()
    return t
