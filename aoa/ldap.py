"""纯标准库 LDAP simple bind —— 验证 AD 账号能否认证。

不引 ldap3 / python-ldap：目标机没网装包，而且我们只需要 bind 一件事。
BER/DER 手写一个最小子集即可。

AD 的安全做法：只把用户名密码透传给域控验证，密码不落地、不写日志。
"""
import socket


def _len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag, body):
    return bytes([tag]) + _len(len(body)) + body


def _int(n):
    if n == 0:
        return _tlv(0x02, b"\x00")
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    if b[0] & 0x80:
        b = b"\x00" + b
    return _tlv(0x02, b)


def _octet(s):
    return _tlv(0x04, s.encode("utf-8") if isinstance(s, str) else s)


def _parse(buf, i=0):
    """解析一个 TLV，返回 (tag, body, next_index)。够用就行。"""
    tag = buf[i]
    i += 1
    l = buf[i]
    i += 1
    if l & 0x80:
        n = l & 0x7F
        l = int.from_bytes(buf[i:i + n], "big")
        i += n
    return tag, buf[i:i + l], i + l


def bind(host, user, password, domain="", port=389, timeout=6, dn_style="upn"):
    """返回 (ok, result_code, message)。result_code 0 = 认证成功。
    domain 由调用方（config auth.domain）传入；未配置时 upn 方式为 user 本身。"""
    """返回 (ok, result_code, message)。result_code 0 = 认证成功。"""
    if dn_style == "upn":
        name = f"{user}@{domain}"
    elif dn_style == "netbios":
        name = f"{domain.split('.')[0].upper()}\\{user}"
    else:
        name = user

    msgid = 1
    bind_req = _tlv(0x60, _int(3) + _octet(name) + _tlv(0x80, password.encode("utf-8")))
    msg = _tlv(0x30, _int(msgid) + bind_req)

    s = socket.create_connection((host, port), timeout=timeout)
    try:
        s.sendall(msg)
        head = s.recv(2)
        if len(head) < 2:
            return False, -1, "域控没响应"
        if head[1] & 0x80:
            n = head[1] & 0x7F
            rest = s.recv(n)
            total = int.from_bytes(rest, "big")
        else:
            total = head[1]
        body = b""
        while len(body) < total:
            chunk = s.recv(total - len(body))
            if not chunk:
                break
            body += chunk
    finally:
        s.close()

    # LDAPMessage: INTEGER msgid, BindResponse[APPLICATION 1] { ENUMERATED resultCode, ... }
    _, _, i = _parse(body, 0)          # skip msgid
    tag, bind_resp, _ = _parse(body, i)
    if tag != 0x61:
        return False, -1, f"意外的响应标签 0x{tag:02x}"
    t2, code_raw, _ = _parse(bind_resp, 0)
    code = int.from_bytes(code_raw, "big", signed=True)
    return code == 0, code, _explain(code)


def _explain(code):
    return {
        0: "认证成功",
        49: "账号或密码错误（或账号被禁用/锁定）",
        52: "账号不存在",
        53: "账号被锁定，请联系 IT",
        32: "域控上找不到该对象",
        34: "参数非法",
        -1: "无法判定",
    }.get(code, f"域控返回 code={code}")


if __name__ == "__main__":
    import sys
    host = sys.argv[1] if len(sys.argv) > 1 else ""
    user = sys.argv[2]
    pwd = sys.argv[3]
    for style in ("upn", "netbios"):
        try:
            ok, code, msg = bind(host, user, pwd, dn_style=style)
            print(f"{style:9} -> ok={ok} code={code} {msg}")
        except Exception as e:
            print(f"{style:9} -> {type(e).__name__}: {e}")
