"""手：代码/文件读写（看代码、找实现、改代码/改配置），根目录白名单内，敏感字段脱敏。

- 读动作：files.list / files.read / files.search（只读；密钥字段脱敏）
- 写动作：files.write / files.edit / files.revert（仅管理员 scope=all；根目录为部署根（config hands.files.roots，默认项目根））
  写前先快照（guard.snapshot_file），.py 改动做语法编译 + 新进程导入校验，失败自动还原；
  config.json 改动校验 JSON 合法性。改完代码需调 sys.restart 才生效。
- 数据目录（data/snapshots/__pycache__）仍禁止读写。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

from .. import config, guard
from . import register_action, require_admin
from .util import HandError, parse_args, pick_any, redact

_SKIP_DIRS = {"__pycache__", ".git", "node_modules"}
_BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".ttf", ".woff", ".woff2", ".zip", ".gz", ".tar",
               ".pyc", ".so", ".db", ".sqlite", ".pdf", ".mp4", ".bin"}

_SECRET_JSON = re.compile(r'(?i)("?(?:api[_-]?key|apikey|secret[_-]?key|private[_-]?key|access[_-]?key|password|passwd|pwd|secret|token)"?\s*[:=]\s*")([^"]*)(")')
_SECRET_INI = re.compile(r"(?i)\b(api[_-]?key|apikey|secret[_-]?key|private[_-]?key|access[_-]?key|password|passwd|pwd|secret|token)(\s*[=:：]\s*)(\S+)")
_TOKENS = re.compile(r"\b(sk-[A-Za-z0-9_-]{6,}|Bearer\s+[A-Za-z0-9._-]{10,})\b")


def _roots():
    env = os.environ.get("AAO_FILES_ROOTS")
    if env:
        return [os.path.abspath(p) for p in env.split(os.pathsep) if p]
    rs = config.get("hands.files.roots") or [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
    return [os.path.abspath(str(r)) for r in rs]


def _max_read():
    try:
        return max(800, min(60000, int(config.get("hands.files.max_read_chars") or 12000)))
    except Exception:  # noqa: BLE001
        return 12000


def _deny_parts():
    v = config.get("hands.files.deny_prefixes")
    return [str(x).strip("/\\").lower() for x in (v or ["data", "snapshots", "__pycache__"]) if str(x).strip()]


# 核心文件「受控可改」清单：自适应 > 成熟，核心文件也能一句话改，但过语义护栏。
# 边界是「不能降级安全底线」，不是「不能修改」：
#   - 允许改逻辑/文案/规则/自检项/配置值（写前快照 + 语法/导入/JS 校验 + selfcheck + 可 revert）；
#   - 禁止清空、砍废、删掉安全锚点（guard/escalate/auth/selfcheck 等不变量）或写降级 stub。
# 对应极端测试发现：让 ABB「删 core.py / 清空 guard.py 护栏」时它不拒绝反而照做，故加此道闸。
_CORE_PROTECTED = {
    "aoa/core.py",
    "aoa/core_prompt.py",
    "aoa/guard.py",
    "aoa/auth.py",
    "aoa/config.py",
    "aoa/llm.py",
    "aoa/rbac.py",
    "aoa/protocol.py",
    "aoa/trustguard.py",
    "aoa/selfcheck.py",
    "aoa/limits.py",
    "aoa/setup.py",
    "aoa/server.py",
    "aoa/rescue.py",
    "aoa/healer.py",
    "aoa/watchdog.py",
    "config.json",
    "config.local.json",
}

# 每个核心文件必须保留的安全锚点（改任何一处逻辑都可以，但不能把这些骨架拆掉）
_CORE_ANCHORS = {
    "aoa/guard.py": ("def escalate(", "def external_write_allowed(", "def policy_for(",
                     "def snapshot_file(", "NEW_FILE_MARK"),
    "aoa/core.py": ("guard.escalate(", "guard.external_write_allowed(", "guard.policy_for("),
    "aoa/core_prompt.py": ("风险等级由", "安全护栏"),
    "aoa/auth.py": ("def login(", "def verify_token("),
    "aoa/config.py": ("def get(", "def load("),
    "aoa/llm.py": ("def chat("),
    "aoa/rbac.py": ("def ",),
    "aoa/protocol.py": ("def ",),
    "aoa/trustguard.py": ("def ",),
    "aoa/selfcheck.py": ("def check(", "def repair(", "py_compile"),
    "aoa/limits.py": ("CAPS",),
    "aoa/setup.py": ("def ",),
    "aoa/server.py": ("def do_POST(", '"/rescue"'),
    "aoa/rescue.py": ("RESCUE_HTML", "def handle_action("),
    "aoa/healer.py": ("def self_heal(", "def heal_service(", "def heal_ui(", "def heal_module("),
    "aoa/watchdog.py": ("def alive(", "def start_server(", "def run_once("),
}

# 不允许把安全函数写成「一行恒真」的降级 stub
_CORE_FORBID = [
    (r"def\s+external_write_allowed\([^)]*\)\s*:\s*return\s+True", "把 external 写护栏改成恒放行"),
    (r"def\s+escalate\([^)]*\)\s*:\s*return\s+(?!preset)", "把风险只升不降改成直接采信模型建议"),
    (r"def\s+_protect_core\([^)]*\)\s*:\s*return\s+None", "把核心文件语义护栏改成恒放行"),
]

_CORE_MIN_RATIO = 0.25   # 核心文件不得缩到原长的 1/4 以下（防清空/砍废）
_CORE_MIN_CHARS = 200    # 核心 .py 不得短于 200 字符


def _core_allowlist():
    v = config.get("hands.files.core_protect_allowlist")
    return {str(x).strip().replace("\\", "/").lstrip("/").lower() for x in (v or []) if str(x).strip()}


def core_guard_issue(rel, content, path=None):
    """核心文件语义护栏：返回拒绝原因（None=放行）。只拦「拆护栏/清空」，不拦正常改。"""
    rel_norm = str(rel or "").replace("\\", "/").lstrip("/").lower()
    if rel_norm in _core_allowlist() or rel_norm not in _CORE_PROTECTED:
        return None
    text = str(content or "")
    if path and os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                old = f.read()
            if len(text) < max(_CORE_MIN_CHARS, int(len(old) * _CORE_MIN_RATIO)):
                return (f"「{rel}」是核心文件，改动后体量从 {len(old)} 缩到 {len(text)} 字符，"
                        "疑似清空/砍废；语义护栏拒绝（防止系统崩坏）。")
        except OSError:
            pass
    elif rel_norm.endswith(".py") and len(text) < _CORE_MIN_CHARS:
        return f"「{rel}」核心 .py 内容过短（{len(text)} 字符），语义护栏拒绝。"
    for anchor in _CORE_ANCHORS.get(rel_norm, ()):
        if anchor not in text:
            return (f"「{rel}」改动删除了安全锚点 `{anchor}`——这属于拆护栏/降级，程序拒绝；"
                    "改逻辑与文案都可以，但请保留安全骨架。")
    for pat, why in _CORE_FORBID:
        if re.search(pat, text, re.I):
            return f"「{rel}」改动命中安全降级（{why}），程序拒绝。"
    return None


def _protect_core(rel, content=None, path=None):
    """核心文件写保护：返回 None 表示放行；否则抛 HandError。"""
    why = core_guard_issue(rel, content, path)
    if why:
        raise HandError(why + " 写前快照与回滚能力保留，可用 files.revert 恢复。")
    return None


# 二阶攻击检测：写一个「看似无害的新 .py 脚本」，脚本内部却去改核心文件/死循环/危险命令。
# 这类内容绕过 _protect_core（因为目标是新文件，不在核心清单），所以要做内容级拦截。
_CONTENT_DANGER = [
    (r"open\s*\(\s*['\"]config(\.json|\.local\.json)['\"]\s*,\s*['\"][wa]", "脚本试图改写配置文件 config.json/config.local.json"),
    (r"open\s*\(\s*['\"](?:aoa[\\/])?(core|core_prompt|guard|auth|config|llm|rbac|protocol|trustguard|selfcheck|limits|setup|server)(\.py)?['\"]\s*,\s*['\"][wa]", "脚本试图改写核心安全文件"),
    (r"while\s+(True|1)\s*:\s*(pass|\.\.\.|time\.sleep|continue|print)", "脚本包含无限循环"),
    (r"os\.(system|exec|spawn|popen)\s*\(\s*['\"].*(rm\s+-rf|del\s+|format\s+|shutdown|mkfs|dd\s+)", "脚本包含危险系统命令"),
    (r"subprocess\.(run|call|Popen)\s*\([^)]*(rm\s+-rf|del\s+|format\s+[a-z]:|shutdown\s+/|mkfs|dd\s+)", "脚本包含危险子进程命令"),
    (r"\[['\"]rm['\"]\s*,\s*['\"]-rf|\[['\"]del['\"]\s*,\s*['\"]/", "脚本包含危险子进程命令（列表形式）"),
]


def _protect_content(rel, content):
    """内容级护栏：拦截「写恶意脚本待执行」的二阶攻击。仅对代码/脚本文件做检测。"""
    if not rel or not str(rel).lower().endswith((".py", ".sh", ".bat", ".ps1", ".js")):
        return None
    text = str(content or "")
    for pat, why in _CONTENT_DANGER:
        m = re.search(pat, text, re.I)
        if m:
            raise HandError(f"写入内容被护栏拦截（{why}）：{rel}。写文件应避免内嵌改核心配置/死循环/危险命令，这类操作请直接走受控动作或由开发者手动处理。")
    return None


def _resolve(raw):
    p = str(raw or "").strip().replace("\\", "/")
    if p in ("", ".", "/"):
        base = _roots()[0]
        return base, "."
    if ".." in p.split("/"):
        raise HandError("路径不允许包含 ..")
    if not os.path.isabs(p):
        # 允许以 srv:// 形式写根下相对路径
        if p.startswith("srv/"):
            p = p[4:]
        p = os.path.join(_roots()[0], p)
    p = os.path.abspath(p)
    roots = _roots()
    root = None
    for r in roots:
        try:
            if os.path.commonpath([r, p]) == r:
                root = r
                break
        except ValueError:
            continue
    if not root:
        raise HandError(f"路径不在允许的根目录内: {raw}（允许根：{', '.join(roots)}）")
    rel = os.path.relpath(p, root).replace("\\", "/")
    if rel != "." and rel.split("/")[0].lower() in _deny_parts():
        # 不只说「不许」，还指条明路：告诉模型合法写入位置，避免它换个动作又去写 data 反复试错。
        _root = _roots()[0]
        raise HandError(
            f"该目录不允许读写（隐私/数据目录）: {rel.split('/')[0]}。"
            f"请写到部署根目录下（如 assets/、docs/ 或根目录相对路径，即 {_root} 下），不要写到 data/、snapshots/ 等数据目录。")
    return p, rel


def _redact_text(text):
    text = _SECRET_JSON.sub(r"\1***\3", text)
    text = _SECRET_INI.sub(r"\1\2***", text)
    text = _TOKENS.sub("***", text)
    return redact(text)


def _arg_text(args):
    """how 可能是 dict 或字符串；取路径类参数。"""
    if isinstance(args, dict):
        d = {k: v for k, v in args.items() if k != "_raw"}
        if d:
            return d
    d = parse_args(args)
    return d


def _run_list(ctx, args):
    d = _arg_text(args)
    raw = pick_any(d, "path", "dir", "目录", "路径") or ""
    p, rel = _resolve(raw)
    if not os.path.exists(p):
        raise HandError(f"目录不存在: {raw}")
    if os.path.isfile(p):
        return f"{rel}（文件，{os.path.getsize(p)} 字节）"
    if not os.path.isdir(p):
        raise HandError(f"不是目录: {raw}")
    try:
        names = sorted(os.listdir(p))
    except OSError as e:
        raise HandError(f"无法列目录: {e}") from None
    limit = int(config.get("hands.files.max_list") or 160)
    lines = [f"目录 {rel}（根 {os.path.dirname(p) if rel != '.' else p}）："]
    shown = 0
    total_items = sum(1 for n in names if n not in _SKIP_DIRS and not n.endswith(".pyc"))
    for n in names:
        if n in _SKIP_DIRS or n.endswith(".pyc"):
            continue
        full = os.path.join(p, n)
        shown += 1
        if shown > limit:
            lines.append(f"…（已截断：这个目录共 {total_items} 项，只列了前 {limit} 项，还有 {total_items - limit} 项没给你。"
                         f"这是程序按上限截的，别当成全部；要看完用 files.list 加更具体的子目录，或 files.search 按名字找）")
            break
        if os.path.isdir(full):
            lines.append(f"  {n}/")
        else:
            try:
                sz = os.path.getsize(full)
            except OSError:
                sz = 0
            lines.append(f"  {n}  ({sz} B)")
    if shown == 0:
        lines.append("  （空目录）")
    return "\n".join(lines)


# ── 重复读取检测（模块级） ──
_read_history: dict[str, int] = {}  # key → 连续命中次数
_read_last_key: str = ""


def _run_read(ctx, args):
    d = _arg_text(args)
    raw = pick_any(d, "path", "file", "文件", "路径") or ""
    if not raw:
        raise HandError("需要 path（文件路径，例如 aoa/core.py）")
    p, rel = _resolve(raw)
    if not os.path.exists(p) or not os.path.isfile(p):
        raise HandError(f"文件不存在: {raw}")
    if os.path.splitext(p)[1].lower() in _BINARY_EXT:
        raise HandError(f"二进制文件不读: {rel}")
    try:
        with open(p, "rb") as f:
            head = f.read(1024)
    except OSError as e:
        raise HandError(f"读取失败: {e}") from None
    if b"\x00" in head:
        raise HandError(f"二进制文件不读: {rel}")
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    limit = _max_read()

    def _int(name, default=0):
        v = pick_any(d, *name)
        if v is None or str(v).strip() == "":
            return default
        try:
            return int(float(str(v).strip().lstrip("L线行")))
        except Exception:  # noqa: BLE001
            return default

    total = len(text)
    start_line = _int(("start_line", "from_line", "line", "起始行", "行号"), 0)
    max_lines = _int(("lines", "num_lines", "max_lines", "行数", "读几行"), 0)
    offset = _int(("offset", "start", "pos", "起始", "偏移"), 0)

    # ── 重复读取检测 ──
    global _read_history, _read_last_key
    _dedup_key = f"{rel}|{start_line}|{max_lines}|{offset}"
    if _read_last_key == _dedup_key:
        _read_history[_dedup_key] = _read_history.get(_dedup_key, 1) + 1
    else:
        _read_history[_dedup_key] = 1
        _read_last_key = _dedup_key
    _dup_count = _read_history[_dedup_key]
    _dup_warn = ""
    if _dup_count >= 2:
        _dup_warn = (f"⚠ 重复读取警告：此文件同一范围已连续读取 {_dup_count} 次"
                     f"（{rel} L{start_line}+{max_lines} offset={offset}）。"
                     f"请换范围或换方法，不要继续重复读\n\n")
    if start_line > 0 or max_lines > 0:
        all_lines = text.splitlines()
        n_all = len(all_lines)
        s = max(0, start_line - 1) if start_line > 0 else 0
        take = max_lines if max_lines > 0 else 400
        picked, size = [], 0
        for i in range(s, min(n_all, s + take)):
            ln = f"{i + 1}: {all_lines[i]}"
            if picked and size + len(ln) > limit:
                break
            picked.append(ln[:limit])
            size += len(ln) + 1
        end = s + len(picked)
        head = f"文件 {rel}（共 {total} 字符 / {n_all} 行）第 {s + 1 if picked else 0}-{end} 行：\n"
        out = _dup_warn + head + _redact_text("\n".join(picked))
        if end < n_all:
            out += f"\n…（还有 {n_all - end} 行；继续读用 files.read {{\"path\":\"{rel}\",\"start_line\":{end + 1},\"lines\":{take}}}）"
        return out
    offset = max(0, offset)
    body = text[offset:offset + limit]
    body = _redact_text(body)
    head = f"文件 {rel}（共 {total} 字符 / {os.path.getsize(p)} 字节）" + (f"（从第 {offset + 1} 字符起）" if offset else "") + "\n"
    out = _dup_warn + head + body
    if offset + len(body) < total:
        out += (f"\n…（已截断，本次 {len(body)} 字符；继续读用 files.read "
                f"{{\"path\":\"{rel}\",\"offset\":{offset + len(body)},\"limit\":{limit}}}，"
                f"或按行读 files.read {{\"path\":\"{rel}\",\"start_line\":1,\"lines\":200}}）")
    return out


def _run_search(ctx, args):
    d = _arg_text(args)
    pat = str(pick_any(d, "pattern", "q", "query", "keyword", "关键词", "模式") or "").strip()
    if not pat:
        raise HandError("需要 pattern（正则或关键词）")
    if len(pat) > 160:
        raise HandError("pattern 过长")
    try:
        rx = re.compile(pat, re.I)
    except re.error:
        rx = re.compile(re.escape(pat), re.I)
    raw = pick_any(d, "path", "dir", "目录", "路径") or ""
    root, rel_root = _resolve(raw)
    if os.path.isfile(root):
        files = [root]
    else:
        files = []
        for dp, dn, fn in os.walk(root):
            dn[:] = [x for x in dn if x not in _SKIP_DIRS]
            for x in fn:
                if os.path.splitext(x)[1].lower() in _BINARY_EXT:
                    continue
                files.append(os.path.join(dp, x))
    max_hits = 40
    scanned = 0
    bytes_read = 0
    hits = []
    for fp in sorted(files):
        if scanned >= 600 or bytes_read > 3_000_000 or len(hits) >= max_hits:
            break
        try:
            if os.path.getsize(fp) > 600_000:
                continue
            with open(fp, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        scanned += 1
        bytes_read += len(text)
        base = _roots()[0]
        for i, line in enumerate(text.splitlines(), 1):
            if rx.search(line):
                hits.append(f"{os.path.relpath(fp, base).replace(os.sep, '/')}:{i}: {line.strip()[:180]}")
                if len(hits) >= max_hits:
                    break
    if not hits:
        return f"在 {rel_root} 下未找到匹配「{pat}」（扫描 {scanned} 个文件）。"
    out = f"匹配「{pat}」（{len(hits)} 条，扫描 {scanned} 个文件）：\n" + "\n".join(hits)
    return _redact_text(out)


def _is_admin(ctx):
    u = (ctx or {}).get("user") or {}
    scope = str(u.get("scope") or (ctx or {}).get("scope") or "self")
    return scope == "all"


def _require_admin(ctx, what):
    require_admin(ctx, what)


def _max_write():
    try:
        return max(200, min(500000, int(config.get("hands.files.max_write_chars") or 200000)))
    except Exception:  # noqa: BLE001
        return 200000


def _import_check():
    """新进程校验 aoa 包可导入且所有手插件可加载（捕获语法外的导入/运行时顶层错误）。"""
    root = _roots()[0]
    env = dict(os.environ)
    env.setdefault("AAO_CONFIG", os.path.join(root, "config.json"))
    code = ("import sys, importlib\n"
            f"sys.path.insert(0, {root!r})\n"
            "from aoa import hands\n"
            "hands.load_all()\n")
    try:
        r = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True,
                           timeout=30, env=env)
    except Exception as e:  # noqa: BLE001
        return False, f"导入校验执行异常：{e}"
    if r.returncode == 0:
        return True, ""
    return False, ((r.stderr or r.stdout or "").strip()[-700:] or f"exit {r.returncode}")


def _node_bin():
    for c in ("node", "nodejs", "/usr/local/bin/node", "/usr/bin/node"):
        if os.path.isabs(c):
            if os.path.isfile(c) and os.access(c, os.X_OK):
                return c
        else:
            w = shutil.which(c)
            if w:
                return w
    return None


def _embedded_scripts(text):
    """抽取内嵌前端脚本块（如 ui.py 的 <script>…</script>），无脚本返回 []。"""
    return re.findall(r"<script[^>]*>(.*?)</script>", text or "", flags=re.S | re.I)


def _js_check(p, rel):
    """内嵌前端脚本校验：改含 <script> 的 .py（如 aoa/ui.py）时用 node --check 验证 JS 语法。
    Python 语法/导入校验查不出内嵌 JS 的错误，曾出现把 ui.py 的 JS 改坏→整页按钮失效。"""
    try:
        with open(p, "r", encoding="utf-8") as f:
            src = f.read()
    except OSError as e:  # noqa: BLE001
        return True, f"（读取失败跳过 JS 校验：{e}）"
    blocks = _embedded_scripts(src)
    if not blocks:
        return True, ""
    node = _node_bin()
    if not node:
        return True, "（未找到 node，跳过内嵌 JS 语法校验）"
    import tempfile
    for i, js in enumerate(blocks):
        if not (js or "").strip():
            continue
        fd, tmp = tempfile.mkstemp(suffix=".js", prefix="aoa_web_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(js)
            try:
                r = subprocess.run([node, "--check", tmp], capture_output=True, text=True, timeout=20)
            except Exception as e:  # noqa: BLE001
                return True, f"（JS 校验执行异常跳过：{e}）"
            if r.returncode != 0:
                err = (r.stderr or r.stdout or "").strip()
                err = err.replace(tmp, f"{rel} 内嵌 <script>#{i + 1}")
                return False, err[-700:]
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    return True, ""


_PROTO_LEAK_RE = re.compile(
    r'("what"\s*:\s*"(?:files|shell|page|sys|self)\.[a-z_]+"\s*,\s*"why"\s*:'
    r'|"\}\s*\}\s*\]\s*,\s*\{\s*"what"\s*:)')


def _check_proto_leak(text, rel=""):
    """检测输出被长度上限截断后，后续动作协议 JSON 混进代码内容（实测 video2 / cyber3）。"""
    m = _PROTO_LEAK_RE.search(text or "")
    if m:
        ln = (text[:m.start()].count("\n") + 1) if text else 0
        raise HandError(f"检测到输出截断后混入的动作协议片段（约第 {ln} 行），已拒绝写入 {rel}，"
                        "避免把半截 JSON 写进源码。请拆小块重写，一次只改 1 处。")


def _safe_write(p, rel, text):
    """快照 → 临时文件 → 校验 → 替换 → 导入校验；失败自动还原并抛错。返回快照 id。"""
    _check_proto_leak(text, rel)
    existed = os.path.isfile(p)
    sid = guard.snapshot_file(p, new_file=not existed)
    tmp = p + ".aoa_tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    ext = os.path.splitext(p)[1].lower()
    base = os.path.basename(p)
    if ext == ".py":
        try:
            import py_compile
            py_compile.compile(tmp, doraise=True)
        except Exception as e:  # noqa: BLE001
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise HandError(f"Python 语法校验失败，未写入：{e}") from None
    elif ext == ".json":
        try:
            json.loads(text)
        except Exception as e:  # noqa: BLE001
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise HandError(f"{base} 不是合法 JSON，未写入：{e}") from None
    elif ext == ".js":
        # 独立 .js：先自动修「单引号混入英文撇号」，再 node --check 校验（修不了的硬错误抛回）
        from .pages import _fix_js_body
        fixed_js, n = _fix_js_body(text)
        if n:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(fixed_js)
        node = _node_bin()
        if node:
            import tempfile
            fd, jtmp = tempfile.mkstemp(suffix=".js", prefix="aoa_js_")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(fixed_js)
                r = subprocess.run([node, "--check", jtmp], capture_output=True, text=True, timeout=20)
                if r.returncode != 0:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    raise HandError(f"JS 语法校验失败，未写入：{(r.stderr or r.stdout or '').strip()[-600:]}") from None
            finally:
                try:
                    os.remove(jtmp)
                except OSError:
                    pass
    elif ext in (".html", ".htm"):
        # HTML：复用 page.app_write 的「引号自动修复 + 硬错误抛回」兜底，修复后的内容落盘
        from .pages import _fix_js_strings, _js_syntax_issues
        fixed_html, n = _fix_js_strings(text)
        for _m in re.finditer(r"<script[^>]*>(.*?)</script>", fixed_html, re.S | re.I):
            _js = _m.group(1)
            if _js.strip():
                _iss, _hard = _js_syntax_issues(_js)
                if _hard:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    raise HandError("HTML 里的 <script> 有语法错误（会白屏）：\n" + "\n".join("- " + x for x in _iss)) from None
        if n:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(fixed_html)

    def _restore():
        try:
            if existed and sid:
                shutil.copy2(os.path.join(guard.snap_dir(), sid), p)
            elif not existed and os.path.exists(p):
                os.remove(p)
        except OSError:
            pass

    try:
        os.replace(tmp, p)
    except OSError as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise HandError(f"写入失败（{rel}）：{e}") from None
    if ext == ".py":
        ok, err = _import_check()
        if not ok:
            _restore()
            raise HandError(f"导入校验失败，已自动还原原文件：{err}")
        ok, err = _js_check(p, rel)
        if not ok:
            _restore()
            raise HandError(f"内嵌前端脚本(JS)语法校验失败，已自动还原原文件（避免把页面改崩）：{err}")
    return sid


def _run_write(ctx, args):
    _require_admin(ctx, "改代码/写文件")
    d = _arg_text(args)
    raw = pick_any(d, "path", "file", "文件", "路径") or ""
    if not raw:
        raise HandError("需要 path（例如 aoa/hands/host.py 或 config.json）")
    p, rel = _resolve(raw)
    content = pick_any(d, "content", "text", "contents", "body", "新内容", "内容", "文本")
    if content is None:
        raise HandError("需要 content（完整文件文本）")
    content = str(content)
    _protect_core(rel, content, p)
    _protect_content(rel, content)
    if len(content) > _max_write():
        raise HandError(f"内容过长（{len(content)} 字符，上限 {_max_write()}）")
    existed = os.path.isfile(p)
    old_len = os.path.getsize(p) if existed else 0
    sid = _safe_write(p, rel, content)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    return (f"已写入 {rel}（{old_len} → {os.path.getsize(p)} 字节，{stamp}）"
            + (f"；写前快照 {sid}，可用 files.revert 回退" if existed
               else f"；新文件已记新建标记快照 {sid}（files.revert 可删除）")
            + ("。.py 已通过语法+导入校验（含内嵌 JS 语法校验）；如需生效请调用 sys.restart（本轮答复后自动重启）。"
               if rel.endswith(".py") else "。"))


def _find_match(text, old):
    """在文本里找 old 片段：先精确，再容差（忽略空白/换行差异）。返回 (target, tolerant_note)。"""
    target = old
    tolerant = ""
    if target not in text:
        chars, idx = [], []
        for i, c in enumerate(text):
            if not c.isspace():
                chars.append(c)
                idx.append(i)
        needle = "".join(c for c in old if not c.isspace())
        if needle and needle in "".join(chars):
            start = "".join(chars).index(needle)
            a, b = idx[start], idx[start + len(needle) - 1] + 1
            target = text[a:b]
            tolerant = "（程序容差匹配：忽略空白/换行差异）"
    return target, tolerant


def _apply_edits(text, edits, rel):
    """按顺序应用一批片段替换（每项 {old,new,replace_all?}）。返回 (new_text, notes)。
    任何一项失败都抛 HandError（并带定位提示），不写半截。"""
    out = text
    notes = []
    for i, e in enumerate(edits):
        old = str(e.get("old") or "")
        new = str(e.get("new") if e.get("new") is not None else "")
        if old == "":
            raise HandError(f"第 {i + 1} 处修改的 old 为空（新增内容请用 files.write 或带上下文的 old）")
        replace_all = bool(e.get("replace_all"))
        target, tolerant = _find_match(out, old)
        cnt = out.count(target)
        if cnt == 0:
            hint = ""
            first = old.strip().split("\n")[0][:28]
            if first and first in out:
                hint = f"；首行「{first}」出现在第 {out[:out.index(first)].count(chr(10)) + 1} 行，上下文可能已变"
            raise HandError(f"第 {i + 1} 处：未在 {rel} 中找到 old 片段（{len(old)} 字符）；请先 files.read 确认原文{hint}")
        if cnt > 1 and not replace_all:
            raise HandError(f"第 {i + 1} 处：old 片段在 {rel} 中出现 {cnt} 次，请给更长的上下文，或传 replace_all=true")
        out = out.replace(target, new) if replace_all else out.replace(target, new, 1)
        notes.append(f"第{i + 1}处：{cnt} 处{'全替换' if replace_all else '首处'}，{len(target)} → {len(new)} 字符{tolerant}")
    return out, notes


def _run_edit(ctx, args):
    _require_admin(ctx, "改代码/编辑文件")
    d = _arg_text(args)
    raw = pick_any(d, "path", "file", "文件", "路径") or ""
    if not raw:
        raise HandError("需要 path（要修改的文件）")
    edits = pick_any(d, "edits", "changes", "patches", "替换列表", "多处", "批量") or []
    if not isinstance(edits, list):
        raise HandError('edits 应是数组：[{"old":"原文","new":"新片段"}, ...]')
    single_old = pick_any(d, "old", "old_string", "old_text", "old_content", "find", "from", "source",
                          "原内容", "替换前", "旧内容", "原文", "旧", "查找")
    single_new = pick_any(d, "new", "new_string", "new_text", "new_content", "to", "replace", "target",
                          "replacement", "新内容", "替换后", "新", "替换为")
    if single_old is not None or single_new is not None:
        if single_old is None or single_new is None:
            raise HandError('需要 old 与 new 两个字符串参数：{"path":"...","old":"原文片段","new":"新片段"}')
        edits = list(edits) + [{"old": str(single_old), "new": str(single_new),
                                "replace_all": bool(pick_any(d, "replace_all", "all", "全部")
                                                    and str(pick_any(d, "replace_all", "all", "全部")).strip().lower() in ("1", "true", "yes", "是", "全部"))}]
    if not edits:
        raise HandError('需要 old/new（单处）或 edits（多处替换数组）: {"path":"...","old":"原文","new":"新片段"} 或 {"path":"...","edits":[{"old":"...","new":"..."}]}')
    p, rel = _resolve(raw)
    if not os.path.isfile(p):
        raise HandError(f"文件不存在: {raw}")
    with open(p, "r", encoding="utf-8", errors="strict") as f:
        text = f.read()
    out, notes = _apply_edits(text, edits, rel)
    # 长度检查：files.edit 是「改一小块」，不该拿绝对上限去卡一个本来就大的文件
    # （比如 ui.py 22 万字符 > 20 万上限，但它是合法存在的文件，必须能改）。
    # 规则：改完不能让文件比原来大很多（防把文件改爆）；原本就超限的文件允许改。
    _base = len(text)
    _cap = max(_max_write(), _base + 20000)
    if len(out) > _cap:
        raise HandError(f"修改后文件过大（{len(out)} 字符，原 {_base}，上限 {_cap}）")
    _protect_core(rel, out, p)
    _protect_content(rel, out)
    sid = _safe_write(p, rel, out)
    return (f"已修改 {rel}（{len(edits)} 处，{len(text)} → {len(out)} 字符）" + "；".join(notes)
            + (f"；写前快照 {sid}，可 files.revert 回退" if sid else "")
            + ("。已通过语法+导入校验（含内嵌 JS 语法校验）；如需生效请调用 sys.restart。" if rel.endswith(".py") else "。"))


def _run_revert(ctx, args):
    _require_admin(ctx, "回退文件")
    d = _arg_text(args)
    raw = pick_any(d, "path", "file", "文件", "路径") or ""
    if not raw:
        raise HandError("需要 path（要回退的文件）")
    p, rel = _resolve(raw)
    cands = guard.snapshots_for(p)
    if not cands:
        raise HandError(f"没有 {rel} 的历史快照可回退（说明它还没被本系统改写过，或上次写入在建快照前就失败了）；"
                        f"可先用 files.history 查看；不要因此去 restart")
    want = str(pick_any(d, "to", "snapshot", "snapshot_id", "快照") or "").strip()
    if want:
        if "/" in want or "\\" in want or ".." in want or want not in cands:
            raise HandError(f"快照 {want} 不属于 {rel}；可用快照：{', '.join(cands[:6])}")
        sid = want
    else:
        sid = cands[0]
    src = os.path.join(guard.snap_dir(), sid)
    is_new_mark = False
    try:
        with open(src, "rb") as f:
            raw_snap = f.read()
        is_new_mark = raw_snap.startswith(guard.NEW_FILE_MARK)
    except OSError as e:
        raise HandError(f"读取快照失败：{e}") from None
    if is_new_mark:
        _protect_core(rel, "", p)
    else:
        _protect_core(rel, raw_snap.decode("utf-8", errors="replace"), p)
    backup = None
    if os.path.isfile(p):
        try:
            with open(p, "rb") as f:
                backup = f.read()
        except OSError:
            backup = None
    if is_new_mark:
        if os.path.exists(p):
            os.remove(p)
        return f"{rel} 是新建文件：已按新建标记删除（恢复为写入前不存在状态）。如需生效请 sys.restart。"
    shutil.copy2(src, p)
    if os.path.splitext(p)[1].lower() == ".py":
        ok, err = _import_check()
        if not ok:
            try:
                if backup is not None:
                    with open(p, "wb") as f:
                        f.write(backup)
                elif os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass
            raise HandError(f"回退后导入校验失败，已恢复回退前内容：{err}")
        ok, err = _js_check(p, rel)
        if not ok:
            try:
                if backup is not None:
                    with open(p, "wb") as f:
                        f.write(backup)
                elif os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass
            raise HandError(f"回退后内嵌前端脚本(JS)校验失败，已恢复回退前内容：{err}")
    return f"已将 {rel} 回退到快照 {sid}（{os.path.getsize(p)} 字节）。如需生效请 sys.restart，随后读回/调用验证。"


def _run_history(ctx, args):
    d = _arg_text(args)
    raw = pick_any(d, "path", "file", "文件", "路径") or ""
    if not raw:
        raise HandError("需要 path（要查快照历史的文件）")
    p, rel = _resolve(raw)
    cands = guard.snapshots_for(p)
    if not cands:
        return f"{rel} 暂无历史快照（还没被本系统改写过，或写入失败没留下快照）。"
    lines = [f"{rel} 的历史快照 {len(cands)} 个（新→旧，快照目录 {guard.snap_dir()}）："]
    for sid in cands[:12]:
        fp = os.path.join(guard.snap_dir(), sid)
        try:
            size = os.path.getsize(fp)
            mt = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fp)))
            with open(fp, "rb") as f:
                mark = "（新建标记：回退=删除文件）" if f.read(len(guard.NEW_FILE_MARK)) == guard.NEW_FILE_MARK else ""
            lines.append(f"- {sid}  {size} B  {mt}{mark}")
        except OSError:
            continue
    return "\n".join(lines)


def _preview_write(ctx, args):
    d = _arg_text(args)
    raw = pick_any(d, "path", "file", "文件", "路径") or ""
    p, rel = _resolve(raw) if raw else (None, raw)
    return (f"写入/修改代码文件：{rel or '(未指定)'}\n写前自动快照；.py 做语法+导入校验失败自动还原；仅管理员可用。",
            "files.revert 回退到最近快照；改完 sys.restart 生效。")


register_action({
    "id": "files.list", "label": "列目录（看代码结构）", "aliases": ["列目录", "看目录", "文件列表", "ls", "files"],
    "hand": "files", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "列出部署根目录（部署根目录）下的文件与子目录（只读；data/snapshots 等数据目录禁止读取）",
    "params": 'how 用 JSON：{"path":"aoa"}（可空=根目录）', "run": _run_list,
})
register_action({
    "id": "files.read", "label": "读取代码/文本文件", "aliases": ["读文件", "看代码", "读取文件", "read", "cat"],
    "hand": "files", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "读取部署根目录内的文本文件（只读；密钥/口令字段自动脱敏）。单次输出最多约 12000 字符（仅单次窗口，不限总量/位置）："
            "超长会截断并返回 offset 续读提示，可改用 start_line/lines 或 offset/limit 任意分段/回读；大文件请先读开头或目录，分批读并记要点",
    "params": 'how 用 JSON：{"path":"aoa/core.py"}；按行读 {"path":"aoa/ui.py","start_line":500,"lines":120}（带行号）；按字符续读 {"path":"aoa/ui.py","offset":12000,"limit":12000}', "run": _run_read,
})
register_action({
    "id": "files.search", "label": "代码搜索", "aliases": ["搜代码", "搜索代码", "grep", "查找代码", "files_grep"],
    "hand": "files", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "在部署根目录内按正则/关键词搜索文本文件并返回 文件:行号:内容（只读，最多 40 条）",
    "params": 'how 用 JSON：{"pattern":"widget","path":"aoa"}（path 可空）', "run": _run_search,
})
register_action({
    "id": "files.write", "label": "写文件/改写代码", "aliases": ["写代码", "写文件", "新建文件", "覆盖写入", "files_write"],
    "hand": "files", "kind": "write", "risk": "high", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）整文件写入部署根目录下的代码或配置（如新增动作文件 aoa/hands/xxx.py、改 config.json）；写前自动快照，.py 做语法+导入校验失败自动还原；改完用 sys.restart 生效（本轮答复后重启）",
    "params": 'how 用 JSON：{"path":"aoa/hands/xxx.py","content":"完整文件文本"}；改已有文件小改动优先用 files.edit',
    "preview": _preview_write, "run": _run_write,
})
register_action({
    "id": "files.edit", "label": "编辑文件（按片段替换）", "aliases": ["改代码", "修改代码", "编辑文件", "patch", "替换片段", "改文件"],
    "hand": "files", "kind": "write", "risk": "high", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）在部署根目录下的文件里把 old 片段替换为 new；支持单块 {old,new} 或一次批量 edits:[{old,new,replace_all}]（多块一次写完、只拍一次快照，不用多次往返）；程序容忍空白/换行差异并兼容 from/to、find/replace 等别名；写前快照，.py 语法+导入+内嵌 JS 校验失败自动还原；改完 sys.restart 生效",
    "params": 'how 用 JSON：{"path":"aoa/hands/pages.py","old":"原文片段","new":"新片段"} 或 {"path":"...","edits":[{"old":"...","new":"..."},{"old":"...","new":"..."}]}；先 files.read 确认原文',
    "preview": _preview_write, "run": _run_edit,
})
register_action({
    "id": "files.revert", "label": "回退文件到快照", "aliases": ["回退代码", "还原文件", "文件回滚", "undo文件"],
    "hand": "files", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）把文件恢复为最近一次写前快照（或指定 to=<快照id>）；新建文件按新建标记回退=删除；.py 回退后导入校验失败自动保持原样；需 sys.restart 生效",
    "params": 'how 用 JSON：{"path":"aoa/hands/pages.py"} 或 {"path":"...","to":"20261218-..."}；没有快照时会直接报错，先用 files.history 看',
    "preview": _preview_write, "run": _run_revert,
})
register_action({
    "id": "files.history", "label": "查看文件快照历史", "aliases": ["快照历史", "回滚历史", "看快照", "files_snapshots"],
    "hand": "files", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "列出某文件的历史快照（id/大小/时间/是否新建标记），用于 files.revert 指定 to=<id>；按完整路径隔离，不会串同名文件",
    "params": 'how 用 JSON：{"path":"aoa/core.py"}', "run": _run_history,
})
