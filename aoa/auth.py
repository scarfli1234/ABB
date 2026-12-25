"""AD 账号登录 + 无状态会话签名（沿用已验证的"转交验证"模式）。

密码不落地、不写日志、不进 token：只拿去做一次 LDAP simple bind，成功即丢。
"""
import base64
import hashlib
import hmac
import json
import time

from . import config, ldap, org, rbac


class AuthError(RuntimeError):
    pass


def _conf():
    c = config.get("auth") or {}
    return {
        "hosts": c.get("hosts") or [],
        "port": int(c.get("port", 389)),
        "domain": c.get("domain", ""),
        "dn_style": c.get("dn_style", "upn"),
        "timeout": int(c.get("timeout", 6)),
        "session_hours": int(c.get("session_hours", 12)),
        "secret": c.get("secret") or "aoa-default-secret-change-me",
        "dev_bypass": bool(c.get("dev_bypass", False)),
    }


def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue(user):
    c = _conf()
    payload = dict(user)
    payload["exp"] = int(time.time()) + c["session_hours"] * 3600
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    body = _b64(raw)
    sig = hmac.new(c["secret"].encode(), body.encode(), hashlib.sha256).hexdigest()[:32]
    return body + "." + sig


def verify_token(token):
    if not token or "." not in token:
        return None
    try:
        body, sig = token.split(".", 1)
    except ValueError:
        return None
    c = _conf()
    want = hmac.new(c["secret"].encode(), body.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(sig, want):
        return None
    try:
        payload = json.loads(_unb64(body))
    except Exception:  # noqa: BLE001
        return None
    if payload.get("exp", 0) < time.time():
        return None
    return payload


def _public(user):
    return {k: user.get(k, "") for k in ("username", "name", "dept", "job", "scope", "scope_why", "personId")}


def login(username, password):
    username = (username or "").strip().lower()
    if not username or not password:
        raise AuthError("请输入域账号和密码")
    c = _conf()

    if c["dev_bypass"]:
        for acc in (config.get("auth.local_accounts") or []):
            if str(acc.get("user", "")).lower() == username and acc.get("password") == password:
                prof = org.profile(username) or {"username": username, "name": acc.get("name", username),
                                                 "dept": acc.get("dept", ""), "job": acc.get("job", ""), "roles": ""}
                prof["username"] = username
                if acc.get("scope"):
                    prof["scope"] = acc["scope"]
                    prof["scope_why"] = "本地测试账号"
                return _public(prof), issue(prof)

    last = None
    for host in c["hosts"]:
        try:
            ok, code, msg = ldap.bind(host, username, password, domain=c["domain"], port=c["port"],
                                      timeout=c["timeout"], dn_style=c["dn_style"])
        except Exception as e:  # noqa: BLE001
            last = f"{host} 不可达：{type(e).__name__}"
            continue
        if ok:
            prof = org.profile(username)
            if prof is None:
                prof = {"username": username, "name": username, "dept": "", "job": "", "roles": "",
                        "scope": "self", "scope_why": "未在组织索引中找到，权限默认仅本人"}
            return _public(prof), issue(prof)
        last = msg
        if code in (49, 52, 53, 32):
            break  # 密码错/账号问题，换域控也没用，别把账号试锁
    raise AuthError(last or "认证失败")
