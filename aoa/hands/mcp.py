"""手：MCP 外部工具（stdio 服务器）——mcp.servers / mcp.tools / mcp.call（仅管理员）。

- 服务器登记在 config.datasources.mcp.servers（name/command/env/cwd/timeout）；未登记则只提示怎么登记；
- mcp.call 是高风险写动作：审批模式下会生成审批单，通过后才真正调用外部 MCP 工具。
"""
import json

from .. import mcp
from . import register_action
from .util import HandError, clip, parse_args, pick_any


def _d(args):
    return parse_args(args) if isinstance(args, str) else (dict(args) if isinstance(args, dict) else {})


def _run_servers(ctx, args):
    ss = mcp.servers()
    if not ss:
        return ("还没有登记 MCP 服务器。在 config.json → datasources.mcp.servers 里加一项即可，例如：\n"
                '{"name":"demo","command":["python3","<项目根>/mcp_demo.py"],"env":{},"timeout":20}\n'
                "（当前客户端仅支持 stdio 传输：JSON-RPC 2.0 按行走的子进程服务器）")
    lines = [f"已登记 {len(ss)} 个 MCP 服务器（stdio）："]
    for s in ss:
        cmd = s.get("command")
        if isinstance(cmd, list):
            cs = " ".join(str(x) for x in cmd[:4]) + (" …" if len(cmd) > 4 else "")
        else:
            cs = str(cmd or "")[:100]
        lines.append(f"- {s.get('name')}：{cs}（超时 {s.get('timeout') or mcp.DEFAULT_TIMEOUT}s）")
    lines.append("用 mcp.tools server=<名字> 看它有哪些工具；用 mcp.call server=<名字> tool=<工具> arguments={...} 调用（走审批）。")
    return clip("\n".join(lines), 3500)


def _run_tools(ctx, args):
    d = _d(args)
    name = str(pick_any(d, "server", "服务器", "name") or "").strip()
    targets = [name] if name else [str(s.get("name")) for s in mcp.servers()]
    if not targets:
        raise HandError("还没有登记 MCP 服务器（config.datasources.mcp.servers）")
    lines = []
    for t in targets:
        try:
            ts = mcp.list_tools(t)
        except Exception as e:  # noqa: BLE001
            lines.append(f"== {t}：连接失败：{e}")
            continue
        lines.append(f"== {t}（{len(ts)} 个工具）")
        for x in ts:
            desc = " ".join(str(x.get("description") or "").split())[:160]
            params = json.dumps((x.get("inputSchema") or {}).get("properties") or {}, ensure_ascii=False)[:260]
            lines.append(f"- {x.get('name')}：{desc}｜参数 {params}")
    return clip("\n".join(lines), 6000)


def _run_call(ctx, args):
    d = _d(args)
    name = str(pick_any(d, "server", "服务器") or "").strip()
    tool = str(pick_any(d, "tool", "工具", "name") or "").strip()
    if not name or not tool:
        raise HandError('需要 server 和 tool，例如 {"server":"demo","tool":"echo","arguments":{"text":"你好"}}')
    argv = pick_any(d, "arguments", "args", "参数", "param")
    if isinstance(argv, str):
        try:
            argv = json.loads(argv)
        except Exception:  # noqa: BLE001
            argv = {}
    if not isinstance(argv, dict):
        argv = {}
    try:
        res = mcp.call_tool(name, tool, argv)
    except Exception as e:  # noqa: BLE001
        raise HandError(f"MCP 调用失败：{e}") from None
    txt = mcp.content_text(res)
    err = "【工具报错】" if (res or {}).get("isError") else ""
    return clip(f"{err}MCP {name}.{tool} 返回：\n{txt or '（无内容）'}", 6000)


register_action({
    "id": "mcp.servers", "label": "查看已登记的 MCP 服务器", "aliases": ["MCP服务器", "mcp servers", "外部工具"],
    "hand": "mcp", "kind": "read", "risk": "low", "min_scope": "all", "admin_only": True,
    "desc": "（仅管理员）列出 config.datasources.mcp.servers 里登记的 MCP 服务器（stdio）与用法",
    "params": "无需参数", "run": _run_servers,
})

register_action({
    "id": "mcp.tools", "label": "查看 MCP 服务器的工具清单", "aliases": ["MCP工具", "mcp tools"],
    "hand": "mcp", "kind": "read", "risk": "low", "min_scope": "all", "admin_only": True,
    "desc": "（仅管理员）列出某个/全部已登记 MCP 服务器提供的工具（名称/说明/参数）",
    "params": 'how 用 JSON：{"server":"demo"}（不填 server 则看全部）', "run": _run_tools,
})

register_action({
    "id": "mcp.call", "label": "调用 MCP 外部工具", "aliases": ["MCP调用", "调用mcp工具", "mcp call"],
    "hand": "mcp", "kind": "write", "risk": "high", "min_scope": "all", "admin_only": True,
    "desc": "（仅管理员）调用已登记 MCP 服务器的某个工具；风险按高处理，正式审批模式下会生成审批单，通过后才执行；"
            "不确定参数先 mcp.tools 看 inputSchema",
    "params": 'how 用 JSON：{"server":"demo","tool":"echo","arguments":{"text":"你好"}}', "run": _run_call,
})
