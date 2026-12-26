"""页面体检：用无头 Chromium 打开本机 aoa 界面（PC/手机多视口），检查界面问题。

只读、不点会改数据的按钮：只切页签/视图，检测横向溢出、被遮挡、越界、控制台报错。
结果写 data/ui_check/latest.json|md，供 self.review / idle_review 引用。
"""
import argparse
import datetime as dt
import json
import os
import sys

from . import auth, config, org

VIEWPORTS = [
    ("PC-1440", 1440, 900),
    ("PC-1280", 1280, 800),
    ("手机-390", 390, 844),
    ("手机-360", 360, 780),
]
SUBTABS = ["chat", "group", "tickets", "memory", "audit"]
BASE = f"http://127.0.0.1:{config.get('server.port', 8090)}"


def _data_dir():
    return os.path.join(config.pdir("data_dir") or "data", "ui_check")


def _token(username="admin"):
    prof = org.profile(username)
    if not prof:
        prof = {"username": username, "name": username, "dept": "", "job": "",
                "scope": "all", "scope_why": "UI 体检", "personId": ""}
    return auth.issue(prof)


def _probe_js():
    """在页面里跑的检查：横向溢出、越界、fixed/sticky 遮挡、控制台已捕获错误由外层收集。"""
    return """
    () => {
      const out = { overflow: false, docScrollW: 0, docClientW: 0, overflows: [], covered: [], offscreen: [] };
      const de = document.documentElement;
      out.docScrollW = de.scrollWidth; out.docClientW = de.clientWidth;
      out.overflow = de.scrollWidth > de.clientWidth + 1;
      const vw = de.clientWidth, vh = window.innerHeight;
      const visible = (el) => {
        const s = getComputedStyle(el);
        if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) === 0) return false;
        const r = el.getBoundingClientRect();
        return r.width > 1 && r.height > 1;
      };
      // 1) 找出溢出到视口右边界之外的可见元素（排除 fixed/modal 预期）
      const walk = document.querySelectorAll('body *');
      const seen = new Set();
      const scrollable = (el) => {
        // 判断是否处于可横向滚动容器内（正常横滑，不算越界问题）
        let p = el.parentElement;
        while (p) {
          const s = getComputedStyle(p);
          if ((s.overflowX === 'auto' || s.overflowX === 'scroll') && p.scrollWidth > p.clientWidth + 2) return true;
          p = p.parentElement;
        }
        return false;
      };
      for (const el of walk) {
        if (!visible(el)) continue;
        const r = el.getBoundingClientRect();
        // 跳过 aria-hidden 或覆盖层内部
        if (r.right > vw + 2 && r.width > 8 && r.height > 8) {
          const tag = el.tagName.toLowerCase(), cls = (el.className || '').toString().slice(0, 40);
          if (scrollable(el)) continue;  // 可横滑容器内不算问题
          const key = tag + '|' + cls + '|' + Math.round(r.right);
          if (!seen.has(key) && seen.size < 12) {
            seen.add(key);
            out.overflows.push({ tag, cls, right: Math.round(r.right), w: Math.round(r.width), vw });
          }
        }
        if (r.bottom > vh + 2 && r.top < vh && r.width > 30 && r.height > 8) {
          // 元素延伸到视口下方（可能是长内容，可接受）——仅记录几个超大块
          if (r.height > vh * 1.5 && out.offscreen.length < 5) {
            out.offscreen.push({ tag: el.tagName.toLowerCase(), cls: (el.className || '').toString().slice(0, 40), h: Math.round(r.height), vh });
          }
        }
      }
      // 2) 遮罩层检查：存在 fixed 且 opacity>0 且非预期背景的层覆盖整个视口
      for (const el of document.querySelectorAll('body *')) {
        const s = getComputedStyle(el);
        if (s.position === 'fixed' && visible(el)) {
          const r = el.getBoundingClientRect();
          const cover = (r.width >= vw - 2 && r.height >= vh - 2);
          if (cover && (s.pointerEvents !== 'none') && !/modal|dialog|mask|overlay|backdrop|popup/i.test((el.className||'').toString())) {
            // 判断是否把主内容挡住的遮罩（排除 toast 低高度）
            out.covered.push({ tag: el.tagName.toLowerCase(), cls: (el.className||'').toString().slice(0,40), z: s.zIndex, pointer: s.pointerEvents });
          }
        }
      }
      return out;
    }
    """


