"""文件在线预览：把 /uploads 里的常见文档转成安全的 HTML / 文本，给前端预览弹窗用。

- 只读，所有文本都先 html.escape 再由本模块拼标签，不透传原始 HTML（防 XSS）；
- 图片 / PDF 由前端直接展示原文件（PDF 走 /api/file?u=... 内联流式输出）；
- 其余不支持的类型返回 unsupported，前端提示下载查看。
"""
import html
import os

MAX_HTML = 140000
MAX_ROWS = 300
MAX_COLS = 30

IMG_EXT = {"png", "jpg", "jpeg", "gif", "webp", "bmp"}
TEXT_EXT = {"txt", "csv", "json", "log", "xml", "yml", "yaml", "ini", "conf", "sql"}
MD_EXT = {"md", "markdown"}


def _ext(name):
    n = str(name or "").lower()
    return n.rsplit(".", 1)[-1] if "." in n else ""


def _esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def _read_text(fp, cap=MAX_HTML):
    with open(fp, "r", encoding="utf-8", errors="replace") as f:
        return f.read(cap)


def _row_html(cells, tag="td"):
    return "<tr>" + "".join(f"<{tag}>{_esc(c)}</{tag}>" for c in cells) + "</tr>"


def _table_html(rows):
    """rows: list[list[str]]；第一行当表头。"""
    if not rows:
        return '<div class="pvnote">（空表）</div>'
    out = ['<div class="pvtablewrap"><table class="pvtable"><thead>', _row_html(rows[0][:MAX_COLS], "th"),
           "</thead><tbody>"]
    for r in rows[1:MAX_ROWS]:
        out.append(_row_html(r[:MAX_COLS]))
    out.append("</tbody></table></div>")
    if len(rows) - 1 > MAX_ROWS:
        out.append(f'<div class="pvnote">仅显示前 {MAX_ROWS} 行，共约 {len(rows) - 1} 行。</div>')
    return "".join(out)


def _docx(fp):
    try:
        import docx  # type: ignore
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "kind": "unsupported", "error": f"缺 python-docx 库：{type(e).__name__}"}
    try:
        d = docx.Document(fp)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "kind": "unsupported", "error": f"docx 打开失败：{type(e).__name__}"}
    out = ['<div class="pvdoc">']
    total = 0

    def push(s):
        nonlocal total
        if total < MAX_HTML:
            out.append(s)
            total += len(s)

    # 按文档顺序遍历段落与表格
    try:
        from docx.oxml.ns import qn  # type: ignore
        body = d.element.body
    except Exception:  # noqa: BLE001
        body = None
    paras = {id(p._p): p for p in d.paragraphs} if body is not None else {}
    tables = {id(t._tbl): t for t in d.tables} if body is not None else {}
    if body is not None:
        for child in body.iterchildren():
            if child.tag == qn("w:p"):
                p = paras.get(id(child))
                if p is None:
                    continue
                txt = (p.text or "").strip()
                if not txt:
                    continue
                style = str((p.style.name if p.style is not None else "") or "")
                if style.lower().startswith("heading") or style.startswith("标题"):
                    push(f'<div class="pvh">{_esc(txt)}</div>')
                else:
                    push(f'<div class="pvp">{_esc(txt)}</div>')
            elif child.tag == qn("w:tbl"):
                tb = tables.get(id(child))
                if tb is None:
                    continue
                rows = [[c.text.strip() for c in row.cells] for row in tb.rows]
                push(_table_html(rows))
    else:
        for p in d.paragraphs:
            if (p.text or "").strip():
                push(f'<div class="pvp">{_esc(p.text.strip())}</div>')
        for tb in d.tables:
            rows = [[c.text.strip() for c in row.cells] for row in tb.rows]
            push(_table_html(rows))
    out.append("</div>")
    return {"ok": True, "kind": "html", "html": "".join(out), "note": ""}


