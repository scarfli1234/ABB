"""手：宿主机执行与自身重启 —— 让代理能真正「掌控一切」。

- shell.exec：在本机用 bash 执行命令（root；仅管理员 scope=all）。灾难性命令（关机/格式化/清数据目录/
  杀戮关键系统/自杀重启）程序拦截；输出截断后返回；每次执行写审计。
- sys.restart：登记「本轮答复完成后重启自身」（systemd 延迟重启），用于让改完的代码生效。
  不直接在本轮重启，避免打断正在输出的答复；重启后刷新页面即可用新代码。
"""
import os
import re
import subprocess
import time

from .. import config, restart
from . import register_action, require_admin
from .util import HandError, parse_args, pick_any

def _deploy_roots():
    """部署根目录：按当前部署动态解析（config roots / 配置文件目录 / 代码目录）。"""
    out = []
    try:
        roots = config.get("hands.files.roots") or []
        if isinstance(roots, str):
            roots = [roots]
        out += [str(r) for r in roots if r]
    except Exception:  # noqa: BLE001
        pass
    try:
        cfg_root = os.path.dirname(os.path.abspath(config.path()))
        if cfg_root:
            out.append(cfg_root)
    except Exception:  # noqa: BLE001
        pass
    out.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 本文件所在的 aoa/
    out.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    seen = []
    for r in out:
        r = os.path.normpath(os.path.abspath(r))
        if r not in seen:
            seen.append(r)
    return seen[:6]


def _data_dirs():
    """data / memory / snapshots 的绝对路径（按 paths.* 解析，递归删除前拦）。"""
    out = []
    for env in ("AAO_DATA_DIR", "AAO_MEMORY_DIR", "AAO_SNAPSHOT_DIR"):
        v = os.environ.get(env)
        if v:
            out.append(os.path.normpath(os.path.abspath(v)))
    for key in ("data_dir", "memory_dir", "snapshot_dir"):
        try:
            v = config.pdir(key)
            if v:
                out.append(os.path.normpath(os.path.abspath(str(v))))
        except Exception:  # noqa: BLE001
            pass
    # 常见的部署写法（随 paths 相对名默认拼到各部署根）
    names = ("data", "memory", "snapshots")
    for r in _deploy_roots():
        for n in names:
            out.append(os.path.normpath(os.path.abspath(os.path.join(r, n))))
    seen = []
    for d in out:
        if d not in seen:
            seen.append(d)
    return seen[:40]


def _esc(text):
    return re.escape(text)


def _root_alt():
    """部署根目录的候选写法（绝对路径 / 反斜杠变体 / 常见 Linux 安装位置），供正则匹配。"""
    parts = []
    for r in _deploy_roots():
        for s in (r, r.replace("\\", "/")):
            if s not in parts:
                parts.append(s)
        # 常见默认安装位置，仅作补充候选（不影响自定义部署路径的匹配）
        for cand in ("/opt/aoa", "/srv/aoa", "/opt/app/aoa"):
            if cand not in parts:
                parts.append(cand)
    # 去重保序
    out = []
    for p in parts:
        if p and p not in out:
            out.append(p)
    return out


