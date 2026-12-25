"""手：定位界面文字（text.find）—— 给「改界面文字/翻译界面」这类任务一个定位器。

不是给「一键全改」的大权限，是给「找得到」的能力：
- 在代码里找出**给人看的文字**（引号/模板里的中文字符串），按 文件:行号:文字 列出；
- 可选 pattern 只找命中的那些；
- 它自己判断哪些要改、改成什么，再走 files.edit 精确改（files.edit 一次只改一处/小块）。

中文和英文能区分搜索：用正则 [\u4e00-\u9fff] 就能定位中文；想找英文串就给 pattern。
"""
import os
import re

from .. import config
from . import register_action
from .util import HandError, clip, parse_args, pick_any

# 中文字符（含常见中文标点）
_CN = re.compile(r"[\u4e00-\u9fff]")
# 引号里的字符串（单引号 / 双引号 / 反引号 / 模板字符串），取一段
_STR = re.compile(r"""(['"`])((?:\\.|(?!\1).){1,300}?)\1""")
_BINARY = {".pyc", ".pyo", ".so", ".o", ".a", ".jpg", ".png", ".gif", ".ico", ".woff", ".woff2",
           ".ttf", ".eot", ".mp3", ".mp4", ".zip", ".tar", ".gz", ".db", ".sqlite"}
_SKIP_DIRS = {"snapshots", "data", "memory", "__pycache__", ".git", "node_modules", ".venv",
              "uploads", "docs", "versions", "logs", "tmp", "backup", "backups", "data_bak_20261225"}


def _run_find(ctx, args):
    d = parse_args(args) if not isinstance(args, dict) else dict(args)
    pat = str(pick_any(d, "pattern", "q", "query", "关键词", "模式") or "").strip()
    raw = str(pick_any(d, "path", "dir", "目录", "路径") or "").strip()
    try:
        limit = int(float(str(pick_any(d, "limit", "max", "条数") or 60)))
    except Exception:  # noqa: BLE001
        limit = 60
    limit = max(1, min(200, limit))
    try:
        offset = int(float(str(pick_any(d, "offset", "跳过", "起始") or 0)))
    except Exception:  # noqa: BLE001
        offset = 0
    offset = max(0, offset)
    # 只找“界面文字”：带引号的中文字符串
    out = []
    try:
        from . import files as _files
        if raw:
            tgt, _rel = _files._resolve(raw)
        else:
            tgt, _rel = _files._resolve("")
        base = _files._roots()[0]
    except Exception as e:  # noqa: BLE001
        raise HandError(f"路径解析失败：{e}") from None
    if os.path.isfile(tgt):
        base = os.path.dirname(tgt)
    cand = []
    if os.path.isfile(tgt):
        cand = [tgt]
    else:
        for dp, dn, fn in os.walk(tgt):
            dn[:] = [x for x in dn if x not in _SKIP_DIRS]
            for x in fn:
                if os.path.splitext(x)[1].lower() in _BINARY:
                    continue
                if x.endswith((".py", ".js", ".html", ".htm", ".css", ".json", ".md", ".txt")):
                    cand.append(os.path.join(dp, x))
    out = []
    for fp in sorted(cand):
        try:
            if os.path.getsize(fp) > 800_000:
                continue
            text = open(fp, "r", encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        rel = os.path.relpath(fp, base).replace(os.sep, "/")
        for i, line in enumerate(text.splitlines(), 1):
            for m in _STR.finditer(line):
                s = m.group(2)
                if not _CN.search(s):
                    continue
                if pat and not re.search(pat, s, re.I):
                    continue
                out.append(f"{rel}:{i}: {s[:120]}")
    total = len(out)
    if total == 0:
        return "没有找到带中文的界面文字" + (f"（pattern={pat}）" if pat else "") + "。"
    page = out[offset:offset + limit]
    if not page:
        return (f"共找到 {total} 条界面文字，但 offset={offset} 已超出范围。"
                f"把 offset 调小（范围 0 ~ {max(0, total - 1)}），或换 path/pattern 缩小范围。")
    end = offset + len(page)
    head = (f"共找到 {total} 条界面文字" + (f"（pattern={pat}）" if pat else "")
            + f"；本次返回第 {offset + 1}-{end} 条" + ("（已分页，后面还有）" if end < total else "（这是全部）")
            + "：\n")
    tail = ""
    if end < total:
        tail = (f"\n…还有 {total - end} 条未返回。继续拿用：text.find "
                f"{{\"path\":\"{raw or ''}\""
                + (f",\"pattern\":\"{pat}\"" if pat else "")
                + f",\"offset\":{end},\"limit\":{limit}}}")
    body = head + "\n".join(page) + tail
    if len(body) > 6000:
        body = body[:6000] + (f"\n…（本次输出还被 6000 字上限截断：共 {total} 条，已返回 {len(page)} 条；"
                              f"把 limit 调小或用 pattern 缩小范围再取。）")
    return body


register_action({
    "id": "text.find", "label": "定位界面文字（找出代码里给人看的文字）", "aliases": ["找界面文字", "界面文字在哪", "找中文", "定位文字", "text.find"],
    "hand": "textfind", "kind": "read", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）在代码/页面里找出「给人看的文字」：引号/模板里的中文字符串，按 文件:行号:文字 列出。"
            "用于「改界面文字/翻译界面」这类任务：先 text.find 定位，再自己判断哪些要改，用 files.edit 精确改。"
            "可给 path 限定文件、给 pattern 只找命中的（比如某个词）。",
    "params": 'how 用 JSON：{"path":"aoa/ui.py"} 或 {"pattern":"当前页面","path":"aoa/ui.py"}（都可空）',
    "run": _run_find,
})
