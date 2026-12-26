# -*- coding: utf-8 -*-
"""ABB 恢复控制台（逃生舱）：主界面被改坏时的独立对话与恢复通道。

设计要点：
- 由 server.py 在固定路由 `/rescue` 直接提供，不依赖 aoa/ui.py、page_configs、
  assets/grpapps 或任何页面配置；哪怕主界面对话框被删、全屏接管盖住、ui.py 语法坏掉，
  这个页面仍然能打开。
- 自带一个可用的对话入口（走 /api/chat），用户可以直接在这里让 ABB 修新版。
- 一键恢复动作是纯程序操作，不依赖模型：退出全屏、回退页面上一版、恢复界面代码、
  恢复默认页面、自检修复、切回最新版本。
- 恢复动作全部写审计，且走写前快照/页面版本机制，可再退回来。
"""
import importlib
import json
import os
import sys

from . import guard, store

RESCUE_HTML = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ABB · 恢复控制台</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#f7f9fa;--white:#fff;--ink:#1f2937;--muted:#6b7280;--line:#e5e7eb;--cyan:#0891b2;--cyanbg:#ecfeff;--red:#dc2626;--redbg:#fef2f2}
@media(prefers-color-scheme:dark){:root{--bg:#111827;--white:#1f2937;--ink:#e5e7eb;--muted:#9ca3af;--line:#374151;--cyan:#22d3ee;--cyanbg:#083344;--red:#f87171;--redbg:#450a0a}}
body{font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--ink);height:100vh;display:flex;flex-direction:column}
header{background:var(--white);border-bottom:1px solid var(--line);padding:12px 20px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header b{font-size:17px;letter-spacing:.02em}
.badge{font-size:11px;padding:2px 8px;border-radius:99px;background:var(--cyanbg);color:var(--cyan)}
.user{margin-left:auto;color:var(--muted);font-size:12.5px}
.bar{background:var(--white);border-bottom:1px solid var(--line);padding:10px 20px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
button{font:inherit;cursor:pointer;border:1px solid var(--line);background:var(--white);color:var(--ink);border-radius:8px;padding:7px 12px}
button:hover{border-color:var(--cyan);color:var(--cyan)}
button.primary{background:var(--cyan);border-color:var(--cyan);color:#fff}
button.primary:hover{opacity:.9;color:#fff}
button:disabled{opacity:.5;cursor:not-allowed}
.info{font-size:12px;color:var(--muted);margin-left:auto}
#msg{font-size:12.5px;padding:6px 20px;min-height:22px;color:var(--cyan)}
#msg.err{color:var(--red)}
#log{flex:1;overflow:auto;padding:18px 20px;display:flex;flex-direction:column;gap:10px;max-width:920px;width:100%;margin:0 auto}
.m{background:var(--white);border:1px solid var(--line);border-radius:10px;padding:10px 14px;white-space:pre-wrap;word-break:break-word}
.m.me{background:var(--cyanbg);border-color:transparent;align-self:flex-end;max-width:82%}
.m.bot{align-self:flex-start;max-width:92%}
.m .tag{font-size:11px;color:var(--muted);margin-bottom:4px}
#login{background:var(--white);border:1px solid var(--line);border-radius:10px;padding:14px 16px;max-width:360px;width:92%;margin:24px auto;display:none}
#login input{width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);margin-bottom:8px;font:inherit}
#sendbar{background:var(--white);border-top:1px solid var(--line);padding:12px 20px;display:none}
#sendbox{max-width:920px;margin:0 auto;display:flex;gap:8px;align-items:flex-end}
#txt{flex:1;resize:none;min-height:42px;max-height:140px;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--bg);color:var(--ink);font:inherit}
</style></head><body>
<header><b>ABB</b><span class="badge">恢复控制台 · 逃生舱</span>
<span class="user" id="who">未登录</span></header>
<div class="bar">
  <button data-act="fullscreen_off">退出全屏接管</button>
  <button data-act="page_rollback">回退页面上一版</button>
  <button data-act="revert_ui">恢复界面代码</button>
  <button data-act="reset_page">恢复默认页面</button>
  <button data-act="selfcheck_repair">自检并修复</button>
  <button data-act="self_heal">一键自我修复</button>
  <button data-act="version_latest">切回最新版本</button>
  <span class="info" id="status">正在读取状态…</span>
</div>
<div id="msg"></div>
<div id="log"></div>
<div id="login">
  <div style="font-weight:600;margin-bottom:10px;">登录 ABB 以恢复</div>
  <input id="u" placeholder="账号" autocomplete="username">
  <input id="p" type="password" placeholder="密码" autocomplete="current-password">
  <button class="primary" id="doLogin">登录</button>
</div>
<div id="sendbar"><div id="sendbox">
  <textarea id="txt" placeholder="在这里直接对 ABB 说：把新版改正常……"></textarea>
  <button class="primary" id="doSend">发送</button>
</div></div>
<script>
var $=function(s){return document.querySelector(s)};
function note(t,err){var e=$('#msg');e.textContent=t;e.className=err?'err':''}
function add(role,text){var d=document.createElement('div');d.className='m '+role;
  var tag=document.createElement('div');tag.className='tag';tag.textContent=role==='me'?'我':'ABB';
  var body=document.createElement('div');body.textContent=text;d.appendChild(tag);d.appendChild(body);
  $('#log').appendChild(d);$('#log').scrollTop=$('#log').scrollHeight;return body}
async function api(url,body){var r=await fetch(url,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
  if(r.status===401)throw new Error('NEED_LOGIN');var d=await r.json();if(!d.ok)throw new Error(d.message||'请求失败');return d}
async function refresh(){
  try{var me=await api('/api/me');$('#who').textContent=me.name||me.username||'已登录';
    $('#login').style.display='none';$('#sendbar').style.display='block';
    var info=await api('/api/rescue/info');var d=info.info||{};
    $('#status').textContent='页面版本 rev '+(d.rev||'-')+(d.fullscreen?' · 全屏:'+d.fullscreen:' · 正常界面')+' · 界面快照 '+d.ui_snapshots+' 个';
  }catch(e){if(String(e.message)==='NEED_LOGIN'){$('#login').style.display='block';$('#sendbar').style.display='none';$('#who').textContent='未登录';$('#status').textContent='登录后可使用恢复动作';}
    else note(String(e.message),true)}
}
document.querySelectorAll('[data-act]').forEach(function(b){b.onclick=async function(){
  b.disabled=true;note('正在执行：'+b.textContent+'…');
  try{var r=await api('/api/rescue/action',{act:b.getAttribute('data-act')});note(r.message||'已完成');await refresh()}
  catch(e){note(String(e.message),true);if(String(e.message)==='NEED_LOGIN')$('#login').style.display='block'}
  finally{b.disabled=false}}});
$('#doLogin').onclick=async function(){try{await api('/api/login',{username:$('#u').value,password:$('#p').value});note('已登录');await refresh()}catch(e){note(String(e.message),true)}};
async function send(){var t=$('#txt').value.trim();if(!t)return;$('#txt').value='';add('me',t);
  var box=add('bot','思考中…');note('ABB 正在处理（可继续等待）…');
  try{var r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:t,page:'personal'})});
    if(r.status===401){box.textContent='登录已失效，请重新登录';$('#login').style.display='block';return}
    var txt=await r.text(),ans='',buf='';
    txt.split('\n').forEach(function(l){if(!l.startsWith('data: '))return;try{var e=JSON.parse(l.slice(6));
      if(e.event==='answer'||e.event==='stage'){buf=e.data&&(e.data.content||e.data.text);if(buf)ans=buf}
      if(e.event==='done'&&e.data&&e.data.answer)ans=e.data.answer;
      if(e.event==='error'&&e.data)ans='⚠ '+(e.data.message||'处理失败');
    }catch(_){}});
    box.textContent=ans||'（未返回文本，请查看对话记录）';note('完成');await refresh();
  }catch(e){box.textContent='⚠ '+String(e.message);note(String(e.message),true)}}
$('#doSend').onclick=send;
$('#txt').onkeydown=function(e){if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}};
refresh();
</script></body></html>"""


def _cfg(user):
    return store.page_cfg_get("personal", user.get("username", "")) or {"config": {}, "rev": 0}


def _status(user):
    rev = 0
    fullscreen = ""
    try:
        row = _cfg(user)
        rev = int(row.get("rev") or 0)
        fs = (row.get("config") or {}).get("fullscreen")
        if isinstance(fs, dict) and fs.get("url"):
            fullscreen = str(fs.get("url"))
    except Exception:  # noqa: BLE001
        pass
    snaps = 0
    try:
        from .hands import files
        snaps = len(guard.snapshots_for(os.path.join(files._roots()[0], "aoa", "ui.py")))
    except Exception:  # noqa: BLE001
        pass
    return {"rev": rev, "fullscreen": fullscreen, "ui_snapshots": snaps}


def rescue_info(user):
    return {"ok": True, "info": _status(user)}


def _page_revs(user):
    try:
        return list(store.page_revs("personal", user.get("username", ""), 30) or [])
    except Exception:  # noqa: BLE001
        return []


def _set_cfg(user, cfg, summary):
    store.page_cfg_set("personal", user.get("username", ""), cfg,
                       actor=user.get("username", ""), actor_name=user.get("name", ""),
                       summary=summary)


def handle_action(act, user):
    """一键恢复动作；不依赖模型，纯程序执行并写审计。"""
    if str((user or {}).get("scope") or "") != "all":
        return {"ok": False, "message": "恢复控制台仅管理员可用"}
    owner = user.get("username", "")
    act = str(act or "")
    if act == "fullscreen_off":
        row = _cfg(user)
        cfg = row.get("config") or {}
        if not cfg.get("fullscreen"):
            return {"ok": True, "message": "当前没有全屏接管，主界面已正常"}
        store.page_mark_newest("personal", owner, int(row.get("rev") or 0))
        cfg.pop("fullscreen", None)
        _set_cfg(user, cfg, "恢复控制台：退出全屏接管")
        return {"ok": True, "message": "已退出全屏接管，主界面已恢复"}

    if act in ("page_rollback", "version_latest"):
        revs = _page_revs(user)
        cur = int(_cfg(user).get("rev") or 0)
        if act == "version_latest":
            target = store.page_newest("personal", owner)
            if not target:
                return {"ok": True, "message": "当前已经是最新版本（rev %s）" % cur}
        else:
            older = [r for r in revs if int(r.get("rev", 0)) < cur]
            if not older:
                return {"ok": False, "message": "没有更早的页面版本可回退"}
            target = max(int(r.get("rev", 0)) for r in older)
            store.page_mark_newest("personal", owner, cur)
        snap = store.page_rev_get("personal", owner, target)
        if not snap or not snap.get("config"):
            return {"ok": False, "message": "读取 rev %s 失败" % target}
        cfg = json.loads(snap["config"]) if isinstance(snap["config"], str) else snap["config"]
        _set_cfg(user, cfg, "恢复控制台：切到%s rev %s" % ("最新版本" if act == "version_latest" else "上一版", target))
        if act == "version_latest":
            store.page_mark_newest("personal", owner, 0)
        return {"ok": True, "message": "已切到页面版本 rev %s（切换本身也记成新版本，可再切回）" % target}

    if act == "reset_page":
        from .hands import pages
        cfg = pages._normalize({})
        _set_cfg(user, cfg, "恢复控制台：恢复默认页面配置")
        return {"ok": True, "message": "已恢复默认页面配置（全屏/标签/组件/交互开关回到默认）"}

    if act == "revert_ui":
        from .hands import files
        ctx = {"user": user, "scope": user.get("scope", "all")}
        try:
            msg = files._run_revert(ctx, {"path": "aoa/ui.py"})
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "message": "恢复界面代码失败：" + str(e)}
        if "aoa.ui" in sys.modules:
            importlib.reload(sys.modules["aoa.ui"])
        store.audit(owner, user.get("name", ""), "", "personal", user.get("scope", ""),
                    "sys", "low", "rescue.revert_ui", str(msg)[:200], True)
        return {"ok": True, "message": msg + "（已热重载界面，无需重启）"}

    if act == "selfcheck_repair":
        from . import selfcheck
        r = selfcheck.run(repair_mode=True)
        store.audit(owner, user.get("name", ""), "", "personal", user.get("scope", ""),
                    "sys", "low", "rescue.selfcheck", str(r.get("issues") or [])[:200], bool(r.get("ok")))
        return {"ok": bool(r.get("ok")),
                "message": ("自检通过" if r.get("ok") else "自检仍有问题：" + "; ".join(r.get("issues") or [])[:200])
                           + ("；已自动回退坏文件" if r.get("repaired") else "")}

    if act == "self_heal":
        from . import healer
        r = healer.self_heal("all")
        try:
            st = healer.load_state()
            st["last_heal"] = {"ts": r.get("ts"), "focus": r.get("focus"), "ok": r.get("ok"),
                               "steps": [(s.get("layer"), s.get("ok"), str(s.get("detail"))[:100])
                                         for s in (r.get("steps") or [])]}
            healer.save_state(st)
        except Exception:  # noqa: BLE001
            pass
        store.audit(owner, user.get("name", ""), "", "personal", user.get("scope", ""),
                    "sys", "low", "rescue.self_heal", str([(s.get("layer"), s.get("ok")) for s in (r.get("steps") or [])])[:200],
                    bool(r.get("ok")))
        return {"ok": bool(r.get("ok")),
                "message": ("自我修复完成" if r.get("ok") else "自我修复部分未成功") +
                           "：" + "；".join(f"{s.get('layer')}={s.get('detail')}" for s in (r.get("steps") or []))[:300]}

    return {"ok": False, "message": "未知的恢复动作：" + act}
