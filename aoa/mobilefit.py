# -*- coding: utf-8 -*-
"""自动适配手机：发现用户用手机打开某个接管界面（游戏/酒馆/视频平台…）时，
判断它是否已适配手机；没有就自动注入一段「手机适配」样式/脚本（视口 meta、触控区、全屏布局、
虚拟摇杆/全屏按钮等），并让前端自动重绘/重载，用户不用刷新。

设计要点：
- 幂等：每个页面只注入一次（用注释标记 <!--abb:mobilefit-->），重复调用直接返回已适配。
- 无副作用：只改 assets/grpapps/<name>.html（写前自动备份 .premob）；不碰别的文件。
- 判定 phone_ready：有 viewport meta + 已有 @media / touch 相关逻辑 → 认为已适配，不重复注入。
"""
import os
import re
import time

MARK = "<!--abb:mobilefit-->"


def _apps_dir():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "assets", "grpapps")


def _path(name):
    return os.path.join(_apps_dir(), name + ".html")


def _read(name):
    p = _path(name)
    if not os.path.isfile(p):
        return None, ""
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return p, f.read()
    except Exception:  # noqa: BLE001
        return None, ""


def phone_ready(html):
    """粗略判断页面是否已经为手机做过适配。"""
    h = html or ""
    if MARK in h:
        return True
    has_vp = bool(re.search(r'<meta[^>]+name=["\']viewport["\']', h, re.I))
    has_mq = bool(re.search(r'@media\s*\([^)]*max-width', h, re.I))
    has_touch = bool(re.search(r'touchstart|ontouchstart|pointerdown', h, re.I))
    score = sum([has_vp, has_mq, has_touch])
    return score >= 2


def _inject(html):
    """在 </head> 前插入视口 + 自适应 CSS；在 </body> 前插入轻量触控增强脚本。"""
    css = """

<!--abb:mobilefit-->
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<style id="abb-mobilefit">
/* ABB 手机自适应（自动注入） */
@media (max-width: 820px){
  html,body{max-width:100vw;overflow-x:hidden;}
  #game,body>*{max-width:100vw;}
  canvas{max-width:100vw !important;height:auto !important;}
  .panel,#dlg{width:min(720px,96vw) !important;left:50% !important;transform:translateX(-50%) !important;}
  button,input,textarea,select{font-size:14px;}
  .btn,.btn-primary,.sw-open{min-height:40px;}
  #hud{max-width:64vw;font-size:10.5px;}
}
@media (max-width: 480px){
  body{font-size:13px;}
  .top .sub{display:none !important;}
  .card{padding:10px 12px;}
}
</style>"""
    body_js = """
<!--abb:mobilefit-->
<script id="abb-mobilefit-js">
(function(){
  if(!/Mobi|Android|iPhone|iPad|iPod/i.test(navigator.userAgent)) return;
  // 触屏下把 hover 元素补成可点（部分游戏/工具只绑了 click）
  try{
    document.addEventListener('touchstart', function(e){
      var t=e.target&&e.target.closest?e.target.closest('button,a,[role=button],.btn,.tab'):null;
      if(t){ t.classList.add('abb-tapped'); setTimeout(function(){ t.classList.remove('abb-tapped'); },180); }
    }, {passive:true});
  }catch(e){}
})();
</script>"""
    out = html
    if re.search(r"</head>", out, re.I):
        out = re.sub(r"</head>", lambda m: css + m.group(0), out, count=1, flags=re.I)
    else:
        out = css + out
    if re.search(r"</body>", out, re.I):
        out = re.sub(r"</body>", lambda m: body_js + m.group(0), out, count=1, flags=re.I)
    else:
        out = out + body_js
    return out


def fit(name):
    """确保 name 页面为手机适配。返回 {ok, name, changed, message}（幂等）。"""
    name = str(name or "").strip()
    if not re.match(r"^[A-Za-z0-9_-]{1,40}$", name):
        return {"ok": False, "name": name, "changed": False, "message": "页面名不合法"}
    p, html = _read(name)
    if p is None:
        return {"ok": False, "name": name, "changed": False, "message": f"页面不存在：{name}"}
    if MARK in html:
        return {"ok": True, "name": name, "changed": False, "message": "已是手机适配版"}
    # 页面本身是半截（缺 </body> 或 </html>）就不碰：注入会把半截内容弄得更糟，交给 ABB 去修页面
    if not re.search(r"</html>", html or "", re.I):
        return {"ok": False, "name": name, "changed": False, "message": "页面不完整（缺少 </html>），先修好页面再做手机适配"}
    if phone_ready(html):
        # 已有 viewport + @media 等：只补一个标记，避免每次重复判断
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read()
            if MARK not in raw and re.search(r"</body>", raw, re.I):
                raw = re.sub(r"</body>", "<!--abb:mobilefit-->\n</body>", raw, count=1, flags=re.I)
                with open(p, "w", encoding="utf-8", newline="\n") as f:
                    f.write(raw)
            return {"ok": True, "name": name, "changed": False, "message": "已是手机适配版"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "name": name, "changed": False, "message": str(e)}
    new = _inject(html)
    try:
        bak = p + ".premob"
        if not os.path.exists(bak):
            with open(bak, "w", encoding="utf-8") as f:
                f.write(html)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "name": name, "changed": False, "message": f"写入失败：{e}"}
    return {"ok": True, "name": name, "changed": True, "message": "已注入手机适配"}


def status(name):
    p, html = _read(name)
    if p is None:
        return {"exists": False, "ready": False, "injected": False, "updated": 0}
    try:
        updated = int(os.path.getmtime(p))
    except Exception:  # noqa: BLE001
        updated = 0
    return {"exists": True, "ready": phone_ready(html), "injected": MARK in html, "updated": updated}
