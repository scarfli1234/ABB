"""自身重启协调：动作 sys.restart 只登记请求，本轮回复写完、消息落库后再触发重启。

这样改完代码后：模型在当轮收尾并回复「已改完，正在重启生效」，随后
ssh 里的 systemd-run 定时器（独立于 aoa cgroup）执行 systemctl restart aoa。
"""
import subprocess
import time

_PENDING = False


def request(_=None):
    """登记「本轮结束后重启」。由 sys.restart 动作调用。"""
    global _PENDING
    _PENDING = True
    return True


def pending():
    return bool(_PENDING)


def reset():
    global _PENDING
    _PENDING = False


def _win_restart(delay=2.0):
    """Windows 下没有 systemd：用 subprocess 起一个分离的 python 进程，延迟后结束当前进程再拉起来。"""
    import os
    import sys
    me = os.getpid()
    script = (
        "import time,os,subprocess,sys\n"
        "time.sleep(float(sys.argv[1]))\n"
        "try://n"
        "    subprocess.run(['taskkill','/PID',str(int(sys.argv[2])),'/F'], capture_output=True)\n"
        "except Exception: pass\n"
        "subprocess.Popen([sys.executable,'-m','aoa.server'], cwd=sys.argv[3], env=dict(os.environ),\n"
        "                 stdout=open(sys.argv[4],'a'), stderr=subprocess.STDOUT)\n"
    )
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    log = os.path.join(root, "_server.log")
    try:
        subprocess.Popen([sys.executable, "-c", script, str(float(delay)), str(me), root, log],
                         creationflags=0x00000008 if hasattr(subprocess, "DETACHED_PROCESS") else 0,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, "win-python"
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def trigger(delay=2.0, unit="aoa"):
    """触发重启（在延迟后由独立 transient unit 执行，避免被停止 cgroup 连带杀掉）。"""
    global _PENDING
    _PENDING = False
    import os as _os
    if _os.name == "nt":
        return _win_restart(delay)
    cmd = f"sleep {float(delay):.1f}; systemctl restart {unit}.service"
    try:
        # systemd-run 在 33（CentOS 8 / systemd 239）可用；--collect 让 transient unit 运行后自动清理
        r = subprocess.run(
            ["systemd-run", "--quiet", "--collect", f"--unit=aoa-selfrestart-{int(time.time())}",
             "/bin/sh", "-c", cmd],
            capture_output=True, text=True, timeout=8)
        if r.returncode == 0:
            return True, "systemd-run"
    except Exception:  # noqa: BLE001
        pass
    try:
        subprocess.Popen(["/bin/sh", "-c", cmd], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, "popen"
    except Exception as e:  # noqa: BLE001
        return False, str(e)
