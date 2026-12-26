"""HTTP 门面：三页面 UI + JSON API + SSE 对话（流式展示有界自主循环的每一步）。"""
import json
import mimetypes
import os
import re
import sys
import time
import traceback
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import auth, background, cancel, chats, config, conv, core, federation, feedback, grouppage, hands, healer, health, limits, memory, mytools, notices, pclink, prefs, preview, rbac, reminders, rescue, restart, setup, signals, store, tickets, ui

ALLOWED_ASSETS = {"logo_w.png", "logo_b.png", "favicon.ico", "MiSans-Regular.ttf", "MiSans-Medium.ttf",
                  "icon-192.png", "icon-512.png"}
COOKIE = "aoa_token"

STARTED_AT = time.strftime("%Y-%m-%d %H:%M:%S")


def _assets_dir():
    d = config.pdir("assets_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
    return d


def _log_last_error(path, e):
    """把最近一次未捕获异常写到 data/selfcheck/last_error.json（healer 靠它定位坏模块）。"""
    try:
        import traceback as _tb
        data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "selfcheck")
        os.makedirs(data_dir, exist_ok=True)
        with open(os.path.join(data_dir, "last_error.json"), "w", encoding="utf-8") as f:
            json.dump({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "path": path,
                       "error": f"{type(e).__name__}: {e}",
                       "traceback": _tb.format_exc()[-4000:]}, f, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        pass


def _default_page(user):
    return "personal"


def _trace_of(result):
    """裁给前端留存的精简轨迹（避免 messages 表膨胀）。"""
    return {
        "need": result.get("need"),
        "judgement": result.get("judgement"),
        "reads": result.get("reads") or [],
        "lesson": result.get("lesson") or "",
        "todo": result.get("todo") or "",
        "elapsed": result.get("elapsed"),
        "rounds": result.get("rounds") or 1,
        "stop_reason": result.get("stop_reason") or "",
        "model": result.get("model"),
        "steps": result.get("steps") or [],
        "flow": result.get("flow") or [],
        "choices": result.get("choices") or [],
        "ask": result.get("ask") or None,
        "changes": [
            {
                "what": c.get("what"), "label": c.get("label"), "kind": c.get("kind"), "risk": c.get("risk"),
                "preset_risk": c.get("preset_risk"), "mode": c.get("mode"), "status": c.get("status"),
                "ticket": c.get("ticket"), "error": c.get("error"), "escalated": c.get("escalated"),
                "downgrade_blocked": c.get("downgrade_blocked"),
                "preview": (c.get("preview") or "")[:500],
                "output": (c.get("output") or "")[:600],
            }
            for c in (result.get("changes") or [])
        ],
    }


def _llm_payload():
    """当前模型 + 已存档案（profiles）列表，给前端“选择/切换模型”用。"""
    o = config.get("llm.openai") or {}
    profs = []
    for name, v in (config.get("llm.profiles") or {}).items():
        if not isinstance(v, dict) or str(name).startswith("_"):
            continue
        profs.append({"name": name, "model": str(v.get("model") or ""),
                      "base": str(v.get("base") or ""),
                      "model_label": str(v.get("model_label") or ""),
                      "context_window": int(v.get("context_window") or 0),
                      "max_output_tokens": int(v.get("max_output_tokens") or 0),
                      "active": (str(v.get("base") or "") == str(o.get("base") or "")
                                 and str(v.get("model") or "") == str(o.get("model") or "")
                                 and str(v.get("model_label") or "") == str(o.get("model_label") or ""))})
    return {"base": str(o.get("base") or ""), "model": str(o.get("model") or ""),
            "model_label": str(o.get("model_label") or ""),
            "context_window": int(o.get("context_window") or 0),
            "max_output_tokens": int(o.get("max_output_tokens") or 0),
            "has_key": bool(o.get("key")), "profiles": profs}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "ABB/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s - %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), self.address_string(), fmt % args))

    # ---------------------------------------------------------------- helpers
    def _send(self, code, ctype, body, headers=None):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError):
            pass

    def _not_found(self):
        self._send(404, "text/plain; charset=utf-8", "not found")

    def _json(self, obj, code=200, headers=None):
        self._send(code, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False), headers)

    def _body(self, max_bytes=2_000_000):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > max_bytes:
            return {}
        raw = self.rfile.read(n)
        try:
            v = json.loads(raw.decode("utf-8", "replace"))
            return v if isinstance(v, dict) else {}
        except Exception:  # noqa: BLE001
            return {}

    def _cookie_token(self):
        raw = self.headers.get("Cookie") or ""
        try:
            c = SimpleCookie()
            c.load(raw)
            if COOKIE in c:
                return c[COOKIE].value
        except Exception:  # noqa: BLE001
            pass
        for part in raw.split(";"):
            if "=" in part and part.split("=", 1)[0].strip() == COOKIE:
                return part.split("=", 1)[1].strip()
        return ""

    def _user(self):
        return auth.verify_token(self._cookie_token())

    def _require(self):
        if not setup.is_initialized():
            self._json({"ok": False, "message": "尚未完成首次配置：请先打开首页完成配置向导"}, 403)
            return None
        u = self._user()
        if not u:
            self._json({"ok": False, "message": "未登录或会话已过期"}, 401)
            return None
        return u

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        try:
            self._do_get()
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            try:
                self._json({"ok": False, "message": f"服务端错误：{e}"}, 500)
            except Exception:  # noqa: BLE001
                pass

    def _do_get(self):
        sp = urlsplit(self.path)
        path = sp.path or "/"
        qs = parse_qs(sp.query or "")

        # ---- public paths (no auth required) ----
        # 恢复控制台（逃生舱）：固定路由，独立于 ui.py / page_configs / grpapps，主界面坏掉也能打开
        if path in ("/rescue", "/rescue/"):
            self._send(200, "text/html; charset=utf-8", rescue.RESCUE_HTML.encode("utf-8"),
                       {"Cache-Control": "no-store"})
            return
        if path.startswith("/uploads/"):
            fname = path[len("/uploads/"):]
            if "/" in fname or ".." in fname:
                self._not_found()
                return
            fp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads", fname)
            if not os.path.isfile(fp):
                self._not_found()
                return
            ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
            hdr = {"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"}
            if not fname.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")):
                ctype = "application/octet-stream"
                hdr["Content-Disposition"] = 'attachment; filename="%s"' % fname
            with open(fp, "rb") as f:
                data = f.read()
            self._send(200, ctype, data, hdr)
            return
        if path.startswith("/grpapp/"):
            # 群页签自研工具页（AOA 自己托管的 HTML，如 /grpapp/attendance）
            name = path[len("/grpapp/"):].strip("/")
            if name.endswith(".html"):
                name = name[:-5]
            if not re.match(r"^[A-Za-z0-9_-]{1,40}$", name):
                self._not_found()
                return
            fp = os.path.join(_assets_dir(), "grpapps", name + ".html")
            if not os.path.isfile(fp):
                self._not_found()
                return
            with open(fp, "rb") as f:
                data = f.read()
            self._send(200, "text/html; charset=utf-8", data, {"Cache-Control": "no-cache"})
            return
        if path.startswith("/assets/"):
            name = path[len("/assets/"):]
            if name not in ALLOWED_ASSETS:
                self._not_found()
                return
            fp = os.path.join(_assets_dir(), name)
            if not os.path.isfile(fp):
                self._not_found()
                return
            ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
            if name.endswith(".ttf"):
                ctype = "font/ttf"
            with open(fp, "rb") as f:
                data = f.read()
            self._send(200, ctype, data, {"Cache-Control": "public, max-age=86400"})
            return
        if path in ("/manifest.webmanifest", "/manifest.json"):
            man = {
                "name": "ABB", "short_name": "ABB",
                "description": "常驻服务器、可自主多轮干活的通用 AI 工作助手",
                "start_url": "/", "scope": "/", "display": "standalone",
                "background_color": "#f0f8f9", "theme_color": "#3496b3", "lang": "zh-CN",
                "icons": [
                    {"src": "/assets/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                    {"src": "/assets/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
                ],
            }
            self._send(200, "application/manifest+json; charset=utf-8",
                       json.dumps(man, ensure_ascii=False).encode("utf-8"),
                       {"Cache-Control": "public, max-age=3600"})
            return
        if path == "/api/setup/status":
            if setup.is_initialized():
                self._json({"ok": True, "initialized": True, "title": setup.status().get("title")})
            else:
                d = config.get("llm.openai") or {}
                self._json({"ok": True, "initialized": False, "title": setup.status().get("title"),
                            "defaults": {"base": d.get("base") or "", "model": d.get("model") or ""}})
            return
        # ---- end public paths ----

        if path in ("/", "/index.html"):
            if not setup.is_initialized():
                self._send(200, "text/html; charset=utf-8", ui.SETUP_HTML)
                return
            try:
                from . import hotreload as _hr
                _hr.bump_ui_sha()
            except Exception:  # noqa: BLE001
                pass
            self._send(200, "text/html; charset=utf-8", ui.HTML)
            return
        if path.startswith("/assets/"):
            name = path[len("/assets/"):]
            if name not in ALLOWED_ASSETS:
                self._not_found()
                return
            fp = os.path.join(_assets_dir(), name)
            if not os.path.isfile(fp):
                self._not_found()
                return
            ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
            if name.endswith(".ttf"):
                ctype = "font/ttf"
            with open(fp, "rb") as f:
                data = f.read()
            self._send(200, ctype, data, {"Cache-Control": "public, max-age=86400"})
            return
        if path.startswith("/uploads/"):
            fname = path[len("/uploads/"):]
            if "/" in fname or ".." in fname:
                self._not_found()
                return
            fp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads", fname)
            if not os.path.isfile(fp):
                self._not_found()
                return
            ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
            with open(fp, "rb") as f:
                data = f.read()
            self._send(200, ctype, data, {"Cache-Control": "public, max-age=86400"})
            return

        if path == "/favicon.ico":
            self.send_response(302)
            self.send_header("Location", "/assets/favicon.ico")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if path == "/api/pc/files":
            u = self._user()
            if not u:
                self._json({"ok": False, "message": "请先登录"}, 401)
                return
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可浏览宿主机文件"}, 403)
                return
            from .hands import files as _files
            rawp = (qs.get("path") or [""])[0].strip()
            q = (qs.get("q") or [""])[0].strip()
            try:
                base, rel = _files._resolve(rawp)
                if os.path.isfile(base):
                    base = os.path.dirname(base)
                items = []
                limit = 200
                if q:
                    import fnmatch
                    for root, dirs, fs in os.walk(base):
                        dirs[:] = [d for d in dirs if d not in _files._SKIP_DIRS and not d.startswith(".")]
                        for f in fs:
                            if fnmatch.fnmatch(f.lower(), ("*" + q.lower() + "*")):
                                fp = os.path.join(root, f)
                                try:
                                    st = os.stat(fp)
                                    items.append({"name": f, "path": fp, "dir": False, "size": st.st_size,
                                                  "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))})
                                except Exception:  # noqa: BLE001
                                    pass
                            if len(items) >= limit:
                                break
                        if len(items) >= limit:
                            break
                else:
                    for n in sorted(os.listdir(base)):
                        if n in _files._SKIP_DIRS or n.startswith("."):
                            continue
                        fp = os.path.join(base, n)
                        try:
                            st = os.stat(fp)
                            items.append({"name": n, "path": fp, "dir": os.path.isdir(fp), "size": st.st_size if not os.path.isdir(fp) else 0,
                                          "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))})
                        except Exception:  # noqa: BLE001
                            continue
                        if len(items) >= limit:
                            break
                    items.sort(key=lambda x: (not x["dir"], x["name"].lower()))
                self._json({"ok": True, "path": base, "items": items})
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": str(e)[:200]}, 400)
            return
        if path == "/api/self/status":
            u = self._user()
            if not u:
                self._json({"ok": False, "message": "请先登录"}, 401)
                return
            try:
                from .hands import status_collect as _st
                self._json({"ok": True, "status": _st.collect()})
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": f"采集失败：{e}"}, 500)
            return
        if path == "/api/ui/mobile_status":
            from . import mobilefit as _mf
            name = str(qs.get("name", [""])[0] or "").strip()
            self._json({"ok": True, "status": _mf.status(name)})
            return

        if path == "/api/live":
            try:
                from . import hotreload as _hr
                _hr.refresh_if_needed()
            except Exception:  # noqa: BLE001
                pass
            u = self._user()
            if not u:
                self._json({"ok": False, "message": "请先登录"}, 401)
                return
            try:
                from . import hotreload as _hr
                st = _hr.rev()
                self._json({"ok": True, "rev": st.get("rev"), "ts": st.get("ts"),
                            "ui_sha": st.get("ui_sha"), "last": st.get("last") or []})
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": str(e)}, 500)
            return
        if path == "/api/self/health":
            u = self._user()
            if not u:
                self._json({"ok": False, "message": "请先登录"}, 401)
                return
            self._json({"ok": True, "health": health.snapshot()})
            return
        if path == "/api/health":
            try:
                _self_h = health.snapshot()
            except Exception as e:  # noqa: BLE001
                _self_h = {"ok": False, "problems": [f"自我体检异常：{e}"]}
            self._json({
                "ok": True, "service": "aoa", "title": config.get("server.title"),
                "started": STARTED_AT,
                "llm": {"provider": config.get("llm.provider"), "model": config.get("llm.openai.model") if (config.get("llm.provider") or "") == "openai" else config.get("llm.ollama.model")},
                "write_execute_enabled": bool(config.get("hands.write_execute_enabled", False)),
                "tickets_pending": len([t for t in _all_pending()]),
                "config_warnings": config.check()[:5],
                "self": {"ok": bool(_self_h.get("ok")), "problems": (_self_h.get("problems") or [])[:5],
                         "modules_loaded": _self_h.get("modules_loaded"),
                         "module_load_errors": (_self_h.get("module_load_errors") or [])[:5],
                         "missing_actions": (_self_h.get("missing_actions") or [])[:5]},
            })
            return

        if path == "/api/me":
            u = self._require()
            if not u:
                return
            d = rbac.describe(u)
            self._json({"ok": True, "username": u.get("username"), "name": u.get("name"), "dept": u.get("dept"),
                        "job": u.get("job"), "scope": u.get("scope"), "personId": u.get("personId"),
                        "scope_desc": {"label": d["label"], "reason": d["reason"], "scope": d["scope"]},
                        "pages": d["pages"], "page_policy": d["page_policy"], "default_page": _default_page(u),
                        "llm": _llm_payload(),
                        "features": {"group_chat": bool(config.get("features.group_chat", False)),
                                     "governance": bool(config.get("features.governance", False)),
                                     "tickets": bool(config.get("features.tickets", False)),
                                     "dept_company_pages": bool(config.get("features.dept_company_pages", False)),
                                     "multi_model": bool(config.get("features.multi_model", False)),
                                     "federation": bool(config.get("features.federation", False)),
                                     "skill_names": dict(config.get("features.skill_names") or {}),
                                     "pc_link": bool(config.get("features.pc_link", False))}})
            return


        if path == "/api/rescue/info":
            u = self._require()
            if not u:
                return
            self._json(rescue.rescue_info(u))
            return

        u = self._require()
        if not u:
            return
        page = (qs.get("page") or ["personal"])[0]
        if page not in rbac.PAGES:
            page = "personal"

        if path == "/api/presence/list":
            self._json({"ok": True, **pclink.presence_list(u.get("username"))})
            return
        if path == "/api/pc/tasks":
            self._json({"ok": True, "tasks": pclink.tasks_list(u.get("username"), 20)})
            return
        if path == "/api/pc/agents":
            self._json({"ok": True, "agents": pclink.agents_list(u.get("username")),
                        "actions": list(pclink.ALLOWED_ACTIONS), "read_actions": list(pclink.READ_ACTIONS),
                        "write_actions": list(pclink.WRITE_ACTIONS)})
            return

        if path == "/api/signals":
            self._json({"ok": True, "open": store.signals_open()})
            return

        if path == "/api/page":
            if not rbac.can_page(u, page):
                self._json({"ok": False, "message": "无权访问该页面"}, 403)
                return
            try:
                from .hands import pages as pagehand
                st = pagehand.page_state(u, page)
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": f"读取页面配置失败：{e}"}, 500)
                return
            scope = u.get("scope", "self")
            can_edit = True if page == "personal" else (page == "dept" and scope in ("dept", "all")) or (page == "company" and scope == "all")
            try:
                from . import hotreload as _hr
                _rev = _hr.rev()
            except Exception:  # noqa: BLE001
                _rev = {"rev": 1, "ui_sha": ""}
            self._json({"ok": True, **st, "can_edit": bool(can_edit),
                        "hot_rev": _rev.get("rev"), "hot_ui_sha": _rev.get("ui_sha"),
                        "company_requires_approval": bool(config.get("approval.company_requires_approval", True))})
            return

        if path == "/api/updates":
            try:
                from . import updates as _upd
                r = _upd.check(force=True)
                self._json({"ok": True, **r})
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": str(e)}, 500)
            return

        if path == "/api/habit":
            # 该用户的习惯记录 + 后台自省建议（只读）
            uname = str(u.get("username") or "")
            from .hands import habit as _habit
            from . import habit_review as _hr
            self._json({"ok": True, "habit": _habit.get_habit(uname),
                        "review": _hr.latest(uname) or {}})
            return

        if path == "/api/page/versions":
            # 页面版本列表（给"新旧版本切换"按钮用）：只读，当前用户可看自己的页面
            if not rbac.can_page(u, page):
                self._json({"ok": False, "message": "无权访问该页面"}, 403)
                return
            from .hands import pages as pagehand
            try:
                _page, owner, _cfg, cur_rev = pagehand._ctx_load({"user": u, "scope": u.get("scope"), "page": page})
                rows = store.page_revs(_page, owner, 20)
                out = [{"rev": r["rev"], "ts": r["ts"], "actor": r.get("actor_name") or r.get("actor") or "",
                        "summary": r.get("summary") or "", "current": r["rev"] == cur_rev} for r in rows]
                self._json({"ok": True, "page": _page, "current_rev": cur_rev, "versions": out})
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": f"读取版本失败：{e}"}, 500)
            return

        if path == "/api/discussions":
            from . import multimodel
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可看多模型讨论"}, 403)
                return
            did = str((qs.get("id") or [""])[0]).strip()
            if did:
                d = multimodel.get_discussion(did)
                self._json({"ok": bool(d), "discussion": d})
            else:
                self._json({"ok": True, "discussions": multimodel.list_discussions(), "status": multimodel.status()})
            return

        if path == "/api/llm":
            self._json({"ok": True, "llm": _llm_payload()})
            return

        if path == "/api/federation/status":
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可看联邦状态"}, 403)
                return
            self._json({"ok": True, **federation.status()})
            return

        if path == "/api/tickets":
            if not rbac.can_page(u, page):
                self._json({"ok": False, "message": "无权访问该页面"}, 403)
                return
            ts = [tickets.enrich(t, u) for t in store.ticket_list(u, page)]
            self._json({"ok": True, "tickets": ts})
            return

        if path == "/api/memory":
            # 记忆是 AOA 的内部工作底稿：仅管理员（scope=all）可读，普通员工 403
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "无权访问"}, 403)
                return
            fname = (qs.get("file") or [""])[0]
            if fname:
                if not memory.valid_name(fname):
                    self._json({"ok": False, "message": "不允许读取该文件（前缀白名单外）"}, 400)
                    return
                try:
                    p = memory.path_of(fname)
                except ValueError as e:
                    self._json({"ok": False, "message": str(e)}, 400)
                    return
                if not os.path.isfile(p):
                    self._json({"ok": False, "message": "文件不存在"}, 404)
                    return
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()
                title = ""
                for line in content.splitlines():
                    if line.startswith("#"):
                        title = line.lstrip("#").strip()
                        break
                self._json({"ok": True, "name": fname, "title": title or fname, "content": content})
                return
            idx = memory.index()
            self._json({"ok": True, "files": idx.get("files", []), "updated": idx.get("updated")})
            return

        if path == "/api/audit":
            if not rbac.can_page(u, page):
                self._json({"ok": False, "message": "无权访问该页面"}, 403)
                return
            try:
                limit = int((qs.get("limit") or ["80"])[0])
            except ValueError:
                limit = 80
            self._json({"ok": True, "audit": store.audit_list(u, page, limit)})
            return

        if path == "/api/history":
            if page not in rbac.PAGES:
                page = "personal"
            uname = u.get("username", "")
            cid = (qs.get("chat_id") or [""])[0].strip()
            ch = chats.get(uname, cid) if cid else None
            if ch and ch.get("page") != page:
                ch = None
            if not ch and not cid:
                _l = chats.list_chats(uname, page, 1)
                ch = _l[0] if _l else None
            if not ch:
                self._json({"ok": True, "chat_id": "", "title": "", "messages": []})
                return
            ms = chats.messages(uname, ch["id"], 60)
            msgs = []
            for m in ms:
                item = {"role": m["role"], "content": m["content"], "ts": m["ts"], "meta": m.get("meta") or {}}
                _ch = (item["meta"] or {}).get("choices")
                if _ch:
                    item["choices"] = _ch
                _ask = (item["meta"] or {}).get("ask") or ((item["meta"] or {}).get("trace") or {}).get("ask")
                if _ask:
                    item["ask"] = _ask
                if m["role"] == "assistant":
                    try:
                        item["fb"] = feedback.rating_for(uname, ch["id"], m["content"])
                    except Exception:  # noqa: BLE001
                        item["fb"] = 0
                msgs.append(item)
            self._json({"ok": True, "chat_id": ch["id"], "title": ch["title"], "messages": msgs})
            return

        if path == "/api/chats":
            pg = (qs.get("page") or ["personal"])[0]
            if pg not in rbac.PAGES:
                pg = "personal"
            self._json({"ok": True, "chats": chats.list_chats(u.get("username", ""), pg)})
            return

        if path == "/api/chats/search":
            q = (qs.get("q") or [""])[0]
            try:
                lim = max(1, min(60, int((qs.get("limit") or ["40"])[0])))
            except ValueError:
                lim = 40
            self._json({"ok": True, "q": q, "items": chats.search(u.get("username", ""), q, lim)})
            return

        if path in ("/api/preview", "/api/file"):
            raw_u = (qs.get("u") or [""])[0].strip()
            if not raw_u.startswith("/uploads/"):
                self._json({"ok": False, "message": "只支持预览 /uploads/ 下的文件"}, 400)
                return
            fname = raw_u[len("/uploads/"):]
            if not fname or "/" in fname or "\\" in fname or ".." in fname:
                self._json({"ok": False, "message": "文件名不合法"}, 400)
                return
            updir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")
            fp = os.path.join(updir, fname)
            if not os.path.isfile(fp):
                self._json({"ok": False, "message": "文件不存在"}, 404)
                return
            if path == "/api/file":
                ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
                if not fname.lower().endswith((".pdf",)) and ctype != "application/pdf":
                    self._json({"ok": False, "message": "只支持内联预览 PDF"}, 400)
                    return
                with open(fp, "rb") as f:
                    data = f.read()
                self._send(200, "application/pdf", data, {"Content-Disposition": 'inline; filename="%s"' % fname,
                                                          "X-Content-Type-Options": "nosniff",
                                                          "Cache-Control": "private, max-age=300"})
                return
            res = preview.render(fp, fname)
            self._json({"ok": bool(res.get("ok")), "kind": res.get("kind"), "html": res.get("html") or "",
                        "text": res.get("text") or "", "error": res.get("error") or "", "note": res.get("note") or "",
                        "size": res.get("size") or 0, "url": raw_u})
            return

        if path == "/api/notices":
            self._json({"ok": True, **notices.list_for(u.get("username", ""), 20)})
            return

        if path == "/api/prefs":
            self._json({"ok": True, "text": prefs.get(u.get("username", ""))})
            return

        if path == "/api/mytools":
            self._json({"ok": True, "tools": mytools.list_own(u.get("username", ""))})
            return

        # ---- 群聊（多人共享会话）----
        if path == "/api/conv/page":
            pcid = (qs.get("cid") or [""])[0]
            if not pcid or not conv.is_member(pcid, u.get("username")):
                self._json({"ok": False, "message": "你不在这个对话里"}, 403)
                return
            gp = grouppage.get(pcid)
            self._json({"ok": True, "cid": pcid, **gp})
            return
        if path == "/api/conv/list":
            self._json({"ok": True, "convs": conv.list_for(u.get("username", ""))})
            return

        if path == "/api/conv/msgs":
            cid = (qs.get("cid") or [""])[0]
            try:
                after = int((qs.get("after") or ["0"])[0] or 0)
            except ValueError:
                after = 0
            try:
                dseq = int((qs.get("dseq") or ["0"])[0] or 0)
            except ValueError:
                dseq = 0
            wait = (qs.get("wait") or ["0"])[0] == "1"
            if not conv.is_member(cid, u.get("username")):
                self._json({"ok": False, "message": "你不在这个对话里"}, 403)
                return
            conv.touch(cid, u.get("username"))
            if wait:
                msgs, had = conv.wait_for_msgs(cid, u.get("username"), after=after, timeout=24, draft_seq=dseq)
            else:
                msgs, had = conv.get_msgs(cid, u.get("username"), after=after), False
            self._json({"ok": True, "msgs": msgs, "members": conv.members(cid),
                        "is_owner": conv.is_owner(cid, u.get("username")),
                        "page_rev": grouppage.rev_of(cid),
                        "typing": conv.is_typing(cid), "draft": conv.get_draft(cid),
                        "wait_timeout": wait and not had})
            return

        if path == "/api/people":
            q = (qs.get("q") or [""])[0]
            try:
                from . import org
                people = org._people()
            except Exception:  # noqa: BLE001
                people = {}
            out = []
            for pid, p in people.items():
                if (p.get("status") or "").upper() not in ("ACTIVE", ""):
                    continue
                uname = (p.get("jobNo") or p.get("email") or "").strip().lower()
                if "@" in uname:
                    uname = uname.split("@")[0]
                if not uname:
                    continue
                name = p.get("name") or uname
                if q and q not in name and q not in uname and q not in (p.get("dept") or ""):
                    continue
                out.append({"username": uname, "name": name, "dept": p.get("dept") or "", "job": p.get("job") or ""})
            out = out[:40]
            self._json({"ok": True, "people": out})
            return

        self._json({"ok": False, "message": "接口不存在"}, 404)

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        # 员工触发的写/请求 → 记一次人类活动并置抢占标志，正在跑的后台自主学习会在下一轮前停
        # 例外：PC 助手轮询/回结果、浏览器在线心跳属于后台机制，不算“员工发起请求”，不能反复抢占后台学习
        _p = (urlsplit(self.path).path or "/")
        _quiet = _p.startswith("/api/pc/agent/") or _p == "/api/presence/ping" or _p.startswith("/api/federation/")
        try:
            if not _quiet:
                background.human_touch(preempt=True)
        except Exception:  # noqa: BLE001
            pass
        try:
            self._do_post()
        except (BrokenPipeError, ConnectionAbortedError):
            pass
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            try:
                self._json({"ok": False, "message": f"服务端错误：{e}"}, 500)
            except Exception:  # noqa: BLE001
                pass

    def _do_post(self):
        sp = urlsplit(self.path)
        path = sp.path or "/"
        body = self._body(40_000_000 if path == "/api/upload" else 2_000_000)
        # 未捕获异常的落盘记录：让 healer 能定位「最近一次崩溃来自哪个模块/线程」并据此自愈。
        # 记完不 raise：do_POST 外层已经写了统一兜底（500 + traceback），这里再抛只会重复打印。
        try:
            self._do_post_inner(path, body)
        except Exception as e:  # noqa: BLE001
            _log_last_error(path, e)

    def _do_post_inner(self, path, body):

        if not setup.is_initialized() and path not in ("/api/setup/complete", "/api/setup/test-llm", "/api/setup/status") and not path.startswith("/api/federation/"):
            self._json({"ok": False, "message": "尚未完成首次配置：请先打开首页完成配置向导"}, 403)
            return

        if path == "/api/setup/test-llm":
            r = setup.test_llm(body or {})
            self._json(r, 200 if r.get("ok") else 400)
            return

        if path == "/api/setup/complete":
            try:
                path_written = setup.complete(body or {})
            except ValueError as e:
                self._json({"ok": False, "message": str(e)}, 400)
                return
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self._json({"ok": False, "message": f"保存失败：{e}"}, 500)
                return
            store.audit(str(body.get("username") or ""), "首次配置", "", "", "all",
                        "auth", "", "setup.complete", "首次配置向导完成", True)
            self._json({"ok": True, "title": config.get("server.title") or "ABB", "config_written": path_written})
            return

        if path == "/api/login":
            username = str(body.get("username") or "").strip()
            password = str(body.get("password") or "")
            try:
                user, token = auth.login(username, password)
            except auth.AuthError as e:
                store.audit(username, username, "", "", "", "auth", "", "login.failed", str(e)[:120], False)
                self._json({"ok": False, "message": str(e)}, 401)
                return
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": f"登录异常：{e}"}, 500)
                return
            c = config.get("auth") or {}
            max_age = int(c.get("session_hours", 12)) * 3600
            store.audit(user.get("username", ""), user.get("name", ""), user.get("dept", ""), "", user.get("scope", ""),
                        "auth", "", "login.ok", f"scope={user.get('scope')} why={user.get('scope_why')}", True)
            self._json({"ok": True, "user": user},
                       headers={"Set-Cookie": f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}"})
            return

        if path == "/api/logout":
            self._json({"ok": True}, headers={"Set-Cookie": f"{COOKIE}=; Path=/; HttpOnly; Max-Age=0"})
            return

        # ---- 电脑工具（管理员）：清理内存 ----
        if path == "/api/pc/clean_mem":
            u = self._user()
            if not u:
                self._json({"ok": False, "message": "请先登录"}, 401)
                return
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可清理本机内存"}, 403)
                return
            try:
                from .hands import pc_clean
                r = pc_clean._run_clean(u, {})
                self._json({"ok": True, "message": r})
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": f"清理失败：{e}"}, 500)
            return

        # ---- 自我修复接口（健康检查/一键自愈，不依赖主界面）----
        if path in ("/api/self/health", "/api/self/heal"):
            u = self._user()
            if not u:
                self._json({"ok": False, "message": "请先登录"}, 401)
                return
            if path == "/api/self/health":
                self._json({"ok": True, "health": health.snapshot()})
                return
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "自我修复仅管理员可用"}, 403)
                return
            r = healer.self_heal(body.get("focus"))
            try:
                healer.remember_heal(r)
            except Exception:  # noqa: BLE001
                pass
            self._json(r, 200 if r.get("ok") else 400)
            return

        # ---- 恢复控制台（逃生舱）：不依赖主界面，纯程序恢复动作 ----
        if path in ("/api/rescue/info", "/api/rescue/action"):
            u = self._user()
            if not u:
                self._json({"ok": False, "message": "请先登录"}, 401)
                return
            if path.endswith("/info"):
                self._json(rescue.rescue_info(u))
                return
            r = rescue.handle_action(body.get("act"), u)
            self._json(r, 200 if r.get("ok") else 400)
            return

        # ---- PC 助手（凭 agent token，不用网页会话）----
        if path == "/api/pc/agent/register":
            r = pclink.agent_register(body.get("code"), body.get("name") or "",
                                      roots=body.get("roots") or [])
            self._json(r, 200 if r.get("ok") else 400)
            return
        if path == "/api/pc/agent/poll":
            tok = self.headers.get("X-PC-Token") or body.get("token") or ""
            r = pclink.agent_poll(tok)
            self._json(r, 200 if r.get("ok") else 401)
            return
        if path == "/api/pc/agent/result":
            tok = self.headers.get("X-PC-Token") or body.get("token") or ""
            r = pclink.agent_result(tok, body.get("task_id"), bool(body.get("ok")),
                                    body.get("output") or "", body.get("error") or "")
            self._json(r, 200 if r.get("ok") else 400)
            return

        if path == "/api/federation/ask":
            res = federation.handle_ask(body or {}, self.headers.get("Authorization") or "")
            payload, code = res if isinstance(res, tuple) else (res, 200)
            self._json(payload, code)
            return

        u = self._require()
        if not u:
            return

        if path == "/api/federation/invite":
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可生成邀请码"}, 403)
                return
            r = federation.make_invite(note=str(body.get("note") or ""))
            self._json(r, 200 if r.get("ok") else 400)
            return

        if path == "/api/federation/accept":
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可配对"}, 403)
                return
            r = federation.accept_invite(body.get("code") or "", peer_name=str(body.get("name") or ""))
            self._json(r, 200 if r.get("ok") else 400)
            return

        if path == "/api/discussions/run":
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可发起多模型讨论"}, 403)
                return
            if not config.get("features.multi_model", False):
                self._json({"ok": False, "message": "多模型讨论未开启：先在 /api/features 设 multi_model=true（或 config.features.multi_model）"}, 403)
                return
            from . import multimodel
            try:
                res = multimodel.run_discussion(
                    topic=body.get("topic") or "",
                    participants=body.get("participants") or [],
                    rounds=body.get("rounds") or 2,
                    user=u,
                    max_chars=int(body.get("max_chars") or 800),
                )
            except ValueError as e:
                self._json({"ok": False, "message": str(e)}, 400)
                return
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self._json({"ok": False, "message": f"讨论执行失败：{e}"}, 500)
                return
            self._json(res)
            return

        if path == "/api/llm":
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可改模型配置"}, 403)
                return
            b = body or {}
            want = b.get("llm") if isinstance(b.get("llm"), dict) else b
            # 只收白名单字段，避免随便写
            upd = {}
            for k in ("base", "model", "model_label", "key", "context_window", "max_output_tokens"):
                if k in want and want[k] is not None:
                    v = want[k]
                    if k in ("context_window", "max_output_tokens"):
                        try: v = int(v)
                        except Exception: v = 0
                    upd[k] = v
            if upd.get("base") is not None and not str(upd["base"]).strip():
                self._json({"ok": False, "message": "base 不能为空"}, 400)
                return
            save_as = str(b.get("save_as") or "").strip()
            act = str(b.get("activate_profile") or "").strip()
            try:
                import json as _json
                cp = config.path()
                with open(cp, "r", encoding="utf-8") as f:
                    raw = _json.load(f)
                if act:
                    prof = (raw.get("llm", {}).get("profiles") or {}).get(act)
                    if not isinstance(prof, dict):
                        self._json({"ok": False, "message": f"档案不存在：{act}"}, 404)
                        return
                    upd = {k: prof.get(k) for k in ("base", "model", "model_label", "context_window", "max_output_tokens", "key") if prof.get(k) is not None}
                raw.setdefault("llm", {}).setdefault("openai", {}).update(upd)
                if save_as:
                    nm = save_as[:40]
                    slot = {k: raw["llm"]["openai"].get(k) for k in ("base", "key", "model", "model_label", "context_window", "max_output_tokens") if raw["llm"]["openai"].get(k) is not None}
                    raw["llm"].setdefault("profiles", {})[nm] = slot
                    for k2 in list(raw["llm"]["profiles"]):
                        if k2 != nm and isinstance(raw["llm"]["profiles"][k2], dict) and k2 == act:
                            pass
                with open(cp, "w", encoding="utf-8") as f:
                    _json.dump(raw, f, ensure_ascii=False, indent=1)
                config.load(force=True)
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": f"写入失败：{e}"}, 500)
                return
            store.audit(str(u.get("username") or ""), u.get("name") or "", u.get("dept") or "",
                        "personal", u.get("scope") or "all", "auth", "", "llm.update",
                        "模型配置已更新：" + json.dumps(upd, ensure_ascii=False)[:200], True)
            self._json({"ok": True, "llm": _llm_payload()})
            return

        if path == "/api/llm/test":
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可测试模型"}, 403)
                return
            r = setup.test_llm(body or {})
            self._json(r, 200 if r.get("ok") else 400)
            return

        if path == "/api/skills":
            # 技能改名（显示名）：admin 可把机制换成任意叫法，如 confirm→会签、chat_group→讨论室
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可改技能名"}, 403)
                return
            want = body.get("set") if isinstance(body.get("set"), dict) else {}
            if not want:
                self._json({"ok": False, "message": "需要 set：{技能键: 显示名}"}, 400)
                return
            cur = dict(config.get("features.skill_names") or {})
            for k, v in want.items():
                kk = str(k).strip()
                vv = str(v or "").strip()[:20]
                if not kk:
                    continue
                if vv:
                    cur[kk] = vv
                else:
                    cur.pop(kk, None)
            try:
                import json as _json
                cp = config.path()
                with open(cp, "r", encoding="utf-8") as f:
                    raw = _json.load(f)
                raw.setdefault("features", {})["skill_names"] = cur
                with open(cp, "w", encoding="utf-8") as f:
                    _json.dump(raw, f, ensure_ascii=False, indent=1)
                config.load(force=True)
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": f"写入失败：{e}"}, 500)
                return
            self._json({"ok": True, "skill_names": cur})
            return

        if path == "/api/ui/mobile_fit":
            from . import mobilefit as _mf
            name = str(body.get("name") or "").strip()
            r = _mf.fit(name)
            if r.get("changed"):
                try:
                    from . import hotreload as _hr
                    _hr.bump("mobilefit " + name)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    store.audit(str(u.get("username") or ""), str(u.get("name") or ""), str(u.get("dept") or ""),
                                "personal", str(u.get("scope") or ""), "ui", "", "mobile_fit",
                                f"{name}: {r.get('message')}", bool(r.get("ok")))
                except Exception:  # noqa: BLE001
                    pass
            self._json(r, 200 if r.get("ok") else 400)
            return

        if path == "/api/page/fullscreen_off":
            from .hands import pages as pagehand
            pg = str(body.get("page") or "personal")
            try:
                r = pagehand._run_fullscreen_off({"user": u, "scope": u.get("scope"), "page": pg}, {})
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": str(e)}, 400)
                return
            self._json({"ok": True, "message": r})
            return

        if path == "/api/page/rollback":
            from .hands import pages as pagehand
            pg = str(body.get("page") or "personal")
            if not rbac.can_page(u, pg):
                self._json({"ok": False, "message": "无权访问该页面"}, 403)
                return
            rev = body.get("rev")
            if rev is None:
                self._json({"ok": False, "message": "需要 rev（版本号）"}, 400)
                return
            try:
                r = pagehand._run_rollback({"user": u, "scope": u.get("scope"), "page": pg}, {"rev": rev})
                self._json({"ok": True, "message": r})
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": str(e)}, 400)
            return

        if path == "/api/page/fullscreen":
            from .hands import pages as pagehand
            pg = str(body.get("page") or "personal")
            try:
                r = pagehand._run_fullscreen({"user": u, "scope": u.get("scope"), "page": pg},
                                             {"url": body.get("url"), "title": body.get("title") or ""})
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": str(e)}, 400)
                return
            self._json({"ok": True, "message": r})
            return

        if path == "/api/features":
            # 环境开关（管理员）：个人/小环境默认全关；识别到公司环境后可用这个接口（或让 ABB 改 config）打开
            if str(u.get("scope") or "") != "all":
                self._json({"ok": False, "message": "仅管理员可改环境开关"}, 403)
                return
            want = body.get("set") if isinstance(body.get("set"), dict) else {}
            cur = dict(config.get("features") or {})
            for k in ("governance", "group_chat", "tickets", "dept_company_pages", "multi_model", "federation", "pc_link"):
                if k in want:
                    cur[k] = bool(want[k])
            # 写回配置文件（保持其他字段不变）
            try:
                import json as _json
                cp = config.path()
                with open(cp, "r", encoding="utf-8") as f:
                    raw = _json.load(f)
                raw.setdefault("features", {})
                raw["features"].update({k: cur[k] for k in ("governance", "group_chat", "tickets", "dept_company_pages", "multi_model", "federation", "pc_link")})
                raw["features"].setdefault("_note", cur.get("_note", ""))
                with open(cp, "w", encoding="utf-8") as f:
                    _json.dump(raw, f, ensure_ascii=False, indent=1)
                config.load(force=True)
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": f"写入配置失败：{e}"}, 500)
                return
            self._json({"ok": True, "features": {k: bool(cur.get(k)) for k in ("governance", "group_chat", "tickets", "dept_company_pages", "multi_model", "federation", "pc_link")}})
            return

        if path == "/api/mytools/run":
            # 业务失败统一 200 + {ok:false, message}，前端才能显示具体原因（如未映射/未授权），而不是 HTTP 400
            ref = body.get("id") if body.get("id") not in (None, "") else (body.get("name") or body.get("tool") or "")
            try:
                r = mytools.run_for_user(u, ref, body.get("inputs") or {})
            except LookupError as e:
                self._json({"ok": False, "message": str(e)})
                return
            except Exception as e:  # noqa: BLE001
                self._json({"ok": False, "message": str(e)[:300]})
                return
            self._json(r)
            return
        if path == "/api/mytools/delete":
            try:
                x = mytools.remove(u, body.get("id") if body.get("id") not in (None, "") else (body.get("name") or ""))
            except LookupError as e:
                self._json({"ok": False, "message": str(e)})
                return
            self._json({"ok": True, "removed": x["name"], "id": x["id"]})
            return
        if path == "/api/prefs":
            uname = u.get("username", "")
            txt = body.get("text")
            if body.get("clear") or (txt is not None and not str(txt).strip()):
                r = prefs.clear(uname)
            else:
                r = prefs.set(uname, txt if txt is not None else "")
            self._json(r, 200 if r.get("ok") else 400)
            return
        if path == "/api/notices/read":
            nid = body.get("id")
            try:
                nid = int(nid) if nid else None
            except (TypeError, ValueError):
                nid = None
            r = notices.mark_read(u.get("username", ""), nid)
            self._json({"ok": True, **r})
            return
        if path == "/api/feedback":
            pg = str(body.get("page") or "personal")
            if pg not in rbac.PAGES:
                pg = "personal"
            r = feedback.add(u.get("username", ""), str(body.get("chat_id") or ""),
                             body.get("rating"), body.get("answer") or "",
                             question=body.get("question") or "", page=pg)
            self._json(r, 200 if r.get("ok") else 400)
            return
        if path == "/api/chat/stop":
            stopping = cancel.request_stop(u.get("username", ""), str(body.get("req_id") or ""))
            self._json({"ok": True, "stopping": bool(stopping)})
            return
        if path == "/api/chats/new":
            pg = str(body.get("page") or "personal")
            if pg not in rbac.PAGES or not rbac.can_page(u, pg):
                pg = "personal"
            self._json({"ok": True, "chat": chats.create(u.get("username", ""), pg, str(body.get("title") or ""))})
            return
        if path == "/api/chats/rename":
            r = chats.rename(u.get("username", ""), body.get("id"), body.get("title"))
            self._json(r, 200 if r.get("ok") else 400)
            return
        if path == "/api/chats/pin":
            r = chats.pin(u.get("username", ""), body.get("id"), bool(body.get("pinned")))
            self._json(r, 200 if r.get("ok") else 400)
            return
        if path == "/api/chats/delete":
            r = chats.delete(u.get("username", ""), body.get("id"))
            self._json(r, 200 if r.get("ok") else 400)
            return

        if path == "/api/chat":
            background.human_begin()
            try:
                self._chat(u, body)
            finally:
                background.human_end()
            return

        # ---- 同账号设备在线心跳 / PC 配对 / 远程任务 ----
        if path == "/api/presence/ping":
            ip = ""
            try:
                ip = str(self.client_address[0])
            except Exception:  # noqa: BLE001
                pass
            r = pclink.presence_ping(u.get("username"), body.get("device_id"), body.get("kind"),
                                     body.get("ua") or self.headers.get("User-Agent", ""), ip)
            self._json({"ok": True, **r})
            return
        if path == "/api/pc/pair":
            r = pclink.pair_create(u.get("username"))
            self._json({"ok": True, **r})
            return
        if path == "/api/pc/task":
            r = pclink.task_create(u.get("username"), body.get("action"), body.get("params") or {})
            if not r.get("ok"):
                self._json(r, 400)
                return
            if body.get("wait"):
                try:
                    to = float(body.get("timeout") or 15)
                except Exception:  # noqa: BLE001
                    to = 15.0
                t = pclink.wait_task(u.get("username"), r["task_id"], timeout=max(1, min(60, to)))
                self._json({"ok": True, "task": t})
                return
            self._json(r)
            return
        if path == "/api/pc/tasks":
            self._json({"ok": True, "tasks": pclink.tasks_list(u.get("username"), int(body.get("limit") or 20))})
            return
        if path == "/api/pc/permissions":
            # 授权由员工本人决定：只能改自己账号名下的 PC 助手
            r = pclink.set_permissions(u.get("username"), body.get("agent_id"),
                                       actions=body.get("actions"), roots=body.get("roots"),
                                       grant_actions=body.get("grant_actions"),
                                       grant_roots=body.get("grant_roots"),
                                       revoke_actions=body.get("revoke_actions"),
                                       revoke_roots=body.get("revoke_roots"))
            self._json(r, 200 if r.get("ok") else 400)
            return

        m = re.match(r"^/api/tickets/(\d+)/(approve|reject|execute)$", path)
        if m:
            tid, action = int(m.group(1)), m.group(2)
            t = store.ticket_get(tid)
            if not t:
                self._json({"ok": False, "message": f"{tickets.noun()}不存在"}, 404)
                return
            if action == "approve":
                r = tickets.approve(tid, u, note=str(body.get("note") or ""), confirm_second=bool(body.get("second")))
            elif action == "reject":
                r = tickets.reject(tid, u, note=str(body.get("note") or ""))
            else:
                r = tickets.attempt_execute(tid, u)
            code = 200 if r.get("ok") or r.get("stale") else 403 if "权限" in str(r.get("message")) else 400
            if r.get("ok") and t and t.get("requester") and action in ("approve", "reject"):
                try:
                    _word = ("已记录第一次确认（危险级需再确认一次）" if r.get("stage") == 1
                             else ("已通过" if action == "approve" else "已驳回"))
                    notices.add(t.get("requester"), t.get("page") or "personal",
                                f"{tickets.noun()} #{tid} {_word}",
                                f"{t.get('title') or t.get('action')}：{r.get('message') or ''}", kind="ticket")
                except Exception:  # noqa: BLE001
                    pass
            self._json(r, code)
            return

        if path == "/api/signals/scan":
            new = signals.scan()
            self._json({"ok": True, "new": new, "open": store.signals_open()})
            return

        # ---- 群聊（多人共享会话）----
        if path == "/api/conv/create":
            me = u.get("username") or ""
            title = str(body.get("title") or "").strip() or "新项目对话"
            ms = [m for m in (body.get("members") or []) if isinstance(m, dict)]
            cid = conv.create(title, me, u.get("name") or me, ms)
            store.audit(me, u.get("name", ""), u.get("dept", ""), "personal", u.get("scope", ""),
                        "conv", "", "conv.create", f"{title} · {len(ms)}人（创建时）", True)
            self._json({"ok": True, "cid": cid, "title": title, "members": conv.members(cid)})
            return

        if path == "/api/conv/add":
            cid = str(body.get("cid") or "").strip()
            if not conv.is_member(cid, u.get("username")):
                self._json({"ok": False, "message": "你不在这个对话里"}, 403)
                return
            ms = [m for m in (body.get("members") or []) if isinstance(m, dict)]
            added = conv.add_members(cid, ms)
            self._json({"ok": True, "added": added, "members": conv.members(cid)})
            return

        if path == "/api/conv/say":
            cid = str(body.get("cid") or "").strip()
            txt = str(body.get("text") or "").strip()
            if not cid or not txt:
                self._json({"ok": False, "message": "cid 和 text 都要有"}, 400)
                return
            if not conv.is_member(cid, u.get("username")):
                self._json({"ok": False, "message": "你不在这个对话里"}, 403)
                return
            if len(txt) > 4000:
                txt = txt[:4000]
            priv = bool(body.get("private"))
            mid = conv.add_msg(cid, u.get("username"), u.get("name"), "user", txt,
                               private_to=(u.get("username") if priv else None))
            if priv:
                self._json({"ok": True, "id": mid, "chime": False, "why": "仅自己可见"})
                return
            dec, why = conv.should_chime(cid, txt)
            if dec is not False:
                conv.schedule_chime(cid, dict(u), txt, mid, run_round=core.run_round)
            self._json({"ok": True, "id": mid, "chime": dec is not False, "why": why})
            return

        if path == "/api/conv/remove":
            cid = str(body.get("cid") or "").strip()
            if (body.get("action") or "delete") == "leave":
                ok, err = conv.leave(cid, u.get("username"))
            else:
                ok, err = conv.remove(cid, u.get("username"))
            self._json({"ok": ok, "error": err or None})
            return

        if path == "/api/upload":
            import base64, uuid
            b64 = body.get("data", "")
            if not b64:
                self._json({"ok": False, "message": "无文件数据"}, 400)
                return
            if ";base64," in b64:
                b64 = b64.split(";base64,", 1)[1]
            try:
                raw = base64.b64decode(b64)
            except Exception:
                self._json({"ok": False, "message": "base64 解码失败"}, 400)
                return
            orig = str(body.get("name") or "").strip().replace("\\", "/").split("/")[-1][:120]
            is_img, ext = False, ""
            if raw[:4] == b'\x89PNG':
                ext, is_img = "png", True
            elif raw[:3] == b'\xff\xd8\xff':
                ext, is_img = "jpg", True
            elif raw[:6] in (b'GIF87a', b'GIF89a'):
                ext, is_img = "gif", True
            elif raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
                ext, is_img = "webp", True
            elif raw[:2] == b'BM':
                ext, is_img = "bmp", True
            limit = 10 * 1024 * 1024 if is_img else 20 * 1024 * 1024
            if len(raw) > limit:
                self._json({"ok": False, "message": ("图片超过 10MB" if is_img else "附件超过 20MB")}, 400)
                return
            if not is_img:
                m = re.search(r"\.([A-Za-z0-9]{1,10})$", orig)
                ext = m.group(1).lower() if m else "bin"
            fname = uuid.uuid4().hex[:12] + "." + ext
            updir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")
            os.makedirs(updir, exist_ok=True)
            with open(os.path.join(updir, fname), "wb") as f:
                f.write(raw)
            if not orig:
                orig = ("图片." + ext) if is_img else ("附件." + ext)
            self._json({"ok": True, "url": "/uploads/" + fname, "name": orig, "size": len(raw),
                        "kind": "image" if is_img else "file", "ext": ext})
            return

        self._json({"ok": False, "message": "接口不存在"}, 404)

    # ---------------------------------------------------------------- SSE chat
    def _chat(self, u, body):
        _t_start = time.time()
        retry = bool(body.get("retry"))
        page = str(body.get("page") or "personal")
        message = str(body.get("message") or "").strip()
        cid = str(body.get("cid") or "").strip()          # 群聊 @助手 时带 cid
        in_conv = bool(cid)
        if page not in rbac.PAGES:
            page = "personal"
        if not rbac.can_page(u, page):
            self._json({"ok": False, "message": f"当前账号无权进入{core.PAGE_LABEL.get(page, page)}"}, 403)
            return
        if in_conv and not conv.is_member(cid, u.get("username")):
            self._json({"ok": False, "message": "你不在这个对话里"}, 403)
            return
        if not message and not retry:
            self._json({"ok": False, "message": "消息为空"}, 400)
            return
        # 浮窗/页内提问可带当前视图（chat/group/tickets/memory/audit/tab:<id>），让 AI 知道用户正在看哪块
        view = str(body.get("view") or "").strip()
        if view and view != "chat":
            view_label = {"group": "群聊", "tickets": "审批单", "memory": "分层记忆", "audit": "审计"}.get(view)
            if view.startswith("tab:"):
                view_label = "自定义标签页"
            if view_label:
                message = f"[当前视图：{view_label}] {message}"
        if len(message) > 4000:
            message = message[:4000]

        uname = u.get("username", "")
        req_id = str(body.get("req_id") or "").strip()[:80]
        chat_id = str(body.get("chat_id") or "").strip()
        if in_conv:
            display = message
            # 去掉 @助手 / @AI 后再喂给模型；群里点名是让它答，不是让它复述名字
            message = re.sub(r"@(助手|AI|ai|小太)\s*", "", message).strip() or display
            conv.add_msg(cid, u.get("username"), u.get("name"), "user", display)
            conv.set_typing(cid, True)
        else:
            _ch, _created = chats.ensure(uname, page, chat_id)
            chat_id = _ch["id"]
            _retried = False
            if retry:
                _lu = chats.last_user_message(uname, chat_id)
                if _lu:
                    message = _lu
                    chats.drop_trailing_assistant(uname, chat_id)
                    _retried = True
            if not _retried:
                chats.add_message(uname, page, chat_id, "user", message)

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def emit(event, data):
            if in_conv and event in ("final", "answer"):
                conv.set_draft(cid, str(data.get("content") or data.get("text") or ""), u.get("name") or "助手")
            if (not in_conv) and event == "done" and isinstance(data, dict):
                data = dict(data)
                data["chat_id"] = chat_id
                data["chat_title"] = (chats.get(uname, chat_id) or {}).get("title") or ""
            payload = json.dumps({"event": event, "data": data}, ensure_ascii=False)
            try:
                self.wfile.write(("data: " + payload + "\n\n").encode("utf-8"))
                self.wfile.flush()
            except Exception:  # noqa: BLE001
                pass

        try:
            if in_conv:
                hist = conv.history_for(cid, u.get("username"), int(limits.effective().get("history_turns", 3)) * 2)
            else:
                _turns = int(limits.effective().get("history_turns", 3)) * 2
                hist = chats.messages(uname, chat_id, _turns)
                _c = chats.get(uname, chat_id) or {}
                emit("chat", {"chat_id": chat_id, "title": _c.get("title") or "新对话"})
            cancel.begin(uname, req_id)
            try:
                result = core.run_round(
                    message, u, page, history=hist, emit=emit,
                    conv_id=(cid if in_conv else ""),
                    should_cancel=(None if in_conv else (lambda _un=uname: cancel.is_cancelled(_un))))
            finally:
                cancel.end(uname, req_id)
            trace = _trace_of(result)
            answer = result.get("answer", "")
            if in_conv:
                conv.add_msg(cid, "assistant", "助手", "assistant", answer, msg_type="chat")
            else:
                chats.add_message(uname, page, chat_id, "assistant", answer, {"trace": trace})
                # 长任务完成通知（站内铃铛）：耗时长、已正常完成/超轮次收尾时记一条；用户主动停止的不记
                try:
                    _el = time.time() - _t_start
                    _th = float(config.get("notify.long_task_sec", 20) or 20)
                    if _el >= _th and str(result.get("stop_reason") or "") != "cancelled":
                        notices.add(uname, page, "长任务已完成",
                                    f"{chats.get(uname, chat_id)['title'] if chats.get(uname, chat_id) else '对话'}：{answer[:160]}",
                                    kind="task", link=chat_id)
                except Exception:  # noqa: BLE001
                    traceback.print_exc()
            # 每轮答复结束：先尽力热更新（免重启）；只有显式登记了 sys.restart 才真重启
            try:
                from . import hotreload as _hr
                _hr.refresh_if_needed()
            except Exception:  # noqa: BLE001
                pass
            if restart.pending():
                # 公司场景最后一道闸：非管理员/未适配也不许触发重启（防绕过）
                _u = u
                _sc = str((_u or {}).get("scope") or "")
                _feats = config.get("features") or {}
                _co = bool(_feats.get("governance") or _feats.get("company_mode") or _feats.get("tickets"))
                if _co and _sc != "all":
                    restart.reset()
                    store.audit(str((_u or {}).get("username") or ""), str((_u or {}).get("name") or ""), str((_u or {}).get("dept") or ""),
                                page, _sc, "sys", "", "restart.denied", "公司场景：非管理员重启被拒", False)
                else:
                    ok, how = restart.trigger(delay=2.0)
                store.audit(u.get("username", ""), u.get("name", ""), u.get("dept", ""), page,
                            u.get("scope", ""), "sys", "", "restart.scheduled",
                            f"sys.restart 触发：ok={ok} via={how}（答复完成后约2秒重启）", bool(ok))
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            emit("error", {"message": str(e)})
            try:
                self.wfile.write(b"data: {\"event\":\"done\",\"data\":{\"answer\":\"\xe2\x9a\xa0 \xe6\x9c\xac\xe8\xbd\xae\xe5\xa4\x84\xe7\x90\x86\xe5\xa4\xb1\xe8\xb4\xa5\",\"need\":\"stop\",\"judgement\":\"\",\"reads\":[],\"changes\":[],\"steps\":[],\"elapsed\":0}}\n\n")
                self.wfile.flush()
            except Exception:  # noqa: BLE001
                pass
        finally:
            if in_conv:
                conv.set_typing(cid, False)
                conv.clear_draft(cid)


def _all_pending():
    import sqlite3
    try:
        c = sqlite3.connect(os.path.join(store._data_dir(), "aoa.db"), timeout=5)
        try:
            return c.execute("SELECT id FROM tickets WHERE status='pending'").fetchall()
        finally:
            c.close()
    except Exception:  # noqa: BLE001
        return []


def main():
    store.init()
    chats.init()
    feedback.init()
    notices.init()
    reminders.init()
    conv.init()
    grouppage.init()
    memory.ensure()
    hands.load_all()
    signals.start_background()
    try:
        background.start()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(f"[background] 启动失败：{e}\n")
    try:
        reminders.start_background()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write(f"[reminders] 启动失败：{e}\n")
    host = config.get("server.host", "0.0.0.0")
    port = int(config.get("server.port", 8090))
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    sys.stderr.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] ABB listening on {host}:{port}\n")
    sys.stderr.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