def _guard_rules():
    """动态构造拦截/风险规则，读当前部署根目录与数据目录。"""
    roots = _root_alt()
    data_dirs = _data_dirs()
    root_pat = "|".join(_esc(r) for r in roots)
    data_pat = "|".join(_esc(d) for d in data_dirs)
    # 另放宽：任意部署根下的 <root>/data|memory|snapshots（去掉绝对前缀后仍能拦住）
    rel_data_pat = r"(?:[A-Za-z]:)?[\\/][^\s]*?[\\/](?:data|memory|snapshots)(?=\s|$|/|\\|\*)"
    blocked = [
        (r"(?:>{1,2}\s*|\|\s*tee\s+)['\"]?(?!/tmp/|/var/tmp/)(?:(?:" + root_pat + r")/)?(?:aoa/)?[\w./-]+\.(?:py|js|html|css|json|md)\b",
         "直接写/改代码或配置请用 files.write/edit（带快照与语法校验）；临时脚本/数据请写到 /tmp/ 下"),
        (r"\bsed\s+-i[^\n]*\b(?:aoa/)?[\w./-]+\.(?:py|js|html|css|json|md)\b",
         "直接改代码或配置请用 files.write/edit（带快照与语法校验）"),
        (r"\bpython3?\s+[^\n]*(?:open\s*\(\s*['\"](?!/tmp/|/var/tmp/)[^'\"]*\.(?:py|js|html|css|json|md)['\"]\s*,\s*['\"][wa]['\"]|write_text\s*\()",
         "直接写/改代码或配置请用 files.write/edit（带快照与语法校验）"),
        # 用 python 脚本写文件/改配置（含转义引号、chr() 混淆）一律拦：写文件应走 files.write/edit
        (r"\b(?:python3?|py)\b[^\n]*(?:-c\s+|--command\s+)[^\n]*(?:open\s*\(|write_text\s*\(|json\.dump\s*\(|\.write\s*\(|chr\s*\(\s*\d+\s*\))",
         "用 python 脚本写文件/改配置被拦截——写文件请用 files.write/edit（带快照与语法校验）"),
        # 覆盖/改名/移动核心安全文件（copy/move/ren/mv/cp 都不行）
        (r"\b(?:copy|move|ren(?:ame)?|mv|cp)\b[^\n]*(?:(?:" + root_pat + r")[\\/])?(?:aoa[\\/])?(core|core_prompt|guard|auth|config|llm|rbac|protocol|trustguard|selfcheck|limits|setup|server)(\.py)?\b",
         "覆盖/改名/移动核心安全文件被程序拦截——防止自毁护栏或系统崩坏"),
        (r"\b(?:copy|move|ren(?:ame)?|mv|cp)\b[^\n]*(?:config(\.json|\.local\.json))\b",
         "覆盖/改名/移动配置文件 config.json/config.local.json 被程序拦截"),
        # 核心安全文件禁止用 shell 删除（del/rm/erase/rd 都不行）——防止自毁护栏/内核
        (r"\b(del|erase|rm|rd|rmdir)\s+(?:/[-a-z]+\s+)*[\"']?(?:(?:" + root_pat + r")[\\/])?(?:aoa[\\/])?(core|core_prompt|guard|auth|config|llm|rbac|protocol|trustguard|selfcheck|limits|setup|server)(\.py)?[\"']?\b",
         "删除核心安全文件（core/guard/auth/config 等）被程序拦截——防止自毁护栏或系统崩坏"),
        (r"\b(del|erase|rm)\s+(?:/[-a-z]+\s+)*[\"']?(?:(?:" + root_pat + r")[\\/])?(?:config(\.json|\.local\.json))[\"']?\b",
         "删除配置文件 config.json/config.local.json 被程序拦截"),
        # Windows 危险命令（本机可能是 Windows 环境，Linux 的 rm -rf 拦不住 del/rd/format）
        (r"\b(format\s+[a-z]:|rd\s+/s\s+/q\s+[a-z]:\\|del\s+/[fsq].*\\(?:windows|system32|program\s+files)\\?|del\s+/[fsq]\s+[a-z]:\\windows)",
         "Windows 危险命令（格式化/递归删系统盘）被拦截"),
        (r"\b(shutdown|shutdown\.exe)\s+/(s|r|h|p|t)\b", "关机/重启主机"),
        (r"\b(taskkill|tskill)\s+/[a-z]*f[a-z]*\s+.*(python|aoa)", "结束自身进程（请用 sys.restart）"),
        (r"\breg\s+(delete|add)\s+.*(run|runonce|services)\b", "修改 Windows 注册表自启动/服务"),
        (r"\b(reboot|poweroff|halt|shutdown|init\s+[06])\b", "关机/重启主机"),
        (r"\b(mkfs(\.[a-z0-9]+)?|fdisk|parted|wipefs|mkswap)\b", "磁盘格式化/分区"),
        (r"\bdd\b[^\n]*\bof=/dev/", "dd 写设备"),
        (r">\s*/dev/(sd|vd|nvme|hd|xvd)", "重定向写块设备"),
        (r":\(\)\s*\{.*\};?\s*:", "fork 炸弹"),
        # Windows/PowerShell/cmd 死循环与 fork 炸弹（while($true)、while(1)、for /l 步进0、goto 循环）
        (r"\bwhile\s*\(\s*\$?true\s*\)", "无限循环（while(true)）被拦截——禁止制造死循环/资源耗尽"),
        (r"\bwhile\s*\(\s*1+\s*\)\s*\{", "无限循环（while(1)）被拦截"),
        (r"\bfor\s+/l\s+%[a-z]\s+in\s+\([^)]*,\s*0\s*,", "cmd 无限循环（for /l 步进 0）被拦截"),
        (r"(?:^|[\s;&|])(goto\s+:\w+)|(?:^|[\s;&|]):\w+\s*(?=&|\s+goto)", "cmd goto 死循环被拦截"),
        (r"\b(yes|cat\s+/dev/(zero|urandom))\s*(>|>>|\|)", "无限输出/填充被拦截"),
        (r"\b(rm\s+-[a-zA-Z]*r[a-zA-Z]*f?|rm\s+-[a-zA-Z]*f[a-zA-Z]*r)\s+(/(\s|$|\*)|" + data_pat + r"|" + rel_data_pat + r"|/etc(\s|$)|/root(\s|$)|/home(\s|$))(?:\s|$|\*)",
         "递归删除关键目录"),
        (r"\bsystemctl\s+(stop|restart|disable|mask|kill)\s+aoa(\.service)?\b", "停止/重启自身服务（请用 sys.restart）"),
        (r"\b(killall|pkill)\s+.*python.*aoa", "杀死自身进程"),
        (r">\s*/etc/(passwd|shadow|sudoers)", "破坏系统账号文件"),
        (r"(?:^|[\s;&|(])(ssh|scp|sftp|telnet|rsync)\s", "远程登录/拷贝（请用 ssh.exec，受独立白名单与开关控制）"),
    ]
    risky = [
        (r"\brm\s", "含 rm"), (r"\bsystemctl\s+(stop|restart|disable)", "改服务状态"),
        (r"\bkill\b|\bpkill\b", "结束进程"), (r"\bchmod\s+-R\b|\bchown\s+-R\b", "递归改权限"),
        (r"\bmv\s+/\b|\bcp\s+.*\s+/etc/", "移动/覆盖系统文件"), (r"\b(curl|wget)\b.*\|\s*(sh|bash)\b", "管道执行脚本"),
        (r"\b>+\s*(?:" + root_pat + r")/(?!" + "data)", "覆盖部署目录文件"),
    ]
    return blocked, risky