def run(force=False, save=True):
    """执行一次页面体检。返回报告 dict。"""
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"playwright 不可用：{e}", "runs": []}

    token = _token()
    result = {"ok": True, "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "base": BASE, "runs": []}
    console_errors = []

    _ARGS = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu", "--no-zygote",
             "--disable-software-rasterizer"]
    with sync_playwright() as p:
        for vp_name, vw, vh in VIEWPORTS:
            browser = ctx = None
            try:
                # 每个视口独立起浏览器：共享 single-process 时切 context 易崩
                browser = p.chromium.launch(headless=True, args=_ARGS)
                ctx = browser.new_context(viewport={"width": vw, "height": vh})
                ctx.add_cookies([{"name": "aoa_token", "value": token, "url": BASE}])
                pg = ctx.new_page()
            except Exception as e:  # noqa: BLE001
                result["runs"].append({"viewport": vp_name, "error": f"启动浏览器失败：{e}"[:200]})
                try:
                    if ctx:
                        ctx.close()
                except Exception:  # noqa: BLE001
                    pass
                try:
                    if browser:
                        browser.close()
                except Exception:  # noqa: BLE001
                    pass
                continue
            pg.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: console_errors.append(str(e)))
            run_errors = []
            try:
                pg.goto(BASE + "/", timeout=30000, wait_until="domcontentloaded")
                pg.wait_for_timeout(2500)
                # 确认已自动登录进主界面
                logged = pg.evaluate("!!document.querySelector('#appView') && !document.querySelector('#appView').classList.contains('hidden')")
                shot_dir = _data_dir() if save else None
                if shot_dir:
                    os.makedirs(shot_dir, exist_ok=True)
                    try:
                        pg.screenshot(path=os.path.join(shot_dir, f"pc_{vp_name}.png"), full_page=False)
                    except Exception:  # noqa: BLE001
                        pass
                probe = pg.evaluate(_probe_js())
                # 逐个 sub-tab 视图检查
                tabs = []
                for st in SUBTABS:
                    try:
                        pg.evaluate(
                            """(st)=>{ const b=document.querySelector('.subtab[data-view="'+st+'"]'); if(b) b.click(); }"""
                            , st)
                        pg.wait_for_timeout(900)
                        tabs.append({"tab": st, "probe": pg.evaluate(_probe_js())})
                    except Exception as e:  # noqa: BLE001
                        tabs.append({"tab": st, "error": str(e)[:120]})
                result["runs"].append({
                    "viewport": vp_name, "logged_in": bool(logged), "probe": probe, "tabs": tabs,
                })
            except Exception as e:  # noqa: BLE001
                run_errors.append(str(e)[:200])
                result["runs"].append({"viewport": vp_name, "error": str(e)[:200]})
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass
    result["console_errors"] = console_errors[:20]

    # 汇总问题
    issues = []
    for r in result["runs"]:
        if r.get("error"):
            issues.append(f"{r['viewport']} 打开失败：{r['error'][:80]}")
            continue
        pr = r.get("probe") or {}
        if pr.get("overflow"):
            issues.append(f"{r['viewport']} 页面横向溢出（{pr['docScrollW']}>{pr['docClientW']}）")
        for o in (pr.get("overflows") or [])[:3]:
            issues.append(f"{r['viewport']} 元素越界：{o['tag']}.{o['cls']} right={o['right']} > vw={o['vw']}")
        for c in (pr.get("covered") or [])[:2]:
            issues.append(f"{r['viewport']} 疑似遮罩遮挡主内容：{c['tag']}.{c['cls']} z={c['z']}")
        for t in (r.get("tabs") or []):
            tp = t.get("probe") or {}
            if tp.get("overflow"):
                issues.append(f"{r['viewport']} 视图 {t['tab']} 横向溢出（{tp['docScrollW']}>{tp['docClientW']}）")
            for o in (tp.get("overflows") or [])[:2]:
                issues.append(f"{r['viewport']} 视图 {t['tab']} 元素越界：{o['tag']}.{o['cls']} right={o['right']}")
    if console_errors:
        issues.append(f"控制台报错 {len(console_errors)} 条：" + "；".join(console_errors[:2])[:160])
    result["issues"] = issues
    result["issue_count"] = len(issues)

    if save:
        d = _data_dir()
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "latest.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        with open(os.path.join(d, "latest.md"), "w", encoding="utf-8") as f:
            f.write(format_md(result))
    return result


def format_md(r):
    lines = [f"# 页面体检 {r.get('generated_at')}",
             f"视口：{', '.join(x.get('viewport','?') for x in r.get('runs', []))}",
             f"问题 {r.get('issue_count', 0)} 项："]
    if not r.get("issues"):
        lines.append("未发现明显界面问题。")
    else:
        for i, x in enumerate(r["issues"], 1):
            lines.append(f"{i}. {x}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    r = run(force=args.force, save=True)
    print(json.dumps({k: r.get(k) for k in ("ok", "issue_count", "issues", "error")}, ensure_ascii=False))
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
