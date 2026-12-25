"""协作式取消：正在生成的那一轮对话可以被本人停止（POST /api/chat/stop）。

- 每个账号同一时刻只记一个正在运行的请求 req_id（同一账号多端同时提问时，后发者覆盖）；
- core.run_round 在「每轮开始前」和「执行每个动作前」检查 is_cancelled()，命中就把
  stop_reason 记为 cancelled 并尽快收尾（正在进行的模型调用无法中途打断，最多等这次返回）。
"""
import threading

_LOCK = threading.Lock()
_RUNNING = {}      # username -> req_id
_CANCEL = set()    # username 集合（有待生效的停止请求）


def begin(username, req_id=""):
    if not username:
        return
    with _LOCK:
        _RUNNING[username] = str(req_id or "")
        _CANCEL.discard(username)


def end(username, req_id=""):
    if not username:
        return
    with _LOCK:
        cur = _RUNNING.get(username)
        if cur is not None and (not req_id or cur == str(req_id or "")):
            _RUNNING.pop(username, None)
            _CANCEL.discard(username)


def request_stop(username, req_id=""):
    """请求停止：有正在运行的一轮就标取消并返回 True；没有则返回 False。"""
    if not username:
        return False
    rq = str(req_id or "")
    with _LOCK:
        cur = _RUNNING.get(username)
        if cur is None:
            return False
        if rq and cur and rq != cur:
            return False
        _CANCEL.add(username)
        return True


def is_cancelled(username):
    if not username:
        return False
    with _LOCK:
        return username in _CANCEL


def running(username):
    with _LOCK:
        return username in _RUNNING
