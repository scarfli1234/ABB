# -*- coding: utf-8 -*-
"""文档文本抽取（2026-12-24 加）：给 AOA 读本地/挂载资料用，支持 PDF/Word/Excel/PPT/DXF/DWG/文本/压缩包。

- 缺库/损坏不抛异常：返回 {"ok": False/True, "kind", "chars", "text", "note"}，由调用方决定怎么用。
- 纯读：只打开文件读取，不写回原文件。
"""
import os
import re
import zipfile

MAX_CHARS = 60000

TEXT_EXT = {"txt", "md", "csv", "json", "log", "xml", "html", "htm", "ini", "conf", "sql", "yml", "yaml"}
SUPPORTED = {"pdf", "docx", "doc", "xlsx", "xls", "pptx", "ppt", "dxf", "dwg", "zip"} | TEXT_EXT


def ext_of(name):
    n = str(name or "").strip().lower()
    return n.rsplit(".", 1)[-1] if "." in n else ""


def _cap(s, cap):
    s = str(s or "")
    return s[:cap] if cap and len(s) > cap else s


def _pdf(p, cap):
    try:
        import pymupdf as fitz  # noqa: F401
    except Exception:  # noqa: BLE001
        try:
            import fitz  # type: ignore
        except Exception as e:  # noqa: BLE001
            return "", f"缺 pymupdf 库：{type(e).__name__}"
    try:
        doc = fitz.open(p)
    except Exception as e:  # noqa: BLE001
        return "", f"PDF 打开失败：{type(e).__name__}: {str(e)[:60]}"
    try:
        n = doc.page_count
        out = []
        for i in range(min(n, 60)):
            try:
                t = doc[i].get_text() or ""
            except Exception:  # noqa: BLE001
                t = ""
            if t.strip():
                out.append(t)
            if sum(len(x) for x in out) >= cap:
                break
        txt = _cap("\n".join(out), cap)
        note = f"{n} 页"
        if not out:
            note += "；无文本层（疑似扫描件/图片型 PDF，需 OCR 才能读）"
        elif n > 60:
            note += "；仅抽取前 60 页文本"
        return txt, note
    finally:
        try:
            doc.close()
        except Exception:  # noqa: BLE001
            pass


def _docx(p, cap):
    try:
        import docx  # type: ignore
    except Exception as e:  # noqa: BLE001
        return "", f"缺 python-docx 库：{type(e).__name__}"
    try:
        d = docx.Document(p)
        parts = [x.text for x in d.paragraphs if x.text and x.text.strip()]
        for tb in d.tables:
            for row in tb.rows:
                cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return _cap("\n".join(parts), cap), f"段落/表格文本；{len(parts)} 段"
    except Exception as e:  # noqa: BLE001
        return "", f"docx 解析失败：{type(e).__name__}: {str(e)[:60]}"


def _xlsx(p, cap):
    try:
        import openpyxl  # type: ignore
    except Exception as e:  # noqa: BLE001
        return "", f"缺 openpyxl 库：{type(e).__name__}"
    try:
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001
        return "", f"xlsx 打开失败：{type(e).__name__}: {str(e)[:60]}"
    out, sheets = [], []
    try:
        for ws in wb.worksheets[:12]:
            sheets.append(ws.title)
            out.append(f"## sheet: {ws.title}")
            nrow = 0
            for row in ws.iter_rows(values_only=True):
                vals = ["" if v is None else str(v).strip() for v in row]
                while vals and vals[-1] == "":
                    vals.pop()
                if any(vals):
                    out.append(" | ".join(vals))
                    nrow += 1
                if nrow >= 300 or sum(len(x) for x in out) >= cap:
                    break
            if sum(len(x) for x in out) >= cap:
                break
        return _cap("\n".join(out), cap), f"sheets={','.join(sheets)}"
    finally:
        try:
            wb.close()
        except Exception:  # noqa: BLE001
            pass


def _xls(p, cap):
    try:
        import xlrd  # type: ignore
    except Exception as e:  # noqa: BLE001
        return "", f"缺 xlrd 库：{type(e).__name__}"
    try:
        wb = xlrd.open_workbook(p)
        out = []
        for sh in wb.sheets()[:12]:
            out.append(f"## sheet: {sh.name}")
            for r in range(min(sh.nrows, 300)):
                vals = [str(sh.cell_value(r, c)).strip() for c in range(sh.ncols)]
                while vals and vals[-1] == "":
                    vals.pop()
                if any(vals):
                    out.append(" | ".join(vals))
                if sum(len(x) for x in out) >= cap:
                    break
        return _cap("\n".join(out), cap), f"{len(wb.sheets())} sheets"
    except Exception as e:  # noqa: BLE001
        return "", f"xls 解析失败：{type(e).__name__}: {str(e)[:60]}"


def _pptx(p, cap):
    try:
        from pptx import Presentation  # type: ignore
    except Exception as e:  # noqa: BLE001
        return "", f"缺 python-pptx 库：{type(e).__name__}"
    try:
        prs = Presentation(p)
        out = []
        for i, slide in enumerate(prs.slides[:80], 1):
            texts = []
            for sh in slide.shapes:
                if getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip():
                    texts.append(sh.text_frame.text.strip())
                if getattr(sh, "has_table", False):
                    for row in sh.table.rows:
                        cells = [c.text.strip() for c in row.cells if c.text.strip()]
                        if cells:
                            texts.append(" | ".join(cells))
            if texts:
                out.append(f"## slide {i}\n" + "\n".join(texts))
            if sum(len(x) for x in out) >= cap:
                break
        return _cap("\n".join(out), cap), f"{len(prs.slides)} 页幻灯片"
    except Exception as e:  # noqa: BLE001
        return "", f"pptx 解析失败：{type(e).__name__}: {str(e)[:60]}"