def _xlsx(fp):
    try:
        import openpyxl  # type: ignore
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "kind": "unsupported", "error": f"缺 openpyxl 库：{type(e).__name__}"}
    try:
        wb = openpyxl.load_workbook(fp, read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "kind": "unsupported", "error": f"xlsx 打开失败：{type(e).__name__}"}
    out = ['<div class="pvdoc">']
    try:
        for ws in wb.worksheets[:6]:
            rows = []
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                vals = ["" if v is None else str(v) for v in row]
                while vals and vals[-1] == "":
                    vals.pop()
                if vals:
                    rows.append(vals)
                if i > MAX_ROWS:
                    break
            out.append(f'<div class="pvh">工作表：{_esc(ws.title)}</div>')
            out.append(_table_html(rows))
            if sum(len(x) for x in out) > MAX_HTML:
                break
    finally:
        try:
            wb.close()
        except Exception:  # noqa: BLE001
            pass
    out.append("</div>")
    return {"ok": True, "kind": "html", "html": "".join(out), "note": ""}


def _xls(fp):
    try:
        import xlrd  # type: ignore
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "kind": "unsupported", "error": f"缺 xlrd 库：{type(e).__name__}"}
    try:
        wb = xlrd.open_workbook(fp)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "kind": "unsupported", "error": f"xls 打开失败：{type(e).__name__}"}
    out = ['<div class="pvdoc">']
    for sh in wb.sheets()[:6]:
        rows = []
        for r in range(min(sh.nrows, MAX_ROWS + 1)):
            vals = [str(sh.cell_value(r, c)) for c in range(min(sh.ncols, MAX_COLS))]
            while vals and vals[-1] == "":
                vals.pop()
            if vals:
                rows.append(vals)
        out.append(f'<div class="pvh">工作表：{_esc(sh.name)}</div>')
        out.append(_table_html(rows))
        if sum(len(x) for x in out) > MAX_HTML:
            break
    out.append("</div>")
    return {"ok": True, "kind": "html", "html": "".join(out), "note": ""}


def _pptx(fp):
    try:
        from pptx import Presentation  # type: ignore
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "kind": "unsupported", "error": f"缺 python-pptx 库：{type(e).__name__}"}
    try:
        prs = Presentation(fp)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "kind": "unsupported", "error": f"pptx 打开失败：{type(e).__name__}"}
    out = ['<div class="pvdoc">']
    for i, slide in enumerate(prs.slides[:40], 1):
        out.append(f'<div class="pvh">第 {i} 页</div>')
        for sh in slide.shapes:
            if getattr(sh, "has_text_frame", False) and sh.text_frame is not None:
                for p in sh.text_frame.paragraphs:
                    t = "".join(r.text for r in p.runs).strip()
                    if t:
                        out.append(f'<div class="pvp">{_esc(t)}</div>')
        if sum(len(x) for x in out) > MAX_HTML:
            break
    out.append("</div>")
    return {"ok": True, "kind": "html", "html": "".join(out), "note": ""}


def render(fp, name=None):
    """把本地文件 fp 转成预览结构：{ok, kind, html|text, error, note, size}。"""
    ext = _ext(name or fp)
    try:
        size = os.path.getsize(fp)
    except OSError:
        return {"ok": False, "kind": "unsupported", "error": "文件不存在"}
    base = {"ok": True, "kind": "unsupported", "size": size, "note": ""}
    if ext in IMG_EXT:
        return {**base, "kind": "image"}
    if ext == "pdf":
        return {**base, "kind": "pdf"}
    if ext in MD_EXT:
        return {**base, "kind": "markdown", "text": _read_text(fp)}
    if ext in TEXT_EXT:
        return {**base, "kind": "text", "text": _read_text(fp)}
    if ext == "docx":
        return _docx(fp)
    if ext == "xlsx":
        return _xlsx(fp)
    if ext == "xls":
        return _xls(fp)
    if ext == "pptx":
        return _pptx(fp)
    return {"ok": False, "kind": "unsupported", "size": size,
            "error": f"该类型（{ext or '未知'}）暂不支持在线预览，请下载后查看"}