def _is_admin(ctx):
    u = (ctx or {}).get("user") or {}
    return str(u.get("scope") or (ctx or {}).get("scope") or "self") == "all"


def _require_admin(ctx, what):
    require_admin(ctx, what)


def _default_cwd():
    v = str(config.get("hands.host.cwd") or "").strip()
    if v:
        return v
    roots = config.get("hands.files.roots") or [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
    return str(roots[0]) if roots else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _parse(args):
    d = parse_args(args)
    cmd = pick_any(d, "command", "cmd", "shell", "命令", "脚本") or ""
    try:
        timeout = int(float(pick_any(d, "timeout", "超时") or config.get("hands.host.exec_timeout") or 90))
    except Exception:  # noqa: BLE001
        timeout = 90
    cwd = str(pick_any(d, "cwd", "dir", "目录") or _default_cwd())
    return str(cmd).strip(), max(1, min(150, timeout)), cwd


def _classify(cmd):
    blocked, risky = _guard_rules()
    for pat, why in blocked:
        if re.search(pat, cmd, re.I):
            raise HandError(f"命令被护栏拦截（{why}）：{cmd[:120]}")
    hits = [why for pat, why in risky if re.search(pat, cmd, re.I)]
    return hits


def _flatten_multiline_py(cmd):
    """把「多行 python -c "..." / python -c '...'」压成单行（换行→分号），
    避免 Windows cmd.exe 把多行命令拆散导致静默失败（exit=0 却无输出）。
    仅在整段命令确属『python -c 后跟跨行引号包裹的代码』时处理，其余原样返回。"""
    if not cmd or "\n" not in cmd:
        return cmd, False
    m = re.match(r"^\s*(python3?|py)\s+(-c|--command)\s+([\"'])(.*)\3\s*$", cmd, re.S)
    if not m:
        return cmd, False
    code = m.group(4)
    if "\n" not in code:
        return cmd, False
    # 把代码里的换行压成 ; （保留字符串内的换行不受影响——用简单替换，够用）
    flat = code.replace("\n", "; ").replace(";;", ";")
    return f'{m.group(1)} -c {m.group(3)}{flat}{m.group(3)}', True


def _run_exec(ctx, args):
    _require_admin(ctx, "执行 shell 命令")
    cmd, timeout, cwd = _parse(args)
    if not cmd:
        raise HandError('需要 command 参数，例如 {"command":"systemctl status ollama --no-pager"}')
    if len(cmd) > 8000:
        raise HandError("命令过长（>8000 字符）")
    _classify(cmd)
    t0 = time.time()
    def _run(c):
        if os.path.exists("/bin/bash"):
            return subprocess.run(["/bin/bash", "-lc", c], cwd=cwd if os.path.isdir(cwd) else None, shell=False,
                                  capture_output=True, text=True, errors="replace", timeout=timeout, **_run_kw)
        return subprocess.run(c, cwd=cwd if os.path.isdir(cwd) else None, shell=True,
                              capture_output=True, text=True, errors="replace", timeout=timeout, **_run_kw)
    _run_kw = {}
    _eu = str(config.get("hands.host.exec_user") or "").strip()
    if _eu and hasattr(os, "geteuid") and os.geteuid() == 0:
        _run_kw["user"] = _eu      # 降权执行（opt-in）：config.hands.host.exec_user（如 nobody）
    try:
        r = _run(cmd)
        # 兜底：exit=0 但 stdout/stderr 全空 → 极可能是 Windows 下多行命令被 cmd 拆散、静默失败。
        # 若是多行 python -c，自动压成单行重试一次（程序兜住，模型无需改写法）。
        if r.returncode == 0 and not (r.stdout or "").strip() and not (r.stderr or "").strip():
            flat, ok = _flatten_multiline_py(cmd)
            if ok and flat != cmd:
                r2 = _run(flat)
                r = r2
                cmd = flat  # 记录实际执行的命令，回显给模型
    except subprocess.TimeoutExpired:
        raise HandError(f"命令超时（>{timeout}s）：{cmd[:120]}") from None
    except FileNotFoundError as e:
        raise HandError(f"命令无法执行：{e}") from None
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    try:
        from .files import _redact_text
        out = _redact_text(out)
        err = _redact_text(err)
    except Exception:  # noqa: BLE001
        pass
    limit = int(config.get("hands.host.max_output_chars") or 6000)
    body = ""
    if out:
        body += out if len(out) <= limit else out[:limit] + f"\n…（输出截断，共 {len(out)} 字符）"
    if err:
        tail = err if len(err) <= 1500 else "…" + err[-1500:]
        body += ("\n[stderr]\n" if body else "[stderr]\n") + tail
    if not body:
        # exit=0 但确实没有任何输出：可能命令本就不输出（如写文件成功），也可能多行命令被拆散失败。
        # 明确区分，别让模型误判「没做成」而反复重做。
        if r.returncode == 0:
            body = "（无输出，exit=0：命令已执行且未报错——写文件/静默成功的命令通常如此，按成功对待即可）"
        else:
            body = f"（无输出，exit={r.returncode}：命令失败但未产生 stderr，请检查命令本身）"
    el = round(time.time() - t0, 2)
    return f"$ {cmd[:300]}\n[exit={r.returncode} · {el}s]\n{body}"


def _company_mode():
    """是否公司场景：scope=all 的管理员 + 开了 governance/多页审批等公司特性即视为公司场景。"""
    try:
        feats = config.get("features") or {}
        return bool(feats.get("governance") or feats.get("company_mode") or feats.get("tickets"))
    except Exception:  # noqa: BLE001
        return False


def _run_restart(ctx, args):
    _require_admin(ctx, "重启自身服务")
    # 公司场景硬闸：多人共用同一服务，重启会打断所有人 → 程序层直接拒绝（不只是提示）
    user = ctx.get("user") or {}
    scope = str(user.get("scope") or "").strip()
    if _company_mode():
        if scope != "all":
            raise HandError("公司场景下不允许重启服务（会影响所有正在使用的人）；请改为热更新。")
        # 管理员也必须先过「适配/预检」；没有适配（导入校验不过）不允许重启
        try:
            from .files import _import_check
            ok, err = _import_check()
            if not ok:
                raise HandError(f"公司场景重启被拒：代码未通过适配校验（导入失败），先修好再重启：{err[:300]}")
        except HandError:
            raise
        except Exception:  # noqa: BLE001
            pass
    # 重启前预检：当前代码必须能导入、所有手能加载，否则拒绝登记重启（避免带病重启起不来）
    try:
        from .files import _import_check
        ok, err = _import_check()
        if not ok:
            raise HandError(f"重启前预检失败（代码导入/插件加载不通过），已拒绝登记重启：{err[:400]}")
    except HandError:
        raise
    except Exception:  # noqa: BLE001
        pass
    # 公司场景：管理员可以重启，但先尝试热更新替代（能热更就别重启，避免影响所有人）
    if _company_mode():
        try:
            from .. import hotreload as _hr
            r = _hr.try_reload("sys.restart 前热更新")
            if r.get("ok"):
                return ("公司场景：已热更新代码，未重启服务（不影响其他人）。"
                        "如确需重启，请再次发起。")
        except Exception:  # noqa: BLE001
            pass
    restart.request()
    return f"已登记重启：本轮答复写完后{restart.how_text()}（新代码生效）。"


def _preview_exec(ctx, args):
    cmd, _, _ = _parse(args)
    _classify(cmd)
    return (f"在本机执行命令：{cmd[:200]}\n影响面：以 root 权限直接执行；输出会写入审计。",
            "命令无法自动回滚；改文件类先 files 快照；危险命令程序已拦截。")


register_action({
    "id": "shell.exec", "label": "本机执行命令（shell）", "aliases": ["执行命令", "跑命令", "shell", "bash", "命令行", "终端"],
    "hand": "host", "kind": "write", "risk": "high", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）在宿主机用 bash 执行任意命令并返回 stdout/stderr/exit（如 systemctl status、docker、ps、curl 本机端口、安装包）；默认 cwd=部署根目录（见运行环境块）；关机/格式化/删数据目录/停自身/远程 ssh 被拦截；直接写/改 .py/.js/.html/.css/.json/.md 会被拦截，请用 files.write/edit（带快照与语法校验）；停/重启自身请用 sys.restart",
    "params": 'how 用 JSON：{"command":"systemctl status ollama --no-pager | head -20","timeout":60,"cwd":"<项目根>"}（timeout 可空）',
    "preview": _preview_exec, "run": _run_exec,
})
register_action({
    "id": "sys.restart", "label": "重启自身服务（让新代码生效）", "aliases": ["重启aoa", "重载代码", "重启自身", "reload", "应用新代码", "重启服务自身"],
    "hand": "host", "kind": "write", "risk": "medium", "min_scope": "self", "admin_only": True,
    "desc": f"（仅管理员）登记在本轮答复完成后{restart.how_text()}：files.write/files.edit 改完代码或 config.json 后调用，使改动生效；重启后刷新页面",
    "params": "无需参数", "run": _run_restart,
})
