# -*- coding: utf-8 -*-
"""手：清理电脑内存（pc.clean_mem）——真的释放一点内存的实用动作（Windows 用 EmptyWorkingSet）。

原理：Windows 上对进程调用 psapi.EmptyWorkingSet(handle) 可以把工作集「赶」到页面文件（需要权限），
只对「自己/同一用户可访问」的进程有效；Linux/macOS 用 drop_caches（需 root）或建议用户手动。
这是个低危实用动作，只做「尝试清理」，做完如实报告释放前后可用内存。
"""
import ctypes
import os
import sys

from . import register_action, user_of, as_dict
from .util import HandError, pick_any


def _mem_info():
    """返回 (总 KB, 可用 KB)。"""
    try:
        from .status_collect import collect
        m = collect().get("memory") or {}
        return m.get("total", 0), m.get("available", 0)
    except Exception:  # noqa: BLE001
        return 0, 0


def _win_clear():
    """Windows：对所有可访问进程调 EmptyWorkingSet。返回 (成功数, 失败数, 备注)。"""
    if os.name != "nt":
        return 0, 0, "非 Windows"
    ok_n = fail_n = 0
    try:
        import ctypes.wintypes as wt
        psapi = ctypes.WinDLL("psapi")
        kernel32 = ctypes.WinDLL("kernel32")
        psapi.EmptyWorkingSet.argtypes = [wt.HANDLE]
        psapi.EmptyWorkingSet.restype = wt.BOOL
        kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        kernel32.OpenProcess.restype = wt.HANDLE
        kernel32.CloseHandle.argtypes = [wt.HANDLE]
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        PROCESS_SET_QUOTA = 0x0100
        PROCESS_QUERY_INFORMATION = 0x0400
        try:
            import psutil  # type: ignore
            pids = [p.pid for p in psutil.process_iter()]
        except Exception:  # noqa: BLE001
            # 没 psutil：用 tasklist 拿 pid
            import subprocess
            out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=20).stdout
            pids = []
            for ln in out.splitlines():
                parts = ln.split('","')
                if len(parts) >= 2:
                    try:
                        pids.append(int(parts[1].strip('"')))
                    except Exception:  # noqa: BLE001
                        pass
        for pid in pids:
            h = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, False, int(pid))
            if not h:
                h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SET_QUOTA, False, int(pid))
            if not h:
                fail_n += 1
                continue
            try:
                if psapi.EmptyWorkingSet(h):
                    ok_n += 1
                else:
                    fail_n += 1
            finally:
                kernel32.CloseHandle(h)
    except Exception as e:  # noqa: BLE001
        return ok_n, fail_n, f"异常：{e}"
    return ok_n, fail_n, ""


def _run_clean(ctx, args):
    d = as_dict(args)
    if not pick_any(d, "confirm", "确认"):
        pass  # 低危动作无需确认
    t0, a0 = _mem_info()
    ok_n, fail_n, note = 0, 0, ""
    if os.name == "nt":
        ok_n, fail_n, note = _win_clear()
    else:
        note = "当前系统非 Windows：未自动清理（Linux 可 sudo sync && echo 3 > /proc/sys/vm/drop_caches，macOS 可 purge）"
    t1, a1 = _mem_info()
    delta = (a1 - a0) if (a1 and a0) else 0
    lines = ["清理内存完成：" if os.name == "nt" else "清理内存尝试完成："]
    if t1:
        lines.append(f"可用内存 {a0/1024:.0f} MB → {a1/1024:.0f} MB（{'释放 ' + f'{delta/1024:.0f} MB' if delta > 0 else '变化 ' + f'{delta/1024:.0f} MB'}）")
    if ok_n or fail_n:
        lines.append(f"处理进程：成功 {ok_n} 个，跳过/无权限 {fail_n} 个")
    if note:
        lines.append(note)
    lines.append("说明：这只是把工作集赶出物理内存（Windows EmptyWorkingSet），不是杀进程；对可用内存的提升视系统状态而定。")
    return "\n".join(lines)


register_action({
    "id": "pc.clean_mem", "label": "清理电脑内存（瘦身工作集）",
    "aliases": ["清理内存", "清内存", "释放内存", "memory clean", "pc_clean_mem", "pc.clean_mem"],
    "hand": "pc_clean", "kind": "write", "risk": "low", "min_scope": "all", "admin_only": True,
    "desc": "（仅管理员）尝试清理本机内存：Windows 上对所有可访问进程调用 EmptyWorkingSet 把工作集赶出物理内存，"
            "并报告清理前后可用内存；非 Windows 给出系统对应做法。不杀进程、不改配置。",
    "params": "无需参数",
    "preview": lambda ctx, args: ("清理本机内存（EmptyWorkingSet，各进程工作集瘦身；不杀进程）", "幂等；随时可再跑；没有持久副作用"),
    "run": _run_clean,
})
