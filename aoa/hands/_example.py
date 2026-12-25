"""手插件示例（_example.py）——照抄这个文件就能给核心加一个新能力。

约定（详见 README「扩展：给核心接新能力」）：
- 每个 .py 放一个或多个 register_action({...})，重启服务后自动被发现（hands/_discover）；
- 文件名不要以 _ 开头（以 _ 开头不会被自动发现，本文件只作模板）；
- kind: "read"（只查不改）或 "write"（会改状态）；risk: low / medium / high；
- external=True + kind="read"：外部系统连接器——注册阶段硬拦截写动作，不能改外部系统；
- 凭证从环境变量/config.datasources 读，绝不写进 desc/prompt；
- run(ctx, args) 返回一段文本（会回给模型/用户），失败抛 HandError，不要崩流程。

这个示例动作只在部署根目录内列出一个子目录里的条目数，不联网、不写任何东西。
"""
import os
import re

from .. import config
from . import register_action
from .util import HandError, parse_args, pick_any


def _root():
    roots = config.get("hands.files.roots") or [os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))]
    return str(roots[0])


def _run_count(ctx, args):
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    sub = str(pick_any(d, "sub", "dir", "目录") or "").strip()
    if re.search(r"(^|[\\/])\.\.([\\/]|$)", sub) or sub.startswith(("/", "\\")):
        raise HandError("只允许部署根目录内的相对子目录，不能越界")
    target = os.path.join(_root(), sub) if sub else _root()
    if not os.path.isdir(target):
        raise HandError(f"目录不存在：{sub or '（根目录）'}")
    n = sum(1 for _ in os.scandir(target))
    return f"{sub or '根目录'} 下共有 {n} 个条目（只读演示，count={n}）"


register_action({
    "id": "example.count", "label": "示例：列目录条目数", "aliases": ["示例动作", "example_count"],
    "hand": "_example", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "（示例）统计部署根目录内某个相对子目录的条目数；只读、不越界，用来演示如何注册一个新动作",
    "params": 'how 用 JSON：{"sub":"aoa"}（sub 可空=根目录）',
    "run": _run_count,
})
