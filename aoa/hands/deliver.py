"""手：files.publish —— 把生成好的文档/表格/图片发布成对话里的文件卡片（可点击下载）。

- 只能发布允许根目录（hands.files.roots）内的普通文件，且扩展名限文档/表格/图片/压缩包白名单（不发布 .py/.json/.env 等）；
- 单文件 ≤ 20MB；复制进 aoa/uploads/ 生成随机名（公开可下载路径 /uploads/<名>，与聊天附件同一套）；
- 返回的卡片标记 `[file:/uploads/xxx|原名|大小]` 由前端渲染为文件卡：AOA 把该标记原样写进 answer 即可。
"""
import os
import shutil
import uuid

from . import register_action
from .util import HandError, parse_args, pick_any

ALLOW_EXT = {"doc", "docx", "xls", "xlsx", "ppt", "pptx", "pdf", "csv", "txt", "md",
             "zip", "png", "jpg", "jpeg", "gif", "webp", "bmp"}
MAX_BYTES = 20 * 1024 * 1024


def _d(args):
    return parse_args(args) if not isinstance(args, dict) else dict(args)


def _run_publish(ctx, args):
    from . import files as _files
    d = _d(args)
    raw = pick_any(d, "path", "file", "路径", "文件") or ""
    if not str(raw).strip():
        raise HandError('需要 path（要发布成下载卡片的文件路径，例如 "data/outputs/周报.xlsx"）')
    p, _rel = _files._resolve(str(raw))
    if not os.path.isfile(p):
        raise HandError(f"文件不存在：{p}")
    ext = os.path.splitext(p)[1].lower().lstrip(".")
    if ext not in ALLOW_EXT:
        raise HandError(f"该类型文件不允许发布为下载卡片（{ext or '无扩展名'}）；允许：{'/'.join(sorted(ALLOW_EXT))}")
    size = os.path.getsize(p)
    if size <= 0:
        raise HandError("文件是空的，无法发布")
    if size > MAX_BYTES:
        raise HandError(f"文件超过 20MB（{size} 字节），无法发布")
    fname = uuid.uuid4().hex[:12] + "." + ext
    updir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "uploads")
    os.makedirs(updir, exist_ok=True)
    shutil.copyfile(p, os.path.join(updir, fname))
    orig = os.path.basename(p)[:120]
    marker = f"[file:/uploads/{fname}|{orig}|{size}]"
    return (f"已发布为下载卡片（{size} 字节）：{marker}\n"
            "请把这个 [file:...] 标记原样写进你的 answer（不要加反引号或改动），前端会把它显示成可点击下载的文件卡片。")


register_action({
    "id": "files.publish", "label": "把生成的文件发布成下载卡片", "aliases": ["发布文件", "发出来下载", "生成下载卡片", "导出为下载", "文件卡片"],
    "hand": "deliver", "kind": "write", "risk": "low", "min_scope": "self", "admin_only": True,
    "desc": "（仅管理员）把已生成好的文档/表格/PPT/PDF/CSV/图片/压缩包（允许根目录内，≤20MB，扩展名白名单）"
            "发布到对话里成为可下载的文件卡片：返回 [file:/uploads/...|原名|大小] 标记，把它原样放进最终 answer 即可显示。"
            "适合「帮我生成一份 Word/Excel 并给我下载」这类交付。",
    "params": 'how 用 JSON：{"path":"data/outputs/周报.xlsx"}',
    "run": _run_publish,
})
