"""手：更新检查（update.check）——去仓库读 updates.md，看有什么新能力，问用户要不要。"""
from .. import updates
from . import register_action
from .util import clip


def _run_check(ctx, args):
    r = updates.check(force=True)
    if not r.get("ok"):
        return f"读取更新源失败：{r.get('error')}"
    items = r.get("new") or []
    if not items:
        return "目前没有新能力（更新源里没有新条目）。"
    lines = ["发现新的能力（来源：仓库 updates.md）："]
    for it in items:
        lines.append(f"- {it['text']}" + (f"（{it['date']}）" if it.get("date") else ""))
    lines.append("要不要我帮你加上？说一声就行。")
    return clip("\n".join(lines), 3000)


register_action({
    "id": "update.check", "label": "查更新（仓库里加了什么新能力）", "aliases": ["检查更新", "看更新", "有什么新能力", "更新了吗"],
    "hand": "updates", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "去仓库读 updates.md，看有没有新的能力；有就列出来并问用户要不要加（只读；加不加由用户定）",
    "params": "无需参数", "run": _run_check,
})