def _dxf(p, cap):
    try:
        import ezdxf  # type: ignore
    except Exception as e:  # noqa: BLE001
        return "", f"缺 ezdxf 库：{type(e).__name__}"
    try:
        doc = ezdxf.readfile(p)
        out = []
        for e in doc.modelspace():
            t = e.dxftype()
            if t == "TEXT":
                out.append(str(e.dxf.text))
            elif t == "MTEXT":
                out.append(str(e.text))
            elif t == "INSERT" and getattr(e.dxf, "name", ""):
                out.append(f"[块:{e.dxf.name}]")
            if sum(len(x) for x in out) >= cap:
                break
        return _cap("\n".join(out), cap), f"DXF 文本实体；layers={len(list(doc.layers))}"
    except Exception as e:  # noqa: BLE001
        return "", f"dxf 解析失败：{type(e).__name__}: {str(e)[:60]}"


def _dwg(p, cap):
    """DWG 二进制：优先 LibreDWG/ODA 命令；没有则尽力抽可读文本（UTF-16LE/GBK/ASCII 串），并如实提示。"""
    import shutil
    import subprocess
    for cmd in (["dwg2dxf", "-o", "-", p], ["dwgread", "-O", "JSON", "-o", "-", p]):
        exe = shutil.which(cmd[0])
        if exe:
            try:
                r = subprocess.run([exe] + cmd[1:], capture_output=True, timeout=60)
                txt = (r.stdout or b"").decode("utf-8", "replace")
                if txt.strip():
                    return _cap(txt, cap), f"用 {cmd[0]} 转换读取（原始输出）"
            except Exception:  # noqa: BLE001
                pass
    try:
        raw = open(p, "rb").read(8 * 1024 * 1024)
    except Exception as e:  # noqa: BLE001
        return "", f"DWG 读取失败：{type(e).__name__}"
    strs = []
    for enc in ("utf-16le", "gbk", "latin1"):
        try:
            s = raw.decode(enc, "ignore")
        except Exception:  # noqa: BLE001
            continue
        for m in re.findall(r"[\u4e00-\u9fffA-Za-z0-9][\u4e00-\u9fffA-Za-z0-9 _\-./()（）#]{3,60}", s):
            strs.append(m.strip())
    seen, uniq = set(), []
    for x in strs:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
        if len(uniq) >= 400:
            break
    note = ("DWG 二进制（未安装 LibreDWG/ODA 转换器）：仅尽力抽取可读字符串，可能不含全部图框/标注文字；"
            "如需准确读图可导出 PDF/DXF 再读")
    return _cap("\n".join(uniq), cap), note


def _zip(p, cap):
    try:
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            out = [f"压缩包内 {len(names)} 项："] + names[:200]
            return _cap("\n".join(out), cap), "仅列文件清单（不解压）"
    except Exception as e:  # noqa: BLE001
        return "", f"zip 解析失败：{type(e).__name__}"


def _text(p, cap):
    raw = open(p, "rb").read(min(os.path.getsize(p), max(cap * 4, 65536)))
    for enc in ("utf-8-sig", "utf-8", "gbk", "utf-16", "latin1"):
        try:
            return _cap(raw.decode(enc), cap), ""
        except Exception:  # noqa: BLE001
            continue
    return _cap(raw.decode("utf-8", "replace"), cap), ""


def extract(path, name=None, max_chars=MAX_CHARS):
    """抽取文档文本。返回 {"ok":bool,"kind":ext,"chars":n,"text":str,"note":str}。"""
    name = name or os.path.basename(path)
    ext = ext_of(name) or ext_of(path)
    if not os.path.isfile(path):
        return {"ok": False, "kind": ext, "chars": 0, "text": "", "note": "文件不存在"}
    try:
        if ext == "pdf":
            txt, note = _pdf(path, max_chars)
        elif ext == "docx":
            txt, note = _docx(path, max_chars)
        elif ext == "xlsx":
            txt, note = _xlsx(path, max_chars)
        elif ext == "xls":
            txt, note = _xls(path, max_chars)
        elif ext == "pptx":
            txt, note = _pptx(path, max_chars)
        elif ext == "dxf":
            txt, note = _dxf(path, max_chars)
        elif ext == "dwg":
            txt, note = _dwg(path, max_chars)
        elif ext in TEXT_EXT:
            txt, note = _text(path, max_chars)
        elif ext == "zip":
            txt, note = _zip(path, max_chars)
        elif ext in ("doc", "ppt"):
            # 旧二进制 Office：无解析库时退回可打印字符
            try:
                raw = open(path, "rb").read(4 * 1024 * 1024).decode("latin1", "ignore")
                frags = re.findall(r"[\u4e00-\u9fffA-Za-z0-9][\u4e00-\u9fffA-Za-z0-9 ，。；：、（）()%.-]{3,80}", raw)
                txt, note = _cap("\n".join(dict.fromkeys(frags)), max_chars), f"旧版 .{ext} 二进制，仅尽力抽取文本"
            except Exception as e:  # noqa: BLE001
                txt, note = "", f".{ext} 读取失败：{type(e).__name__}"
        else:
            return {"ok": False, "kind": ext or "?", "chars": 0, "text": "", "note": f"不支持的格式 .{ext}"}
        return {"ok": bool(txt.strip()), "kind": ext, "chars": len(txt), "text": txt, "note": note}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "kind": ext, "chars": 0, "text": "", "note": f"抽取异常：{type(e).__name__}: {str(e)[:80]}"}
