"""门面 UI —— 单文件、无 CDN、无构建（可配置品牌色/字体；默认 #3496b3 + 系统字体回退）。"""

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ABB</title>
<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#3496b3">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="ABB">
<link rel="apple-touch-icon" href="/assets/icon-192.png">
<link rel="icon" href="/assets/favicon.ico">
<style>
@font-face{font-family:MiSans;src:url('/assets/MiSans-Regular.ttf') format('truetype');font-weight:400;font-display:swap;}
@font-face{font-family:MiSans;src:url('/assets/MiSans-Medium.ttf') format('truetype');font-weight:500;font-display:swap;}
:root{
  --brand:#3496b3; --brand-d:#2a7a94; --brand-l:#e1f2f6; --brand-xl:#f0f8f9;
  --ink:#333333; --ink-2:#777777; --ink-3:#9a9a9a;
  --line:#e4eaea; --white:#fff; --ok:#2e7d32; --warn:#b26a00; --bad:#b91c1c;
}
*{box-sizing:border-box;}
html,body{height:100%;margin:0;}
body{font-family:MiSans,-apple-system,"Microsoft YaHei","Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif;color:var(--ink);background:#fff;
  font-size:14px;line-height:1.65;-webkit-font-smoothing:antialiased;}
button,input,textarea{font-family:inherit;}
.hidden{display:none!important;}

/* ---------- 登录 ---------- */
#loginView{min-height:100%;display:flex;align-items:center;justify-content:center;padding:24px;
  background:var(--brand-xl);}
.card{width:100%;max-width:400px;background:var(--white);border:1px solid var(--line);border-radius:16px;
  padding:40px 36px 34px;}
.card .logo{display:flex;justify-content:center;margin-bottom:26px;}
.card .logo img{height:44px;}
.logo-txt{font:500 26px/1 MiSans,-apple-system,"Microsoft YaHei",sans-serif;letter-spacing:3px;color:var(--ink);}
.card h1{font-size:22px;font-weight:500;text-align:center;margin:0 0 4px;letter-spacing:.5px;}
.card .sub{font-size:12.5px;color:var(--ink-2);text-align:center;margin:0 0 26px;}
.field{margin-bottom:16px;}
.field label{display:block;font-size:13px;color:var(--ink);margin-bottom:8px;font-weight:500;}
.field input{width:100%;height:44px;padding:0 14px;border:1px solid var(--line);border-radius:10px;font-size:14px;
  color:var(--ink);background:#fff;transition:border-color .15s;}
.field input:focus{outline:none;border-color:var(--brand);background:#fff;}
.btn-primary{width:100%;height:44px;border:0;border-radius:10px;background:var(--brand);color:#fff;font-size:15px;
  font-weight:500;cursor:pointer;transition:background .15s;}
.btn-primary:hover{background:var(--brand-d);}
.btn-primary:disabled{opacity:.6;cursor:not-allowed;}
.err{color:var(--bad);font-size:12.5px;min-height:20px;margin:6px 0 4px;text-align:center;}
.foot{text-align:center;font-size:11.5px;color:var(--ink-3);margin-top:20px;line-height:1.8;}

/* ---------- 顶栏 ---------- */
#appView{height:100%;display:flex;flex-direction:column;position:relative;}
#fullscreenBox{position:absolute;inset:0;z-index:80;background:#000;}
#fullscreenBox iframe{display:block;width:100%;height:100%;border:0;}
#fsExit{position:absolute;top:10px;right:10px;z-index:81;border:0;border-radius:999px;background:rgba(0,0,0,.55);
  color:#fff;font-size:12px;padding:6px 12px;cursor:pointer;}
#fsExit:hover{background:rgba(0,0,0,.8);}
body.fs-on .topbar, body.fs-on .subbar, body.fs-on .chatpane, body.fs-on .body{overflow:hidden;}
.topbar{height:58px;flex:0 0 58px;background:#fff;border-bottom:1px solid var(--line);
  display:flex;align-items:center;padding:0 18px;gap:16px;}
.topbar .brand{display:flex;align-items:center;gap:10px;}
.topbar .brand img{height:30px;}
.topbar .name{font-size:15px;font-weight:500;line-height:1.2;}
.topbar .name small{display:block;font-size:10.5px;color:var(--ink-3);font-weight:400;letter-spacing:.3px;}
.tabs{display:flex;gap:6px;margin-left:14px;padding:4px;border-radius:10px;}
.tab{border:0;background:transparent;color:var(--ink-2);font-size:13px;padding:6px 14px;border-radius:8px;cursor:pointer;}
.tab:hover{color:var(--ink);}
.tab.on{background:var(--white);color:var(--brand-d);font-weight:500;border:1px solid var(--line);}
.tab:disabled{opacity:.42;cursor:not-allowed;}
.me{margin-left:auto;display:flex;align-items:center;gap:10px;font-size:13px;color:var(--ink-2);}
.me .who{color:var(--ink);font-weight:500;}
.avatar{width:30px;height:30px;border-radius:50%;background:var(--brand-l);color:var(--brand-d);
  display:flex;align-items:center;justify-content:center;font-weight:500;font-size:13px;}
.pill{font-size:11px;padding:2px 9px;border-radius:20px;background:var(--brand-l);color:var(--brand-d);white-space:nowrap;}
.ghost{border:0;background:transparent;color:var(--ink-2);border-radius:8px;padding:5px 12px;
  font-size:12.5px;cursor:pointer;}
.ghost:hover{background:var(--brand-xl);color:var(--brand-d);}

/* ---------- 布局 ---------- */
.body{flex:1;display:flex;min-height:0;}
.side{width:236px;flex:0 0 236px;background:#fff;border-right:1px solid var(--line);overflow:auto;padding:16px 14px 24px;}
.side h3{font-size:11px;font-weight:500;color:var(--ink-3);letter-spacing:1px;margin:0 0 8px;}
.scard{border:1px solid var(--line);border-radius:12px;padding:12px 13px;margin-bottom:12px;background:#fff;}
.scard .t{font-size:12.5px;font-weight:500;margin-bottom:5px;}
.scard .d{font-size:11.5px;color:var(--ink-2);line-height:1.7;}
.scard .d b{color:var(--brand-d);font-weight:500;}
.dash .w.panelw{grid-column:span 2;}
.dash .w .scard{border:0;padding:0;margin:0;background:transparent;border-radius:0;}
.dash .w .rsw{margin-bottom:0;}
.side.empty{display:none;}
.sig{font-size:11.5px;padding:6px 8px;border-radius:8px;background:#fff5f3;color:#9b3b2a;margin-top:6px;line-height:1.5;}
.sig.low{background:#fff9ec;color:#8a5a00;}
.memitem{font-size:11.5px;color:var(--ink-2);padding:5px 6px;border-radius:6px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.memitem:hover{background:var(--brand-xl);color:var(--brand-d);}
.memitem .ty{font-size:9.5px;color:var(--ink-3);border:1px solid var(--line);border-radius:4px;padding:0 4px;margin-right:4px;}
.main{flex:1;min-width:0;display:flex;flex-direction:column;}
.subbar{height:44px;flex:0 0 44px;display:flex;align-items:center;gap:4px;padding:0 18px;border-bottom:1px solid var(--line);background:#fff;}
.subtab{border:0;background:transparent;color:var(--ink-2);font-size:13px;padding:6px 12px;border-radius:8px;cursor:pointer;position:relative;}
.subtab:hover{color:var(--ink);}
.subtab.on{background:transparent;color:var(--brand-d);font-weight:500;}
.subtab .bd{display:inline-block;min-width:16px;height:16px;line-height:16px;border-radius:8px;background:var(--brand);color:#fff;
  font-size:10px;text-align:center;margin-left:4px;padding:0 4px;}
.pane{flex:1;min-height:0;overflow:auto;padding:18px 22px;}
.pane.chatpane{display:flex;flex-direction:column;padding:0;overflow:hidden;}

/* ---------- 对话 ---------- */
.msgs{flex:1;overflow:auto;padding:20px 24px 8px;}
.msg{display:flex;gap:10px;margin-bottom:16px;max-width:920px;}
.msg .bubble{padding:11px 14px;border-radius:12px;font-size:13.5px;line-height:1.75;white-space:pre-wrap;word-break:break-word;overflow-wrap:anywhere;min-width:0;}
.msg.user{flex-direction:row-reverse;margin-left:auto;}
.msg.user .bubble{background:var(--brand-l);color:var(--ink);border-top-right-radius:4px;}
.msg.bot .bubble{background:transparent;border:0;border-top-left-radius:4px;padding:11px 0;}
.msg .ava{width:28px;height:28px;border-radius:50%;flex:0 0 28px;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:500;margin-top:2px;}
.msg.user .ava{background:#cfe7ee;color:var(--brand-d);}
.msg.bot .ava{background:var(--brand);color:#fff;}
.trace{margin-top:8px;border-top:1px dashed var(--line);padding-top:8px;font-size:12px;color:var(--ink-2);}
.trace summary{cursor:pointer;color:var(--brand-d);font-size:12px;user-select:none;outline:none;}
.flow{position:relative;margin:0 0 12px;padding:0 0 10px 14px;border-left:1px solid var(--line);border-bottom:1px solid var(--line);}
.flow-item{position:relative;display:flex;gap:7px;align-items:baseline;margin-bottom:5px;font-size:12.5px;line-height:1.6;color:var(--ink-2);}
.flow-item:last-child{margin-bottom:0;}
.flow-item::before{content:'';position:absolute;left:-17.5px;top:8px;width:6px;height:6px;border-radius:50%;background:var(--brand);}
.flow-item.warn::before{background:var(--warn);}
.flow-item.done::before{background:var(--ok);}
.flow-tag{flex:0 0 auto;font-size:11px;color:var(--ink-3);}
.flow-item.warn .flow-tag,.flow-item.warn .flow-txt{color:var(--warn);}
.flow-txt{min-width:0;word-break:break-word;overflow-wrap:anywhere;}
.tstep{margin-top:4px;line-height:1.65;}
.tstep b{color:var(--ink-2);font-weight:500;}
.chg{margin-top:6px;border:1px solid var(--line);border-radius:8px;padding:7px 9px;background:#fbfdfd;font-size:11.5px;color:var(--ink-2);}
.chg .hd{font-weight:500;color:var(--ink);display:flex;gap:6px;align-items:center;flex-wrap:wrap;}
.chg pre{margin:5px 0 0;white-space:pre-wrap;font-family:inherit;font-size:11.5px;color:var(--ink-2);max-height:170px;overflow:auto;}
.badge{font-size:10.5px;padding:1px 7px;border-radius:20px;white-space:nowrap;font-weight:500;}
.risk-low{background:#e8f5e9;color:#2e7d32;}
.risk-medium{background:#fff4e0;color:#b26a00;}
.risk-high{background:#ffedd5;color:#c2410c;}
.risk-danger{background:#fee2e2;color:#b91c1c;}
.st-pending{background:#fff4e0;color:#b26a00;}
.st-approved{background:#e1f2f6;color:#2a7a94;}
.st-rejected{background:#fee2e2;color:#b91c1c;}
.st-stale{background:#eceff0;color:#777;}
.st-done,.st-executed{background:#e8f5e9;color:#2e7d32;}
.st-blocked{background:#eceff0;color:#555;}
.st-error,.st-failed{background:#fee2e2;color:#b91c1c;}
.st-ticket{background:#fff4e0;color:#b26a00;}
.welcome{max-width:760px;margin:34px auto 10px;border-radius:16px;padding:22px 24px;}
.welcome h2{font-size:17px;font-weight:500;margin:0 0 6px;}
.welcome p{font-size:12.5px;color:var(--ink-2);margin:0 0 12px;line-height:1.8;}
.chips{display:flex;flex-wrap:wrap;gap:8px;}
.chip{border:1px solid #c9e4eb;background:var(--brand-xl);color:var(--brand-d);font-size:12px;padding:6px 11px;border-radius:20px;cursor:pointer;}
.chip:hover{background:var(--brand-l);}
/* ---------- 输入区（微信风格：语音 / 输入 / 加号 / 发送） ---------- */
.composer{flex:0 0 auto;padding:8px 16px calc(12px + env(safe-area-inset-bottom));border-top:1px solid var(--line);background:#fff;}
.composer-inner{max-width:920px;margin:0 auto;}
.inputbar{display:flex;align-items:center;gap:6px;background:#fff;border:1px solid var(--line);border-radius:16px;padding:6px 8px;transition:border-color .15s;}
.inputbar:focus-within{border-color:var(--brand);}
.icobtn{flex:0 0 36px;width:36px;height:36px;border:0;border-radius:50%;background:transparent;color:#5b6b70;display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0;transition:background .15s,color .15s;}
.icobtn:hover{background:var(--brand-xl);color:var(--brand-d);}
.icobtn:active{background:var(--brand-l);}
.icobtn svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;display:block;}
.icobtn.rec{color:#e74c3c;background:#fdecea;animation:vpulse 1.2s ease-in-out infinite;}
@keyframes vpulse{0%,100%{box-shadow:0 0 0 0 rgba(231,76,60,.35);}50%{box-shadow:0 0 0 6px rgba(231,76,60,0);}}
.inputbar textarea{flex:1;min-width:0;border:0;outline:none;resize:none;font-size:14px;line-height:22px;height:22px;min-height:22px;max-height:120px;background:transparent;color:var(--ink);padding:0 2px;margin:8px 0;box-sizing:content-box;display:block;}
.inputbar textarea::placeholder{color:#9aa7ab;}
.sendbtn{flex:0 0 36px;width:36px;height:36px;border:0;border-radius:50%;background:var(--brand);color:#fff;display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0;transition:background .15s,opacity .15s,transform .1s;}
.sendbtn:hover{background:var(--brand-d);}
.sendbtn:active{transform:scale(.94);}
.sendbtn:disabled{background:#d5e1e5;cursor:not-allowed;opacity:.85;}
.sendbtn svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round;display:block;}
.attach-bar{display:flex;flex-wrap:wrap;gap:8px;margin:0 2px 8px;}
.attach-bar:empty{display:none;}
.att{position:relative;display:flex;align-items:center;gap:8px;background:#fff;border:1px solid var(--line);border-radius:12px;padding:5px 8px;max-width:240px;box-shadow:0 2px 8px rgba(52,150,179,.06);}
.att img{width:52px;height:52px;object-fit:cover;border-radius:8px;display:block;background:var(--brand-xl);}
.att .docico{width:36px;height:36px;flex:0 0 36px;border-radius:9px;background:var(--brand-l);color:var(--brand-d);display:flex;align-items:center;justify-content:center;}
.att .docico svg{width:19px;height:19px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;}
.att .docico .ext{font-size:8.5px;font-weight:600;letter-spacing:.2px;}
.att .meta{min-width:0;display:flex;flex-direction:column;line-height:1.35;}
.att .nm{font-size:12px;color:var(--ink);max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.att .sz{font-size:10.5px;color:var(--ink-3);}
.att .spin{font-size:11px;color:var(--ink-2);}
.att .rm{position:absolute;top:-6px;right:-6px;width:18px;height:18px;border-radius:50%;background:#8a979b;color:#fff;border:0;font-size:12px;line-height:18px;cursor:pointer;padding:0;display:flex;align-items:center;justify-content:center;}
.att .rm:hover{background:#e74c3c;}
.att.uploading{opacity:.72;}
.plus-panel{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;padding:12px 2px 2px;}
.plus-panel.hidden{display:none!important;}
.pi{border:1px solid var(--line);background:var(--white);border-radius:14px;padding:12px 6px 9px;display:flex;flex-direction:column;align-items:center;gap:7px;cursor:pointer;font-size:12px;color:var(--ink-2);transition:border-color .15s,background .15s;}
.pi:hover{border-color:var(--brand);background:var(--brand-xl);color:var(--brand-d);}
.pi .pic{width:48px;height:48px;border-radius:14px;background:var(--brand-xl);color:var(--brand-d);display:flex;align-items:center;justify-content:center;}
.pi .pic svg{width:26px;height:26px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;}
.hintline{max-width:920px;margin:6px auto 0;font-size:11px;color:var(--ink-3);display:flex;justify-content:space-between;gap:8px;}
.chatpane{position:relative;}
.dropmask{position:absolute;inset:8px;border:2px dashed var(--brand);border-radius:16px;background:rgba(52,150,179,.08);display:none;align-items:center;justify-content:center;flex-direction:column;gap:6px;color:var(--brand-d);font-size:14px;z-index:30;pointer-events:none;}
.dropmask.on{display:flex;}
.dropmask svg{width:38px;height:38px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;}
.msgs{background:#fff;}
.msg .bubble{border-radius:16px;}
.msg.user .bubble{background:var(--brand-l);color:var(--ink);border-top-right-radius:5px;}
.msg.bot .bubble{border-top-left-radius:5px;}
.msg .bubble .chat-img{max-width:min(320px,100%);max-height:280px;border-radius:10px;display:block;margin:5px 0;cursor:zoom-in;}
.msg .bubble .filecard{display:flex;align-items:center;gap:9px;margin:6px 0;padding:8px 10px;border-radius:10px;background:#f4f8f9;border:1px solid var(--line);text-decoration:none;color:var(--ink);max-width:320px;}
.msg.user .bubble .filecard{background:rgba(255,255,255,.95);border-color:transparent;color:var(--ink);}
.msg .bubble .filecard .fico{width:34px;height:34px;flex:0 0 34px;border-radius:9px;background:var(--brand-l);color:var(--brand-d);display:flex;align-items:center;justify-content:center;font-size:8.5px;font-weight:600;letter-spacing:.2px;}
.msg .bubble .filecard .fmeta{min-width:0;display:flex;flex-direction:column;line-height:1.35;text-align:left;}
.msg .bubble .filecard .fnm{font-size:12.5px;word-break:break-all;}
.msg .bubble .filecard .fsz{font-size:10.5px;color:var(--ink-3);}

/* ---------- 列表卡片 ---------- */
.pane h2{font-size:15px;font-weight:500;margin:0 0 12px;display:flex;align-items:center;gap:10px;}
.pane h2 small{font-size:12px;color:var(--ink-3);font-weight:400;}
.tcard{background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:12px;}
.tcard .hd{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:13.5px;font-weight:500;}
.tcard .meta{font-size:12px;color:var(--ink-2);margin-top:4px;line-height:1.7;}
.tcard pre{margin:8px 0 0;background:#fbfdfd;border:1px solid var(--line);border-radius:8px;padding:9px 11px;font-size:12px;white-space:pre-wrap;font-family:inherit;color:var(--ink-2);max-height:240px;overflow:auto;}
.tcard .actions{display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap;}
.tcard .actions input{height:32px;border:1px solid var(--line);border-radius:8px;padding:0 10px;font-size:12.5px;flex:1;min-width:180px;}
.btn{border:0;border-radius:8px;padding:7px 14px;font-size:12.5px;cursor:pointer;font-weight:500;}
.btn-ok{background:var(--brand);color:#fff;}
.btn-ok:hover{background:var(--brand-d);}
.btn-no{background:#fff;color:var(--bad);border:1px solid #f0c9c9;}
.btn-no:hover{background:#fff5f5;}
.btn-2{background:#c2410c;color:#fff;}
.empty{font-size:12.5px;color:var(--ink-3);padding:26px;text-align:center;border:1px dashed var(--line);border-radius:12px;background:#fbfdfd;}
.mfile{background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 13px;margin-bottom:8px;cursor:pointer;}
.mfile:hover{border-color:#c9e4eb;background:#fcfefe;}
.mfile .n{font-size:13px;font-weight:500;display:flex;gap:8px;align-items:center;flex-wrap:wrap;}
.mfile .d{font-size:11.5px;color:var(--ink-2);margin-top:2px;}
.mpre{background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px 16px;white-space:pre-wrap;font-size:12.5px;line-height:1.75;}
.aud{background:#fff;border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin-bottom:6px;font-size:12px;color:var(--ink-2);}
.aud b{color:var(--ink);font-weight:500;}
.aud .ev{color:var(--brand-d);}
.aud.bad{border-color:#f3d0d0;background:#fffafa;}
.toast{position:fixed;right:20px;bottom:22px;background:#333;color:#fff;padding:9px 15px;border-radius:10px;font-size:12.5px;opacity:0;transition:opacity .2s;pointer-events:none;z-index:99;}
.toast.on{opacity:.92;}

/* ---------- 对话区左右分栏 + 右侧工具栏（position=sidebar 的组件） ---------- */
.chatwrap{flex:1;min-height:0;display:flex;}
.chatcol{flex:1;min-width:0;display:flex;flex-direction:column;}
.rside{width:316px;flex:0 0 316px;border-left:1px solid var(--line);background:#fbfdfd;overflow:auto;padding:10px 12px 20px;}
.rside-hd{display:flex;align-items:center;justify-content:space-between;padding:2px 2px 9px;font-size:11px;color:var(--ink-3);letter-spacing:1px;font-weight:500;}
.rside-close{padding:2px 9px!important;font-size:11.5px!important;}
.rsw{background:#fff;border:1px solid var(--line);border-radius:10px;margin-bottom:8px;overflow:hidden;}
.rsw>summary{cursor:pointer;list-style:none;padding:9px 11px;font-size:12.5px;font-weight:500;display:flex;align-items:center;gap:6px;color:var(--ink);outline:none;}
.rsw>summary::-webkit-details-marker{display:none;}
.rsw>summary::before{content:'▸';font-size:10px;color:var(--brand-d);}
.rsw[open]>summary::before{content:'▾';}
.rsw>summary .rsw-ty{margin-left:auto;font-size:10px;color:var(--ink-3);font-weight:400;}
.rsw .rsw-bd{padding:0 11px 11px;}

/* ---------- 页面定制：组件面板（个人/部门/公司页面按配置渲染） ---------- */
.dash{flex:0 1 auto;max-height:44vh;overflow:auto;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;padding:14px 24px 0;align-content:start;}
".dash .w{background:#fff;border:1px solid var(--line);border-radius:12px;padding:11px 13px;min-width:0;overflow:hidden;box-shadow:0 2px 10px rgba(52,150,179,.04);}
/* iframe 组件：内嵌页自带完整界面 → 不再套外框/标题，避免「电脑状态」外面再写一遍「电脑状态」 */
.dash .w.wiframe{padding:0;border:0;border-radius:12px;overflow:hidden;background:transparent;box-shadow:none;}
.dash .w.wiframe .wt{display:none;}
.dash .w.wiframe .wb{padding:0;}
.dash .w.wiframe iframe{display:block;width:100%;border:0;border-radius:12px;}
.dash .wb{overflow:hidden;}
.dash .w.span2{grid-column:span 2;}
.dash .w.span3{grid-column:span 3;}
.dash .wt{font-size:12.5px;font-weight:500;margin-bottom:8px;display:flex;justify-content:space-between;gap:8px;align-items:center;}
.dash .wsub{font-size:10.5px;color:var(--ink-3);font-weight:400;}
.dash .wnote{font-size:12px;color:var(--ink-2);white-space:pre-wrap;line-height:1.75;}
.tabdash{max-height:none;padding:0;margin-top:4px;}
.tabdash .empty{grid-column:1/-1;}
#customTabs{display:flex;gap:4px;margin-left:4px;}
/* 整页工具标签：一个标签 = 一个完整 HTML 小工具，占满整个标签页 */
#view-tab.fullpage{padding:0;overflow:hidden;display:flex;flex-direction:column;}
#view-tab.fullpage #tabHead{display:none;}
#view-tab.fullpage #tabDash{flex:1;min-height:0;display:flex;flex-direction:column;padding:0;margin:0;max-width:none;}
#view-tab.fullpage #tabDash .w{flex:1;min-height:0;display:flex;flex-direction:column;border:0;border-radius:0;box-shadow:none;background:transparent;}
#view-tab.fullpage #tabDash .w .wt{display:none;}
#view-tab.fullpage #tabDash .w .wb{flex:1;min-height:0;padding:0;}
#view-tab.fullpage #tabDash iframe.apppage{width:100%;height:100%;border:0;border-radius:0;display:block;background:#000;}
.swapwrap{padding:4px 2px 0;}
.swap-hd{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:12px;}
.swap-hd h2{font-size:15px;margin:0;}
.swap-note{font-size:12px;color:var(--ink-3);}
.swapgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px;}
.swapcard{background:var(--white);border:1px solid var(--line);border-radius:14px;padding:14px 16px;display:flex;flex-direction:column;gap:4px;
  box-shadow:0 1px 3px rgba(0,0,0,.04);transition:border-color .15s,transform .15s;}
.swapcard:hover{border-color:#8fcbdc;transform:translateY(-1px);}
.sw-ic{font-size:26px;line-height:1;margin-bottom:2px;}
.sw-tt{font-size:14px;font-weight:600;color:var(--ink);}
.sw-sub{font-size:11px;color:var(--ink-3);word-break:break-all;}
.sw-open{margin-top:8px;align-self:flex-start;border:0;border-radius:9px;background:var(--brand);color:#fff;font-size:12.5px;font-weight:500;padding:7px 14px;cursor:pointer;}
.sw-open:hover{background:var(--brand-d);}
.swap-cur{display:flex;align-items:center;justify-content:space-between;gap:10px;background:#fff6e8;border:1px solid #f0d8ae;border-radius:10px;padding:9px 13px;margin-bottom:12px;font-size:12.5px;color:#7a5a22;}
.swap-cur .btn-1{border:0;border-radius:8px;background:#b97a1e;color:#fff;padding:5px 12px;font-size:12px;cursor:pointer;}
#customTabs .subtab{border:0;color:var(--ink-3);}
#customTabs .subtab.on{border:0;color:var(--brand-d);font-weight:500;box-shadow:inset 0 -2px 0 var(--brand);}
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:8px;}
.kpi .k{background:var(--brand-xl);border-radius:9px;padding:8px 10px;min-width:0;}
.kpi .kv{font-size:17px;font-weight:500;color:var(--brand-d);line-height:1.35;word-break:break-word;}
.kpi .kl{font-size:11px;color:var(--ink-2);margin-top:1px;}
.kpi .kh{font-size:10px;color:var(--ink-3);}
.bars .row{display:grid;grid-template-columns:72px minmax(0,1fr) 52px;gap:7px;align-items:center;font-size:11.5px;margin-bottom:6px;color:var(--ink-2);}
.bars .row:last-child{margin-bottom:0;}
.bars .lb{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.bars .tr{height:8px;background:var(--brand-xl);border-radius:6px;overflow:hidden;}
.bars .fl{height:100%;background:var(--brand);border-radius:6px;min-width:2px;}
.bars .vl{text-align:right;color:var(--ink);font-variant-numeric:tabular-nums;}
.wline{display:block;width:100%;height:auto;max-height:150px;}
.wlinks{display:flex;flex-wrap:wrap;gap:8px;}
.wlinks a{display:block;border:1px solid #c9e4eb;background:var(--brand-xl);color:var(--brand-d);text-decoration:none;border-radius:9px;padding:7px 11px;font-size:12px;max-width:100%;}
.wlinks a:hover{background:var(--brand-l);}
.wlinks a small{display:block;font-size:10.5px;color:var(--ink-3);font-weight:400;}
.wring{display:flex;justify-content:center;}
.wring svg{width:116px;height:116px;}
body[data-density="compact"] .msgs{padding:12px 20px 4px;}
body[data-density="compact"] .msg{margin-bottom:10px;}
body[data-density="compact"] .msg .bubble{padding:8px 11px;font-size:13px;line-height:1.65;}
/* ---------- 群聊：会话列表 + 多人对话 ---------- */
.grpwrap{display:flex;gap:0;height:100%;min-height:0;}
.grplist{width:238px;flex:0 0 238px;border-right:1px solid var(--line);background:#fff;display:flex;flex-direction:column;min-height:0;}
.grplist-hd{padding:12px 12px 8px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:8px;}
.grplist-hd h3{margin:0;font-size:13px;font-weight:500;flex:1;}
.grplist-hd .mini{font-size:11.5px;padding:4px 8px;}
.grp-scroll{flex:1;overflow:auto;padding:8px;}
.grp-head{font-size:11px;color:var(--ink-3);padding:8px 6px 4px;letter-spacing:.5px;}
.grp-item{padding:9px 10px;border-radius:9px;cursor:pointer;margin-bottom:3px;display:flex;gap:9px;align-items:center;}
.grp-item:hover{background:var(--brand-xl);}
.grp-item.on{background:var(--brand-l);}
.grp-item .gi{width:32px;height:32px;flex:0 0 32px;border-radius:9px;background:var(--brand-l);color:var(--brand-d);display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:500;}
.grp-item.on .gi{background:var(--brand);color:#fff;}
.grp-item .gm{flex:1;min-width:0;}
.grp-item .gm b{display:block;font-size:12.5px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.grp-item .gm small{display:block;font-size:11px;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.grp-item .gc{font-size:10.5px;color:var(--ink-3);background:var(--brand-xl);border-radius:20px;padding:1px 7px;}
.grp-main{flex:1;min-width:0;display:flex;flex-direction:column;background:#f7fbfc;}
.grp-hd{padding:12px 18px;border-bottom:1px solid var(--line);background:#fff;display:flex;align-items:center;gap:10px;flex-wrap:wrap;}
.grp-hd .gt{font-size:14px;font-weight:500;}
.grp-hd .gactors{display:flex;gap:6px;margin-left:auto;flex-wrap:wrap;}
.grp-hd .gmem{font-size:11.5px;color:var(--ink-2);}
.grp-hd .gmem .dot{display:inline-block;width:6px;height:6px;border-radius:50%;background:#3aaa6a;margin-left:2px;}
.grp-msgs{flex:1;overflow:auto;padding:16px 20px 8px;min-height:0;}
.grp-empty{margin:auto;text-align:center;color:var(--ink-3);font-size:13px;padding:40px 20px;line-height:2;}
.grp-item-msg{display:flex;gap:10px;margin-bottom:14px;max-width:88%;}
.grp-item-msg.me{flex-direction:row-reverse;margin-left:auto;}
.grp-item-msg .ava{width:30px;height:30px;flex:0 0 30px;border-radius:50%;background:var(--brand-l);color:var(--brand-d);display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:500;margin-top:1px;}
.grp-item-msg.me .ava{background:var(--brand);color:#fff;}
.grp-item-msg .mb{min-width:0;}
.grp-item-msg .mn{font-size:11px;color:var(--ink-3);margin-bottom:3px;}
.grp-item-msg.me .mn{text-align:right;}
.grp-item-msg .bub{display:inline-block;background:#fff;border:1px solid var(--line);border-radius:14px;padding:9px 13px;font-size:13px;line-height:1.7;white-space:pre-wrap;word-break:break-word;}
.grp-item-msg.me .bub{background:linear-gradient(135deg,var(--brand),var(--brand-d));color:#fff;border-color:transparent;border-top-right-radius:4px;}
.grp-item-msg.ai .bub{background:var(--brand-xl);border-color:#c9e4eb;border-top-left-radius:4px;}
.grp-item-msg .bub img.chat-img{max-width:min(300px,100%);max-height:260px;border-radius:9px;display:block;margin:4px 0;cursor:zoom-in;}
.grp-typing{font-size:11.5px;color:var(--ink-3);padding:2px 4px 8px;}
.grp-compose{border-top:1px solid var(--line);background:#fff;padding:10px 14px;}
.grp-compose .cin{display:flex;gap:8px;align-items:flex-end;}
.grp-compose textarea{flex:1;min-height:40px;max-height:110px;resize:none;border:1px solid var(--line);border-radius:10px;padding:9px 12px;font-size:13px;line-height:1.55;color:var(--ink);background:#fcfdfd;}
.grp-compose textarea:focus{outline:none;border-color:var(--brand);box-shadow:0 0 0 3px rgba(52,150,179,.12);}
.grp-compose .sbtn{height:40px;padding:0 18px;border:0;border-radius:10px;background:var(--brand);color:#fff;font-size:13px;font-weight:500;cursor:pointer;}
.grp-compose .sbtn:hover{background:var(--brand-d);}
.grp-compose .sbtn:disabled{opacity:.5;cursor:not-allowed;}
.grp-compose .priv{font-size:11.5px;color:var(--ink-2);display:flex;align-items:center;gap:4px;margin-top:6px;}
.pickmask{position:fixed;inset:0;background:rgba(20,40,50,.32);z-index:80;display:flex;align-items:center;justify-content:center;padding:20px;}
.pickbox{background:#fff;border-radius:16px;width:100%;max-width:440px;max-height:80vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 20px 60px rgba(0,0,0,.2);}
.pickbox h3{margin:0;padding:16px 18px 10px;font-size:15px;font-weight:500;}
.pickbox .psearch{padding:0 18px 10px;}
.pickbox .psearch input{width:100%;height:36px;border:1px solid var(--line);border-radius:9px;padding:0 12px;font-size:13px;}
.pickbox .plist{flex:1;overflow:auto;padding:0 18px;}
.pickbox .prow{display:flex;align-items:center;gap:10px;padding:8px 4px;border-bottom:1px solid var(--line);font-size:13px;}
.pickbox .prow .pn{flex:1;}
.pickbox .prow .pd{font-size:11px;color:var(--ink-3);}
.pickbox .pfoot{padding:12px 18px;border-top:1px solid var(--line);display:flex;justify-content:flex-end;gap:8px;}
@media(max-width:900px){.side{display:none}.topbar .name small{display:none}.tabs{margin-left:4px}.me .who{display:none}.dash{grid-template-columns:1fr 1fr;padding:10px 14px 0}.dash .w.span2,.dash .w.span3{grid-column:span 2}.rside{position:fixed;top:0;right:0;bottom:0;width:min(316px,86vw);z-index:60;box-shadow:-8px 0 30px rgba(0,0,0,.16)}}
/* ---------- 手机自适应 ---------- */
@media(max-width:600px){
  .topbar{padding:0 10px;gap:6px;}
  .topbar .brand img{height:28px;}
  .topbar .name{font-size:13px;}
  .me .pill{display:none;}
  .me .avatar{width:28px;height:28px;font-size:12px;}
  .tabs{overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;}
  .tabs::-webkit-scrollbar{display:none;}
  .subbar{overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;padding:0 8px;}
  .subbar::-webkit-scrollbar{display:none;}
  .dash{grid-template-columns:1fr!important;padding:8px 10px 0;gap:8px;}
  .dash .w.span2,.dash .w.span3{grid-column:span 1;}
  .msgs{padding:10px 10px 4px;}
  .msg .bubble{max-width:95%;font-size:13.5px;padding:9px 11px;}
  .composer{padding:6px 8px calc(8px + env(safe-area-inset-bottom));}
  .inputbar{border-radius:16px;padding:5px 6px;gap:4px;}
  .icobtn,.sendbtn{flex-basis:34px;width:34px;height:34px;}
  .inputbar textarea{font-size:16px;padding:0 2px;margin:7px 0;}
  .hintline{display:none;}
  .plus-panel{gap:8px;padding:10px 0 0;}
  .att .nm{max-width:120px;}
  .attach-bar{gap:6px;margin-bottom:6px;}
  .rside{width:100vw!important;}
  .card{margin:0 8px;padding:28px 20px 22px;}
  .card h1{font-size:19px;}
  .wring svg{width:90px;height:90px;}
  .bars .lb{font-size:11px;}
  .wlinks{flex-direction:column;}
  .wlinks a{width:100%;}
  #view-tab h2{font-size:15px;}
  .tabdash{padding:8px 10px 0;}
}
@media(max-width:380px){
  .topbar .brand img{height:24px;}
  .topbar .name{font-size:12px;}
  .dash{padding:6px 6px 0;}
  .msgs{padding:8px 6px 4px;}
  .msg .bubble{max-width:98%;font-size:13px;}
}

/* ---------- 布局优化：只改间距/尺寸/对齐/滚动，沿用上面既有配色 ---------- */
.topbar{height:62px;flex-basis:62px;padding:0 22px;gap:20px;}
.topbar .brand img{height:32px;}
.topbar .brand .name{white-space:nowrap;}
.topbar .name small{margin-top:2px;}
.tabs{flex:0 1 auto;min-width:0;overflow-x:auto;scrollbar-width:none;margin-left:10px;}
.tabs::-webkit-scrollbar{display:none;}
.tab{white-space:nowrap;padding:7px 16px;}
.me{gap:12px;}
.subbar{height:48px;flex-basis:48px;padding:0 22px;gap:6px;}
.subtab{padding:8px 14px;white-space:nowrap;}
.subtab.on{box-shadow:inset 0 -2px 0 var(--brand);}
.side{padding:20px 16px 28px;}
.pane{padding:22px 26px;}
.pane h2{margin-bottom:16px;}
.msgs{padding:26px 30px 10px;}
.msg{max-width:880px;margin-left:auto;margin-right:auto;margin-bottom:20px;gap:12px;}
.msg .ava{align-self:flex-start;margin-top:3px;}
.msg .bubble{padding:12px 16px;line-height:1.8;}
.msg.bot .bubble{padding:12px 0;}
.msg .bubble .mdh{font-weight:500;margin:10px 0 4px;line-height:1.5;}
.msg .bubble .mdh:first-child{margin-top:0;}
.msg .bubble .mdli{position:relative;padding-left:16px;margin:2px 0;}
.msg .bubble .mdli::before{content:'•';position:absolute;left:2px;color:var(--ink-3);}
.msg .bubble .mdli i{font-style:normal;color:var(--brand-d);}
.msg .bubble .mdsp{height:6px;}
.trace{margin-top:10px;padding-top:10px;}
.trace>summary{display:inline-block;padding:3px 10px;border-radius:20px;background:var(--brand-xl);}
.chg{padding:9px 11px;}
.chg pre{max-height:140px;}
.welcome{max-width:880px;margin:36px auto 14px;padding:26px 30px;}
.welcome h2{font-size:19px;}
.chips{gap:10px;}
.chip{padding:8px 14px;}
.composer{padding:10px 20px calc(14px + env(safe-area-inset-bottom));}
.composer-inner{max-width:880px;}
.inputbar{padding:7px 10px;border-radius:20px;}
.inputbar textarea{padding:0 2px;margin:8px 0;}
.hintline{max-width:880px;margin-top:8px;}
.plus-panel{padding:14px 4px 4px;}
.pi{padding:16px 8px 12px;}
.dash{gap:12px;padding:18px 26px 0;}
.dash .w{padding:14px 16px;border-radius:14px;}
.tcard{padding:16px 18px;border-radius:14px;}
.rside{padding:14px;}
.toast{right:24px;bottom:26px;padding:11px 18px;border-radius:12px;}
@media(max-width:900px){
  .topbar{padding:0 12px;gap:8px;}
  .topbar .brand img{height:28px;}
  .tabs{margin-left:2px;}
  .tab{padding:6px 11px;font-size:12.5px;}
  .subbar{padding:0 12px;}
  .subtab{padding:7px 10px;font-size:12.5px;}
  .pane{padding:16px;}
  .dash{padding:12px 14px 0;}
  .msgs{padding:18px 16px 8px;}
  .welcome{margin:24px 12px 10px;padding:22px;}
  .composer{padding:8px 12px calc(10px + env(safe-area-inset-bottom));}
}
@media(max-width:600px){
  .topbar{height:52px;flex-basis:52px;padding:0 8px;gap:4px;}
  .topbar .brand .name{display:none;}
  .topbar .brand img{height:26px;}
  .tabs{flex:1 1 auto;margin-left:2px;padding:3px;gap:3px;}
  .tab{padding:6px 10px;font-size:12px;}
  .me{gap:4px;}
  .me .avatar{width:26px;height:26px;font-size:11px;}
  .me .ghost{padding:5px 8px;font-size:11.5px;}
  .subbar{height:44px;flex-basis:44px;padding:0 6px;gap:2px;overflow-x:auto;}
  .subbar>span[style*="margin-left:auto"]{gap:3px!important;}
  .subtab{padding:7px 9px;font-size:12px;}
  .msgs{padding:14px 12px 6px;}
  .msg{margin-bottom:16px;gap:8px;}
  .msg .bubble{max-width:94%;padding:10px 12px;font-size:13.5px;line-height:1.75;}
  .msg.bot .bubble{padding:10px 0;}
  .msg .ava{width:24px;height:24px;flex-basis:24px;font-size:11px;}
  .welcome{margin:16px 8px 8px;padding:18px 16px;border-radius:14px;}
  .welcome h2{font-size:17px;}
  .chips{gap:7px;}
  .chip{padding:7px 10px;font-size:11.5px;}
  .composer{padding:7px 8px calc(8px + env(safe-area-inset-bottom));}
  .inputbar{padding:6px 7px;border-radius:16px;}
  .pi{padding:12px 4px 10px;}
  .pi .pic{width:42px;height:42px;}
  .dash{padding:8px 8px 0;gap:8px;}
  .pane{padding:12px 10px;}
  .tcard{padding:12px 14px;}
  .toast{left:12px;right:12px;bottom:calc(14px + env(safe-area-inset-bottom));text-align:center;}
}
@media(max-width:380px){
  .tab{padding:5px 8px;font-size:11.5px;}
  .subtab{padding:6px 7px;font-size:11.5px;}
  .msg .bubble{max-width:96%;}
}
/* ---------- 非对话页面的 AI 浮窗 + 框选 ---------- */
.fab{position:fixed;right:22px;bottom:76px;z-index:75;width:54px;height:54px;border-radius:50%;border:none;
  background:linear-gradient(135deg,var(--brand,#3496b3),#1f6f86);color:#fff;font-size:20px;cursor:pointer;
  box-shadow:0 6px 18px rgba(0,0,0,.24);display:none;align-items:center;justify-content:center;}
.fab.show{display:flex;}
.fab:hover{transform:scale(1.06);}
.fabwin{position:fixed;right:22px;bottom:140px;z-index:76;width:360px;max-width:calc(100vw - 24px);
  height:440px;max-height:calc(100vh - 100px);background:#fff;border:1px solid var(--line,#e5e5e5);
  border-radius:14px;box-shadow:0 12px 40px rgba(0,0,0,.25);display:none;flex-direction:column;overflow:hidden;}
.fabwin.show{display:flex;}
.fabwin.small{height:auto;max-height:60vh;}
.fabwin-hd{display:flex;align-items:center;gap:8px;padding:8px 10px;background:#f3f8fa;border-bottom:1px solid var(--line,#e5e5e5);
  cursor:move;user-select:none;flex:0 0 auto;}
.fabwin-hd b{font-size:12.5px;color:#1f6f86;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.fabwin-hd button{background:none;border:none;cursor:pointer;font-size:12px;color:#4a6470;padding:2px 6px;border-radius:6px;}
.fabwin-hd button:hover{background:#e3eef2;}
.fabwin-msgs{flex:1;overflow:auto;padding:8px 10px;display:flex;flex-direction:column;gap:6px;font-size:12.5px;line-height:1.6;}
.fabwin-msgs .fm{max-width:92%;padding:6px 9px;border-radius:10px;white-space:pre-wrap;word-break:break-word;}
.fabwin-msgs .fm.u{align-self:flex-end;background:#e8f4f8;color:#153b48;}
.fabwin-msgs .fm.a{align-self:flex-start;background:#f5f5f5;color:#222;}
.fabwin-msgs .fm.ref{align-self:flex-start;background:#fff7e6;border:1px dashed #e0b76a;font-size:11.5px;color:#8a5a00;}
.fabwin-ft{display:flex;gap:6px;align-items:flex-end;padding:6px 8px;border-top:1px solid var(--line,#e5e5e5);flex:0 0 auto;}
.fabwin-ft textarea{flex:1;resize:none;border:1px solid var(--line,#dcdcdc);border-radius:10px;padding:7px 9px;font-size:12.5px;line-height:1.4;max-height:90px;font-family:inherit;}
.fabwin-ft button{flex:0 0 auto;padding:6px 10px;border-radius:9px;border:1px solid var(--line,#dcdcdc);background:#fff;cursor:pointer;font-size:12px;color:#335;}
.fabwin-ft button.pri{background:#3496b3;color:#fff;border-color:#3496b3;}
.fabwin-ft button.pick{cursor:crosshair;}
.fabwin-ft button.on{background:#e0b76a;border-color:#e0b76a;color:#fff;}
.fabcross{position:fixed;inset:0;z-index:90;cursor:crosshair;background:rgba(20,40,50,.12);display:none;}
.fabcross.on{display:block;}
.fabsels{position:fixed;border:2px solid #e0b76a;background:rgba(224,183,106,.12);z-index:91;display:none;pointer-events:none;}
.fabsels.on{display:block;}
.fabhint{position:fixed;left:50%;top:14px;transform:translateX(-50%);z-index:92;background:#333;color:#fff;font-size:12px;
  padding:6px 14px;border-radius:8px;display:none;pointer-events:none;}
.fabhint.on{display:block;}
@media(max-width:600px){
  .fab{right:14px;bottom:70px;}
  .fabwin{right:8px;left:8px;bottom:130px;width:auto;height:52vh;}
}
/* ---------- 2026-12-25 移动端顶栏 / 代码块 / 气泡操作 ---------- */
.msg .bubble .mdp{margin:0;}
.msg .bubble .mdi{background:#eef5f7;padding:0 4px;border-radius:4px;font-family:Consolas,monospace;font-size:12.5px;word-break:break-all;overflow-wrap:anywhere;}
.mdcb{position:relative;margin:8px 0;}
.mdcb pre{margin:0;padding:12px 14px;background:#0f2b33;color:#e6f4f7;border-radius:10px;overflow-x:auto;font-size:12.5px;line-height:1.6;font-family:Consolas,"Courier New",monospace;white-space:pre;}
.mdcopy{position:absolute;top:6px;right:8px;border:0;border-radius:6px;background:rgba(255,255,255,.14);color:#e6f4f7;font-size:11px;padding:2px 8px;cursor:pointer;}
.mdcopy:hover{background:rgba(255,255,255,.28);}
.msg .ops{display:flex;gap:4px;margin-top:6px;}
.ghost{white-space:nowrap;}
#pcAuthBody input{min-width:0;}
.msg .op{font-size:11.5px;color:var(--ink-3);border:0;background:transparent;cursor:pointer;padding:2px 6px;border-radius:6px;}
.msg .op:hover{color:var(--brand-d);background:var(--brand-xl);}
@media(max-width:600px){
  .topbar{height:auto;flex-basis:auto;flex-wrap:wrap;padding:6px 10px 4px;gap:6px;align-items:center;}
  .topbar .brand img{height:24px;}
  .topbar .brand .name{display:block;font-size:13px;font-weight:500;white-space:nowrap;}
  .topbar .brand .name small{display:none;}
  .tabs{order:5;flex:0 0 100%;width:100%;margin:2px 0 4px;justify-content:flex-start;gap:4px;padding:3px;}
  .tab{flex:1 0 auto;text-align:center;padding:6px 8px;font-size:12px;}
  .me{margin-left:auto;gap:6px;min-width:0;flex-wrap:nowrap;}
  .me .meinfo{display:none;}
  .me .ghost,.me .pill{white-space:nowrap;}
  .me .ghost{padding:4px 7px;font-size:11px;}
  #pcChip{max-width:92px;overflow:hidden;text-overflow:ellipsis;}
  .inputbar textarea{min-height:24px;}
  .sendbtn:not(:disabled){box-shadow:0 2px 8px rgba(52,150,179,.35);}
  .msg .op{padding:3px 8px;}
}
/* ---------- 2026-12-25 多会话 + 停止生成 ---------- */
.pane.chatpane{position:relative;}
.chatbar{flex:0 0 auto;display:flex;align-items:center;gap:8px;padding:8px 16px;border-bottom:1px solid var(--line);background:#fff;}
.chatbar .chatTitle{flex:1;min-width:0;font-size:13px;color:var(--ink-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.chatdrawer{position:absolute;top:0;left:0;bottom:0;width:min(320px,86vw);background:#fff;border-right:1px solid var(--line);box-shadow:8px 0 28px rgba(20,60,70,.14);z-index:72;display:flex;flex-direction:column;}
.cd-hd{flex:0 0 auto;display:flex;align-items:center;justify-content:space-between;padding:12px 14px;border-bottom:1px solid var(--line);font-size:14px;}
.cd-list{flex:1;overflow:auto;padding:8px;}
.cd-item{position:relative;padding:8px 10px;border-radius:10px;cursor:pointer;margin-bottom:4px;border:1px solid transparent;}
.cd-item:hover{background:var(--brand-xl);}
.cd-item.on{background:var(--brand-l);border-color:#cfe7ee;}
.cd-item .t{font-size:13px;font-weight:500;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding-right:96px;}
.cd-item .p{font-size:11.5px;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px;padding-right:6px;}
.cd-item .d{font-size:11px;color:var(--ink-3);margin-top:1px;}
.cd-ops{position:absolute;right:6px;top:8px;display:flex;gap:2px;}
.cd-op{border:0;background:transparent;color:var(--ink-3);font-size:11px;padding:2px 4px;border-radius:5px;cursor:pointer;white-space:nowrap;}
.cd-op:hover{background:#e9f3f6;color:var(--brand-d);}
.cd-empty{color:var(--ink-3);font-size:12.5px;padding:18px 8px;text-align:center;line-height:1.8;}
.stopbtn{flex:0 0 auto;height:36px;padding:0 12px;border-radius:18px;border:1px solid #f0c9c9;background:#fff;color:#b91c1c;font-size:12.5px;cursor:pointer;white-space:nowrap;}
.stopbtn:hover{background:#fff5f5;}
.stopbtn:disabled{opacity:.55;cursor:default;}
@media(max-width:600px){
  .chatbar{padding:6px 8px;gap:6px;}
  .chatbar .ghost{padding:4px 7px;font-size:11px;}
  .chatbar .chatTitle{font-size:12px;}
  .stopbtn{height:34px;padding:0 9px;font-size:12px;}
  .cd-item .t{padding-right:126px;}
  .cd-op{font-size:11.5px;padding:5px 5px;min-height:30px;}
  .cd-hd .ghost.mini,.chatbar #chatListBtn{min-height:34px;padding:6px 10px;}
  .inputbar textarea{font-size:16px;}
  /* 手机端：历史对话抽屉滑出动画 + 遮罩（桌面端保持原样） */
  .pane.chatpane{touch-action:pan-y;}
  .chatdrawer{transform:translateX(0);visibility:visible;
    transition:transform .22s cubic-bezier(.2,.8,.2,1),visibility .22s;touch-action:pan-y;}
  .chatdrawer.hidden{display:flex!important;transform:translateX(-100%);visibility:hidden;pointer-events:none;}
  #chatDrawerMask{display:block;position:absolute;inset:0;z-index:71;background:rgba(15,23,42,.42);
    opacity:0;pointer-events:none;transition:opacity .22s;}
  #chatDrawer:not(.hidden) + #chatDrawerMask{opacity:1;pointer-events:auto;}
}
/* ---------- 2026-12-25 站内通知 ---------- */
.ndot{display:inline-block;min-width:15px;height:15px;line-height:15px;padding:0 4px;margin-left:5px;border-radius:8px;background:var(--bad);color:#fff;font-size:9.5px;text-align:center;font-weight:500;}
.notif-card{background:var(--white);color:var(--ink);border-radius:14px;width:min(520px,96vw);max-height:86vh;overflow:auto;padding:16px 18px;box-shadow:0 12px 40px rgba(0,0,0,.18);font-size:13px;}
.notif-card .empty{color:var(--ink-3);padding:10px 0;}
.nt-item{padding:9px 10px;border-radius:10px;border:1px solid var(--line);margin-bottom:6px;cursor:pointer;}
.nt-item.unread{background:var(--brand-xl);border-color:var(--brand-l);}
.nt-item:hover{border-color:var(--brand);}
.nt-item .t{font-size:13px;font-weight:500;color:var(--ink);}
.nt-item .x{font-size:12px;color:var(--ink-2);margin-top:2px;word-break:break-word;}
.nt-item .m{font-size:11px;color:var(--ink-3);margin-top:2px;}
/* ---------- 2026-12-25 历史搜索 / 表格 / 链接 / 预览 / 斜杠 / 反馈 ---------- */
.composer-inner{position:relative;}
.cd-search{flex:0 0 auto;padding:8px 10px 6px;border-bottom:1px solid var(--line);display:flex;gap:6px;}
.cd-search input{flex:1;min-width:0;border:1px solid var(--line);border-radius:8px;padding:6px 9px;font-size:12.5px;background:var(--white);color:var(--ink);outline:none;}
.cd-search input:focus{border-color:var(--brand);}
.cd-search input::-webkit-search-cancel-button,.cd-search input::-webkit-search-decoration{-webkit-appearance:none;display:none;}
.cd-search .ghost{padding:4px 8px;font-size:11.5px;}
.cd-item mark{background:#ffe58a;color:#333;border-radius:2px;padding:0 1px;}
.msg .bubble .mdtwrap{overflow-x:auto;margin:8px 0;max-width:100%;}
.msg .bubble .mdt{border-collapse:collapse;font-size:12.5px;width:100%;}
.msg .bubble .mdt th,.msg .bubble .mdt td{border:1px solid #a9cdd8;padding:5px 8px;text-align:left;vertical-align:top;white-space:nowrap;}
.msg .bubble .mdt th{background:var(--brand-xl);font-weight:600;}
.msg .bubble .mdq{border-left:3px solid var(--brand);padding:3px 10px;margin:6px 0;color:var(--ink-2);background:rgba(52,150,179,.07);border-radius:0 6px 6px 0;}
.msg .bubble .mdlink{color:var(--brand-d);text-decoration:underline;word-break:break-all;}
.msg .bubble .mdhr{height:1px;background:var(--line);margin:10px 0;}
.filecard .fprev{margin-left:auto;flex:0 0 auto;border:0;border-radius:6px;background:var(--brand-l);color:var(--brand-d);font-size:11px;padding:2px 8px;cursor:pointer;white-space:nowrap;}
.msg .op.on{color:var(--brand-d);font-weight:600;}
.pvMask{position:fixed;inset:0;background:rgba(15,23,42,.42);z-index:10000;display:flex;align-items:center;justify-content:center;padding:12px;}
.pvMask.hidden{display:none;}
.pvBox{background:var(--white);border-radius:14px;width:min(920px,97vw);height:min(86vh,860px);display:flex;flex-direction:column;overflow:hidden;box-shadow:0 16px 48px rgba(0,0,0,.22);}
.pvHd{display:flex;align-items:center;gap:8px;padding:10px 14px;border-bottom:1px solid var(--line);font-size:13px;background:var(--white);}
.pvHd b{font-size:13.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1;min-width:0;color:var(--ink);}
.pvBody{flex:1;overflow:auto;padding:14px 16px;font-size:13px;line-height:1.7;color:var(--ink);background:var(--white);}
.pvBody img{max-width:100%;height:auto;display:block;margin:0 auto;}
.pvBody iframe{width:100%;height:100%;border:0;min-height:70vh;background:#fff;}
.pvBody pre{white-space:pre-wrap;word-break:break-word;font-family:Consolas,monospace;font-size:12.5px;margin:0;}
.pvnote{color:var(--ink-3);font-size:12px;margin:8px 0;}
.pvtablewrap{overflow-x:auto;margin:6px 0;}
.pvtable{border-collapse:collapse;font-size:12.5px;min-width:40%;}
.pvtable th,.pvtable td{border:1px solid #a9cdd8;padding:5px 8px;text-align:left;vertical-align:top;white-space:pre-wrap;}
.pvtable th{background:var(--brand-xl);font-weight:600;}
.pvdoc .pvh{font-weight:600;margin:10px 0 4px;}
.pvdoc .pvp{margin:3px 0;}
.slashmenu{position:absolute;left:0;right:0;bottom:calc(100% + 6px);background:var(--white);border:1px solid var(--line);border-radius:12px;box-shadow:0 8px 28px rgba(20,60,70,.16);z-index:60;max-height:260px;overflow:auto;padding:4px;}
.slashmenu.hidden{display:none;}
.sl-item{display:flex;gap:10px;align-items:baseline;padding:7px 10px;border-radius:8px;cursor:pointer;font-size:12.5px;}
.sl-item.on,.sl-item:hover{background:var(--brand-xl);}
.sl-item .c{font-family:Consolas,monospace;color:var(--brand-d);font-weight:600;white-space:nowrap;}
.sl-item .d{color:var(--ink-3);font-size:12px;}
/* ---------- 2026-12-25 群聊共享页签（群工作区） ---------- */
.grp-tabs{display:flex;gap:6px;align-items:center;padding:6px 12px;border-bottom:1px solid var(--line);background:#fff;overflow-x:auto;flex:0 0 auto;}
.gtab{border:1px solid transparent;background:transparent;color:var(--ink-2);font-size:12.5px;padding:5px 10px;border-radius:8px;cursor:pointer;white-space:nowrap;}
.gtab:hover{color:var(--brand-d);background:var(--brand-xl);}
.gtab.on{background:var(--brand-l);color:var(--brand-d);font-weight:500;border-color:#cfe7ee;}
.grp-tabs .gthint{font-size:11px;color:var(--ink-3);margin-left:4px;white-space:nowrap;}
.grp-page{flex:1;overflow:auto;padding:14px 18px;min-height:0;background:#f7fbfc;}
.gp-head{display:flex;align-items:baseline;gap:8px;max-width:1100px;margin:0 auto 10px;}
.gp-head h3{margin:0;font-size:14.5px;font-weight:600;color:var(--ink);}
.gp-kind{font-size:10.5px;color:var(--brand-d);background:var(--brand-l);border-radius:10px;padding:1px 8px;white-space:nowrap;}
.gp-meta{font-size:11px;color:var(--ink-3);margin-left:auto;white-space:nowrap;}
.gp-doc{max-width:860px;margin:0 auto;background:var(--white);border:1px solid var(--line);border-radius:12px;padding:16px 20px;font-size:13.5px;line-height:1.75;color:var(--ink);}
.gp-doc .mdh{font-weight:600;margin:12px 0 4px;}
.gp-doc .mdh:first-child{margin-top:0;}
.gp-doc .mdp{margin:0;}
.gp-doc .mdli{position:relative;padding-left:16px;margin:2px 0;}
.gp-doc .mdli::before{content:'•';position:absolute;left:2px;color:var(--ink-3);}
.gp-doc .mdli i{font-style:normal;color:var(--brand-d);}
.gp-doc .mdq{border-left:3px solid var(--brand);padding:3px 10px;margin:6px 0;color:var(--ink-2);background:rgba(52,150,179,.07);border-radius:0 6px 6px 0;}
.gp-doc .mdtwrap{overflow-x:auto;margin:8px 0;}
.gp-doc .mdt{border-collapse:collapse;font-size:12.5px;}
.gp-doc .mdt th,.gp-doc .mdt td{border:1px solid #a9cdd8;padding:5px 8px;text-align:left;vertical-align:top;white-space:nowrap;}
.gp-doc .mdt th{background:var(--brand-xl);font-weight:600;}
.gp-doc .mdi{background:var(--brand-xl);padding:0 4px;border-radius:4px;font-family:Consolas,monospace;font-size:12.5px;word-break:break-all;overflow-wrap:anywhere;}
.gp-doc .mdlink{color:var(--brand-d);text-decoration:underline;word-break:break-all;}
.gp-doc .mdcb{position:relative;margin:8px 0;}
.gp-doc .mdcb pre{margin:0;padding:10px 12px;background:#0f2b33;color:#e6f4f7;border-radius:10px;overflow-x:auto;font-size:12.5px;line-height:1.6;font-family:Consolas,monospace;white-space:pre;}
.gp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px;max-width:1100px;margin:0 auto;}
.gpw{background:var(--white);border:1px solid var(--line);border-radius:12px;padding:12px 14px;box-shadow:0 1px 3px rgba(20,60,70,.04);min-width:0;}
.gpw-full{grid-column:1/-1;}
.gpw-full.gpw-iframe{padding:8px;}
.gpw-full.gpw-iframe .gpw-h{margin-bottom:6px;}
.gpw-app{padding:0;border:0;box-shadow:none;background:transparent;grid-column:1/-1;min-width:0;}
.gpw-app .gp-appframe{width:100%;border:0;border-radius:10px;display:block;background:#0b141a;min-height:520px;}
.gp-grid:has(.gpw-app){max-width:none;grid-template-columns:1fr;}
.gpw-h{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin-bottom:8px;}
.gpw-h b{font-size:13.5px;color:var(--ink);}
.gpw-t{font-size:10.5px;color:var(--ink-3);border:1px solid var(--line);border-radius:10px;padding:0 6px;white-space:nowrap;}
.gpw-text{white-space:pre-wrap;font-size:13px;line-height:1.7;color:var(--ink);word-break:break-word;}
.gpw-kpis{display:flex;flex-wrap:wrap;gap:10px;}
.gpw-kpis .kpi{flex:1 1 80px;min-width:80px;background:var(--brand-xl);border-radius:10px;padding:8px 10px;display:flex;flex-direction:column;}
.gpw-kpis .kl{font-size:11px;color:var(--ink-3);}
.gpw-kpis .kv{font-size:18px;font-weight:600;color:var(--brand-d);line-height:1.3;}
.gpw-kpis .kv small{font-size:11px;font-weight:400;margin-left:2px;color:var(--ink-2);}
.gpw-kpis .kt{font-size:11px;color:var(--ink-2);}
.gp-tablewrap{overflow-x:auto;}
.gp-table{border-collapse:collapse;font-size:12.5px;width:100%;}
.gp-table th,.gp-table td{border:1px solid #a9cdd8;padding:5px 8px;text-align:left;vertical-align:top;white-space:pre-wrap;word-break:break-word;}
.gp-table th{background:var(--brand-xl);font-weight:600;}
.gp-list{list-style:none;margin:0;padding:0;font-size:13px;}
.gp-list li{display:flex;gap:8px;align-items:baseline;padding:4px 0;border-bottom:1px dashed var(--line);}
.gp-list li:last-child{border-bottom:0;}
.gp-list li.done .lb{text-decoration:line-through;color:var(--ink-3);}
.gp-list .chk{width:14px;height:14px;border-radius:4px;border:1.5px solid var(--brand);flex:0 0 14px;display:inline-flex;align-items:center;justify-content:center;font-size:10px;color:#fff;line-height:1;}
.gp-list li.done .chk{background:var(--brand);}
.gp-list .val{margin-left:auto;color:var(--ink-2);font-size:12px;white-space:nowrap;}
.gp-links{display:flex;flex-direction:column;gap:6px;}
.gp-links a{color:var(--brand-d);font-size:13px;text-decoration:none;border:1px solid var(--line);border-radius:8px;padding:6px 9px;display:block;word-break:break-all;}
.gp-links a:hover{border-color:var(--brand);background:var(--brand-xl);}
.gp-links a small{display:block;color:var(--ink-3);font-size:11px;}
.gpw-form .gp-desc,.gpw-formbox .gp-desc{font-size:12px;color:var(--ink-2);margin-bottom:8px;white-space:pre-wrap;}
.gpf{display:flex;align-items:center;gap:8px;margin:6px 0;font-size:12.5px;}
.gpf span{flex:0 0 108px;color:var(--ink-2);}
.gpf input{flex:1;min-width:0;border:1px solid var(--line);border-radius:8px;padding:5px 8px;font-size:13px;background:var(--white);color:var(--ink);}
.gpf input:focus{outline:none;border-color:var(--brand);}
.gp-res{margin-top:10px;padding:8px 10px;border-radius:10px;background:var(--brand-xl);display:flex;align-items:baseline;gap:8px;font-size:12.5px;}
.gp-res b{font-size:18px;color:var(--brand-d);}
.gp-err{color:var(--bad);font-size:11.5px;margin-top:4px;}
.gp-empty{padding:36px 16px;text-align:center;color:var(--ink-3);font-size:13px;line-height:2;}
.grp-back{display:none;}
@media(max-width:640px){
  .grpwrap{flex-direction:column;}
  .grplist{width:100%;flex:1;border-right:0;min-height:0;}
  #view-group.grp-open .grplist{display:none;}
  #view-group:not(.grp-open) .grp-main{display:none;}
  #view-group.grp-open .grp-back{display:inline-block;}
  .grp-main{flex:1;min-height:0;}
  .grp-hd{padding:8px 10px;gap:6px;}
  .grp-hd .gt{font-size:13.5px;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
  .grp-hd .gactors{margin-left:0;width:100%;}
  .grp-tabs{padding:6px 8px;}
  .grp-page{padding:10px 10px 16px;}
  .gp-grid{grid-template-columns:1fr;}
  .gp-head{flex-wrap:wrap;gap:4px 8px;}
  .gp-meta{margin-left:0;width:100%;}
  .gp-doc{padding:12px 12px;font-size:13px;}
  .gpw{padding:10px 12px;}
  .gpf span{flex:0 0 86px;}
  .gp-list .val{white-space:normal;}
}
/* ---------- 2026-12-25 部门/公司页面改为展示页 + 通知/任务组件 ---------- */
body.display-mode .subbar .subtab, body.display-mode #customTabs, body.display-mode #dashToggle,
body.display-mode #rsideToggle, body.display-mode #sideCol{display:none!important;}
body.display-mode .subbar{justify-content:flex-end;}
#view-display{flex:1;overflow:auto;padding:16px 22px 30px;min-height:0;}
.dpage{max-width:1100px;margin:0 auto;}
.dpage-head{margin:2px 0 14px;}
.dpage-head h2{margin:0 0 4px;font-size:20px;font-weight:600;color:var(--ink);}
.dpage-head p{margin:0;color:var(--ink-2);font-size:13px;}
.dpage-sec{margin:14px 0 8px;font-size:13.5px;font-weight:600;color:var(--ink);border-left:3px solid var(--brand);padding-left:8px;}
.dpage-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;}
.dpage-grid .w{background:#fff;border:1px solid var(--line);border-radius:12px;padding:11px 13px;min-width:0;box-shadow:0 2px 10px rgba(52,150,179,.04);}
.dpage-grid .w.span2{grid-column:span 2;}
.dpage-grid .w.span3{grid-column:span 3;}
.dpage-grid .wt{font-size:12.5px;font-weight:500;margin-bottom:8px;display:flex;justify-content:space-between;gap:8px;align-items:center;}
.dpage-grid .wsub{font-size:10.5px;color:var(--ink-3);font-weight:400;}
.dpage-grid .wnote{font-size:12px;color:var(--ink-2);white-space:pre-wrap;line-height:1.75;}
.dpage-empty{padding:48px 16px;text-align:center;color:var(--ink-3);font-size:13px;line-height:2;}
@media(max-width:900px){.dpage-grid{grid-template-columns:repeat(2,minmax(0,1fr));}}
@media(max-width:640px){.dpage-grid{grid-template-columns:1fr;}.dpage-grid .w.span2,.dpage-grid .w.span3{grid-column:auto;}#view-display{padding:12px 10px 24px;}.dpage-head h2{font-size:17px;}}
.wnotices{display:flex;flex-direction:column;gap:8px;}
.wnotice{border:1px solid var(--line);border-radius:10px;padding:8px 10px;background:var(--brand-xl);}
.wnotice.pin{border-left:3px solid var(--brand);}
.wn-h{display:flex;align-items:baseline;gap:6px;flex-wrap:wrap;}
.wn-tag{font-size:10.5px;color:var(--brand-d);background:var(--brand-l);border-radius:8px;padding:0 6px;white-space:nowrap;}
.wn-t{font-size:13px;font-weight:600;color:var(--ink);}
.wn-d{margin-left:auto;font-size:11px;color:var(--ink-3);white-space:nowrap;}
.wn-x{font-size:12px;color:var(--ink-2);margin-top:3px;white-space:pre-wrap;word-break:break-word;}
.wn-a{display:inline-block;margin-top:4px;font-size:11.5px;color:var(--brand-d);text-decoration:underline;}
.wtaskwrap{overflow-x:auto;}
.wtask{border-collapse:collapse;width:100%;font-size:12.5px;}
.wtask th,.wtask td{border:1px solid #a9cdd8;padding:5px 8px;text-align:left;vertical-align:top;}
.wtask th{background:var(--brand-xl);font-weight:600;white-space:nowrap;}
.wtask td:first-child,.wtask td:nth-child(3),.wtask td:nth-child(4){white-space:nowrap;}
.wtask tr.done td{color:var(--ink-3);}
.wtask tr.done .tk{text-decoration:line-through;}
.wtask .ws{font-size:11px;border-radius:8px;padding:1px 6px;background:var(--brand-l);color:var(--brand-d);white-space:nowrap;}
.wtask tr.done .ws{background:#e6f4ea;color:#2e7d32;}
/* ---------- 模型设置弹窗（窄屏按钮自动换行，配色跟随主题） ---------- */
#setCard{width:100%;max-width:560px;background:var(--white);color:var(--ink);border-radius:14px;padding:22px 24px;
  box-shadow:0 20px 60px rgba(0,0,0,.25);max-height:calc(100vh - 32px);overflow:auto;}
#setCard .field label{color:var(--ink-2);}
#setCard .set-inp{width:100%;height:38px;padding:0 10px;border:1px solid var(--line);border-radius:8px;
  font-size:13px;background:var(--white);color:var(--ink);}
#setCard .set-name{flex:1 1 120px;min-width:100px;max-width:180px;height:34px;padding:0 8px;
  border:1px solid var(--line);border-radius:8px;font-size:12.5px;background:var(--white);color:var(--ink);}
#setCard .set-hint{font-size:11.5px;color:var(--ink-3);}
#setCard .set-msg{font-size:12.5px;color:var(--ink-2);}
#setCard .set-row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:14px;}
#setCard .set-as{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:10px;}
#setCard .set-actions{display:flex;justify-content:flex-end;gap:8px;align-items:center;margin-top:12px;}
#setCard .btn-primary{width:auto;flex:0 0 auto;}
#setCard .set-foot{margin-top:14px;border-top:1px solid var(--line);padding-top:10px;
  display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
/* ---------- 2026-12-25 自动暗色模式（跟随系统 prefers-color-scheme） ---------- */
.mdchunk{display:block;}
.mdchunk:empty{display:none;}
/* 高危操作红色警示块（:::danger ... :::），亮/暗主题都用 --bad 自适应 */
.mdalert{border:1.5px solid var(--bad);background:rgba(185,28,28,.09);color:var(--bad);
  border-radius:10px;padding:10px 12px;margin:8px 0;font-size:13px;line-height:1.65;font-weight:600;}
.mda-t{font-size:13.5px;font-weight:800;letter-spacing:.3px;margin-bottom:4px;}
/* 助手可生成的快捷选项/列表 chip（来自 reply.choices 或答复里的 ```choices 围栏） */
.mchoices{display:flex;flex-wrap:wrap;gap:7px;margin:8px 0 2px;}
.mchoices .chip{font-size:12.5px;padding:5px 12px;border-radius:16px;border:1px solid var(--line);
  background:var(--white);color:var(--ink);cursor:pointer;line-height:1.5;}
.mchoices .chip:hover{border-color:var(--brand);color:var(--brand-d);background:var(--brand-xl);}
.mchoices.used .chip{opacity:.45;pointer-events:none;}
/* 向用户提问的独立选项小框（ask.user → 服务端 ask 事件 / 或回复里的 ```ask 围栏） */
.askbox{border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:10px 0 4px;background:var(--white);}
.askbox .ask-t{font-size:13px;font-weight:600;color:var(--ink);margin-bottom:2px;}
.askbox .ask-q{font-size:13px;color:var(--ink-2);margin-bottom:9px;line-height:1.6;}
.askbox .ask-opts{display:flex;flex-direction:column;gap:6px;margin-bottom:8px;}
.askbox .ask-opt{border:1px solid var(--line);background:var(--white);color:var(--ink);border-radius:8px;padding:8px 11px;
  font-size:12.5px;text-align:left;cursor:pointer;}
.askbox .ask-opt:hover{border-color:var(--brand);color:var(--brand-d);background:var(--brand-xl);}
.askbox .ask-row{display:flex;gap:6px;align-items:center;}
.askbox .ask-in{flex:1;border:1px solid var(--line);border-radius:8px;padding:7px 10px;font:inherit;font-size:12.5px;
  background:var(--white);color:var(--ink);}
.askbox .ask-send{border:1px solid var(--brand);background:var(--brand);color:#fff;border-radius:8px;padding:7px 12px;font-size:12.5px;cursor:pointer;}
.askbox .ask-cancel{border:0;background:transparent;color:var(--ink-3);font-size:12px;cursor:pointer;padding:4px 2px;}
.askbox.done{opacity:.55;}
.askbox.done .ask-opts,.askbox.done .ask-row{pointer-events:none;}
.askbox .ask-done{font-size:12px;color:var(--brand-d);margin-top:6px;display:none;}
.askbox.done .ask-done{display:block;}
.mchoices .mch-h{width:100%;font-size:11.5px;color:var(--ink-3);margin-bottom:1px;}
@media (prefers-color-scheme: dark){
  :root{--brand:#4aa8c4;--brand-d:#8fd0e2;--brand-l:#17323c;--brand-xl:#102229;
        --ink:#e3edf0;--ink-2:#a8bac1;--ink-3:#7c9198;--line:#243740;--white:#16252d;--ok:#6fcf8f;--warn:#e0a33a;--bad:#f08a8a;}
  body{background:#0c181d;color:var(--ink);}
  #loginView{background:radial-gradient(900px 500px at 20% 0%,#12303a 0%,#0c181d 60%,#0f232b 100%)!important;}
  .topbar,.subbar,.chatbar,.side,.rside,.tcard,.welcome,.chatdrawer,.cd-hd,.cd-list,.pickbox,.card{background:#122129;border-color:var(--line);}
  .pane{background:#0c181d;}
  .msgs{background:transparent;}
  .tab.on{background:#1c313b;color:#c4e8f2;}
  .tab:hover,.subtab:hover,.ghost:hover{color:#c4e8f2;}
  .subtab.on{background:#17323c;color:#9ed6e6;}
  .tabs{background:#0e1e25;}
  .msg.bot .bubble{background:transparent;border:0;color:var(--ink);}
  .msg.user .bubble{background:#1f6a83;color:#fff;}
  .msg.user .ava{background:#1d3b47;color:#9ed6e6;}
  .msg .op{color:var(--ink-3);}
  .msg .op:hover{background:#17323c;color:#c4e8f2;}
  .composer{background:#0f1e24;border-top-color:var(--line);}
  .inputbar{background:#162730;border-color:var(--line);}
  .inputbar textarea{color:var(--ink);}
  .inputbar textarea::placeholder{color:#6f848c;}
  .icobtn{color:var(--ink-2);}
  .ghost{background:transparent;color:var(--ink-2);border-color:var(--line);}
  .chip{background:#17323c;border-color:#24414c;color:#9ed6e6;}
  .welcome p,.hintline,.cd-item .p,.cd-item .d{color:var(--ink-3);}
  .welcome h2{color:var(--ink);}
  .cd-item:hover{background:#17303a;}
  .cd-item.on{background:#17323c;border-color:#25454f;}
  .cd-item .t{color:var(--ink);}
  .cd-op{color:var(--ink-3);}
  .cd-op:hover{background:#1c333d;color:#c4e8f2;}
  .trace>summary{background:#17323c;color:#9ed6e6;}
  .trace{border-top-color:var(--line);}
  .chg{background:#13242c;border-color:var(--line);color:var(--ink-2);}
  .chg .hd{color:var(--ink);}
  .mdcb pre{background:#0a1a20;}
  .msg .bubble .mdt th,.msg .bubble .mdt td,.pvtable th,.pvtable td{border-color:#35525e;}
  .grp-tabs{background:#122129;border-color:var(--line);}
  .swapcard{background:#122129;border-color:var(--line);}
  .swapwrap .empty{background:#122129;border-color:var(--line);color:var(--ink-3);}
  .swapcard:hover{border-color:#2f6f86;}
  .swap-cur{background:#2a2416;border-color:#5a4a22;color:#e0c27a;}
  .grp-hd{background:#122129;}
  .gp-table th,.gp-doc .mdt th{background:#17323c;}
  .gp-table th,.gp-table td,.gp-doc .mdt th,.gp-doc .mdt td{border-color:#35525e;}
  .gpw-kpis .kpi{background:#17323c;}
  .gp-list li{border-bottom-color:var(--line);}
  .dpage-grid .w{background:#122129;border-color:var(--line);}
  .dash .w{background:#122129;border-color:var(--line);}
  .wtask th,.wtask td{border-color:#35525e;}
  .wtask th{background:#17323c;}
  .wnotice{background:#17323c;}
  .dpage-grid .wnote{color:var(--ink-2);}
  .cd-item mark{background:#7a6a1e;color:#fff;}
  .msg .bubble .mdi,.mdi{background:#1c333d;color:#d6eef5;}
  .card .logo,.field label,.card .sub,.card .foot{color:var(--ink-2);}
  .card h1{color:var(--ink);}
  .field input{background:#0f1f26;border-color:var(--line);color:var(--ink);}
  .field input:focus{background:#122730;}
  #setCard .set-inp,#setCard .set-name{background:#0f1f26;}
  .filecard{background:#16292f;border-color:var(--line);color:var(--ink);}
  .toast{background:#1e3945;color:#e6eef1;}
  .ndot{background:var(--bad);}
  .attach-bar .att{background:#16292f;border-color:var(--line);}
  .plus-panel{background:#122129;border-color:var(--line);}
  .pi{color:var(--ink-2);}
  .fabwin,.fab{filter:none;}
  ::-webkit-scrollbar{width:6px;height:6px;}
  ::-webkit-scrollbar-thumb{background:#2a424d;border-radius:6px;}
  ::-webkit-scrollbar-track{background:transparent;}
}
/* ---------- 我的工具弹窗（员工沉淀的可复用工具） ---------- */
.mtmask{position:fixed;inset:0;background:rgba(15,23,42,.38);z-index:9997;display:flex;align-items:flex-start;justify-content:center;padding:44px 12px;overflow:auto;}
.mtbox{background:var(--white);color:var(--ink);border-radius:14px;width:min(620px,96vw);padding:16px 18px;box-shadow:0 12px 40px rgba(0,0,0,.2);font-size:13px;}
.mt-hd{display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.mt-hd b{font-size:15px;}
.mt-sub{font-size:12px;color:var(--ink-2);flex:1;min-width:0;}
.mt-list{display:flex;flex-direction:column;gap:10px;margin-top:12px;}
.mt-card{border:1px solid var(--line);border-radius:12px;padding:10px 12px;background:var(--white);}
.mt-cardhd{display:flex;align-items:center;gap:6px;}
.mt-cardhd b{font-size:14px;flex:0 1 auto;overflow-wrap:anywhere;}
.mt-kind{font-size:11px;color:var(--brand-d);background:var(--brand-l);border-radius:8px;padding:1px 7px;white-space:nowrap;}
.mt-calls{font-size:11px;color:var(--ink-3);}
.mt-del{margin-left:auto;}
.mt-desc{font-size:12px;color:var(--ink-2);margin:3px 0 7px;line-height:1.55;}
.mt-fields{display:flex;flex-wrap:wrap;gap:8px;}
.mt-f{display:flex;flex-direction:column;gap:2px;font-size:11.5px;color:var(--ink-2);}
.mt-f input{width:112px;max-width:40vw;border:1px solid var(--line);border-radius:8px;padding:5px 7px;background:transparent;color:var(--ink);font-size:13px;font-family:inherit;}
.mt-f input:focus{outline:none;border-color:var(--brand);}
.mt-res{font-size:13px;margin-top:8px;color:var(--ink-2);}
.mt-res b{color:var(--brand-d);font-size:15px;}
.mt-run{margin-top:9px;}
.mt-out{margin-top:8px;font-size:12.5px;white-space:pre-wrap;word-break:break-word;background:var(--brand-xl);border-radius:8px;padding:8px 10px;display:none;line-height:1.6;}
.mt-steps{font-size:12.5px;white-space:pre-wrap;line-height:1.65;background:var(--brand-xl);border-radius:8px;padding:8px 10px;}
.mt-send{margin-top:7px;}
.mt-empty{font-size:12.5px;color:var(--ink-2);padding:12px 0;line-height:1.75;}
.mt-foot{margin-top:12px;font-size:11.5px;color:var(--ink-3);line-height:1.6;}
</style>
</head>
<body>

<div id="loginView">
  <div class="card">
    <div class="logo"><b class="logo-txt">ABB</b></div>
    <form id="loginForm">
      <div class="field"><label>账号</label><input id="lu" autocomplete="username" placeholder="用户名" required></div>
      <div class="field"><label>密码</label><input id="lp" type="password" autocomplete="current-password" placeholder="密码" required></div>
      <div class="err" id="lerr"></div>
      <button class="btn-primary" id="lbtn" type="submit">登录</button>
    </form>
    <div class="foot"></div>
  </div>
</div>

<div id="setModal" class="hidden" style="position:fixed;inset:0;z-index:200;background:rgba(0,0,0,.42);display:flex;align-items:center;justify-content:center;padding:16px;">
  <div id="setCard">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <b style="font-size:16px;">模型设置</b>
      <button class="ghost" id="setClose">关闭</button>
    </div>
    <div class="field"><label>选择模型（已保存的档案，点一下即可切换）</label>
      <div id="setProfiles" style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:4px;"></div>
      <div class="set-hint">没有合适的？在下面改好后点「另存为档案」或直接保存。</div>
    </div>
    <div class="field" style="margin-top:10px;"><label>接口地址（base，OpenAI 兼容）</label><input id="setBase" class="set-inp" placeholder="http://127.0.0.1:8687/v1"></div>
    <div class="field" style="margin-top:10px;"><label>模型名称（model）</label><input id="setModel" class="set-inp" placeholder="qwen4-35b-a3b"></div>
    <div class="field" style="margin-top:10px;"><label>API Key（可空）</label><input id="setKey" class="set-inp" placeholder="留空=不改"></div>
    <div class="row" style="display:flex;gap:8px;margin-top:10px;">
      <div class="field" style="flex:1;min-width:0;"><label>上下文窗口（tokens）</label><input id="setCtx" class="set-inp"></div>
      <div class="field" style="flex:1;min-width:0;"><label>单次输出上限（tokens）</label><input id="setOut" class="set-inp"></div>
    </div>
    <div class="set-row">
      <button class="ghost" id="setTest">测试连接</button>
      <span id="setMsg" class="set-msg"></span>
    </div>
    <div class="set-as">
      <input id="setName" class="set-name" placeholder="档案名（可选）">
      <button class="ghost" id="setSaveAs">另存为档案</button>
    </div>
    <div class="set-actions">
      <button class="ghost" id="setCancel">取消</button>
      <button class="btn-primary" id="setSave" style="height:36px;padding:0 18px;">保存</button>
    </div>
    <div class="set-foot">
      <button class="ghost" id="updCheck">检查更新</button>
      <span id="updMsg" class="set-msg">去仓库看有没有新能力（不覆盖你的东西）</span>
    </div>
  </div>
</div>
<div id="verModal" class="hidden" style="position:fixed;inset:0;z-index:200;background:rgba(0,0,0,.42);display:flex;align-items:center;justify-content:center;padding:16px;">
  <div style="width:100%;max-width:560px;background:var(--white);color:var(--ink);border-radius:14px;padding:22px 24px;box-shadow:0 20px 60px rgba(0,0,0,.25);max-height:80vh;overflow:auto;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
      <b style="font-size:16px;">页面版本</b>
      <button class="ghost" id="verClose">关闭</button>
    </div>
    <div style="font-size:12.5px;color:#6b7280;margin-bottom:10px;">点「切到这一版」立即换回当时的页面（样式/组件/标签页）。切换本身也会记成一个新版本，随时能再切回来。</div>
    <div id="verList" style="display:flex;flex-direction:column;gap:6px;"></div>
  </div>
</div>
<div id="appView" class="hidden">
  <div id="fullscreenBox" class="hidden"><iframe id="fsFrame" src="" style="width:100%;height:100%;border:0;background:#000"></iframe><button id="fsExit" title="退出全屏">× 退出</button></div>
  <div class="topbar">
    <button class="ghost" id="hamburgerBtn" style="display:none;font-size:18px;padding:4px 8px;" aria-label="菜单">☰</button>
    <div class="brand"><b class="logo-txt">ABB</b>
    </div>
    <div class="tabs hidden" id="pageTabs"></div>
    <div class="me">
      <div class="avatar" id="avat">·</div>
      <div class="meinfo"><span class="who" id="uname"></span> <span id="udept"></span></div>
      <span class="pill" id="uscope"></span>
      <span class="pill" id="pcChip" style="display:none;">PC 在线</span>
      <button class="ghost" id="notifBtn" style="display:none;" title="通知">通知<span class="ndot hidden" id="notifDot">0</span></button>
      <button class="ghost" id="pcAuthBtn" style="display:none;" title="决定允许 ABB 在你电脑上做什么">我的电脑</button>
      <button class="ghost" id="settingsBtn" title="模型与配置">⚙ 设置</button>
      <button class="ghost" id="logoutBtn">退出</button>
    </div>
  </div>
  <div class="body">
    <div class="side" id="sideCol"></div>
    <div class="main">
      <div class="subbar">
        <button class="subtab on" data-view="chat">对话</button>
        <button class="subtab hidden" data-view="group">群聊</button>
        <button class="subtab hidden" data-view="tickets"><span id="tkTabName">确认单</span> <span class="bd hidden" id="tbTickets">0</span></button>
        <button class="subtab admin-only hidden" data-view="memory">记忆</button>
        <button class="subtab admin-only hidden" data-view="audit">记录</button>
        <span id="customTabs"></span>
        <span style="margin-left:auto;display:flex;gap:6px">
          <button class="ghost hidden" id="dashToggle">概览</button>
          <button class="ghost hidden" id="rsideToggle">工具面板</button>
          <button class="ghost" id="verBtn" title="切回上一版 / 看历史版本">版本</button>
          <button class="ghost" id="refreshBtn">刷新</button>
        </span>
      </div>

      <div class="pane chatpane" id="view-chat">
        <div class="chatwrap">
          <div class="chatcol">
            <div class="chatbar" id="chatBar">
              <button class="ghost mini" id="chatListBtn" type="button" title="历史对话">☰ 对话</button>
              <span class="chatTitle" id="chatTitle">新对话</span>
              <button class="ghost mini" id="chatNewBtn" type="button" title="开始新对话">＋ 新对话</button>
              <button class="ghost mini" id="chatExportBtn" type="button" title="导出当前对话为 Markdown">导出</button>
              <button class="ghost mini" id="chatPrefBtn" type="button" title="偏好">偏好</button>
              <button class="ghost mini" id="myToolsBtn" type="button" title="我的工具：把重复的事沉淀成工具，下次一点就办">工具</button>
            </div>
            <div class="dash hidden" id="dash"></div>
            <div class="msgs" id="msgs"></div>
            <div class="composer">
              <div class="composer-inner">
                <div class="slashmenu hidden" id="slashMenu"></div>
                <div class="attach-bar" id="attachBar"></div>
                <div class="inputbar">
                  <button class="icobtn" id="voiceBtn" type="button" title="语音输入" aria-label="语音输入"><svg viewBox="0 0 24 24"><path d="M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3z"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/></svg></button>
                  <textarea id="inp" rows="1" placeholder="给 ABB 发消息"></textarea>
                  <button class="icobtn" id="plusBtn" type="button" title="更多：图片 / 拍照 / 附件" aria-label="更多"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/></svg></button>
                  <button class="stopbtn hidden" id="stopBtn" type="button" title="停止生成">■ 停止</button>
                  <button class="sendbtn" id="sendBtn" type="button" title="发送" aria-label="发送"><svg viewBox="0 0 24 24"><path d="M12 19V6"/><path d="M6 12l6-6 6 6"/></svg></button>
                </div>
                <div class="plus-panel hidden" id="plusPanel">
                  <button class="pi" id="pickImageBtn" type="button"><span class="pic"><svg viewBox="0 0 28 28"><rect x="4" y="5" width="20" height="18" rx="3"/><circle cx="10" cy="11" r="1.8"/><path d="M5 20l6-5 4 3 3-3 5 4"/></svg></span>图片</button>
                  <button class="pi" id="pickCameraBtn" type="button"><span class="pic"><svg viewBox="0 0 28 28"><path d="M4 9h4l2-3h8l2 3h4v13H4z"/><circle cx="14" cy="15" r="4"/></svg></span>拍照</button>
                  <button class="pi" id="pickFileBtn" type="button"><span class="pic"><svg viewBox="0 0 28 28"><path d="M7 4h9l5 5v15H7z"/><path d="M16 4v5h5"/><path d="M10 15h8M10 19h8"/></svg></span>附件</button>
                </div>
                <div class="hintline"><span></span><span id="phase"></span></div>
                <input type="file" id="fileImage" accept="image/*" multiple style="display:none">
                <input type="file" id="fileCamera" accept="image/*" capture="environment" style="display:none">
                <input type="file" id="fileDoc" multiple style="display:none">
              </div>
            </div>
          </div>
          <aside class="rside hidden" id="rside">
            <div class="rside-hd"><span>工具与面板 · 点击展开</span><button class="ghost rside-close" id="rsideClose">收起</button></div>
            <div id="rsideList"></div>
          </aside>
        </div>
        <div class="chatdrawer hidden" id="chatDrawer">
          <div class="cd-hd"><b>历史对话</b><button class="ghost mini" id="chatDrawerClose" type="button">关闭</button></div>
          <div class="cd-search"><input id="chatSearch" type="search" placeholder="搜索历史对话…" autocomplete="off"><button class="ghost mini" id="chatSearchClear" type="button">清除</button></div>
          <div class="cd-list" id="chatList"></div>
        </div>
        <div id="chatDrawerMask"></div>
        <div class="dropmask" id="dropMask"><svg viewBox="0 0 24 24"><path d="M12 16V4"/><path d="M7 9l5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/></svg><span>松开即可上传图片 / 附件（Word、Excel、PPT 等）</span></div>
      </div>

      <div class="pane hidden" id="view-group">
        <div class="grpwrap">
          <div class="grplist">
            <div class="grplist-hd"><h3>对话</h3><button class="ghost mini" id="grpNewBtn">+ 新建对话</button></div>
            <div class="grp-scroll" id="grpConvList"></div>
          </div>
          <div class="grp-main">
            <div class="grp-hd" id="grpHd"><button class="ghost mini grp-back" id="grpBackBtn" type="button">← 对话</button><span class="gt" id="grpTitle">选择一个对话</span><span class="gactors" id="grpActors"></span></div>
            <div class="grp-tabs hidden" id="grpTabs"></div>
            <div class="grp-msgs" id="grpMsgs"><div class="grp-empty">从左侧选择一个对话开始群聊。<br>把同事拉进对话后，助手会自己找时机参与讨论；@助手 可以直接叫它干活。</div></div>
            <div class="grp-page hidden" id="grpPage"></div>
            <div class="grp-compose hidden" id="grpCompose">
              <div class="cin">
                <textarea id="grpInp" rows="1" placeholder="群聊发言…  @助手 直接叫它；不 @ 时助手自己判断是否接话"></textarea>
                <button class="sbtn" id="grpSendBtn">发送</button>
              </div>
              <label class="priv"><input type="checkbox" id="grpPriv"> 仅自己可见（群里问个人数据时勾选，回答不会公开）</label>
            </div>
          </div>
        </div>
      </div>

      <div class="pane hidden" id="view-display">
        <div id="viewDisplay"></div>
      </div>

      <div class="pane hidden" id="view-tab">
        <h2 id="tabHead">—</h2>
        <div class="dash tabdash" id="tabDash"></div>
      </div>

      <div class="pane hidden" id="view-tickets">
        <h2><span id="tkTitle">确认单</span> <small id="tkHint">—</small></h2>
        <div id="ticketsList"></div>
      </div>

      <div class="pane hidden" id="view-swap">
        <div class="swapwrap">
          <div class="swap-hd"><h2>🎮 主页切换</h2><span class="swap-note">接管原主页的界面都在这：游戏、酒馆、视频平台…… 原页面始终保留，随时能回来</span></div>
          <div class="dash tabdash" id="swapDash"></div>
        </div>
      </div>

      <div class="pane hidden" id="view-memory">
        <h2>分层文件记忆 <small>读写均校验 p7_ 前缀；写前先快照</small></h2>
        <div id="memList"></div>
        <div id="memView" class="hidden" style="margin-top:12px">
          <h2 id="memTitle" style="font-size:13.5px"></h2>
          <div class="mpre" id="memBody"></div>
        </div>
      </div>

      <div class="pane hidden" id="view-audit">
        <h2>审计 <small>谁 / 哪页 / 什么风险 / 做了什么 / 是否成功</small></h2>
        <div id="auditList"></div>
      </div>
    </div>
  </div>
</div>
<div class="toast" id="toast"></div>

<!-- 非对话页面的 AI 浮窗（可拖动 / 可放大 / 可框选页面元素） -->
<button class="fab" id="fabBtn" title="问 AI（可框选页面元素）" aria-label="问 AI">💬</button>
<div class="fabwin" id="fabWin" role="dialog" aria-label="AI 浮窗">
  <div class="fabwin-hd" id="fabHd">
    <b>问 AI</b>
    <button id="fabPickBtn" title="框选页面元素，告诉 AI 你指的是哪里" class="pick">框选</button>
    <button id="fabBigBtn" title="放大/缩小">⤢</button>
    <button id="fabCloseBtn" title="收起">✕</button>
  </div>
  <div class="fabwin-msgs" id="fabMsgs"></div>
  <div class="fabwin-ft">
    <textarea id="fabInp" rows="1" placeholder="针对框选的位置说，或直接问我…"></textarea>
    <button id="fabSendBtn" class="pri">发送</button>
  </div>
</div>
<div class="fabcross" id="fabCross"></div>
<div class="fabsels" id="fabSel"></div>
<div class="fabhint" id="fabHint"></div>

<script>
const $ = (s)=>document.querySelector(s);
const esc = (s)=>String(s==null?'':s).replace(/[&<>"']/g,(c)=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const PAGE_LABEL = {personal:'个人页面',dept:'部门页面',company:'公司页面'};
function copyText(t){
  try{
    if(navigator.clipboard && window.isSecureContext){ navigator.clipboard.writeText(t); return true; }
  }catch(e){}
  try{
    var ta=document.createElement('textarea'); ta.value=t; ta.setAttribute('readonly','');
    ta.style.cssText='position:fixed;left:-9999px;top:0;opacity:0';
    document.body.appendChild(ta); ta.select(); var ok=document.execCommand('copy'); document.body.removeChild(ta); return ok;
  }catch(e){ return false; }
}
function _askBoxEl(q, title, options, allowFree){
  if(!q) return null;
  const box=document.createElement('div'); box.className='askbox';
  const t=document.createElement('div'); t.className='ask-t'; t.textContent=title||'ABB 想确认一下';
  const qq=document.createElement('div'); qq.className='ask-q'; qq.textContent=q;
  box.appendChild(t); box.appendChild(qq);
  if(options && options.length){
    const opts=document.createElement('div'); opts.className='ask-opts';
    options.forEach(function(o){
      const b=document.createElement('button'); b.type='button'; b.className='ask-opt'; b.textContent=o;
      b.onclick=function(){ finish(o); };
      opts.appendChild(b);
    });
    box.appendChild(opts);
  }
  if(allowFree!==false){
    const row=document.createElement('div'); row.className='ask-row';
    const inp=document.createElement('input'); inp.className='ask-in'; inp.placeholder='也可以直接在这里回答…';
    const snd=document.createElement('button'); snd.type='button'; snd.className='ask-send'; snd.textContent='发送';
    snd.onclick=function(){ const v=(inp.value||'').trim(); if(v) finish(v); };
    inp.addEventListener('keydown', function(e){ if(e.key==='Enter'){ e.preventDefault(); snd.click(); } });
    row.appendChild(inp); row.appendChild(snd); box.appendChild(row);
  }
  const cancel=document.createElement('button'); cancel.type='button'; cancel.className='ask-cancel'; cancel.textContent='取消';
  cancel.onclick=function(){ box.classList.add('done'); const d=document.createElement('div'); d.className='ask-done'; d.textContent='已取消'; box.appendChild(d); };
  box.appendChild(cancel);
  const done=document.createElement('div'); done.className='ask-done'; box.appendChild(done);
  function finish(v){
    if(box.classList.contains('done')) return;
    box.classList.add('done');
    done.textContent='已选择：'+v;
    const inp=document.getElementById('inp');
    if(inp) inp.value=v;
    if(typeof send==='function' && !BUSY) send(false);
  }
  return box;
}
function _choicesHtml(lines){
  const items=(lines||[]).map(function(t){ return String(t||'').trim(); }).filter(Boolean).slice(0,12);
  if(!items.length) return '';
  return '<div class="mchoices">'+items.map(function(t){ return '<button type="button" class="chip mch">'+esc(t)+'</button>'; }).join('')+'</div>';
}
function _choicesFromText(s){ return _choicesHtml(String(s||'').split(/\r?\n/)); }
function mdLite(s){
  const lines=String(s==null?'':s).replace(/\r\n/g,'\n').split('\n');
  function inline(t){
    let x=esc(t);
    const ph=[];
    function keep(html){ ph.push(html); return '\u0001'+(ph.length-1)+'\u0001'; }
    // 代码片段 / 链接先换成占位符，避免被后面的自动链接误伤
    x=x.replace(/`([^`\n]+)`/g,function(m,c){ return keep('<code class="mdi">'+c+'</code>'); });
    x=x.replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g,function(m,txt,url){ return keep('<a class="mdlink" href="'+url+'" target="_blank" rel="noopener">'+txt+'</a>'); });
    x=x.replace(/(https?:\/\/[^\s<>"'）)]+)/g,function(u){ return keep('<a class="mdlink" href="'+u+'" target="_blank" rel="noopener">'+u+'</a>'); });
    x=x.replace(/\*\*(.+?)\*\*/g,'<b>$1</b>');
    x=x.replace(/\u0001(\d+)\u0001/g,function(m,i){ return ph[Number(i)]||''; });
    return x;
  }
  const out=[]; let para=[]; let inCode=false; let codeBuf=[]; let inAlert=false; let alertBuf=[]; let inChoices=false;
  function flushPara(){ if(para.length){ out.push('<div class="mdp">'+para.map(inline).join('<br>')+'</div>'); para=[]; } }
  function splitRow(r){ return r.trim().replace(/^\|/,'').replace(/\|$/,'').split('|').map(function(c){ return c.trim(); }); }
  function isSep(r){ const t=String(r||'').trim(); return t.length>=3 && /^[\s|:-]+$/.test(t) && t.indexOf('-')>=0 && t.indexOf('|')>=0; }
  for(let i=0;i<lines.length;i++){
    const ln=lines[i];
    if(/^\s*```/.test(ln)){
      if(!inCode){ flushPara(); inCode=true; codeBuf=[]; inChoices=/^\s*```\s*choices\s*$/i.test(ln); }
      else { inCode=false;
        if(inChoices){ out.push(_choicesHtml(codeBuf)); inChoices=false; codeBuf=[]; }
        else { out.push('<div class="mdcb"><button class="mdcopy" type="button">复制</button><pre><code>'+esc(codeBuf.join('\n'))+'</code></pre></div>'); }
      }
      continue;
    }
    if(inCode){ codeBuf.push(ln); continue; }
    if(/^\s*:::danger\s*$/.test(ln)){
      flushPara();
      if(!inAlert){ inAlert=true; alertBuf=[]; }
      else { out.push('<div class="mdalert"><div class="mda-t">⚠ 高危操作警告</div>'+alertBuf.map(inline).join('<br>')+'</div>'); inAlert=false; alertBuf=[]; }
      continue;
    }
    if(inAlert){ alertBuf.push(ln); continue; }
    if(!ln.trim()){ flushPara(); out.push('<div class="mdsp"></div>'); continue; }
    let m;
    // 表格：当前行含 | 且下一行是分隔行 |---|:--:|
    if(ln.indexOf('|')>=0 && i+1<lines.length && isSep(lines[i+1])){
      flushPara();
      const head=splitRow(ln); i+=1;
      const rows=[];
      while(i+1<lines.length && lines[i+1].trim() && lines[i+1].indexOf('|')>=0){ rows.push(splitRow(lines[++i])); }
      let h='<div class="mdtwrap"><table class="mdt"><thead><tr>'+head.map(function(c){return '<th>'+inline(c)+'</th>';}).join('')+'</tr></thead><tbody>';
      rows.forEach(function(r){ h+='<tr>'+head.map(function(_,k){ return '<td>'+inline(r[k]||'')+'</td>'; }).join('')+'</tr>'; });
      h+='</tbody></table></div>';
      out.push(h); continue;
    }
    if((m=/^\s*>\s?(.*)$/.exec(ln))){ flushPara(); out.push('<div class="mdq">'+inline(m[1])+'</div>'); continue; }
    if(/^\s*([-*_])\1{2,}\s*$/.test(ln)){ flushPara(); out.push('<div class="mdhr"></div>'); continue; }
    if((m=/^#{1,4}\s*(.+)$/.exec(ln))){ flushPara(); out.push('<div class="mdh">'+inline(m[1])+'</div>'); continue; }
    if((m=/^\s*[-*]\s+(.+)$/.exec(ln))){ flushPara(); out.push('<div class="mdli">'+inline(m[1])+'</div>'); continue; }
    if((m=/^\s*(\d+)[.、]\s+(.+)$/.exec(ln))){ flushPara(); out.push('<div class="mdli"><i>'+m[1]+'.</i> '+inline(m[2])+'</div>'); continue; }
    para.push(ln);
  }
  flushPara();
  if(inAlert && alertBuf.length){ out.push('<div class="mdalert"><div class="mda-t">⚠ 高危操作警告</div>'+alertBuf.map(inline).join('<br>')+'</div>'); }
  if(inCode && codeBuf.length){
    if(inChoices){ out.push(_choicesHtml(codeBuf)); }
    else { out.push('<div class="mdcb"><button class="mdcopy" type="button">复制</button><pre><code>'+esc(codeBuf.join('\n'))+'</code></pre></div>'); }
  }
  return out.join('');
}
/* 把 content 渲染进 txt：识别 [img:url] / [file:url|名|大小] 文件卡片，其余按 Markdown 轻渲染（历史消息/最终回答都用它） */
function fillRich(txt, content){
  const c=String(content==null?'':content);
  const re=/(\[img:([^\]]+)\]|\[file:([^\]|]+)(?:\|([^\]|]*))?(?:\|([^\]]*))?\])/g;
  let last=0, m;
  function chunk(t){
    const d=document.createElement('div'); d.className='mdchunk'; d.innerHTML=mdLite(t); txt.appendChild(d);
  }
  while((m=re.exec(c))!==null){
    if(m.index>last) chunk(c.slice(last,m.index));
    if(m[2]!==undefined){
      const img=document.createElement('img'); img.src=m[2]; img.className='chat-img'; img.loading='lazy'; img.alt='图片'; img.title='点击查看原图';
      img.onclick=function(){ window.open(this.src,'_blank'); }; txt.appendChild(img);
    }else{
      const url=m[3], name=String(m[4]||'附件').replace(/\|/g,'_'), size=m[5]||'';
      txt.appendChild(makeFileCard(url, name, size));
    }
    last=re.lastIndex;
  }
  if(last<c.length) chunk(c.slice(last));
}
function setAssistantHtml(txtEl, content){ txtEl.innerHTML=''; fillRich(txtEl, content||''); }
/* 前端渐显（不是逐 token 流式）：最终答案分几步渲染出来，长答案更耐看；短答案/减少动效环境直接显示 */
async function typeWrite(botEl, full){
  const txtEl=botEl.txt, text=String(full||'');
  const reduce=window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const my=++TYPE_SEQ;
  if(reduce || text.length<40){ setAssistantHtml(txtEl, text); return; }
  const steps=Math.max(6, Math.min(16, Math.ceil(text.length/45)));
  for(let i=1;i<=steps;i++){
    if(my!==TYPE_SEQ){ setAssistantHtml(txtEl, text); return; }
    setAssistantHtml(txtEl, text.slice(0, Math.ceil(text.length*i/steps)));
    try{ botEl.el.parentElement.scrollTop=99999; }catch(e){}
    await new Promise(function(r){ setTimeout(r, 45); });
  }
  if(my===TYPE_SEQ) setAssistantHtml(txtEl, text);
}
/* 只在最后一条助手消息上加「重试」（重新生成上一条提问） */
function attachRetryBtn(){
  document.querySelectorAll('#msgs .op-retry').forEach(function(b){ b.remove(); });
  const bots=document.querySelectorAll('#msgs .msg.bot');
  if(!bots.length) return;
  const last=bots[bots.length-1];
  let ops=last.querySelector('.ops');
  if(!ops){ const bub=last.querySelector('.bubble'); if(!bub) return; ops=document.createElement('div'); ops.className='ops'; bub.appendChild(ops); }
  const b=document.createElement('button'); b.type='button'; b.className='op op-retry'; b.textContent='重试';
  b.title='重新生成上一条提问的回答';
  b.onclick=function(){ send(true); };
  ops.appendChild(b);
}
/* 文件卡片：附件/生成物统一入口，可预览的类型带「预览」按钮 */
const PREVIEW_ABLE = {docx:1,xlsx:1,xls:1,pptx:1,pdf:1,txt:1,md:1,csv:1,json:1,log:1,xml:1,yml:1,yaml:1,png:1,jpg:1,jpeg:1,gif:1,webp:1,bmp:1};
function makeFileCard(url, name, size){
  const a=document.createElement('a'); a.className='filecard'; a.href=url; a.target='_blank'; a.rel='noopener'; a.download=name;
  a.innerHTML='<span class="fico">'+esc(fileExt(name))+'</span><span class="fmeta"><span class="fnm">'+esc(name)+'</span>'+(size?'<span class="fsz">'+esc(fmtSize(size))+'</span>':'')+'</span>';
  if(PREVIEW_ABLE[fileExt(name).toLowerCase()]){
    const b=document.createElement('button'); b.type='button'; b.className='fprev'; b.textContent='预览';
    b.onclick=function(e){ e.preventDefault(); e.stopPropagation(); openPreview(url, name); };
    a.appendChild(b);
  }
  return a;
}
function ensurePvMask(){
  if(document.getElementById('pvMask')) return;
  const m=document.createElement('div'); m.id='pvMask'; m.className='pvMask hidden';
  m.innerHTML='<div class="pvBox" role="dialog" aria-modal="true"><div class="pvHd"><b id="pvName">预览</b>'
    +'<a class="ghost mini" id="pvDl" href="#" target="_blank" rel="noopener" download>下载</a>'
    +'<button class="ghost mini" id="pvClose" type="button">关闭</button></div>'
    +'<div class="pvBody" id="pvBody"></div></div>';
  document.body.appendChild(m);
  m.addEventListener('click', function(e){ if(e.target===m) m.classList.add('hidden'); });
  const c=document.getElementById('pvClose'); if(c) c.addEventListener('click', function(){ m.classList.add('hidden'); });
}
async function openPreview(url, name){
  ensurePvMask();
  const m=document.getElementById('pvMask'); m.classList.remove('hidden');
  document.getElementById('pvName').textContent=name||'预览';
  const dl=document.getElementById('pvDl'); dl.href=url; dl.setAttribute('download', name||'');
  const body=document.getElementById('pvBody'); body.innerHTML='<div class="pvnote">加载中…</div>';
  try{
    const r=await api('/api/preview?u='+encodeURIComponent(url));
    if(!r.ok){ body.innerHTML='<div class="pvnote">'+esc(r.error||'无法预览')+'</div>'; return; }
    if(r.kind==='image'){ body.innerHTML='<img src="'+esc(url)+'" alt="">'; }
    else if(r.kind==='pdf'){ body.innerHTML='<iframe src="/api/file?u='+encodeURIComponent(url)+'"></iframe>'; }
    else if(r.kind==='markdown'){ const d=document.createElement('div'); d.className='mdchunk'; d.innerHTML=mdLite(r.text); body.innerHTML=''; body.appendChild(d); }
    else if(r.kind==='text'){ const pre=document.createElement('pre'); pre.textContent=r.text||''; body.innerHTML=''; body.appendChild(pre); }
    else if(r.kind==='html'){ body.innerHTML=r.html||''; }
    else { body.innerHTML='<div class="pvnote">'+esc(r.error||'暂不支持预览')+'</div>'; }
  }catch(e){ body.innerHTML='<div class="pvnote">加载失败：'+esc(e.message||'')+'</div>'; }
}
/* 最后一条回答下的 👍 / 👎（只用于改进回答，不做排名或考核） */
function attachFeedbackBtns(){
  document.querySelectorAll('#msgs .op-fb').forEach(function(b){ b.remove(); });
  const bots=document.querySelectorAll('#msgs .msg.bot'); if(!bots.length) return;
  const last=bots[bots.length-1];
  let ops=last.querySelector('.ops');
  const txt=last.querySelector('.txt'); if(!ops || !txt) return;
  const answer=(txt.innerText||'').trim();
  if(!answer || answer==='正在看…' || answer==='（本轮无结果）') return;
  const cur=Number(last.getAttribute('data-fb')||0);
  function mk(cls, sym, val, title){
    const b=document.createElement('button'); b.type='button'; b.className='op op-fb '+cls+(cur===val?' on':''); b.textContent=sym; b.title=title;
    b.onclick=async function(){
      if(b.classList.contains('on')) return;
      try{
        const r=await api('/api/feedback',{method:'POST',body:JSON.stringify({chat_id:CHAT_ID,rating:val,answer:answer,question:LAST_USER_TEXT||'',page:PAGE})});
        if(!r.ok) throw new Error(r.error||'提交失败');
        last.setAttribute('data-fb', String(val));
        last.querySelectorAll('.op-fb').forEach(function(x){ x.classList.remove('on'); });
        b.classList.add('on');
        toast(val>0?'感谢反馈：有帮助':'感谢反馈：会改进');
      }catch(e){ toast('反馈失败：'+e.message); }
    };
    return b;
  }
  ops.appendChild(mk('up','👍',1,'有帮助'));
  ops.appendChild(mk('down','👎',-1,'没帮助'));
}
const RISK_LABEL = {low:'低',medium:'中',high:'高',danger:'危险'};
const TYPE_LABEL = {kpi:'指标卡',bar:'条形图',line:'折线图',ring:'环形进度',note:'便签',links:'工具链接',notice:'通知公告',task:'任务清单',iframe:'内嵌页'};
const PANEL_IDS = ['pageinfo','scope','signals','pending','memory'];
/* 技能槽：显示名可由 skill_names 改（confirm→会签、chat_group→讨论室…）；机制不变，只换叫法 */
const DEFAULT_SKILL_NAMES = {confirm:'确认单', audit:'记录', memory:'记忆', chat_group:'群聊', share_page:'共享页', notify:'通知', federation:'联邦'};
function SK(key){ const n=((ME&&ME.features)||{}).skill_names||{}; return n[key] || DEFAULT_SKILL_NAMES[key] || key; }
function _skillName(key){ return SK(key); }
const PANEL_LABEL = {pageinfo:'当前页面',scope:'数据范围',signals:'告警信号',pending:'待审批',memory:'分层记忆'};
const ST_LABEL = {pending:'待审批',approved:'已通过',rejected:'已驳回',stale:'已作废',done:'已执行',executed:'已执行',blocked:'写开关关闭·待执行',error:'失败',failed:'失败',ticket:'已转审批',not_run:'未执行'};
const EMP_QUICK = ['你能帮我做什么？','帮我看下系统当前状态','查一下最近的告警','帮我写一个小工具','帮我找一份资料或模板'];
const EMP_SUB = '你的 AI 工作助手：查资料、办事情、做工具，直接说你要办什么。';
const QUICK = {
  personal: ['把我的页面改成……（随便说：换个主题 / 加个面板 / 做个工具页）','你能帮我做什么？','帮我看下这台机器的状态','给这个页面加一个我想要的标签页','把这个对话区的样子改一下'],
  dept: ['看下当前系统状态','看下 aoa/hands 目录有哪些文件','给部门页面加一个便签公告','看看最近日志','当前有什么告警？'],
  company: ['看下当前系统状态','看看 netwatch 最新链路情况','看看 aoa/core.py 的提示词规则','给公司页面加一个关键指标卡','给公司页面加一个通知公告']
};
let ME=null, PAGE='personal', VIEW='chat', BUSY=false, TICKETS=[], PAGECFG={style:{},widgets:[],tabs:[],panels:[]};
let UI_FLAGS={};   // 交互开关（page.ui_flag 控制）：成熟默认不是枷锁，随时可关
let CHAT_ID='', CHATS=[], CUR_REQ='';   // 多会话：当前会话 id / 会话列表 / 正在运行的请求 id（用于停止）
let LAST_USER_TEXT='';                  // 上一条用户提问原文（重试 / 重新生成用）
let IS_ADMIN=false;                     // 当前账号是否管理员（scope=all）：员工界面只保留办事需要的东西
let TYPE_SEQ=0;                         // 渐显序号（新消息开始会作废旧渐显）
let SIGNAL_LIST=null, MEM_FILES=null, TICKETS_READY=false;
const IS_TOUCH = (window.matchMedia && window.matchMedia('(pointer:coarse)').matches) || (('ontouchstart' in window) && (navigator.maxTouchPoints||0)>0);
let ATTACH = [];          // 待发送附件：{marker,url,kind,name,size} 或上传占位 {pending:true,...}
let REC_ON = false, REC = null;
const DOC_ICON = '<svg viewBox="0 0 24 24"><path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4"/></svg>';
function fmtSize(n){ n=Number(n||0); if(!n) return ''; if(n<1024) return n+'B'; if(n<1024*1024) return (n/1024).toFixed(1)+'KB'; return (n/1024/1024).toFixed(1)+'MB'; }
function fileExt(name){ const m=/\.([A-Za-z0-9]{1,8})$/.exec(String(name||'')); return m ? m[1].toUpperCase() : 'FILE'; }
let DASH_HIDE = localStorage.getItem('aoa_dash_hide')==='1', RSIDE_HIDE = localStorage.getItem('aoa_rside_hide')==='1';
// 窄屏（手机/平板）下右侧栏是 fixed 抽屉，默认收起避免铺满整屏盖住主内容；用户点「工具面板」可临时展开
let RSIDE_MOBILE_OPEN = false;
function _isNarrow(){ return window.innerWidth <= 900; }

function toast(t){const el=$('#toast');el.textContent=t;el.classList.add('on');setTimeout(()=>el.classList.remove('on'),1800);}
async function api(path, opt){
  const r = await fetch(path, Object.assign({credentials:'same-origin',headers:{'Content-Type':'application/json'}}, opt||{}));
  let j=null; try{j=await r.json();}catch(e){}
  if(r.status===401){ ME=null; showLogin(); throw new Error('未登录'); }
  if(!r.ok) throw new Error((j&&j.message)||('HTTP '+r.status));
  return j;
}
function showLogin(){ $('#appView').classList.add('hidden'); $('#loginView').classList.remove('hidden'); }
function showApp(){ $('#loginView').classList.add('hidden'); $('#appView').classList.remove('hidden'); }

/* ---------------- 页面定制：样式 + 组件面板 ---------------- */
function shade(hex, p){
  const n=parseInt(hex.slice(1),16), r=n>>16&255, g=n>>8&255, b=n&255, t=p<0?0:255, k=Math.abs(p)/100;
  const f=(v)=>Math.round(v+(t-v)*k);
  return '#'+[f(r),f(g),f(b)].map(v=>v.toString(16).padStart(2,'0')).join('');
}
function applyStyle(st){
  st = st || {};
  const root=document.documentElement.style;
  if(/^#[0-9a-f]{6}$/i.test(st.accent||'')){
    root.setProperty('--brand', st.accent);
    root.setProperty('--brand-d', shade(st.accent,-26));
    root.setProperty('--brand-l', shade(st.accent,78));
    root.setProperty('--brand-xl', shade(st.accent,90));
  }else{
    ['--brand','--brand-d','--brand-l','--brand-xl'].forEach(k=>root.removeProperty(k));
  }
  document.body.style.background = /^#[0-9a-f]{6}$/i.test(st.bg||'') ? st.bg : '';
  document.body.dataset.density = st.density==='compact' ? 'compact' : '';
}
/* 全屏接管：页面配置里 fullscreen.url 存在时，整个 appView 只剩这个 iframe（ABB 可以把整个界面变成游戏） */
function applyFullscreen(cfg){
  const box=$('#fullscreenBox'), fr=$('#fsFrame');
  const fs = (cfg||{}).fullscreen;
  if(!box||!fr) return;
  if(fs && fs.url){
    if(fr.getAttribute('src')!==fs.url) fr.src = fs.url;
    box.classList.remove('hidden');
    document.body.classList.add('fs-on');
    const sb=document.getElementById('swapTabBtn'); if(sb) sb.classList.add('on');
    ['chat','group','tickets','memory','audit','swap'].forEach(v=>{ const e=document.getElementById('view-'+v); if(e) e.classList.add('hidden'); });
    if(isMobileUI() && /^\/grpapp\//.test(String(fs.url||'')) && !MOBILE_ADAPTING){
      const _n=String(fs.url).replace(/^\/grpapp\//,'').split(/[?#]/)[0];
      if(_n && !window.__mobChecked){ window.__mobChecked={}; }
      // 进全屏后再检查一次（防止绕过“进入”按钮直接进）
      api('/api/ui/mobile_status?name='+encodeURIComponent(_n)).then(function(st){
        if(st && st.status && !st.status.ready){ showAdaptMask(true,'正在紧急适配手机操作…','自动优化布局与触控区，完成会自动重开'); mobileAdaptThenEnter(fs.url, fs.title||''); }
      }).catch(function(){});
    }
    const vt=document.getElementById('view-tab'); if(vt) vt.classList.add('hidden');
  } else {
    box.classList.add('hidden');
    document.body.classList.remove('fs-on');
    if(fr.getAttribute('src')) fr.src='';
    const sb=document.getElementById('swapTabBtn'); if(sb) sb.classList.toggle('on', VIEW==='swap');
    renderSwapPage();
  }
}
async function loadPageCfg(){
  let r=null;
  try{
    r=await api('/api/page?page='+encodeURIComponent(PAGE));
    PAGECFG = r.config || {style:{},widgets:[],tabs:[],panels:[]};
  }catch(e){ PAGECFG = {style:{},widgets:[],tabs:[],panels:[]}; }
  UI_FLAGS = (PAGECFG && PAGECFG.ui_flags) || {};
  if(r && r.hot_rev != null){ HOT_REV = r.hot_rev; HOT_UI_SHA = r.hot_ui_sha || ''; }
  window.__CHOICES_OFF = !!(UI_FLAGS && UI_FLAGS.choices === false);
  applyStyle(PAGECFG.style||{});
  renderPanels();
  applyFullscreen(PAGECFG);
  if(PAGE!=='personal'){ renderDisplay(PAGECFG); return; }
  renderDash(PAGECFG);
  renderCustomTabs();
  if(VIEW==='swap') renderSwapPage();
  if(VIEW && VIEW.indexOf('tab:')===0){
    const tid=VIEW.slice(4), ok=(PAGECFG.tabs||[]).some(t=>String(t.id)===tid);
    if(ok) renderCustomTab(tid); else { VIEW='chat'; document.querySelectorAll('.subtab').forEach(b=>b.classList.toggle('on', b.dataset.view==='chat')); ['chat','group','tickets','memory','audit','swap'].forEach(v=>$('#view-'+v).classList.toggle('hidden', v!=='chat')); const _vt=$('#view-tab'); if(_vt){ _vt.classList.add('hidden'); _vt.classList.remove('fullpage'); } }
  }
}

/* ---------- 内置面板：当前页面/数据范围/告警信号/待审批/分层记忆（可 page.panel_layout 调位置/标题/隐藏） ---------- */
function panelsCfg(){
  const raw = (PAGECFG && PAGECFG.panels) || [];
  const out=[], seen={};
  raw.forEach(p=>{ if(p && p.id && !seen[p.id]){ seen[p.id]=1; out.push({id:p.id, title:p.title||PANEL_LABEL[p.id]||p.id, pos:p.pos||'side'}); } });
  PANEL_IDS.forEach(id=>{ if(!seen[id]) out.push({id:id, title:PANEL_LABEL[id], pos:'side'}); });
  return out;
}
function panelBody(id){
  if(id==='pageinfo'){
    const pol=((ME&&ME.page_policy)||{})[PAGE]||'';
    return '<div class="t">'+esc(PAGE_LABEL[PAGE]||PAGE)+'</div><div class="d">'+esc(pol)+'</div>';
  }
  if(id==='scope'){
    const sd=(ME&&ME.scope_desc)||{};
    return '<div class="t">'+esc(sd.label||'')+'</div><div class="d">推导依据：'+esc(sd.reason||'默认')+'</div>';
  }
  if(id==='signals'){
    if(SIGNAL_LIST===null) return '<div class="d">加载中…</div>';
    const list=SIGNAL_LIST||[];
    return list.length ? list.map(s=>'<div class="sig '+(s.severity==='low'?'low':'')+'">'+esc(s.title)+'<br><span style="opacity:.75">命中 '+esc(s.hits)+' 次 · '+esc(s.last_ts)+'</span></div>').join('')
                       : '<div class="d">暂无未关闭告警。<br>探针每 90 秒巡检磁盘/内存/负载/失败单元/关键服务。</div>';
  }
  if(id==='pending'){
    if(!TICKETS_READY) return '<div class="d">加载中…</div>';
    const pend=(TICKETS||[]).filter(t=>t.status==='pending');
    return pend.length ? pend.slice(0,4).map(t=>'<div class="memitem" onclick="openView(\'tickets\')">#'+esc(t.id)+' '+esc(t.title)+' <span class="badge risk-'+esc(t.risk)+'">'+esc(RISK_LABEL[t.risk]||t.risk)+'</span></div>').join('')
                       : '<div class="d">当前页面没有待审批单。</div>';
  }
  if(id==='memory'){
    if(MEM_FILES===null) return '<div class="d">加载中…</div>';
    const files=MEM_FILES||[];
    return files.length ? files.map(f=>'<div class="memitem" onclick="openMem(\''+esc(f.name)+'\')"><span class="ty">'+esc(f.type)+'</span>'+esc(f.name.replace('p7_',''))+'</div>').join('')
                        : '<div class="d">暂无</div>';
  }
  return '';
}
function panelTitleHtml(p){
  if(p.id==='signals' && SIGNAL_LIST) return esc(p.title)+' <span class="pill" style="margin-left:4px">'+(SIGNAL_LIST||[]).length+'</span>';
  return esc(p.title);
}
function renderPanels(){
  const sideBox=$('#sideCol'); if(!sideBox) return;
  if(!IS_ADMIN){ sideBox.innerHTML=''; sideBox.classList.add('empty'); sideBox.style.display='none'; return; }
  // 白板起步：个人/小环境不主动摆侧栏面板（告警/待审批/分层记忆都是治理期的东西）
  const F = ME.features || {};
  if(!F.governance && !F.tickets){
    sideBox.innerHTML=''; sideBox.classList.add('empty'); sideBox.style.display='none'; return;
  }
  sideBox.style.display='';
  const ps=panelsCfg().filter(p=>p.pos==='side');
  sideBox.innerHTML='';
  sideBox.classList.toggle('empty', ps.length===0);
  ps.forEach(p=>{
    const h=document.createElement('h3'); h.innerHTML=panelTitleHtml(p);
    const card=document.createElement('div'); card.className='scard'; card.dataset.panel=p.id; card.innerHTML=panelBody(p.id);
    sideBox.appendChild(h); sideBox.appendChild(card);
  });
}
function panelCard(p, parent){
  const card=document.createElement('div'); card.className='w panelw';
  const hd=document.createElement('div'); hd.className='wt';
  const tt=document.createElement('span'); tt.innerHTML=panelTitleHtml(p); hd.appendChild(tt);
  card.appendChild(hd);
  const bd=document.createElement('div'); bd.className='wb'; bd.innerHTML=panelBody(p.id);
  card.appendChild(bd); parent.appendChild(card);
}
function panelRsw(p, parent){
  const d=document.createElement('details'); d.className='rsw';
  const s=document.createElement('summary');
  const t=document.createElement('span'); t.innerHTML=panelTitleHtml(p);
  const ty=document.createElement('span'); ty.className='rsw-ty'; ty.textContent='面板';
  s.appendChild(t); s.appendChild(ty); d.appendChild(s);
  const bd=document.createElement('div'); bd.className='rsw-bd'; bd.innerHTML=panelBody(p.id);
  d.appendChild(bd); parent.appendChild(d);
}
function repaintPanels(){
  renderPanels(); renderDash(PAGECFG);
  if(VIEW && VIEW.indexOf('tab:')===0) renderCustomTab(VIEW.slice(4));
}
/* 旧“全屏接管”（page.fullscreen）是唯一入口的隐藏机制：现在接管界面统一放进「主页」标签页展示，
   原页面随时可回；fullscreen 字段仍有效（旧版本兼容 + 可被 page.fullscreen 使用），进入后由 fsExit / 主页按钮退出 */
/* 已存在的自研整页（assets/grpapps/*.html）→ 主页卡片用；名字尽量取人类可读的标题 */
const SWAP_KNOWN={game:'对话小镇',tavern:'酒馆',videostation:'视频平台',pixel:'像素世界',cosmos:'星际',fps3d:'3D 场景',
  'pixel-rpg':'像素 RPG',pcdesk:'电脑工具台'};
function pageSwaps(){
  const out=[], seen={};
  function add(name, url, title){
    if(!url || !/^(\/grpapp\/|https?:\/\/)/i.test(String(url))) return;
    const key=String(url);
    if(seen[key]) return; seen[key]=1;
    out.push({name:name||'接管页', url:key, title:title||''});
  }
  const fs=PAGECFG && PAGECFG.fullscreen;
  if(fs && fs.url) add(fs.title||'接管页', fs.url, '');
  const tabs=PAGECFG.tabs||[];
  tabs.forEach(function(t){
    if(!t || !t.id) return;
    const tid=String(t.id);
    if(tid.indexOf('swap_')!==0) return;
    add(t.title||tid, t.url||'');
    (PAGECFG.widgets||[]).forEach(function(w){
      if(String(w.position||'')==='tab:'+tid && w.type==='iframe' && w.url) add(t.title||tid, w.url);
    });
  });
  // 已知接管界面（游戏/酒馆/视频平台）即使没设 fullscreen 也列出来：一键进入
  Object.keys(SWAP_KNOWN).forEach(function(k){
    const u='/grpapp/'+k;
    if(!seen[u]) add(SWAP_KNOWN[k], u, '');
  });
  return out;
}
function renderCustomTabs(){
  const box=$('#customTabs'); if(!box) return;
  box.innerHTML='';
  (PAGECFG.tabs||[]).forEach(t=>{
    if(String(t.id||'')==='swap' || String(t.id||'').indexOf('swap_')===0) return;  // 接管入口统一进「主页」标签
    const b=document.createElement('button');
    b.className='subtab custom'+(VIEW===('tab:'+t.id)?' on':'');
    b.dataset.view='tab:'+t.id;
    b.textContent=t.title||t.id;
    b.title='自定义标签页 '+t.id+'（可在对话里让助手增删/放组件与面板）';
    b.onclick=()=>openCustomTab(t.id);
    box.appendChild(b);
  });
  renderSwapTab();
}
/* 「主页」标签：所有接管原主页的界面（小镇/酒馆/视频平台…）的切换按钮都放这里 */
function renderSwapTab(){
  let b=document.getElementById('swapTabBtn');
  if(!b){
    b=document.createElement('button');
    b.id='swapTabBtn'; b.className='subtab swap-tab'; b.innerHTML='🎮 主页';
    b.title='切换到接管界面（游戏 / 酒馆 / 视频平台）— 原页面始终保留';
    b.addEventListener('click', function(){
      VIEW='swap';
      document.querySelectorAll('.subtab').forEach(x=>x.classList.toggle('on', x===b));
      ['chat','group','tickets','memory','audit','swap'].forEach(v=>$('#view-'+v).classList.toggle('hidden', true));
      $('#view-tab').classList.add('hidden');
      $('#view-swap').classList.remove('hidden');
      renderSwapPage();
      GRP_EPOCH++; GRP_POLLING=false;
      if(GRP_TIMER){ clearTimeout(GRP_TIMER); GRP_TIMER=null; }
      // 同步：当前已在接管界面时也把“主页”点亮
    });
    const ct=$('#customTabs');
    if(ct) ct.parentNode.insertBefore(b, ct);
  }
  b.classList.toggle('hidden', PAGE!=='personal');
  if(VIEW==='swap') b.classList.add('on');
}
function renderSwapPage(){
  const box=$('#swapDash'); if(!box) return;
  box.innerHTML='';
  const items=pageSwaps();
  const fs=PAGECFG && PAGECFG.fullscreen;
  if(fs && fs.url){
    const row=document.createElement('div'); row.className='swap-cur';
    row.innerHTML='<span>当前正接管中：<b>'+esc((fs.title||fs.url))+'</b></span>';
    const off=document.createElement('button'); off.className='btn-1'; off.textContent='回到原页面';
    off.onclick=async function(){
      try{ await api('/api/page/fullscreen_off',{method:'POST',body:JSON.stringify({page:PAGE})}); }catch(e){}
      PAGECFG=Object.assign({},PAGECFG,{fullscreen:null}); applyFullscreen(PAGECFG); renderSwapPage();
    };
    row.appendChild(off); box.appendChild(row);
  }
  if(!items.length){
    const e=document.createElement('div'); e.className='empty';
    e.innerHTML='还没有接管界面。<br>对助手说「把主页变成对话小镇」「把主页变成酒馆」，做好的页面会自动出现在这里，原页面不丢。';
    box.appendChild(e); return;
  }
  const grid=document.createElement('div'); grid.className='swapgrid';
  items.forEach(function(it){
    const card=document.createElement('div'); card.className='swapcard';
    const ic=document.createElement('div'); ic.className='sw-ic'; ic.textContent=/game|town|小镇/i.test(it.url+it.name)?'🏘':(/tavern|酒馆/i.test(it.url+it.name)?'🍺':(/video|视频/i.test(it.url+it.name)?'🎬':'🧩'));
    const tt=document.createElement('div'); tt.className='sw-tt'; tt.textContent=it.name;
    const sub=document.createElement('div'); sub.className='sw-sub'; sub.textContent=it.url;
    const open=document.createElement('button'); open.className='sw-open'; open.textContent='进入 →';
    open.onclick=function(){ fullscreenGo(it.url, it.name); };
    card.appendChild(ic); card.appendChild(tt); card.appendChild(sub); card.appendChild(open);
    grid.appendChild(card);
  });
  box.appendChild(grid);
}
function fullscreenGo(url, title){
  // 手机上点「进入」：先弹出“正在紧急适配手机操作…”，后台检测该页是否已适配；没有就自动注入适配并刷新
  if(isMobileUI() && /^\/grpapp\//.test(String(url||''))){
    mobileAdaptThenEnter(url, title);
    return;
  }
  enterFullscreen(url, title);
}
function enterFullscreen(url, title){
  const cur=(PAGECFG && PAGECFG.fullscreen) || {};
  PAGECFG=Object.assign({},PAGECFG,{fullscreen:Object.assign({},cur,{url:url, title:title||cur.title||''})});
  applyFullscreen(PAGECFG);
  // 已经适配：直接进去；仍需告诉后端记录/兜底
}
let MOBILE_ADAPTING=false;
async function mobileAdaptThenEnter(url, title){
  if(MOBILE_ADAPTING) return;
  MOBILE_ADAPTING=true;
  const name=String(url).replace(/^\/grpapp\//,'').split(/[?#]/)[0];
  showAdaptMask(true, '正在紧急适配手机操作…', '页面结构比手机屏宽，正在自动调整布局与触控区');
  try{
    const st=await api('/api/ui/mobile_status?name='+encodeURIComponent(name));
    if(st && st.status && st.status.ready){
      showAdaptMask(true, '已适配完成', '马上就好…');
      await sleep(260);
      hideAdaptMask(); MOBILE_ADAPTING=false;
      enterFullscreen(url, title);
      return;
    }
    showAdaptMask(true, '正在紧急适配手机操作…', '正在重排按钮、缩放画布、打开触控区');
    const r=await api('/api/ui/mobile_fit',{method:'POST',body:JSON.stringify({name:name, auto:true})});
    if(r && r.ok){
      showAdaptMask(true, '适配完成', '正在打开…');
      await sleep(320);
    }else{
      showAdaptMask(true, '适配遇到问题', (r&&r.message)||'仍按原样打开');
      await sleep(700);
    }
    hideAdaptMask(); MOBILE_ADAPTING=false;
    enterFullscreen(url, title);
    // 如果全屏 iframe 已打开但旧版缓存：强制换 src 刷一次
    try{ const fr=document.getElementById('fsFrame'); if(fr) fr.src=url+ (url.indexOf('?')>=0?'&':'?') + '_mob=' + Date.now(); }catch(e){}
  }catch(e){
    hideAdaptMask(); MOBILE_ADAPTING=false;
    enterFullscreen(url, title);
  }
}
function sleep(ms){ return new Promise(function(res){ setTimeout(res, ms); }); }
let _adaptMask=null;
function adaptMaskEl(){
  if(_adaptMask) return _adaptMask;
  const d=document.createElement('div'); d.id='adaptMask';
  d.style.cssText='position:fixed;inset:0;z-index:300;background:rgba(4,10,15,.72);display:none;align-items:center;justify-content:center;';
  d.innerHTML='<div style="width:min(360px,86vw);background:#0f1e27;border:1px solid #2a5060;border-radius:14px;padding:18px 18px 16px;color:#dfe9ee;box-shadow:0 18px 60px rgba(0,0,0,.5);">'+
    '<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;"><span class="spin" style="width:16px;height:16px;border:2px solid #2a5060;border-top-color:#4aa8c4;border-radius:50%;display:inline-block;animation:abbspin .8s linear infinite;"></span><b id="adaptT" style="font-size:14px;">正在紧急适配手机操作…</b></div>'+
    '<div id="adaptS" style="font-size:12px;color:#8aa3ad;line-height:1.6;"></div></div>';
  document.body.appendChild(d); _adaptMask=d;
  if(!document.getElementById('abbSpinCSS')){
    const st=document.createElement('style'); st.id='abbSpinCSS';
    st.textContent='@keyframes abbspin{from{transform:rotate(0)}to{transform:rotate(360deg)}}';
    document.head.appendChild(st);
  }
  return d;
}
function showAdaptMask(on, title, sub){
  const d=adaptMaskEl(); d.style.display = on?'flex':'none';
  if(title){ const t=d.querySelector('#adaptT'); if(t) t.textContent=title; }
  if(sub!=null){ const x=d.querySelector('#adaptS'); if(x) x.textContent=sub; }
  if(!on){ MOBILE_ADAPTING=false; }
}
function hideAdaptMask(){ if(_adaptMask) _adaptMask.style.display='none'; }
/* iframe 加载完后（手机上）再体检一次：内容比视口宽就自动补适配并重载 */
(function(){
  const fr=document.getElementById('fsFrame');
  if(!fr) return;
  fr.addEventListener('load', function(){
    if(!isMobileUI()) return;
    try{
      const d=fr.contentDocument;
      if(!d) return;
      const w=d.documentElement?d.documentElement.scrollWidth:0;
      const cw=fr.clientWidth||window.innerWidth;
      if(w && cw && w > cw*1.25){
        const src=fr.getAttribute('src')||'';
        if(/^\/grpapp\//.test(src)){
          const n=src.replace(/^\/grpapp\//,'').split(/[?#]/)[0];
          api('/api/ui/mobile_status?name='+encodeURIComponent(n)).then(function(st){
            if(st && st.status && st.status.ready) return;   // 已适配但内容本身就宽（比如游戏世界坐标）→ 不折腾
            showAdaptMask(true,'检测到手机屏放不下','正在自动适配，马上重载…');
            api('/api/ui/mobile_fit',{method:'POST',body:JSON.stringify({name:n})}).then(function(r){
              setTimeout(function(){
                hideAdaptMask();
                try{ fr.src=src.split('?')[0]+'?_mob='+Date.now(); }catch(e){}
              }, 300);
            }).catch(function(){ hideAdaptMask(); });
          }).catch(function(){});
        }
      }
    }catch(e){ /* 跨域 iframe 读不到 document：跳过 */ }
  });
})();
window.__adaptMask={show:showAdaptMask, hide:hideAdaptMask};
function openCustomTab(id){
  VIEW='tab:'+id;
  document.querySelectorAll('.subtab').forEach(b=>b.classList.toggle('on', b.dataset.view===VIEW));
  ['chat','group','tickets','memory','audit','swap'].forEach(v=>$('#view-'+v).classList.toggle('hidden', true));
  const _vt=$('#view-tab'); if(_vt){ _vt.classList.remove('hidden'); _vt.classList.remove('fullpage'); }
  renderCustomTab(id);
}
function renderCustomTab(id){
  const tabs=PAGECFG.tabs||[];
  const t=tabs.find(x=>String(x.id)===String(id));
  const hd=$('#tabHead'); if(hd) hd.innerHTML=esc(t?t.title:id);
  const box=$('#tabDash'); if(!box) return; box.innerHTML='';
  const vt=$('#view-tab');
  const ws=(PAGECFG.widgets||[]).filter(w=>String(w.position||'')==='tab:'+id);
  // 整页工具标签：tab.app = 一个完整 HTML 小工具，占满整个标签页（不再是标签页里的一个小框）
  const appUrl = (t && t.app) || '';
  const fullApp = !!appUrl && /^(\/grpapp\/|https?:\/\/)/i.test(appUrl);
  if(vt) vt.classList.toggle('fullpage', !!fullApp);
  if(fullApp){
    const fr=document.createElement('iframe');
    fr.className='apppage'; fr.src=appUrl;
    fr.setAttribute('sandbox','allow-scripts allow-same-origin allow-popups allow-forms');
    fr.style.cssText='width:100%;height:100%;border:0;border-radius:0;display:block;background:#000';
    box.appendChild(fr);
    return;
  }
  const ps=panelsCfg().filter(p=>p.pos==='tab:'+id);
  if(!ws.length && !ps.length){ box.innerHTML='<div class="empty">这个标签页还没有内容。可以对助手说：给「'+esc(t?t.title:id)+'」标签页加一个图表 / 便签 / 工具卡片，或把告警信号/待审批/分层记忆面板放进来。</div>'; return; }
  ws.forEach(w=>mainWidgetCard(w, box));
  ps.forEach(p=>panelCard(p, box));
}
/* 部门页面 / 公司页面 = 展示页（无对话/审计）：把页面配置里的组件按标签页分节铺开展示 */
function renderDisplay(cfg){
  const box=$('#viewDisplay'); if(!box) return;
  cfg=cfg||{}; const st=cfg.style||{};
  const ws=(cfg.widgets||[]);
  const tabs=cfg.tabs||[];
  const title=st.banner || (PAGE_LABEL[PAGE]||'');
  const sub=st.subtitle || (PAGE==='company' ? '公司通知与共享信息' : '部门信息与任务看板');
  let h='<div class="dpage"><div class="dpage-head"><h2>'+esc(title)+'</h2>'+(sub?'<p>'+esc(sub)+'</p>':'')+'</div>';
  let shown=0;
  tabs.forEach(function(t){
    const list=ws.filter(function(w){ return String(w.position||'')==='tab:'+t.id; });
    if(!list.length) return; shown+=list.length;
    h+='<div class="dsec"><div class="dpage-sec">'+esc(t.title||t.id)+'</div><div class="dpage-grid" data-tab="'+esc(t.id)+'"></div></div>';
  });
  const rest=ws.filter(function(w){ return String(w.position||'').indexOf('tab:')!==0; });
  if(rest.length){ shown+=rest.length; h+='<div class="dsec"><div class="dpage-sec">概览</div><div class="dpage-grid" data-rest="1"></div></div>'; }
  if(!shown){
    h+='<div class="dpage-empty">这个页面还没有展示内容。<br>'
      +(IS_ADMIN ? '在「个人页面」的对话里说：「给公司页面加一个通知公告组件，写……」「给部门页面加一个任务清单……」<br>公司页面修改会生成审批单，通过后就会显示在这里。' : '管理员配置后会显示在这里。')
      +'</div>';
  }
  h+='</div>';
  box.innerHTML=h;
  box.querySelectorAll('.dpage-grid[data-tab]').forEach(function(g){
    const tid=g.dataset.tab;
    ws.filter(function(w){ return String(w.position||'')==='tab:'+tid; }).forEach(function(w){ mainWidgetCard(w, g); });
  });
  const rg=box.querySelector('.dpage-grid[data-rest]');
  if(rg) rest.forEach(function(w){ mainWidgetCard(w, rg); });
}
function _hasMain(){ return ((PAGECFG.widgets)||[]).some(w=>{const p=String(w.position||'main'); return p!=='sidebar' && p.indexOf('tab:')!==0;}) || panelsCfg().some(p=>p.pos==='main'); }
function _hasSide(){ return ((PAGECFG.widgets)||[]).some(w=>(w.position||'main')==='sidebar') || panelsCfg().some(p=>p.pos==='sidebar'); }
function applyDash(has){
  const dash=$('#dash'); if(!dash) return;
  dash.classList.toggle('hidden', !has || DASH_HIDE);
  const b=$('#dashToggle'); if(b){ b.classList.toggle('hidden', !has); b.textContent = DASH_HIDE ? '概览 ▸' : '概览 ▾'; }
}
function applyRside(has){
  const rs=$('#rside'); if(!rs) return;
  const narrow=_isNarrow();
  const hidden = narrow ? !RSIDE_MOBILE_OPEN : RSIDE_HIDE;
  rs.classList.toggle('hidden', !has || hidden);
  const b=$('#rsideToggle'); if(b){ b.classList.toggle('hidden', !has); b.textContent = hidden ? '工具面板 ▸' : '工具面板 ▾'; }
}
function mainWidgetCard(w, parent){
  const card=document.createElement('div');
  card.className='w'+(Number(w.cols)===2?' span2':(Number(w.cols)>=3?' span3':''))+(w.type==='iframe'?' wiframe':'');
  const hd=document.createElement('div'); hd.className='wt';
  const tt=document.createElement('span'); tt.textContent=w.title||''; hd.appendChild(tt);
  if(w.hint){ const s=document.createElement('span'); s.className='wsub'; s.textContent=w.hint; hd.appendChild(s); }
  card.appendChild(hd);
  const bd=document.createElement('div'); bd.className='wb';
  renderWidgetBody(bd, w);
  card.appendChild(bd); parent.appendChild(card);
}
function renderDash(cfg){
  const dash=$('#dash'), rl=$('#rsideList');
  const ws=(cfg&&cfg.widgets)||[];
  if(dash) dash.innerHTML='';
  if(rl) rl.innerHTML='';
  const isSide=w=>(w.position||'main')==='sidebar', isTab=w=>String(w.position||'').indexOf('tab:')===0;
  const main = ws.filter(w=>!isSide(w) && !isTab(w));
  const side = ws.filter(isSide);
  if(dash) main.forEach(w=>mainWidgetCard(w, dash));
  if(rl) side.forEach(w=>{
    const d=document.createElement('details'); d.className='rsw';
    const s=document.createElement('summary');
    const t=document.createElement('span'); t.textContent=w.title||'';
    const ty=document.createElement('span'); ty.className='rsw-ty'; ty.textContent=(TYPE_LABEL[w.type]||w.type||'');
    s.appendChild(t); s.appendChild(ty); d.appendChild(s);
    const bd=document.createElement('div'); bd.className='rsw-bd';
    renderWidgetBody(bd, w); d.appendChild(bd); rl.appendChild(d);
  });
  const ps=panelsCfg();
  const pmain=ps.filter(p=>p.pos==='main'), pside=ps.filter(p=>p.pos==='sidebar');
  if(dash) pmain.forEach(p=>panelCard(p, dash));
  if(rl) pside.forEach(p=>panelRsw(p, rl));
  applyDash(main.length>0 || pmain.length>0);
  applyRside(side.length>0 || pside.length>0);
}
function renderWidgetBody(bd, w){
  const type=w.type||'', unit=w.unit||'';
  if(type==='note'){
    const el=document.createElement('div'); el.className='wnote'; el.textContent=w.text||''; bd.appendChild(el); return;
  }
  if(type==='links'){
    const box=document.createElement('div'); box.className='wlinks';
    (w.items||[]).forEach(it=>{
      const url=String(it.url||'');
      if(!/^https?:\/\//i.test(url)) return;
      const a=document.createElement('a'); a.href=url; a.target='_blank'; a.rel='noopener';
      a.textContent=it.label||url;
      if(it.hint){ const s=document.createElement('small'); s.textContent=it.hint; a.appendChild(s); }
      box.appendChild(a);
    });
    bd.appendChild(box); return;
  }
  if(type==='iframe'){
    const url=w.url||'';
    if(url){
      const fr=document.createElement('iframe');
      fr.src=url;
      const full = !!w.full || !!bd.closest('#view-tab.fullpage');
      if(full){
        fr.className='apppage';
        fr.style.cssText='width:100%;height:100%;border:0;border-radius:0;display:block;background:#000';
      } else {
        fr.style.cssText='width:100%;height:'+((w.height||600)+'px')+';border:none;border-radius:6px';
      }
      fr.setAttribute('sandbox','allow-scripts allow-same-origin allow-popups allow-forms');
      bd.appendChild(fr);
    } else { bd.textContent='（未设置URL）'; }
    return;
  }
  if(type==='kpi'){
    const box=document.createElement('div'); box.className='kpi';
    (w.items||[]).forEach(it=>{
      const k=document.createElement('div'); k.className='k';
      const v=document.createElement('div'); v.className='kv'; v.textContent=(it.value==null?'':String(it.value))+(unit||'');
      const l=document.createElement('div'); l.className='kl'; l.textContent=it.label||'';
      k.appendChild(v); k.appendChild(l);
      if(it.hint){ const h=document.createElement('div'); h.className='kh'; h.textContent=it.hint; k.appendChild(h); }
      box.appendChild(k);
    });
    bd.appendChild(box); return;
  }
  if(type==='ring'){
    const val=Number(w.value)||0, mx=Number(w.max)||100, pct=Math.max(0,Math.min(1,val/mx));
    const r=34, c=2*Math.PI*r, off=c*(1-pct);
    const box=document.createElement('div'); box.className='wring';
    const ns='http://www.w3.org/2000/svg';
    const svg=document.createElementNS(ns,'svg'); svg.setAttribute('viewBox','0 0 90 90');
    const bg=document.createElementNS(ns,'circle');
    bg.setAttribute('cx',45); bg.setAttribute('cy',45); bg.setAttribute('r',r); bg.setAttribute('fill','none');
    bg.setAttribute('stroke','#e4eaea'); bg.setAttribute('stroke-width',9); svg.appendChild(bg);
    const fg=document.createElementNS(ns,'circle');
    fg.setAttribute('cx',45); fg.setAttribute('cy',45); fg.setAttribute('r',r); fg.setAttribute('fill','none');
    fg.setAttribute('stroke','var(--brand)'); fg.setAttribute('stroke-width',9); fg.setAttribute('stroke-linecap','round');
    fg.setAttribute('stroke-dasharray',c.toFixed(1)); fg.setAttribute('stroke-dashoffset',off.toFixed(1));
    fg.setAttribute('transform','rotate(-90 45 45)'); svg.appendChild(fg);
    const tx=document.createElementNS(ns,'text');
    tx.setAttribute('x',45); tx.setAttribute('y',50); tx.setAttribute('text-anchor','middle');
    tx.setAttribute('font-size',15); tx.setAttribute('fill','#333');
    tx.textContent=String(w.value==null?0:w.value)+unit; svg.appendChild(tx);
    box.appendChild(svg); bd.appendChild(box);
    if(w.label){ const l=document.createElement('div'); l.style.cssText='text-align:center;font-size:11px;color:var(--ink-2);margin-top:2px'; l.textContent=w.label; bd.appendChild(l); }
    return;
  }
  if(type==='bar'){
    const items=w.items||[], mx=Math.max(1, ...items.map(i=>Number(i.value)||0));
    const box=document.createElement('div'); box.className='bars';
    items.forEach(it=>{
      const row=document.createElement('div'); row.className='row';
      const lb=document.createElement('div'); lb.className='lb'; lb.textContent=it.label||''; lb.title=it.label||'';
      const tr=document.createElement('div'); tr.className='tr';
      const fl=document.createElement('div'); fl.className='fl'; fl.style.width=Math.max(2,Math.round((Number(it.value)||0)/mx*100))+'%';
      tr.appendChild(fl);
      const vl=document.createElement('div'); vl.className='vl'; vl.textContent=String(it.value==null?'':it.value)+unit;
      row.appendChild(lb); row.appendChild(tr); row.appendChild(vl); box.appendChild(row);
    });
    bd.appendChild(box); return;
  }
  if(type==='line'){
    const items=w.items||[];
    if(!items.length){ bd.textContent='（无数据）'; return; }
    const vals=items.map(i=>Number(i.value)||0);
    let mn=Math.min(...vals), mx=Math.max(...vals);
    if(mn===mx){ mn=Math.min(0,mn); mx=mx+1; }
    const W=320,H=110,P=12,TOP=10,B=20;
    const px=(i)=>P+(items.length===1?(W-2*P)/2:i*(W-2*P)/(items.length-1));
    const py=(v)=>TOP+(H-TOP-B)*(1-(v-mn)/(mx-mn||1));
    let svg='<svg viewBox="0 0 '+W+' '+H+'" class="wline">';
    svg+='<line x1="'+P+'" y1="'+(H-B)+'" x2="'+(W-P)+'" y2="'+(H-B)+'" stroke="#e4eaea" stroke-width="1"/>';
    const pts=items.map((it,i)=>px(i).toFixed(1)+','+py(Number(it.value)||0).toFixed(1)).join(' ');
    svg+='<polyline fill="none" stroke="var(--brand)" stroke-width="2" stroke-linejoin="round" points="'+pts+'"/>';
    items.forEach((it,i)=>{
      svg+='<circle cx="'+px(i).toFixed(1)+'" cy="'+py(Number(it.value)||0).toFixed(1)+'" r="3" fill="var(--brand)"><title>'+esc(it.label)+'：'+esc(it.value)+(unit?esc(unit):'')+'</title></circle>';
    });
    const step=Math.max(1, Math.ceil(items.length/6));
    items.forEach((it,i)=>{
      if(i%step===0 || i===items.length-1){
        svg+='<text x="'+px(i).toFixed(1)+'" y="'+(H-5)+'" font-size="9" text-anchor="middle" fill="#9a9a9a">'+esc(String(it.label||'').slice(0,6))+'</text>';
      }
    });
    svg+='</svg>';
    bd.innerHTML=svg; return;
  }
  if(type==='notice'){
    const items=w.items||[];
    const box=document.createElement('div'); box.className='wnotices';
    items.forEach(function(it){
      const c=document.createElement('div'); c.className='wnotice'+(it.pin?' pin':'');
      const h=document.createElement('div'); h.className='wn-h';
      if(it.tag){ const t=document.createElement('span'); t.className='wn-tag'; t.textContent=it.tag; h.appendChild(t); }
      const b=document.createElement('span'); b.className='wn-t'; b.textContent=it.title||''; h.appendChild(b);
      if(it.date){ const d=document.createElement('span'); d.className='wn-d'; d.textContent=it.date; h.appendChild(d); }
      c.appendChild(h);
      if(it.text){ const x=document.createElement('div'); x.className='wn-x'; x.textContent=it.text; c.appendChild(x); }
      if(it.url && /^https?:\/\//i.test(it.url)){ const a=document.createElement('a'); a.className='wn-a'; a.href=it.url; a.target='_blank'; a.rel='noopener'; a.textContent='查看详情 ↗'; c.appendChild(a); }
      box.appendChild(c);
    });
    if(!items.length){ box.textContent='（暂无通知）'; }
    bd.appendChild(box); return;
  }
  if(type==='task'){
    const items=w.items||[];
    const wrap=document.createElement('div'); wrap.className='wtaskwrap';
    if(!items.length){ wrap.textContent='（暂无任务）'; bd.appendChild(wrap); return; }
    const tb=document.createElement('table'); tb.className='wtask';
    const thead=document.createElement('thead'); thead.innerHTML='<tr><th>负责人</th><th>任务</th><th>截止</th><th>状态</th></tr>'; tb.appendChild(thead);
    const tby=document.createElement('tbody');
    items.forEach(function(it){
      const tr=document.createElement('tr'); if(it.done) tr.className='done';
      function td(txt, cls){ const d=document.createElement('td'); if(cls) d.className=cls; d.textContent=txt||''; return d; }
      tr.appendChild(td(it.who||'—'));
      tr.appendChild(td(it.task||'', 'tk'));
      tr.appendChild(td(it.due||'—'));
      const sd=document.createElement('td');
      if(it.status){ const sp=document.createElement('span'); sp.className='ws'; sp.textContent=it.status; sd.appendChild(sp); } else sd.textContent='—';
      tr.appendChild(sd);
      tby.appendChild(tr);
    });
    tb.appendChild(tby); wrap.appendChild(tb); bd.appendChild(wrap); return;
  }
  bd.textContent='';
}

/* ---------------- 热更新：不用刷新网页，代码/页面变了自动重绘对应位置 ---------------- */
let HOT_REV=0, HOT_UI_SHA='', HOT_TIMER=null, HOT_BUSY=false;
async function hotRefresh(soft){
  if(HOT_BUSY) return; HOT_BUSY=true;
  try{
    const r=await api('/api/live');
    if(!r || !r.ok) return;
    if(r.rev===HOT_REV) return;
    HOT_REV=r.rev;
    // 前端脚本本身改了：重拉页面配置并重绘（不整页刷新，除非样式/脚本结构真变了）
    await loadPageCfg();
    applyStyle(PAGECFG.style||{});
    renderDash(PAGECFG); renderCustomTabs();
    if(VIEW==='swap') renderSwapPage();
    if(VIEW==='tab:'+ (VIEW.slice(4))){ renderCustomTab(VIEW.slice(4)); }
    if(VIEW==='swap') $('#view-swap').classList.remove('hidden');
    toast('已应用更新（无需刷新）');
    if(soft && r.ui_sha && HOT_UI_SHA && r.ui_sha!==HOT_UI_SHA){
      // 前端脚本变化较大时给一个可点的提示；不强制刷新
      const t=document.getElementById('toast'); if(t){ setTimeout(()=>{ t.style.display='none'; },2000); }
    }
  }catch(e){ /* 服务重启中：下次再试 */ }
  finally{ HOT_BUSY=false; }
}
function startHotWatch(){
  if(HOT_TIMER) clearInterval(HOT_TIMER);
  HOT_TIMER=setInterval(()=>{ if(!document.hidden) hotRefresh(true); }, 2500);
  document.addEventListener('visibilitychange', ()=>{ if(!document.hidden) hotRefresh(true); });
}
window.__hotRefresh=hotRefresh;
window.__hotState=function(){ return {rev:HOT_REV, sha:HOT_UI_SHA}; };

/* ---------------- 登录 ---------------- */
$('#loginForm').addEventListener('submit', async (e)=>{
  e.preventDefault();
  const u=$('#lu').value.trim(), p=$('#lp').value;
  $('#lerr').textContent=''; $('#lbtn').disabled=true; $('#lbtn').textContent='验证中…';
  try{
    await api('/api/login',{method:'POST',body:JSON.stringify({username:u,password:p})});
    $('#lp').value='';
    await boot();
  }catch(err){ $('#lerr').textContent = err.message || '登录失败'; }
  $('#lbtn').disabled=false; $('#lbtn').textContent='登 录';
});
$('#fsExit').addEventListener('click', async ()=>{
  try{ await api('/api/page/fullscreen_off', {method:'POST', body: JSON.stringify({page: PAGE})}); }catch(e){}
  PAGECFG = Object.assign({}, PAGECFG, {fullscreen: null});
  applyFullscreen(PAGECFG);
  if(VIEW==='swap') renderSwapPage();
});
/* ---------- 模型设置（⚙ 设置） ---------- */
(function(){
  function paintProfiles(){
    var box=$('#setProfiles'); if(!box) return;
    var cur = (ME && ME.llm) || {};
    var ps = cur.profiles || [];
    box.innerHTML = '';
    if(!ps.length){ box.innerHTML = '<span style="font-size:12px;color:#9ca3af;">（还没有保存的模型档案）</span>'; return; }
    ps.forEach(function(p){
      var b=document.createElement('button'); b.type='button';
      var active = (p.model === (cur.model||'')) && (p.base === (cur.base||''));
      b.textContent = (active ? '✓ ' : '') + (p.model_label || p.name || p.model);
      b.style.cssText = 'padding:6px 12px;border-radius:999px;font-size:12.5px;cursor:pointer;'
        + (active ? 'background:#e8f4f8;border:1px solid #3496b3;color:#1d6b83;font-weight:600;'
                  : 'background:#f8fafc;border:1px solid #e5e7eb;color:#374151;');
      b.onclick = function(){ doSwitch(p); };
      box.appendChild(b);
    });
  }
  function doSwitch(p){
    var msg=$('#setMsg'); msg.textContent = '切换中…';
    // 用“同名档案激活”做到真正切换：服务器按档案名写回 llm.openai
    fetch('/api/llm', {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({activate_profile: p.name})})
    .then(function(r){ return r.json().then(function(j){ return [r.ok, j]; }); })
    .then(function(a){ var ok=a[0], j=a[1];
      if(j.ok){ if(ME) ME.llm = j.llm; paintProfiles();
        $('#setBase').value = ME.llm.base||''; $('#setModel').value = ME.llm.model||'';
        $('#setCtx').value = ME.llm.context_window||0; $('#setOut').value = ME.llm.max_output_tokens||0;
        msg.textContent = '✓ 已切换到 ' + (ME.llm.model_label || ME.llm.model);
        // 切换后把当前模型登记进 message 提示（下一条消息即用新模型）
      } else { msg.textContent = '✗ ' + (j.message||'切换失败'); }
    }).catch(function(err){ msg.textContent='✗ ' + err.message; });
  }
  window.__setPaint = paintProfiles;
  function showSet(on){
    var m=$('#setModal'); if(!m) return;
    m.classList.toggle('hidden', !on);
    if(on && ME && ME.llm){
      $('#setBase').value = ME.llm.base || '';
      $('#setModel').value = ME.llm.model || '';
      $('#setCtx').value = ME.llm.context_window || '';
      $('#setOut').value = ME.llm.max_output_tokens || '';
      $('#setKey').value = '';
      $('#setMsg').textContent = ME.llm.model_label ? ('当前：' + ME.llm.model_label) : '';
      paintProfiles();
    }
  }
  document.addEventListener('click', function(e){
    if(e.target && e.target.id === 'settingsBtn'){ showSet(true); }
    if(e.target && (e.target.id === 'setClose' || e.target.id === 'setCancel')){ showSet(false); }
    if(e.target && e.target.id === 'setModal'){ showSet(false); }
  });
  // ---- 页面版本：新旧版本切换 ----
  function showVer(on){ var m=$('#verModal'); if(!m) return; m.classList.toggle('hidden', !on); }
  function paintVer(list, curRev){
    var box=$('#verList'); if(!box) return;
    box.innerHTML='';
    if(!list || !list.length){ box.innerHTML='<div style="font-size:12.5px;color:#9ca3af;">还没有历史版本。</div>'; return; }
    list.forEach(function(v){
      var row=document.createElement('div');
      row.style.cssText='display:flex;align-items:center;gap:8px;padding:8px 10px;border:1px solid #e5e7eb;border-radius:8px;font-size:13px;';
      var info=document.createElement('div'); info.style.cssText='flex:1;min-width:0;';
      info.innerHTML='<b>rev '+v.rev+'</b>'+(v.current?' <span style="color:#16a34a;">· 当前</span>':'')
        +'<div style="font-size:12px;color:#6b7280;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">'+esc(v.ts||'')+(v.actor?' · '+esc(v.actor):'')+(v.summary?' · '+esc(v.summary):'')+'</div>';
      row.appendChild(info);
      if(!v.current){
        var b=document.createElement('button'); b.className='ghost'; b.textContent='切到这一版';
        b.addEventListener('click', function(){
          b.disabled=true; b.textContent='切换中…';
          api('/api/page/rollback',{method:'POST',body:JSON.stringify({page:PAGE,rev:v.rev})}).then(function(j){
            toast('已切到 rev '+v.rev); showVer(false); if(typeof loadPageCfg==='function') loadPageCfg();
          }).catch(function(err){ b.disabled=false; b.textContent='切到这一版'; toast('切换失败：'+err.message); });
        });
        row.appendChild(b);
      }
      box.appendChild(row);
    });
  }
  document.addEventListener('click', function(e){
    if(e.target && e.target.id === 'verBtn'){
      showVer(true);
      api('/api/page/versions').then(function(j){ paintVer(j.versions||[], j.current_rev); }).catch(function(err){
        var box=$('#verList'); if(box) box.innerHTML='<div style="color:#b91c1c;font-size:12.5px;">读取失败：'+esc(err.message||'')+'</div>';
      });
    }
    if(e.target && (e.target.id === 'verClose' || e.target.id === 'verModal')){ showVer(false); }
  });
  document.addEventListener('click', function(e){
    if(!(e.target && e.target.id === 'setTest')) return;
    var msg=$('#setMsg'); msg.textContent='测试中…';
    fetch('/api/llm/test', {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({base:$('#setBase').value.trim(), key:$('#setKey').value.trim(), model:$('#setModel').value.trim()})})
    .then(function(r){ return r.json().then(function(j){ return [r.ok, j]; }); })
    .then(function(a){ var ok=a[0], j=a[1];
      msg.textContent = j.ok ? ('✓ 连接成功 ' + (j.ms||0) + 'ms ' + String(j.reply||'').slice(0,24)) : ('✗ ' + (j.message||'失败'));
    }).catch(function(err){ msg.textContent='✗ ' + err.message; });
  });
  document.addEventListener('click', function(e){
    if(!(e.target && e.target.id === 'updCheck')) return;
    var m=$('#updMsg'); if(m) m.textContent='检查中…';
    api('/api/updates').then(function(j){
      var n=(j.new||[]).length;
      if(!j.ok){ if(m) m.textContent='检查失败：'+(j.message||''); return; }
      if(!n){ if(m) m.textContent='没有新能力（看过了）。'; return; }
      if(m){ m.style.color='#237a4b'; m.innerHTML='发现 '+n+' 条新能力：'+esc((j.new||[]).map(function(x){return x.text;}).join('；')).slice(0,200)+' —— 去对话里说「看更新」就能加。'; }
    }).catch(function(err){ if(m) m.textContent='检查失败：'+err.message; });
  });
  document.addEventListener('click', function(e){
    if(!(e.target && e.target.id === 'setSaveAs')) return;
    var nm=$('#setName'); var name=(nm.value||'').trim();
    if(!name){ $('#setMsg').textContent='请先填档案名'; return; }
    var msg=$('#setMsg'); msg.textContent='保存档案中…';
    fetch('/api/llm', {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({llm:{base:$('#setBase').value.trim(), model:$('#setModel').value.trim(),
        context_window:parseInt($('#setCtx').value||'0',10)||0,
        max_output_tokens:parseInt($('#setOut').value||'0',10)||0,
        key: ($('#setKey').value.trim()||undefined)}, save_as:name})})
    .then(function(r){ return r.json().then(function(j){ return [r.ok, j]; }); })
    .then(function(a){ var j=a[1];
      if(j.ok){ if(ME) ME.llm=j.llm; paintProfiles(); $('#setName').value=''; msg.textContent='✓ 已另存为档案「'+name+'」'; }
      else msg.textContent='✗ '+(j.message||'失败');
    }).catch(function(err){ msg.textContent='✗ '+err.message; });
  });
  document.addEventListener('click', function(e){
    if(!(e.target && e.target.id === 'setSave')) return;
    var msg=$('#setMsg'); msg.textContent='保存中…';
    var payload = {llm:{base:$('#setBase').value.trim(), model:$('#setModel').value.trim(),
                        context_window: parseInt($('#setCtx').value||'0',10)||0,
                        max_output_tokens: parseInt($('#setOut').value||'0',10)||0}};
    if($('#setKey').value.trim()) payload.llm.key = $('#setKey').value.trim();
    fetch('/api/llm', {method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json'},
      body: JSON.stringify(payload)})
    .then(function(r){ return r.json().then(function(j){ return [r.ok, j]; }); })
    .then(function(a){ var ok=a[0], j=a[1];
      if(j.ok){ msg.textContent='✓ 已保存并生效'; if(ME) ME.llm = j.llm; setTimeout(function(){ showSet(false); }, 600); }
      else { msg.textContent='✗ ' + (j.message||'保存失败'); }
    }).catch(function(err){ msg.textContent='✗ ' + err.message; });
  });
})();
$('#logoutBtn').addEventListener('click', async ()=>{ try{await api('/api/logout',{method:'POST',body:'{}'});}catch(e){} ME=null; showLogin(); });

/* ---------------- 站内通知（长任务完成 / 审批结果）：顶栏铃铛 + 未读 +（可选）桌面通知 ---------------- */
(function(){
  let NOTICES=[], UNREAD=0, LAST_UNREAD=-1;
  function escN(x){ return String(x==null?'':x).replace(/[&<>"']/g,function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
  function paintBtn(){
    const b=$('#notifBtn'), d=$('#notifDot'); if(!b) return;
    const av=$('#appView'); if(!av || av.classList.contains('hidden')) return;
    b.style.display='';
    if(d){ d.textContent=UNREAD>99?'99+':String(UNREAD); d.classList.toggle('hidden', !UNREAD); }
  }
  function ensureMask(){
    if($('#notifMask')) return;
    const m=document.createElement('div'); m.id='notifMask'; m.className='hidden';
    m.style.cssText='position:fixed;inset:0;background:rgba(15,23,42,.35);z-index:9999;display:flex;align-items:center;justify-content:center;padding:12px;';
    m.innerHTML='<div class="notif-card">'
      +'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><b style="font-size:15px;">通知</b>'
      +'<span style="display:flex;gap:6px;"><button class="ghost" id="notifPermBtn" style="display:none;">开启桌面通知</button>'
      +'<button class="ghost" id="notifReadAll">全部已读</button><button class="ghost" id="notifClose">关闭</button></span></div>'
      +'<div id="notifBody" style="line-height:1.6;">加载中…</div></div>';
    document.body.appendChild(m);
    m.addEventListener('click', function(e){ if(e.target===m) closeNotif(); });
    const c=$('#notifClose'); if(c) c.addEventListener('click', closeNotif);
    const ra=$('#notifReadAll'); if(ra) ra.addEventListener('click', async function(){ await markRead(); renderNotif(); });
    const pb=$('#notifPermBtn');
    if(pb && window.Notification && Notification.permission==='default'){
      pb.style.display='';
      pb.addEventListener('click', function(){ Notification.requestPermission().then(function(){ pb.style.display='none'; }); });
    }
  }
  function closeNotif(){ const m=$('#notifMask'); if(m) m.classList.add('hidden'); }
  function openNotif(){
    ensureMask(); const m=$('#notifMask'); if(m) m.classList.remove('hidden');
    const b=$('#notifBody'); if(b) b.textContent='加载中…';
    loadNotices(false).then(renderNotif);
  }
  function renderNotif(){
    const box=$('#notifBody'); if(!box) return;
    if(!NOTICES.length){ box.innerHTML='<div class="empty">还没有通知。耗时的任务完成后会在这里提醒你。</div>'; return; }
    box.innerHTML = NOTICES.map(function(n){
      return '<div class="nt-item'+(n.read?'':' unread')+'" data-id="'+n.id+'"><div class="t">'+(n.read?'':'● ')+escN(n.title)+'</div>'
        +'<div class="x">'+escN(n.text)+'</div><div class="m">'+escN((n.ts||'').slice(5,16))+'</div></div>';
    }).join('');
    box.querySelectorAll('.nt-item').forEach(function(el){
      el.addEventListener('click', function(){
        const n=NOTICES.filter(function(x){ return String(x.id)===el.dataset.id; })[0];
        if(n) openNotice(n);
      });
    });
  }
  async function loadNotices(){
    const av=$('#appView'); if(!av || av.classList.contains('hidden')) return;
    try{
      const r=await fetch('/api/notices',{credentials:'same-origin'}).then(function(x){ return x.json(); });
      if(!r || !r.ok) return;
      NOTICES=r.items||[]; UNREAD=r.unread||0; paintBtn();
      const m=$('#notifMask'); if(m && !m.classList.contains('hidden')) renderNotif();
      if(LAST_UNREAD>=0 && UNREAD>LAST_UNREAD && document.hidden && window.Notification && Notification.permission==='granted'){
        const nt=(NOTICES||[]).filter(function(n){ return !n.read; })[0];
        if(nt){ try{ new Notification(nt.title||'ABB 通知',{body:nt.text||'', tag:'abb-n-'+nt.id}); }catch(e){} }
      }
      LAST_UNREAD=UNREAD;
    }catch(e){}
  }
  async function markRead(id){
    try{ await fetch('/api/notices/read',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(id?{id:id}:{})}); }catch(e){}
    await loadNotices();
  }
  async function openNotice(n){
    closeNotif();
    await markRead(n.id);
    if(!n.link) return;
    try{
      if(n.page && n.page!==PAGE){ PAGE=n.page; renderTabs(); await switchPage(n.page); }
      CHAT_ID=n.link; await loadHistory();
    }catch(e){ toast('打开失败：'+e.message); }
  }
  document.addEventListener('click', function(e){
    if(e.target && e.target.closest && e.target.closest('#notifBtn')) openNotif();
  });
  window.__aoaNotices={poll:loadNotices};
  setTimeout(function(){ loadNotices(); setInterval(loadNotices, 20000); }, 1800);
})();

/* ---------------- 导出对话 / 我的偏好面板 ---------------- */
(function(){
  async function exportChat(){
    try{
      const r=await api('/api/history?page='+encodeURIComponent(PAGE)+(CHAT_ID?'&chat_id='+encodeURIComponent(CHAT_ID):''));
      const ms=r.messages||[];
      if(!ms.length){ toast('当前对话还没有内容'); return; }
      let md='# '+(r.title||'对话')+'\n\n> 导出时间：'+new Date().toLocaleString()+' · 页面：'+(PAGE_LABEL[PAGE]||PAGE)+'\n\n';
      ms.forEach(function(m){ md += (m.role==='user' ? '## 我\n' : '## ABB\n') + (m.content||'') + '\n\n'; });
      const blob=new Blob([md],{type:'text/markdown;charset=utf-8'});
      const a=document.createElement('a'); a.href=URL.createObjectURL(blob);
      a.download=('对话-'+(r.title||'export')).replace(/[\\/:*?"<>|]/g,'_').slice(0,60)+'.md';
      document.body.appendChild(a); a.click();
      setTimeout(function(){ try{ URL.revokeObjectURL(a.href); a.remove(); }catch(e){} }, 600);
      toast('已导出 Markdown');
    }catch(e){ toast('导出失败：'+e.message); }
  }
  function ensurePrefMask(){
    if($('#prefMask')) return;
    const m=document.createElement('div'); m.id='prefMask'; m.className='hidden';
    m.style.cssText='position:fixed;inset:0;background:rgba(15,23,42,.35);z-index:9999;display:flex;align-items:center;justify-content:center;padding:12px;';
    m.innerHTML='<div style="background:var(--white);border-radius:14px;width:min(560px,96vw);padding:18px 20px;box-shadow:0 12px 40px rgba(0,0,0,.18);font-size:13px;color:var(--ink);">'
      +'<div style="display:flex;justify-content:space-between;align-items:center;"><b style="font-size:15px;">我的偏好</b><button class="ghost" id="prefClose">关闭</button></div>'
      +'<textarea id="prefText" rows="7" maxlength="2000" style="width:100%;border:1px solid #d1d5db;border-radius:10px;padding:8px 10px;font-size:13px;line-height:1.65;resize:vertical;box-sizing:border-box;"></textarea>'
      +'<div style="display:flex;gap:8px;margin-top:10px;align-items:center;"><button class="btn btn-ok" id="prefSave">保存</button><button class="ghost" id="prefClear">清空</button><span id="prefMsg" style="margin-left:6px;color:#237a4b;"></span></div>'
      +'<div style="margin-top:14px;border-top:1px solid #e5e7eb;padding-top:10px;">'
      +'<b style="font-size:13px;">我的习惯</b>'
      +'<div style="font-size:11.5px;color:#6b7280;margin:4px 0 6px;">我按你怎么说话、怎么做事记下来的习惯。后台会自己总结；看到觉得对就留，不对就说一声。</div>'
      +'<pre id="habitText" style="margin:0;padding:8px 10px;background:#f8fafc;border:1px solid #e5e7eb;border-radius:8px;font-size:12px;line-height:1.6;white-space:pre-wrap;max-height:120px;overflow:auto;">（还没有）</pre>'
      +'<div id="habitSuggest" style="font-size:12px;color:#6b7280;margin-top:6px;"></div>'
      +'</div></div>';
    document.body.appendChild(m);
    m.addEventListener('click', function(e){ if(e.target===m) closePref(); });
    const c=$('#prefClose'); if(c) c.addEventListener('click', closePref);
    const sv=$('#prefSave'); if(sv) sv.addEventListener('click', function(){ savePref(false); });
    const cl=$('#prefClear'); if(cl) cl.addEventListener('click', function(){ savePref(true); });
  }
  function closePref(){ const m=$('#prefMask'); if(m) m.classList.add('hidden'); }
  async function openPref(){
    ensurePrefMask(); const m=$('#prefMask'); if(m) m.classList.remove('hidden');
    const ta=$('#prefText'), msg=$('#prefMsg'); if(msg) msg.textContent='';
    if(ta) ta.value='';
    try{ const r=await api('/api/prefs'); if(ta) ta.value=r.text||''; }catch(e){ toast('加载失败：'+e.message); }
    try{
      const h=await api('/api/habit');
      const ht=$('#habitText'); if(ht) ht.textContent=(h.habit||'').trim() || '（还没有）';
      const hs=$('#habitSuggest');
      if(hs){
        const rv=h.review||{}; const sugg=rv.suggestions||[];
        if(rv.note || sugg.length){
          hs.textContent = '后台自省：'+(rv.note||'')+(sugg.length?'  建议 '+sugg.length+' 条（可在对话里说「看习惯建议」）':'');
        } else hs.textContent='后台还没有自省记录（空闲时会自动跑）。';
      }
    }catch(e){}
  }
  async function savePref(clear){
    const ta=$('#prefText'), msg=$('#prefMsg');
    if(clear && !window.confirm('清空你的个人偏好？')) return;
    try{
      const body = clear ? {clear:true} : {text: (ta ? ta.value : '')};
      const r=await api('/api/prefs',{method:'POST',body:JSON.stringify(body)});
      if(clear && ta) ta.value='';
      if(msg){ msg.style.color='#237a4b'; msg.textContent = clear ? '已清空' : '已保存（'+(r.chars||0)+' 字）'; }
    }catch(e){ if(msg){ msg.style.color='#b91c1c'; msg.textContent='保存失败：'+e.message; } }
  }
  document.addEventListener('click', function(e){
    const t=e.target && e.target.closest ? e.target : null;
    if(!t) return;
    if(t.closest('#chatExportBtn')) exportChat();
    else if(t.closest('#chatPrefBtn')) openPref();
  });
})();

/* ---------------- 我的工具（员工沉淀的可复用工具：计算器 / 一键查询 / 做法） ---------------- */
(function(){
  var TOOLS=[];
  function esc(x){ return String(x==null?'':x).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];}); }
  function mask(){
    var m=document.getElementById('mtMask');
    if(m) return m;
    m=document.createElement('div'); m.id='mtMask'; m.className='mtmask hidden';
    m.innerHTML='<div class="mtbox"><div class="mt-hd"><b>我的工具</b><span class="mt-sub">把重复的事沉淀成工具，下次一点就办</span><button class="ghost mini" id="mtClose" type="button">关闭</button></div>'
      +'<div class="mt-list" id="mtList"></div>'
      +'<div class="mt-foot">在对话里说「把这个做成工具」（或把一件常办的事告诉我「做成工具」），ABB 就会帮你建好；下次直接点这里就行。</div></div>';
    document.body.appendChild(m);
    m.addEventListener('click', function(e){ if(e.target===m) close(); });
    m.querySelector('#mtClose').addEventListener('click', close);
    m.addEventListener('click', onTap);
    m.addEventListener('input', onInput);
    m.addEventListener('keydown', function(e){ if(e.key==='Enter' && e.target && e.target.tagName==='INPUT'){ var card=e.target.closest('.mt-card'); if(card){ var b=card.querySelector('.mt-run'); if(b) b.click(); } } });
    return m;
  }
  function close(){ var m=document.getElementById('mtMask'); if(m) m.classList.add('hidden'); }
  function fieldHtml(f){
    return '<label class="mt-f"><span>'+esc(f.label||f.key)+(f.unit?'（'+esc(f.unit)+'）':'')+'</span>'
      +'<input data-k="'+esc(f.key)+'" inputmode="decimal" autocomplete="off" value="'+esc(f.default==null?'':f.default)+'"></label>';
  }
  function kindLabel(k){ return {calc:'计算',action:'一键查询',guide:'做法'}[k]||k||''; }
  function cardHtml(t){
    var r=t.run||{}, kind=t.kind||r.mode;
    var h='<div class="mt-card" data-id="'+t.id+'">';
    h+='<div class="mt-cardhd"><b>'+esc(t.name)+'</b><span class="mt-kind">'+esc(kindLabel(kind))+'</span>'
      +(t.calls?('<span class="mt-calls">用过 '+t.calls+' 次</span>'):'')
      +'<button class="ghost mini mt-del" type="button">删除</button></div>';
    if(t.desc) h+='<div class="mt-desc">'+esc(t.desc)+'</div>';
    if(kind==='calc'){
      h+='<div class="mt-fields">'+(r.fields||[]).map(fieldHtml).join('')+'</div>';
      h+='<div class="mt-res">'+esc(r.result_label||'结果')+'：<b data-res>—</b>'+(r.result_unit?'<span> '+esc(r.result_unit)+'</span>':'')+'</div>';
    } else if(kind==='action'){
      if((r.fields||[]).length) h+='<div class="mt-fields">'+r.fields.map(fieldHtml).join('')+'</div>';
      h+='<button class="btn btn-ok mt-run" type="button">运行</button><div class="mt-out"></div>';
    } else {
      h+='<div class="mt-steps">'+esc(r.steps||'')+'</div>';
      if(r.example) h+='<button class="ghost mini mt-send" type="button" data-ex="'+esc(r.example)+'">按这个问 →</button>';
    }
    h+='</div>';
    return h;
  }
  function readInputs(card){
    var o={}; card.querySelectorAll('.mt-fields input').forEach(function(i){ o[i.dataset.k]=i.value; }); return o;
  }
  function calcCard(card, t){
    if(!card) return;
    var r=t.run||{}, out=card.querySelector('[data-res]');
    try{
      var raw=readInputs(card), vars={};
      (r.fields||[]).forEach(function(f){ vars[f.key]=Number(String(raw[f.key]==null?'':raw[f.key]).replace(/,/g,''))||0; });
      var v=grpCalc(r.formula||'', vars);
      if(out) out.textContent=(v==null?'—':grpFmtNum(v));
    }catch(e){ if(out) out.textContent='—'; }
  }
  function render(){
    var box=document.getElementById('mtList'); if(!box) return;
    if(!TOOLS.length){
      box.innerHTML='<div class="mt-empty">你还没有沉淀工具。<br>比如常算「请假天数」「差旅补助」、常查「我的待审批」，跟 ABB 说一句「把这个做成工具」，下次就能在这里一点就办。</div>';
      return;
    }
    box.innerHTML=TOOLS.map(cardHtml).join('');
    TOOLS.forEach(function(t){ if((t.kind||'')==='calc') calcCard(box.querySelector('.mt-card[data-id="'+t.id+'"]'), t); });
  }
  function onInput(e){
    var card=e.target && e.target.closest ? e.target.closest('.mt-card') : null; if(!card) return;
    var t=TOOLS.filter(function(x){ return String(x.id)===card.dataset.id; })[0];
    if(t && t.kind==='calc') calcCard(card, t);
  }
  function onTap(e){
    var t=e.target && e.target.closest ? e.target : null; if(!t) return;
    var card=t.closest('.mt-card'); if(!card) return;
    var id=card.dataset.id;
    if(t.closest('.mt-del')){
      var tool=TOOLS.filter(function(x){ return String(x.id)===id; })[0];
      if(!window.confirm('删除工具「'+(tool?tool.name:'')+'」？')) return;
      api('/api/mytools/delete',{method:'POST',body:JSON.stringify({id:id})}).then(function(){ toast('已删除'); return load(); }).catch(function(err){ toast('删除失败：'+err.message); });
      return;
    }
    if(t.closest('.mt-run')){
      var out=card.querySelector('.mt-out'), b=t.closest('.mt-run');
      b.disabled=true; if(out){ out.style.display='block'; out.textContent='运行中…'; }
      api('/api/mytools/run',{method:'POST',body:JSON.stringify({id:id,inputs:readInputs(card)})})
        .then(function(r){ if(out) out.textContent=r.text || (r.ok ? '完成' : (r.message||'失败')); })
        .catch(function(err){ if(out) out.textContent='失败：'+err.message; })
        .then(function(){ b.disabled=false; });
      return;
    }
    if(t.closest('.mt-send')){
      var ex=t.closest('.mt-send').dataset.ex||''; close();
      var inp=document.getElementById('inp'); if(inp){ inp.value=ex; inp.dispatchEvent(new Event('input',{bubbles:true})); inp.focus(); }
      return;
    }
  }
  function load(){
    return api('/api/mytools').then(function(r){ TOOLS=(r && r.tools)||[]; render(); return r; }).catch(function(err){ toast('加载工具失败：'+err.message); });
  }
  function open(){ mask().classList.remove('hidden'); load(); }
  document.addEventListener('click', function(e){
    if(e.target && e.target.closest && e.target.closest('#myToolsBtn')) open();
  });
  window.__aoaMyTools={open:open, reload:load};
})();

/* ---------------- 启动 ---------------- */
async function boot(){
  const me = await api('/api/me');
  ME = me;
  showApp();
  renderMe();
  const want = ME.default_page || 'personal';
  PAGE = (ME.pages||['personal']).includes(want) ? want : (ME.pages||['personal'])[0];
  renderTabs();
  await switchPage(PAGE);
}
function renderMe(){
  $('#uname').textContent = ME.name || ME.username;
  $('#udept').textContent = [ME.dept, ME.job].filter(Boolean).join(' · ');
  $('#avat').textContent = (ME.name||ME.username||'·').slice(0,1);
  $('#uscope').textContent = '';
  const isAdmin = (ME.scope || '') === 'all';
  IS_ADMIN = isAdmin;
  // 白板起步：个人环境只给「对话 + 记忆（就是我的记忆，不限公司）」；确认单/记录只在真有内容或公司环境才亮；
  // 通用化命名：个人环境叫「确认单 / 记忆 / 记录」，公司环境才叫「审批单 / 分层记忆 / 审计」。
  const F = ME.features || {};
  const gov = !!F.governance;          // 识别到公司环境后才会为 true
  const GRP_ON = !!F.group_chat;
  const govName = gov;                 // 名字切换依据
  const gtab = document.querySelector('.subtab[data-view="group"]');
  if(gtab) gtab.classList.toggle('hidden', !GRP_ON);
  // 确认单/审批单：个人环境只有「有单」时才出现；公司环境常显
  const hasPending = (window.__tkPending||0) > 0;
  // 技能槽显示名：优先 skill_names（用户可改），否则按环境默认（个人=确认单/记忆/记录，公司=审批单/分层记忆/审计）
  const _nm = function(key, defPersonal, defCompany){
    const n = (ME.features && ME.features.skill_names) || {};
    if(n[key]) return n[key];
    return gov ? defCompany : defPersonal;
  };
  document.querySelectorAll('.subtab[data-view="tickets"]').forEach(function(b){
    b.classList.toggle('hidden', !(gov || F.tickets || hasPending));
    const nm=$('#tkTabName'); if(nm) nm.textContent = _nm('confirm','确认单','审批单');
  });
  const tkT=$('#tkTitle'); if(tkT) tkT.textContent = _nm('confirm','确认单','审批单');
  // 记忆：初始也不显示（白板只有对话）；要到用户显式提/公司环境（governance）才出现
  document.querySelectorAll('.subtab[data-view="memory"]').forEach(function(b){
    b.classList.toggle('hidden', !(isAdmin && gov));
    b.textContent = _nm('memory','记忆','分层记忆');
  });
  // 记录/审计：个人环境默认不显示（个人没有审计概念），公司环境显示
  document.querySelectorAll('.subtab[data-view="audit"]').forEach(function(b){
    b.classList.toggle('hidden', !(isAdmin && gov));
    b.textContent = _nm('audit','记录','审计');
  });
  // 数据范围 pill 默认隐藏（环境没确认前不该出现「全公司」这类词；只有公司环境才显示）
  const sc=$('#uscope'); if(sc) sc.style.display = gov ? '' : 'none';
  const _ip=$('#inp');
  if(_ip){
    if(window.innerWidth<=600) _ip.placeholder = isAdmin ? '说点什么…（可发图片 / 附件）' : '说点什么…';
    else _ip.placeholder = '给 ABB 发消息';
  }
  const sd=$('#sideCol'); if(sd && !isAdmin){ sd.innerHTML=''; sd.style.display='none'; }
  renderTabs();
  renderPanels();
}
function renderTabs(){
  const box=$('#pageTabs'); box.innerHTML='';
  // 白板起步：只显示「已存在」的页面（个人页永远存在；部门/公司页要在用出来之后才出现在 ME.pages 里）
  const pages = (ME.pages||['personal']);
  const showTabs = (pages.length > 1);      // 只有一个页面（默认=个人页）时不显示页面 tab，避免「暗示还有别的页面」
  box.classList.toggle('hidden', !showTabs);
  ['personal','dept','company'].forEach(p=>{
    if(!pages.includes(p)) return;          // 没建出来的页面不显示（不显示锁）
    if(!showTabs && p==='personal') return;
    const ok = true;
    const b=document.createElement('button'); b.className='tab'+(p===PAGE?' on':''); b.dataset.page=p;
    b.textContent = PAGE_LABEL[p];
    b.disabled = !ok;
    b.title = PAGE_LABEL[p];
    b.onclick = ()=>{ if(ok && !BUSY){ PAGE=p; renderTabs(); switchPage(p); } };
    box.appendChild(b);
  });
}
async function switchPage(p){
  PAGE = p; VIEW='chat';
  const display = (p !== 'personal');
  document.body.classList.toggle('display-mode', display);
  document.querySelectorAll('.subtab').forEach(b=>b.classList.toggle('on', b.dataset.view==='chat'));
  ['chat','group','tickets','memory','audit','tab','display','swap'].forEach(v=>{ const el=$('#view-'+v); if(el) el.classList.add('hidden'); });
  if(display){
    // 部门页面 / 公司页面：只做展示（无对话/群聊/审批单/记忆/审计）
    CHAT_ID=''; closeChatDrawer();
    renderTabs();
    const vd=$('#view-display'); if(vd) vd.classList.remove('hidden');
    await loadPageCfg();
    await Promise.all([loadSignals(), loadTickets(), loadChats()]);
    return;
  }
  const vc=$('#view-chat'); if(vc) vc.classList.remove('hidden');
  renderSideStatic();
  CHAT_ID=''; closeChatDrawer();
  await loadPageCfg();
  await Promise.all([loadSignals(), loadTickets(), loadMemorySide(), loadChats(), loadHistory()]);
}
function renderSideStatic(){
  renderPanels();
}
function renderQuick(){
  if(window.__CHOICES_OFF) return null;
  const box=document.createElement('div'); box.className='mchoices';
  const items=['看下我能做什么','帮我改个东西','查一下系统状态','你有什么建议'];
  items.forEach(function(t){
    const b=document.createElement('button'); b.type='button'; b.className='chip mch'; b.textContent=t;
    box.appendChild(b);
  });
  return box;
}

/* ---------------- 对话 ---------------- */
function addMsg(role, content, trace, choices, ask){
  const box=$('#msgs');
  const el=document.createElement('div'); el.className='msg '+(role==='user'?'user':'bot');
  const ava=document.createElement('div'); ava.className='ava'; ava.textContent = role==='user' ? (ME.name||'我').slice(0,1) : 'A';
  const bub=document.createElement('div'); bub.className='bubble';
  const txt=document.createElement('div'); txt.className='txt';
  const re=/(\[img:([^\]]+)\]|\[file:([^\]|]+)(?:\|([^\]|]*))?(?:\|([^\]]*))?\])/g;
  let lastIdx=0, m;
  while((m=re.exec(content))!==null){
    if(m.index>lastIdx){ const s=document.createElement('span'); s.textContent=content.slice(lastIdx,m.index); txt.appendChild(s); }
    if(m[2]!==undefined){
      const img=document.createElement('img'); img.src=m[2]; img.className='chat-img'; img.loading='lazy'; img.alt='图片'; img.title='点击查看原图';
      img.onclick=function(){ window.open(this.src,'_blank'); };
      txt.appendChild(img);
    }else{
      const url=m[3], name=String(m[4]||'附件').replace(/\|/g,'_'), size=m[5]||'';
      txt.appendChild(makeFileCard(url, name, size));
    }
    lastIdx=re.lastIndex;
  }
  if(lastIdx<content.length){ const s=document.createElement('span'); s.textContent=content.slice(lastIdx); txt.appendChild(s); }
  const fl=renderFlow(trace); if(fl) bub.appendChild(fl);
  bub.appendChild(txt);
  if(role!=='user'){
    const ops=document.createElement('div'); ops.className='ops';
    const cp=document.createElement('button'); cp.type='button'; cp.className='op'; cp.textContent='复制';
    cp.onclick=function(){
      const t=(txt.innerText||'').trim();
      if(!t || t==='正在看…' || t==='（本轮无结果）'){ toast('还没有可复制的内容'); return; }
      if(copyText(t)){ cp.textContent='已复制'; setTimeout(function(){ cp.textContent='复制'; }, 1200); }
      else { toast('复制失败，请长按文字选择'); }
    };
    ops.appendChild(cp);
    bub.appendChild(ops);
  }
  if(role!=='user' && ask && ask.question){
    const ab=_askBoxEl(ask.question, ask.title, ask.options, ask.allow_free);
    if(ab) bub.appendChild(ab);
  }
  if(role!=='user' && Array.isArray(choices) && choices.length && !window.__CHOICES_OFF){
    const ch=_choicesHtml(choices);
    if(ch){ const d=document.createElement('div'); d.innerHTML=ch; bub.appendChild(d.firstChild); }
  }
  if(trace && IS_ADMIN) bub.appendChild(renderTrace(trace));
  el.appendChild(ava); el.appendChild(bub); box.appendChild(el);
  box.scrollTop = box.scrollHeight;
  return {el, txt, bub};
}
function uploadFile(file){
  return new Promise(function(resolve,reject){
    const reader=new FileReader();
    reader.onerror=function(){ reject('读取文件失败'); };
    reader.onload=function(){
      const b64=String(reader.result||'').split(',')[1]||'';
      fetch('/api/upload',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({data:b64,name:file.name||'image.png'})})
      .then(function(r){ return r.json().catch(function(){return {};}).then(function(d){ return {st:r.status,d:d||{}}; }); })
      .then(function(x){ if(x.d.ok) resolve(x.d); else reject(x.d.message||('上传失败 HTTP '+x.st)); })
      .catch(function(e){ reject(e.message||'网络错误'); });
    };
    reader.readAsDataURL(file);
  });
}
document.addEventListener('click',function(e){
  const t=e.target&&e.target.closest?e.target.closest('.mchoices .chip'):null;
  if(!t) return;
  const box=t.closest('.mchoices'); if(box) box.classList.add('used');
  const inp=document.getElementById('inp');
  if(inp){ inp.value=t.textContent||''; }
  if(typeof send==='function' && !BUSY) send(false);
});
document.addEventListener('DOMContentLoaded',function(){
  const inp=document.getElementById('inp');
  const sendBtn=document.getElementById('sendBtn');
  const plusBtn=document.getElementById('plusBtn');
  const plusPanel=document.getElementById('plusPanel');
  const voiceBtn=document.getElementById('voiceBtn');
  const attachBar=document.getElementById('attachBar');
  const pane=document.getElementById('view-chat');
  if(!inp) return;
  function closePlus(){ if(plusPanel) plusPanel.classList.add('hidden'); }
  function renderAttaches(){
    if(!attachBar) return;
    attachBar.innerHTML='';
    ATTACH.forEach(function(a,i){
      const d=document.createElement('div'); d.className='att'+(a.pending?' uploading':'');
      if(a.pending){
        d.innerHTML='<span class="docico">'+DOC_ICON+'</span><span class="meta"><span class="nm">'+esc(a.name||'图片')+'</span><span class="spin">上传中…</span></span>';
      }else if(a.kind==='image'){
        d.innerHTML='<img src="'+esc(a.url)+'" alt=""><span class="meta"><span class="nm">'+esc(a.name||'图片')+'</span><span class="sz">'+esc(fmtSize(a.size))+'</span></span>';
      }else{
        d.innerHTML='<span class="docico"><span class="ext">'+esc(fileExt(a.name))+'</span></span><span class="meta"><span class="nm">'+esc(a.name||'附件')+'</span><span class="sz">'+esc(fmtSize(a.size))+'</span></span>';
      }
      const rm=document.createElement('button'); rm.type='button'; rm.className='rm'; rm.title='移除'; rm.innerHTML='&times;';
      rm.onclick=function(){ ATTACH.splice(i,1); renderAttaches(); updateSend(); };
      d.appendChild(rm); attachBar.appendChild(d);
    });
  }
  function updateSend(){ if(sendBtn) sendBtn.disabled = BUSY || (!inp.value.trim() && !ATTACH.some(function(a){return !a.pending;})); }
  function autoGrow(){ inp.style.height='auto'; inp.style.height=Math.min(120, Math.max(22, inp.scrollHeight||22))+'px'; }
  function handleFiles(list){
    const arr=Array.prototype.slice.call(list||[]);
    arr.forEach(function(f){
      if(!f) return;
      if(f.size>20*1024*1024){ toast('文件超过 20MB：'+(f.name||'')); return; }
      const ph={pending:true,name:f.name||'图片'};
      ATTACH.push(ph); renderAttaches(); updateSend();
      uploadFile(f).then(function(d){
        const idx=ATTACH.indexOf(ph); if(idx<0) return;
        const isImg=(d.kind==='image');
        let marker;
        if(isImg){ marker='[img:'+d.url+']'; }
        else { const nm=String(d.name||f.name||'附件').replace(/[|\]\[\r\n]/g,'_'); marker='[file:'+d.url+'|'+nm+'|'+(d.size||f.size||0)+']'; }
        ATTACH[idx]={marker:marker,url:d.url,kind:isImg?'image':'file',name:d.name||f.name||'附件',size:d.size||f.size||0};
        renderAttaches(); updateSend();
      }).catch(function(e){
        const idx=ATTACH.indexOf(ph); if(idx>=0) ATTACH.splice(idx,1);
        renderAttaches(); updateSend(); toast('上传失败：'+e);
      });
    });
    closePlus();
  }
  function bindPick(btnId, inputId){ const b=document.getElementById(btnId), t=document.getElementById(inputId); if(b&&t) b.addEventListener('click',function(){ t.click(); }); }
  bindPick('pickImageBtn','fileImage'); bindPick('pickCameraBtn','fileCamera'); bindPick('pickFileBtn','fileDoc');
  ['fileImage','fileCamera','fileDoc'].forEach(function(id){ const el=document.getElementById(id); if(el) el.addEventListener('change',function(){ handleFiles(this.files); this.value=''; }); });
  if(plusBtn&&plusPanel) plusBtn.addEventListener('click',function(e){ e.stopPropagation(); plusPanel.classList.toggle('hidden'); });
  document.addEventListener('click',function(e){ if(plusPanel && !plusPanel.classList.contains('hidden') && !plusPanel.contains(e.target) && e.target!==plusBtn) closePlus(); });
  // 粘贴：图片 / 文件（Word、Excel、PPT 等）
  inp.addEventListener('paste',function(e){
    const cd=e.clipboardData||{}; const fs=[];
    if(cd.files&&cd.files.length){ for(let i=0;i<cd.files.length;i++) fs.push(cd.files[i]); }
    else if(cd.items){ for(let i=0;i<cd.items.length;i++){ const it=cd.items[i]; if(it.kind==='file'){ const f=it.getAsFile(); if(f) fs.push(f); } } }
    if(fs.length){ e.preventDefault(); handleFiles(fs); }
  });
  // 拖拽：整个对话区接受任意文件
  let dragDepth=0; const mask=document.getElementById('dropMask');
  function hasFiles(e){ return !!(e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types||[],'Files')>=0); }
  if(pane){
    pane.addEventListener('dragenter',function(e){ if(!hasFiles(e)) return; e.preventDefault(); dragDepth++; if(mask) mask.classList.add('on'); });
    pane.addEventListener('dragover',function(e){ if(!hasFiles(e)) return; e.preventDefault(); e.dataTransfer.dropEffect='copy'; });
    pane.addEventListener('dragleave',function(e){ if(dragDepth>0) dragDepth--; if(dragDepth<=0 && mask) mask.classList.remove('on'); });
    pane.addEventListener('drop',function(e){ if(!hasFiles(e)) return; e.preventDefault(); dragDepth=0; if(mask) mask.classList.remove('on'); handleFiles(e.dataTransfer.files); });
  }
  // 语音输入（Web Speech API；不支持/受限给出提示）
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if(voiceBtn){
    if(!SR){
      voiceBtn.addEventListener('click',function(){ toast('当前浏览器不支持语音输入，请用输入法语音键或 Chrome/Edge'); });
    }else{
      REC = new SR(); REC.lang='zh-CN'; REC.interimResults=true; REC.continuous=true;
      let base=''; let REC_STARTING=false;
      function recReset(){ REC_ON=false; REC_STARTING=false; voiceBtn.classList.remove('rec'); if($('#phase')) $('#phase').textContent=''; }
      REC.onstart=function(){ REC_STARTING=false; REC_ON=true; voiceBtn.classList.add('rec'); base=inp.value; if($('#phase')) $('#phase').textContent='正在听…'; };
      REC.onresult=function(e){ let t=''; for(let i=e.resultIndex;i<e.results.length;i++){ t+=e.results[i][0].transcript; } inp.value=base+t; autoGrow(); updateSend(); };
      REC.onerror=function(e){ recReset(); const mp={['not-allowed']:'麦克风权限被拒绝，请在浏览器设置里允许',network:'语音识别服务不可用（当前网络受限）',['no-speech']:'没有听到声音',service:'语音识别服务不可用',['already-started']:'语音识别已在运行，请稍候再试'}; toast(mp[e.error]||('语音输入失败：'+(e.error||'未知错误'))); };
      REC.onend=function(){ recReset(); };
      voiceBtn.addEventListener('click',function(){ if(REC_ON||REC_STARTING){ try{REC.stop();}catch(e){} return; } REC_STARTING=true; try{ REC.start(); }catch(e){ REC_STARTING=false; toast('语音输入启动失败，请稍候重试或检查麦克风权限'); } });
    }
  }
  if(window.innerWidth<=600){ inp.placeholder='说点什么…（可发图片 / 附件）'; }
  // 修复：输入框以前没有 input 监听，手机端 sendBtn 一直停留在 disabled（桌面靠回车绕过才没暴露）
  inp.addEventListener('input', function(){ autoGrow(); updateSend(); });
  inp.addEventListener('compositionend', function(){ autoGrow(); updateSend(); });
  // 斜杠快捷指令：输入 / 弹出候选（键盘上下选 + Enter，手机直接点）
  const SLASH_CMDS = [
    {cmd:'/新对话', desc:'开始一条新对话', run:function(){ newChat(); }},
    {cmd:'/搜索 ', desc:'搜索历史对话', act:function(){ openChatDrawer(); const s=document.getElementById('chatSearch'); if(s) setTimeout(function(){ s.focus(); }, 60); }},
    {cmd:'/提醒 ', desc:'到点提醒你，例如 /提醒 明天9点 交周报', fill:'提醒我 '},
    {cmd:'/确认单', desc:'查看确认单 / 审批单', run:function(){ openView('tickets'); }},
    {cmd:'/审批单', desc:'查看确认单 / 审批单', run:function(){ openView('tickets'); }},
    {cmd:'/导出', desc:'把当前对话导出为 Markdown', run:function(){ const b=$('#chatExportBtn'); if(b) b.click(); }},
    {cmd:'/偏好', desc:'设置我的回答风格与称呼', run:function(){ const b=$('#chatPrefBtn'); if(b) b.click(); }}
  ];
  const slashEl=document.getElementById('slashMenu');
  let slashItems=[], slashIdx=0, slashOpen=false;
  function hideSlash(){ slashOpen=false; if(slashEl){ slashEl.classList.add('hidden'); slashEl.innerHTML=''; } }
  function runSlash(c){
    hideSlash(); inp.value='';
    if(c.act){ updateSend(); c.act(); return; }
    if(c.fill){ inp.value=c.fill; autoGrow(); updateSend(); inp.focus(); return; }
    updateSend(); if(c.run) c.run();
  }
  function renderSlash(){
    const v=inp.value;
    if(!v.startsWith('/') || v.indexOf('\n')>=0 || v.length>24){ hideSlash(); return; }
    const q=v.trim().toLowerCase();
    slashItems=SLASH_CMDS.filter(function(c){ return c.cmd.trim().toLowerCase().indexOf(q)===0; });
    if(!slashItems.length){ hideSlash(); return; }
    slashIdx=Math.max(0, Math.min(slashIdx, slashItems.length-1));
    slashOpen=true;
    slashEl.innerHTML=slashItems.map(function(c,i){ return '<div class="sl-item'+(i===slashIdx?' on':'')+'" data-i="'+i+'"><span class="c">'+esc(c.cmd.trim())+'</span><span class="d">'+esc(c.desc)+'</span></div>'; }).join('');
    slashEl.classList.remove('hidden');
  }
  if(slashEl){
    slashEl.addEventListener('mousedown', function(e){
      const it=e.target && e.target.closest ? e.target.closest('.sl-item') : null;
      if(!it) return; e.preventDefault(); runSlash(slashItems[Number(it.dataset.i)]);
    });
    window.__slashHandleKey=function(e){
      if(!slashOpen || !slashItems.length) return false;
      if(e.key==='ArrowDown'){ e.preventDefault(); slashIdx=(slashIdx+1)%slashItems.length; renderSlash(); return true; }
      if(e.key==='ArrowUp'){ e.preventDefault(); slashIdx=(slashIdx-1+slashItems.length)%slashItems.length; renderSlash(); return true; }
      if(e.key==='Enter' || e.key==='Tab'){ if(e.isComposing) return false; e.preventDefault(); if(slashItems[slashIdx]) runSlash(slashItems[slashIdx]); return true; }
      if(e.key==='Escape'){ e.preventDefault(); hideSlash(); return true; }
      return false;
    };
    inp.addEventListener('input', function(){ slashIdx=0; renderSlash(); });
    inp.addEventListener('blur', function(){ setTimeout(hideSlash, 140); });
  }
  window.__aoaFiles={renderAttaches:renderAttaches,updateSend:updateSend,autoGrow:autoGrow,closePlus:closePlus};
  autoGrow(); updateSend();
});

/* 代码块复制（事件委托） */
document.addEventListener('click', function(e){
  const b = e.target && e.target.closest ? e.target.closest('.mdcopy') : null;
  if(!b) return;
  const pre = b.parentNode ? b.parentNode.querySelector('pre') : null;
  const t = pre ? (pre.innerText || pre.textContent || '') : '';
  if(!t){ return; }
  if(copyText(t)){ b.textContent='已复制'; setTimeout(function(){ b.textContent='复制'; }, 1200); }
  else { toast('复制失败，请长按文字选择'); }
});
function riskBadge(r){ return '<span class="badge risk-'+esc(r||'low')+'">风险·'+esc(RISK_LABEL[r]||r||'低')+'</span>'; }
function stBadge(s){ return '<span class="badge st-'+esc(s||'pending')+'">'+esc(ST_LABEL[s]||s)+'</span>'; }
function renderFlow(tr){
  if(UI_FLAGS.flow_timeline===false) return null;
  const fl=(tr && tr.flow)||[];
  if(!fl.length) return null;
  const hasAct=fl.some(function(s){ return s.kind==='act'||s.kind==='warn'||s.kind==='read'; });
  if(!hasAct && fl.length<=2) return null;
  const box=document.createElement('div'); box.className='flow';
  fl.forEach(function(s){
    const it=document.createElement('div'); it.className='flow-item '+(s.status||'');
    const tag=document.createElement('span'); tag.className='flow-tag'; tag.textContent=s.title||'';
    const tx=document.createElement('span'); tx.className='flow-txt'; tx.textContent=s.detail||'';
    it.appendChild(tag); it.appendChild(tx); box.appendChild(it);
  });
  return box;
}
function renderTrace(tr){
  const d=document.createElement('details'); d.className='trace';
  const sum=document.createElement('summary');
  const chg=(tr.changes||[]).length;
  sum.textContent='详细轨迹 · '+(tr.rounds||1)+' 轮'+(tr.elapsed?(' · '+tr.elapsed+' 秒'):'');
  sum.title='原始状态机日志 · 读取 '+(tr.reads||[]).length+' 项 · 动作 '+chg+' 个（仅管理员可见）';
  d.appendChild(sum);
  (tr.steps||[]).forEach(s=>{ const l=document.createElement('div'); l.className='tstep'; l.innerHTML='<b>'+esc(s.stage)+'：</b>'+esc(s.detail); d.appendChild(l); });
  if(tr.judgement){ const j=document.createElement('div'); j.className='tstep'; j.innerHTML='<b>判断：</b>'+esc(tr.judgement); d.appendChild(j); }
  (tr.changes||[]).forEach(c=>{ d.appendChild(chgCard(c)); });
  if(tr.lesson){ const l=document.createElement('div'); l.className='tstep'; l.innerHTML='<b>记·经验：</b>'+esc(tr.lesson); d.appendChild(l); }
  if(tr.todo){ const l=document.createElement('div'); l.className='tstep'; l.innerHTML='<b>记·待办：</b>'+esc(tr.todo); d.appendChild(l); }
  return d;
}
function chgCard(c){
  const el=document.createElement('div'); el.className='chg';
  const st = c.status==='ticket' ? 'ticket' : (c.status||'');
  const hd = '<div class="hd"><b>'+esc(c.what)+(c.label&&c.label!==c.what?'（'+esc(c.label)+'）':'')+'</b>'+riskBadge(c.risk)+
    '<span class="badge st-'+esc(st)+'">'+esc(ST_LABEL[st]||st||'')+'</span>'+
    (c.ticket?'<span>审批单 #'+esc(c.ticket)+'</span>':'')+
    (c.escalated?'<span class="badge risk-'+esc(c.risk)+'">模型已加严</span>':'')+
    (c.downgrade_blocked?'<span class="badge risk-danger">降级建议被拒</span>':'')+'</div>';
  const body = '<pre>'+esc(c.error ? ('失败：'+c.error) : (c.mode==='ticket'||c.status==='ticket' ? (c.preview||c.output||'') : (c.output||'')))+'</pre>';
  el.innerHTML = hd + body;
  return el;
}
async function loadHistory(){
  const box=$('#msgs'); box.innerHTML='';
  try{
    const r=await api('/api/history?page='+encodeURIComponent(PAGE)+(CHAT_ID?'&chat_id='+encodeURIComponent(CHAT_ID):''));
    CHAT_ID = r.chat_id || '';
    const ms=r.messages||[];
    // 只有还没有历史消息时才显示欢迎/示例问题；有历史时不要把它顶在对话最上面
    if(!ms.length){ const qw=renderQuick(); if(qw) box.appendChild(qw); }
    ms.forEach(m=>{ const o=addMsg(m.role==='user'?'user':'assistant', m.content, m.role==='user'?null:(m.meta&&m.meta.trace), m.role==='user'?null:(m.choices||(m.meta&&m.meta.choices)), m.role==='user'?null:(m.ask||(m.meta&&m.meta.ask))); if(m.role!=='user'){ setAssistantHtml(o.txt, m.content); if(m.fb) o.el.setAttribute('data-fb', String(m.fb)); } });
    const _lus=ms.filter(function(m){ return m.role==='user'; });
    LAST_USER_TEXT = _lus.length ? (_lus[_lus.length-1].content||'') : '';
  }catch(e){ const qw=renderQuick(); if(qw) box.appendChild(qw); }
  box.scrollTop=box.scrollHeight;
  renderChatList();
  attachRetryBtn();
  attachFeedbackBtns();
}
/* ---------------- 多会话列表（新建/切换/置顶/改名/删除） ---------------- */
async function loadChats(){
  try{ const r=await api('/api/chats?page='+encodeURIComponent(PAGE)); CHATS=r.chats||[]; }catch(e){ CHATS=[]; }
  renderChatList();
}
function _chatItemHtml(c){
  return '<div class="cd-item'+(c.id===CHAT_ID?' on':'')+'" data-id="'+esc(c.id)+'">'
    +'<div class="t">'+(c.pinned?'📌 ':'')+esc(c.title||'新对话')+'</div>'
    +'<div class="p">'+esc(c.preview||'（还没有消息）')+'</div>'
    +'<div class="d">'+esc((c.updated||'').slice(5,16))+' · '+esc(c.msg_count||0)+' 条消息</div>'
    +'<div class="cd-ops">'
    +'<button class="cd-op" type="button" data-op="pin" data-id="'+esc(c.id)+'">'+(c.pinned?'取消顶':'置顶')+'</button>'
    +'<button class="cd-op" type="button" data-op="rename" data-id="'+esc(c.id)+'">改名</button>'
    +'<button class="cd-op" type="button" data-op="del" data-id="'+esc(c.id)+'">删除</button>'
    +'</div></div>';
}
let CHAT_SEARCH_Q='', SEARCH_ITEMS=null, CHAT_SEARCH_TM=null;
function hlMatch(text, q){
  const t=String(text||''); const qq=String(q||''); if(!qq) return esc(t);
  const low=t.toLowerCase(), ql=qq.toLowerCase(); let out='', i=0, j;
  while((j=low.indexOf(ql,i))>=0 && out.length<2000){ out+=esc(t.slice(i,j))+'<mark>'+esc(t.slice(j,j+qq.length))+'</mark>'; i=j+qq.length; }
  return out+esc(t.slice(i));
}
function _searchItemHtml(c){
  return '<div class="cd-item cd-sitem" data-id="'+esc(c.id)+'" data-page="'+esc(c.page||'personal')+'">'
    +'<div class="t">'+(c.pinned?'📌 ':'')+hlMatch(c.title||'新对话', CHAT_SEARCH_Q)+'</div>'
    +'<div class="p">'+(c.snippet_role==='user'?'我：':(c.snippet_role==='assistant'?'ABB：':''))+hlMatch(c.snippet||'', CHAT_SEARCH_Q)+'</div>'
    +'<div class="d">'+esc((c.updated||'').slice(5,16))+' · 命中 '+esc(c.hits||0)+' 条 · '+esc(PAGE_LABEL[c.page]||c.page||'')+'</div>'
    +'</div>';
}
function resetChatSearch(){ CHAT_SEARCH_Q=''; SEARCH_ITEMS=null; const si=$('#chatSearch'); if(si) si.value=''; }
async function doChatSearch(q){
  CHAT_SEARCH_Q=q||'';
  if(!CHAT_SEARCH_Q){ SEARCH_ITEMS=null; renderChatList(); return; }
  try{ const r=await api('/api/chats/search?q='+encodeURIComponent(CHAT_SEARCH_Q)); if(CHAT_SEARCH_Q!==q) return; SEARCH_ITEMS=r.items||[]; }
  catch(e){ SEARCH_ITEMS=[]; }
  renderChatList();
}
async function openSearchResult(id, pg){
  if(BUSY){ toast('正在处理中，先等这一轮结束或点停止'); return; }
  closeChatDrawer(); resetChatSearch();
  if(pg && pg!==PAGE){ await switchPage(pg); }
  CHAT_ID=''; await openChat(id);
}
function renderChatList(){
  const box=$('#chatList');
  if(box){
    if(CHAT_SEARCH_Q){
      box.innerHTML=(SEARCH_ITEMS&&SEARCH_ITEMS.length) ? SEARCH_ITEMS.map(_searchItemHtml).join('')
        : '<div class="cd-empty">没有找到包含「'+esc(CHAT_SEARCH_Q)+'」的对话。</div>';
      box.querySelectorAll('.cd-sitem').forEach(function(el){
        el.addEventListener('click', function(){ openSearchResult(el.dataset.id, el.dataset.page); });
      });
    }else{
      box.innerHTML=(CHATS||[]).length ? CHATS.map(_chatItemHtml).join('')
        : '<div class="cd-empty">还没有历史对话。<br>直接发一句话，或点「＋ 新对话」开始。</div>';
      box.querySelectorAll('.cd-item').forEach(function(el){
        el.addEventListener('click', function(e){
          if(e.target.closest && e.target.closest('.cd-op')) return;
          openChat(el.dataset.id);
        });
      });
      box.querySelectorAll('.cd-op').forEach(function(b){
        b.addEventListener('click', function(e){
          e.stopPropagation();
          const op=b.dataset.op, id=b.dataset.id;
          const c=(CHATS||[]).filter(function(x){ return x.id===id; })[0];
          if(op==='pin') pinChat(id, !(c&&c.pinned));
          else if(op==='rename') renameChatDialog(id, c?c.title:'');
          else if(op==='del') deleteChatDialog(id);
        });
      });
    }
  }
  const cur=(CHATS||[]).filter(function(x){ return x.id===CHAT_ID; })[0];
  const tt=$('#chatTitle'); if(tt) tt.textContent = cur ? (cur.pinned?'📌 ':'')+(cur.title||'新对话') : '新对话';
}
function closeChatDrawer(){ const d=$('#chatDrawer'); if(d) d.classList.add('hidden'); }
function openChatDrawer(){ const d=$('#chatDrawer'); if(d){ d.classList.remove('hidden'); loadChats(); } }
async function openChat(id){
  if(BUSY){ toast('正在处理中，先等这一轮结束或点停止'); return; }
  closeChatDrawer(); resetChatSearch();
  if(!id || id===CHAT_ID) return;
  CHAT_ID=id; await loadChats(); await loadHistory();
}
async function newChat(){
  if(BUSY){ toast('正在处理中，先等这一轮结束或点停止'); return; }
  closeChatDrawer(); resetChatSearch(); CHAT_ID=''; LAST_USER_TEXT=''; renderChatList();
  const box=$('#msgs'); if(box){ box.innerHTML=''; const qw=renderQuick(); if(qw) box.appendChild(qw); box.scrollTop=0; }
  if(!IS_TOUCH) $('#inp').focus();
}
async function pinChat(id, pinned){
  try{ await api('/api/chats/pin',{method:'POST',body:JSON.stringify({id:id,pinned:!!pinned})}); await loadChats(); }
  catch(e){ toast('操作失败：'+e.message); }
}
async function renameChatDialog(id, oldTitle){
  const t=window.prompt('给这条对话起个名字', oldTitle||'');
  if(t==null) return;
  const v=t.trim(); if(!v) return;
  try{ await api('/api/chats/rename',{method:'POST',body:JSON.stringify({id:id,title:v})}); await loadChats(); }
  catch(e){ toast('改名失败：'+e.message); }
}
async function deleteChatDialog(id){
  const c=(CHATS||[]).filter(function(x){ return x.id===id; })[0];
  if(!window.confirm('删除对话「'+((c&&c.title)||'')+'」？删除后这条对话不再显示。')) return;
  try{
    await api('/api/chats/delete',{method:'POST',body:JSON.stringify({id:id})});
    if(id===CHAT_ID){ CHAT_ID=''; }
    await loadChats();
    if(!CHAT_ID) await loadHistory();
  }catch(e){ toast('删除失败：'+e.message); }
}
async function stopGen(){
  const sb=$('#stopBtn'); if(!CUR_REQ) return;
  if(sb){ sb.disabled=true; sb.textContent='停止中…'; }
  try{ await api('/api/chat/stop',{method:'POST',body:JSON.stringify({req_id:CUR_REQ})}); }catch(e){}
}
function setBusy(b){ BUSY=b; const sb=$('#sendBtn'); if(sb){ sb.disabled = b || (!$('#inp').value.trim() && !ATTACH.some(function(a){return !a.pending;})); } $('#inp').disabled=b; const st=$('#stopBtn'); if(st){ st.classList.toggle('hidden', !b); st.disabled=false; st.textContent='■ 停止'; } }
function parseSSE(chunk, onEvent){
  const lines=chunk.split('\n');
  for(const ln of lines){
    if(!ln.startsWith('data:')) continue;
    const raw=ln.slice(5).trim(); if(!raw) continue;
    try{ const o=JSON.parse(raw); onEvent(o.event, o.data); }catch(e){}
  }
}
async function send(retry){
  if(BUSY) return;
  if(REC_ON && REC){ try{REC.stop();}catch(e){} }
  let full='';
  if(retry){
    full=LAST_USER_TEXT||'';
    if(!full){ toast('没有可以重试的上一条提问'); return; }
    const _bots=document.querySelectorAll('#msgs .msg.bot');
    if(_bots.length) _bots[_bots.length-1].remove();   // 用新回答替换掉上一条失败/不满意的回答
  }else{
    const text=$('#inp').value.trim();
    const markers=ATTACH.filter(function(a){return !a.pending && a.marker;}).map(function(a){return a.marker;});
    if(!text && !markers.length){ toast('请输入内容，或添加图片 / 附件'); return; }
    full=[text].concat(markers).filter(Boolean).join('\n');
    LAST_USER_TEXT=full;
    $('#inp').value=''; ATTACH=[];
    if(window.__aoaFiles){ window.__aoaFiles.renderAttaches(); window.__aoaFiles.autoGrow(); window.__aoaFiles.closePlus(); }
    const w=$('#welcomeBox'); if(w) w.remove();
    addMsg('user', full, null);
  }
  $('#phase').textContent='思考中…';
  const bot=addMsg('assistant', '', null);
  bot.txt.textContent='正在看…';
  let tr={need:'stop',reads:[],changes:[],steps:[],judgement:''};
  let pendingTrace=null;
  function refreshTrace(){ if(!IS_ADMIN) return; var old=bot.el.querySelector('details.trace'); if(old) old.remove(); bot.bub.appendChild(renderTrace(tr)); bot.el.parentElement.scrollTop=99999; }
  const reqId='r_'+Date.now().toString(36)+Math.random().toString(36).slice(2,7); CUR_REQ=reqId;
  setBusy(true);
  try{
    const resp=await fetch('/api/chat',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({page:PAGE,message:full,chat_id:CHAT_ID,req_id:reqId,retry:!!retry})});
    if(resp.status===401){ showLogin(); throw new Error('登录已过期'); }
    if(!resp.ok || !resp.body){ let m='请求失败'; try{m=(await resp.json()).message||m;}catch(e){} throw new Error(m); }
    const reader=resp.body.getReader(); const dec=new TextDecoder(); let buf='';
    while(true){
      const {value,done}=await reader.read(); if(done) break;
      buf+=dec.decode(value,{stream:true});
      let idx;
      while((idx=buf.indexOf('\n\n'))>=0){
        const chunk=buf.slice(0,idx); buf=buf.slice(idx+2);
        parseSSE(chunk,(ev,data)=>{
          if(ev==='chat'){ if(data&&data.chat_id){ CHAT_ID=data.chat_id; const tt=$('#chatTitle'); if(tt&&data.title) tt.textContent=data.title; } }
          else if(ev==='stage'){ $('#phase').textContent=data.stage+'…'; tr.steps.push({stage:data.stage,detail:data.detail}); refreshTrace(); }
          else if(ev==='recall'){ }
          else if(ev==='read'){ tr.reads=(data.items||[]).map(i=>i.key); }
          else if(ev==='decision'){ tr.need=data.need; tr.judgement=data.judgement; }
          else if(ev==='change'){ tr.changes.push(data); refreshTrace(); }
          else if(ev==='memory'){ }
          else if(ev==='error'){ bot.txt.textContent='⚠ '+data.message; }
          else if(ev==='done'){ pendingTrace=data; }
        });
      }
    }
    if(pendingTrace){
      tr=Object.assign({}, tr, pendingTrace);
      await typeWrite(bot, pendingTrace.answer || pendingTrace.judgement || '（无回复）');
      if(pendingTrace.ask && pendingTrace.ask.question){
        const ab=_askBoxEl(pendingTrace.ask.question, pendingTrace.ask.title, pendingTrace.ask.options, pendingTrace.ask.allow_free);
        if(ab) bot.bub.appendChild(ab);
      }
      if(Array.isArray(pendingTrace.choices) && pendingTrace.choices.length && !window.__CHOICES_OFF){
        const ch=_choicesHtml(pendingTrace.choices);
        if(ch){ const d=document.createElement('div'); d.innerHTML=ch; bot.bub.appendChild(d.firstChild); }
      }
      refreshTrace();
      await Promise.all([loadPageCfg(), loadTickets(), loadSignals(), loadMemorySide(), loadAudit()]);
    } else if(!bot.txt.textContent || bot.txt.textContent==='正在看…'){
      bot.txt.textContent = '（本轮无结果）';
    }
  }catch(err){
    bot.txt.textContent='⚠ '+(err.message||'出错了');
  }
  CUR_REQ='';
  $('#phase').textContent=''; setBusy(false);
  if(window.__aoaFiles) window.__aoaFiles.updateSend();
  loadChats();
  attachRetryBtn();
  attachFeedbackBtns();
  if(window.__aoaNotices) window.__aoaNotices.poll();
  if(!IS_TOUCH) $('#inp').focus();
}
$('#sendBtn').addEventListener('click', function(){ send(false); });
$('#stopBtn').addEventListener('click', stopGen);
$('#chatListBtn').addEventListener('click', function(){ const d=$('#chatDrawer'); if(d && !d.classList.contains('hidden')) closeChatDrawer(); else openChatDrawer(); });
$('#chatDrawerClose').addEventListener('click', closeChatDrawer);
(function(){
  const si=document.getElementById('chatSearch'), sc=document.getElementById('chatSearchClear');
  if(si){
    si.addEventListener('input', function(){ clearTimeout(CHAT_SEARCH_TM); const q=si.value.trim(); CHAT_SEARCH_TM=setTimeout(function(){ doChatSearch(q); }, 240); });
    si.addEventListener('keydown', function(e){
      if(e.key==='Enter'){ e.preventDefault(); clearTimeout(CHAT_SEARCH_TM); doChatSearch(si.value.trim()); }
      if(e.key==='Escape'){ si.value=''; doChatSearch(''); }
    });
  }
  if(sc) sc.addEventListener('click', function(){ if(si) si.value=''; doChatSearch(''); if(si) si.focus(); });
})();
$('#chatNewBtn').addEventListener('click', newChat);
$('#inp').addEventListener('keydown', (e)=>{ if(window.__slashHandleKey && window.__slashHandleKey(e)) return; if(e.key==='Enter' && !e.shiftKey && !IS_TOUCH){ e.preventDefault(); send(); } });

/* ---------------- 子视图切换 ---------------- */
document.querySelectorAll('.subtab').forEach(b=>{
  b.addEventListener('click', async ()=>{
    VIEW=b.dataset.view;
    document.querySelectorAll('.subtab').forEach(x=>x.classList.toggle('on',x===b));
    ['chat','group','tickets','memory','audit','swap'].forEach(v=>$('#view-'+v).classList.toggle('hidden', v!==VIEW));
    const _vt=$('#view-tab'); if(_vt){ _vt.classList.add('hidden'); _vt.classList.remove('fullpage'); }
    GRP_EPOCH++; GRP_POLLING=false;
    if(GRP_TIMER){ clearTimeout(GRP_TIMER); GRP_TIMER=null; }
    if(VIEW==='group'){
      await loadConvs();
      if(GRP_CID) grpPoll();
    }
    if(VIEW==='tickets') await loadTickets();
    if(VIEW==='memory') await loadMemory();
    if(VIEW==='audit') await loadAudit();
  });
});
$('#refreshBtn').addEventListener('click', async ()=>{
  if(PAGE!=='personal'){ await loadPageCfg(); toast('已刷新'); return; }
  await Promise.all([loadSignals(), loadTickets(), loadMemorySide(), loadAudit()]);
  if(VIEW==='memory') await loadMemory();
  if(VIEW==='tickets') await loadTickets();
  toast('已刷新');
});
$('#dashToggle').addEventListener('click', ()=>{ DASH_HIDE=!DASH_HIDE; localStorage.setItem('aoa_dash_hide', DASH_HIDE?'1':'0'); applyDash(_hasMain()); });
$('#rsideToggle').addEventListener('click', ()=>{
  if(_isNarrow()){ RSIDE_MOBILE_OPEN=!RSIDE_MOBILE_OPEN; applyRside(_hasSide()); return; }
  RSIDE_HIDE=!RSIDE_HIDE; localStorage.setItem('aoa_rside_hide', RSIDE_HIDE?'1':'0'); applyRside(_hasSide());
});
$('#rsideClose').addEventListener('click', ()=>{
  if(_isNarrow()){ RSIDE_MOBILE_OPEN=false; applyRside(_hasSide()); return; }
  RSIDE_HIDE=true; localStorage.setItem('aoa_rside_hide','1'); applyRside(_hasSide());
});
// 视口变化时同步右侧栏显隐（宽屏↔窄屏切换）
window.addEventListener('resize', ()=>{ if($('#rside')) applyRside(_hasSide()); });

/* ---------------- 数据加载（面板内容缓存后渲染：面板位置/标题由 page.panel_layout 控制） ---------------- */
async function loadSignals(){
  try{
    const r=await api('/api/signals');
    SIGNAL_LIST=r.open||[];
  }catch(e){ SIGNAL_LIST=[]; }
  repaintPanels();
}
async function loadTickets(){
  try{
    const r=await api('/api/tickets?page='+encodeURIComponent(PAGE));
    TICKETS=r.tickets||[];
    const pend=TICKETS.filter(t=>t.status==='pending').length;
    window.__tkPending = pend;
    const bd=$('#tbTickets'); if(bd){ bd.textContent=pend; bd.classList.toggle('hidden', pend===0); }
    renderTickets();
    // 个人环境：有未处理确认单时才把入口亮出来（没有就当它不存在）
    const F = ME.features || {};
    const gov = !!F.governance;
    document.querySelectorAll('.subtab[data-view="tickets"]').forEach(function(b){
      b.classList.toggle('hidden', !(gov || F.tickets || pend>0));
    });
  }catch(e){}
  TICKETS_READY=true;
  repaintPanels();
}
function openView(v){ const b=document.querySelector('.subtab[data-view="'+v+'"]'); if(b) b.click(); }
function renderTickets(){
  const box=$('#ticketsList'); if(!box) return;
  const hint = PAGE==='personal' ? '仅显示我发起的' : (PAGE==='dept' ? '显示本部门相关' : '全公司');
  $('#tkHint').textContent = hint + ' · 共 '+TICKETS.length+' 张';
  if(!TICKETS.length){ box.innerHTML='<div class="empty">暂无审批单。</div>'; return; }
  box.innerHTML='';
  TICKETS.forEach(t=>{
    const el=document.createElement('div'); el.className='tcard';
    const st=t.status;
    let actions='';
    if(t.status==='pending' && t.can_approve){
      const note='<input id="note_'+t.id+'" placeholder="审批意见（可空）">';
      if(t.need_second){
        actions = note + '<button class="btn btn-2" onclick="approveTicket('+t.id+',false)">确认通过（危险级·第 1 次确认）</button>';
      } else if(t.second_confirm && t.confirm_stage>=1){
        actions = note + '<button class="btn btn-2" onclick="approveTicket('+t.id+',true)">二次确认通过</button>';
      } else {
        actions = note + '<button class="btn btn-ok" onclick="approveTicket('+t.id+',false)">通过</button>';
      }
      actions += '<button class="btn btn-no" onclick="rejectTicket('+t.id+')">驳回</button>';
    } else if(t.status==='pending'){
      actions = '<span style="font-size:12px;color:var(--ink-3)">你无权审批：'+esc(t.approve_reason||'')+'（部门级需部门负责人；公司级需公司审批人）</span>';
    } else if(t.status==='approved' && t.exec_state==='blocked'){
      actions = '<span style="font-size:12px;color:var(--ink-3)">已通过；写执行开关关闭（hands.write_execute_enabled=false），仅完成审批闭环。</span>';
    }
    el.innerHTML =
      '<div class="hd">#'+t.id+' '+esc(t.title)+' '+riskBadge(t.risk)+' '+stBadge(t.status)+
        (t.exec_state&&t.exec_state!=='not_run'?' '+stBadge(t.exec_state):'')+
        (t.second_confirm?'<span class="badge st-pending">危险级·需二次确认</span>':'')+'</div>'+
      '<div class="meta">动作 <b>'+esc(t.action)+'</b> · 发起人 '+esc(t.requester_name||t.requester)+'（'+esc(t.dept||'—')+' · '+esc(PAGE_LABEL[t.page]||t.page)+'） · '+esc(t.ts)+
        (t.approver_name?' · 审批人 '+esc(t.approver_name)+' '+esc(t.decided_ts||''):'')+' · 审批范围 '+(t.approver_scope==='dept'?'部门负责人':'公司审批')+'</div>'+
      (t.note?'<div class="meta">审批意见：'+esc(t.note)+'</div>':'')+
      (t.preview?'<pre>【影响面与预案】\n'+esc(t.preview)+'</pre>':'')+
      (t.rollback_plan?'<pre>【回滚预案】\n'+esc(t.rollback_plan)+'</pre>':'')+
      (t.exec_result?'<pre>【执行结果】\n'+esc(t.exec_result)+'</pre>':'')+
      (actions?'<div class="actions">'+actions+'</div>':'');
    box.appendChild(el);
  });
}
async function approveTicket(id, second){
  const note=$('#note_'+id)?$('#note_'+id).value:'';
  try{
    const r=await api('/api/tickets/'+id+'/approve',{method:'POST',body:JSON.stringify({note:note,second:!!second})});
    toast(r.message||'已处理');
    await Promise.all([loadTickets(), loadAudit()]);
  }catch(e){ toast('失败：'+e.message); }
}
async function rejectTicket(id){
  const note=$('#note_'+id)?$('#note_'+id).value:'';
  try{
    const r=await api('/api/tickets/'+id+'/reject',{method:'POST',body:JSON.stringify({note:note})});
    toast(r.message||'已驳回');
    await Promise.all([loadTickets(), loadAudit()]);
  }catch(e){ toast('失败：'+e.message); }
}

/* ---------------- 记忆 ---------------- */
async function loadMemorySide(){
  if(!ME || (ME.scope || '') !== 'all'){ MEM_FILES=[]; repaintPanels(); return; }
  try{
    const r=await api('/api/memory');
    MEM_FILES=r.files||[];
  }catch(e){ MEM_FILES=[]; }
  repaintPanels();
}
async function loadMemory(){
  const r=await api('/api/memory'); const box=$('#memList'); box.innerHTML='';
  (r.files||[]).forEach(f=>{
    const el=document.createElement('div'); el.className='mfile';
    el.innerHTML='<div class="n">'+esc(f.name)+' <span class="badge st-approved">'+esc(f.type)+'</span> <span style="font-size:11px;color:var(--ink-3)">'+esc(f.updated)+' · '+esc(f.bytes)+' B</span></div><div class="d">'+esc(f.title)+(f.desc?' — '+esc(f.desc):'')+'</div>';
    el.onclick=()=>openMem(f.name); box.appendChild(el);
  });
  if(!(r.files||[]).length) box.innerHTML='<div class="empty">记忆目录为空</div>';
}
async function openMem(name){
  try{
    const r=await api('/api/memory?file='+encodeURIComponent(name));
    $('#memView').classList.remove('hidden'); $('#memTitle').textContent=r.name+' · '+r.title;
    $('#memBody').textContent=r.content;
    if(VIEW!=='memory'){ document.querySelector('.subtab[data-view="memory"]').click(); }
  }catch(e){ toast('读取失败：'+e.message); }
}

/* ---------------- 审计 ---------------- */
async function loadAudit(){
  try{
    const r=await api('/api/audit?page='+encodeURIComponent(PAGE)+'&limit=80');
    const box=$('#auditList');
    const rows=r.audit||[];
    if(!rows.length){ box.innerHTML='<div class="empty">暂无审计记录</div>'; return; }
    box.innerHTML = rows.map(a=>'<div class="aud '+(a.ok?'':'bad')+'"><b>'+esc(a.ts)+'</b> · '+esc(a.actor_name||a.actor)+' · '+esc(PAGE_LABEL[a.page]||a.page||'')+' · <span class="ev">'+esc(a.event)+'</span> '+(a.risk?riskBadge(a.risk):'')+(a.ok?'':' <span class="badge st-error">失败</span>')+'<div style="margin-top:2px;word-break:break-word">'+esc((a.detail||'').slice(0,400))+'</div></div>').join('');
  }catch(e){}
}

/* ---------------- 群聊：会话列表 + 长轮询 + 发言 ---------------- */
let GRP_CID='', GRP_LAST=0, GRP_DSEQ=0, GRP_MEM=[], GRP_OWNER=false, GRP_TIMER=null, GRP_BUSY=false, GRP_CONVS=[], GRP_POLLING=false, GRP_EPOCH=0;
function grpConvIcon(c){ return (c.member_count||1)>1 ? '群' : '我'; }
function grpConvLabel(c){ return (c.member_count||1)>1 ? '群聊' : '单聊'; }
async function loadConvs(){
  try{
    const r=await api('/api/conv/list'); GRP_CONVS=r.convs||[];
    renderConvList();
  }catch(e){ $('#grpConvList').innerHTML='<div class="grp-empty">加载失败：'+esc(e.message)+'</div>'; }
}
function renderConvList(){
  const box=$('#grpConvList'); if(!box) return;
  const singles=GRP_CONVS.filter(function(c){return (c.member_count||1)<=1;});
  const groups=GRP_CONVS.filter(function(c){return (c.member_count||1)>1;});
  const split = singles.length && groups.length;
  let h='';
  function item(c){
    return '<div class="grp-item'+(c.id===GRP_CID?' on':'')+'" data-cid="'+esc(c.id)+'">'+
      '<span class="gi">'+grpConvIcon(c)+'</span><span class="gm"><b>'+esc(c.title||'未命名对话')+'</b>'+
      '<small>'+esc(c.last_preview||'（暂无消息）')+'</small></span>'+
      ((c.member_count||1)>1?'<span class="gc">'+(c.member_count||1)+'人</span>':'')+'</div>';
  }
  if(split && groups.length) h+='<div class="grp-head">群聊 · '+groups.length+'</div>'+groups.map(item).join('');
  if(split && singles.length) h+='<div class="grp-head">单聊 · '+singles.length+'</div>'+singles.map(item).join('');
  if(!split) h=GRP_CONVS.map(item).join('');
  if(!GRP_CONVS.length) h='<div class="grp-empty" style="padding:20px 8px">还没有对话。<br>点上方「+ 新建对话」开始。</div>';
  box.innerHTML=h;
  box.querySelectorAll('.grp-item').forEach(function(el){ el.onclick=function(){ openConv(el.dataset.cid); }; });
}
async function newConv(){
  let title='新对话 '+(new Date().toLocaleDateString('zh-CN',{month:'numeric',day:'numeric'}));
  const n=GRP_CONVS.filter(function(c){return (c.title||'').indexOf(title)===0;}).length;
  if(n) title=title+' ('+(n+1)+')';
  try{
    const r=await api('/api/conv/create',{method:'POST',body:JSON.stringify({title:title,members:[]})});
    toast('对话已创建：把同事拉进来就是群聊');
    await loadConvs(); openConv(r.cid);
  }catch(e){ toast('创建失败：'+e.message); }
}
function grpMarkup(content, into){
  const re=/(\[img:([^\]]+)\]|\[file:([^\]|]+)(?:\|([^\]|]*))?(?:\|([^\]]*))?\])/g;
  let last=0,m;
  while((m=re.exec(content))!==null){
    if(m.index>last) into.appendChild(document.createTextNode(content.slice(last,m.index)));
    if(m[2]!==undefined){
      const img=document.createElement('img'); img.src=m[2]; img.className='chat-img'; img.loading='lazy';
      img.onclick=function(){ window.open(this.src,'_blank'); }; into.appendChild(img);
    }else{
      const a=document.createElement('a'); a.className='filecard'; a.href=m[3]; a.target='_blank'; a.rel='noopener';
      a.innerHTML='<span class="fico">'+esc(fileExt(m[4]||'附件'))+'</span><span class="fmeta"><span class="fnm">'+esc(m[4]||'附件')+'</span></span>';
      into.appendChild(a);
    }
    last=re.lastIndex;
  }
  if(last<content.length) into.appendChild(document.createTextNode(content.slice(last)));
}
function grpAddMsg(m){
  const box=$('#grpMsgs'); if(!box) return;
  if(m.id){
    if(box.querySelector('[data-mid="'+m.id+'"]')) return;
  }else{
    const sig=(m.author||'')+'|'+(m.content||'')+'|'+(m.created||'');
    if(Array.from(box.querySelectorAll('.grp-item-msg[data-mid="pending"]'))
       .some(function(x){ return x.dataset.sig===sig; })) return;
  }
  const empty=box.querySelector('.grp-empty'); if(empty) empty.remove();
  const me=(m.author||'').toLowerCase()===(ME.username||'').toLowerCase();
  const ai=m.role==='assistant';
  const el=document.createElement('div'); el.className='grp-item-msg'+(me?' me':'')+(ai?' ai':'');
  if(m.id) el.dataset.mid=String(m.id);
  else { el.dataset.mid='pending'; el.dataset.sig=(m.author||'')+'|'+(m.content||'')+'|'+(m.created||''); }
  const ava=document.createElement('div'); ava.className='ava'; ava.textContent=ai?'A':((m.author_name||m.author||'?').slice(0,1));
  const mb=document.createElement('div'); mb.className='mb';
  const nm=document.createElement('div'); nm.className='mn';
  nm.textContent=(ai?'助手':(m.author_name||m.author||''))+' · '+new Date((m.created||0)*1000).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'})+(m.private_to?' · 仅自己可见':'');
  const bub=document.createElement('div'); bub.className='bub';
  grpMarkup(m.content||'', bub);
  mb.appendChild(nm); mb.appendChild(bub); el.appendChild(ava); el.appendChild(mb); box.appendChild(el);
  box.scrollTop=box.scrollHeight;
}
/* ---------------- 群聊共享页签（群工作区：@助手 把讨论整理成页签/小工具，全群可见） ---------------- */
let GRP_PAGE={rev:0,tabs:[]}, GRP_VIEW_TAB='', GRP_PAGE_LOADING=false;
function grpTabById(id){ return (GRP_PAGE.tabs||[]).filter(function(t){ return t.id===id; })[0]||null; }
function grpBackToList(){
  GRP_EPOCH++; GRP_POLLING=false;
  if(GRP_TIMER){ clearTimeout(GRP_TIMER); GRP_TIMER=null; }
  GRP_CID=''; GRP_VIEW_TAB=''; GRP_PAGE={rev:0,tabs:[]};
  const vg=$('#view-group'); if(vg) vg.classList.remove('grp-open');
  $('#grpCompose').classList.add('hidden'); $('#grpPage').classList.add('hidden'); $('#grpMsgs').classList.remove('hidden');
  grpRenderTabs();
  if($('#grpTitle')) $('#grpTitle').textContent='选择一个对话';
  if($('#grpActors')) $('#grpActors').innerHTML='';
  if($('#grpMsgs')) $('#grpMsgs').innerHTML='<div class="grp-empty">从左侧选择一个对话开始群聊。</div>';
  loadConvs();
}
function grpRenderTabs(){
  const bar=$('#grpTabs'); if(!bar) return;
  if(!GRP_CID){ bar.classList.add('hidden'); bar.innerHTML=''; return; }
  bar.classList.remove('hidden');
  const tabs=GRP_PAGE.tabs||[];
  let h='<button type="button" class="gtab'+(!GRP_VIEW_TAB?' on':'')+'" data-tab="">聊天</button>';
  tabs.forEach(function(t){ h+='<button type="button" class="gtab'+(GRP_VIEW_TAB===t.id?' on':'')+'" data-tab="'+esc(t.id)+'" title="'+esc(t.title)+'">'+esc(t.title)+'</button>'; });
  if(!tabs.length) h+='<span class="gthint">@助手 可把讨论整理成页签或做成群小工具</span>';
  bar.innerHTML=h;
  bar.querySelectorAll('.gtab').forEach(function(b){ b.onclick=function(){ grpSwitchTab(b.dataset.tab||''); }; });
}
function grpSwitchTab(id){
  GRP_VIEW_TAB=id||'';
  const msgs=$('#grpMsgs'), comp=$('#grpCompose'), page=$('#grpPage');
  if(GRP_VIEW_TAB){
    if(msgs) msgs.classList.add('hidden');
    if(comp) comp.classList.add('hidden');
    if(page) page.classList.remove('hidden');
    grpRenderPage();
  }else{
    if(page) page.classList.add('hidden');
    if(msgs) msgs.classList.remove('hidden');
    if(comp && GRP_CID) comp.classList.remove('hidden');
    if(msgs) msgs.scrollTop=msgs.scrollHeight;
  }
  grpRenderTabs();
}
async function grpLoadPage(force){
  if(!GRP_CID) return;
  if(GRP_PAGE_LOADING && !force) return;
  const cid=GRP_CID; GRP_PAGE_LOADING=true;
  try{
    const r=await api('/api/conv/page?cid='+encodeURIComponent(cid));
    if(cid!==GRP_CID || !r.ok) return;
    GRP_PAGE={rev:r.rev||0, tabs:r.tabs||[]};
    if(GRP_VIEW_TAB && !grpTabById(GRP_VIEW_TAB)) GRP_VIEW_TAB='';
    grpRenderTabs();
    if(GRP_VIEW_TAB) grpRenderPage();
  }catch(e){}
  finally{ GRP_PAGE_LOADING=false; }
}
function grpFmtNum(v){
  if(v==null || !isFinite(v)) return '—';
  const neg=v<0; const n=Math.round(Math.abs(v)*10000)/10000;
  const p=String(n).split('.');
  p[0]=p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return (neg?'-':'')+p.join('.');
}
/* 安全公式求值：只支持 + - * / % ( )、数字、变量、round/min/max/abs/ceil/floor（不用 eval） */
function grpCalc(expr, vars){
  const s=String(expr||''); let i=0;
  function ws(){ while(i<s.length && /\s/.test(s[i])) i++; }
  function primary(){
    ws(); const c=s[i];
    if(c==='('){ i++; const v=exprFn(); ws(); if(s[i]!==')') throw new Error('缺少右括号'); i++; return v; }
    if(c==='-'||c==='+'){ i++; const v=primary(); return c==='-'?-v:v; }
    let m=/^\d+(\.\d+)?/.exec(s.slice(i));
    if(m){ i+=m[0].length; return parseFloat(m[0]); }
    m=/^[A-Za-z_][A-Za-z0-9_]*/.exec(s.slice(i));
    if(m){
      i+=m[0].length; const id=m[0]; ws();
      if(s[i]==='('){ i++; const args=[]; ws(); if(s[i]!==')'){ for(;;){ args.push(exprFn()); ws(); if(s[i]===','){ i++; continue; } break; } } if(s[i]!==')') throw new Error('缺少右括号'); i++;
        const fns={round:function(x,d){ const p=Math.pow(10, d||0); return Math.round(x*p)/p; }, min:Math.min, max:Math.max, abs:Math.abs, ceil:Math.ceil, floor:Math.floor};
        const f=fns[id.toLowerCase()]; if(!f) throw new Error('不支持的函数 '+id); return f.apply(null, args); }
      if(!Object.prototype.hasOwnProperty.call(vars,id)) throw new Error('未知变量 '+id);
      const v=Number(vars[id]); return isFinite(v)?v:0;
    }
    throw new Error('无法解析');
  }
  function term(){ let v=primary(); for(;;){ ws(); const c=s[i]; if(c==='*'||c==='/'||c==='%'){ i++; const r=primary(); v = c==='*'? v*r : (c==='/'? (r===0?0:v/r) : (r===0?0:v%r)); } else return v; } }
  function exprFn(){ let v=term(); for(;;){ ws(); const c=s[i]; if(c==='+'||c==='-'){ i++; const r=term(); v = c==='+'? v+r : v-r; } else return v; } }
  ws(); if(!s.trim()) return null;
  const v=exprFn(); ws(); if(i<s.length) throw new Error('公式有多余字符');
  return v;
}
function grpWidgetHtml(w){
  const type=w.type, title=esc(w.title||'');
  const tl={note:'说明',kpi:'指标',table:'表格',list:'清单',links:'链接',form:'小工具',iframe:'内嵌页',app:'自研工具'}[type]||type;
  let inner='';
  if(type==='note'){
    inner='<div class="gpw-text">'+esc(w.text||'')+'</div>';
  }else if(type==='kpi'){
    const its=w.items||[];
    inner='<div class="gpw-kpis">'+(its.length?its.map(function(it){ return '<div class="kpi"><span class="kl">'+esc(it.label||'')+'</span><b class="kv">'+esc(it.value||'—')+(it.unit?'<small>'+esc(it.unit)+'</small>':'')+'</b>'+(it.trend?'<span class="kt">'+esc(it.trend)+'</span>':'')+'</div>'; }).join(''):'<span class="gpw-text">（暂无指标）</span>')+'</div>';
  }else if(type==='table'){
    const cols=w.cols||[], rows=w.rows||[];
    if(!cols.length && !rows.length){ inner='<span class="gpw-text">（空表）</span>'; }
    else{
      let h='<div class="gp-tablewrap"><table class="gp-table">';
      if(cols.length) h+='<thead><tr>'+cols.map(function(c){ return '<th>'+esc(c)+'</th>'; }).join('')+'</tr></thead>';
      h+='<tbody>'+rows.map(function(r){ return '<tr>'+cols.map(function(_,k){ return '<td>'+esc(r[k]||'')+'</td>'; }).join('')+'</tr>'; }).join('')+'</tbody></table></div>';
      inner=h;
    }
  }else if(type==='list'){
    const its=w.items||[];
    inner=its.length?'<ul class="gp-list">'+its.map(function(it){ return '<li class="'+(it.done?'done':'')+'"><span class="chk">'+(it.done?'✓':'')+'</span><span class="lb">'+esc(it.label||'')+'</span>'+(it.value?'<span class="val">'+esc(it.value)+'</span>':'')+'</li>'; }).join('')+'</ul>':'<span class="gpw-text">（暂无条目）</span>';
  }else if(type==='links'){
    const its=w.items||[];
    inner=its.length?'<div class="gp-links">'+its.map(function(it){ const u=String(it.url||''); const ok=/^(https?:\/\/|\/)/i.test(u); return ok?('<a href="'+esc(u)+'" target="_blank" rel="noopener">'+esc(it.label||u)+(it.desc?'<small>'+esc(it.desc)+'</small>':'')+'</a>'):('<span class="gpw-text">'+esc(it.label||'')+'（链接不合法）</span>'); }).join('')+'</div>':'<span class="gpw-text">（暂无链接）</span>';
  }else if(type==='iframe'){
    const u=String(w.url||''), ok=/^(https?:\/\/|\/)/i.test(u);
    const hh=(w.full&&(!w.height||w.height<400))?'calc(100vh - 190px)':((w.height||600)+'px');
    inner=ok?('<iframe src="'+esc(u)+'" style="width:100%;height:'+hh+';border:0;border-radius:8px;background:#fff" loading="lazy" sandbox="allow-scripts allow-same-origin allow-forms allow-popups"></iframe>'):'<span class="gpw-text">（未设置URL）</span>';
  }else if(type==='form'){
    const flds=w.fields||[];
    let h=(w.desc?'<div class="gp-desc">'+esc(w.desc)+'</div>':'');
    h+='<div class="gpw-formbox" data-wid="'+esc(w.id)+'" data-formula="'+esc(w.formula||'')+'">';
    flds.forEach(function(f){ h+='<label class="gpf"><span>'+esc(f.label||f.key)+(f.unit?'（'+esc(f.unit)+'）':'')+'</span><input type="text" inputmode="decimal" data-k="'+esc(f.key)+'" value="'+esc(f.default||'')+'"></label>'; });
    h+='<div class="gp-res"><span>'+esc(w.result_label||'结果')+'</span><b data-res>—</b><span>'+esc(w.result_unit||'')+'</span></div><div class="gp-err" data-err></div></div>';
    inner=h;
  }
  if(type==='app'){
    const u=String(w.src||'');
    const ok=/^\/grpapp\/[A-Za-z0-9_-]+$/.test(u);
    inner=ok?('<iframe class="gp-appframe" src="'+esc(u)+'" style="height:calc(100vh - 150px);min-height:'+(w.height||720)+'px" loading="lazy"></iframe>'):'<span class="gpw-text">（未设置工具页）</span>';
    return '<div class="gpw gpw-app gpw-full">'+inner+'</div>';
  }
  return '<div class="gpw gpw-'+esc(type)+(w.full?' gpw-full':'')+'"><div class="gpw-h"><b>'+title+'</b><span class="gpw-t">'+esc(tl)+'</span></div>'+inner+'</div>';
}
function grpInitForms(root){
  root.querySelectorAll('.gpw-formbox').forEach(function(box){
    const inputs=Array.prototype.slice.call(box.querySelectorAll('input[data-k]'));
    const res=box.querySelector('[data-res]'), err=box.querySelector('[data-err]');
    const formula=box.dataset.formula||'';
    function run(){
      const vars={}; inputs.forEach(function(inp){ const v=parseFloat(inp.value); vars[inp.dataset.k]=isFinite(v)?v:0; });
      try{ const v=grpCalc(formula, vars); if(res) res.textContent=grpFmtNum(v); if(err) err.textContent=''; }
      catch(e){ if(res) res.textContent='—'; if(err) err.textContent='公式有误：'+((e&&e.message)||e); }
    }
    inputs.forEach(function(inp){ inp.addEventListener('input', run); });
    run();
  });
}
function grpRenderPage(){
  const box=$('#grpPage'); if(!box) return;
  const t=grpTabById(GRP_VIEW_TAB);
  if(!t){ box.innerHTML='<div class="gp-empty">这个页签不存在或已被删除。</div>'; return; }
  const meta=(t.updated_ts?('更新于 '+esc(t.updated_ts)+(t.updated_name?(' · '+esc(t.updated_name)):'')):'');
  let body='';
  if(t.kind==='doc'){
    const md=String(t.md||'');
    body='<div class="gp-doc">'+(md.trim()?mdLite(md):'<div class="gp-empty">这个页签还没有内容。在群里 @助手 说「把刚才讨论的整理到这里」，它就会写进来。</div>')+'</div>';
  }else{
    const ws=t.widgets||[];
    body=ws.length?'<div class="gp-grid">'+ws.map(grpWidgetHtml).join('')+'</div>'
      :'<div class="gp-empty">这个工具页签还没有组件。<br>在群里 @助手 说「加一个计算器 / 指标卡 / 表格 / 清单」，它会直接建在这个页签里。</div>';
  }
  box.innerHTML='<div class="gp-head"><span class="gp-kind">'+(t.kind==='doc'?'讨论文档':'群工具看板')+'</span><h3>'+esc(t.title)+'</h3><span class="gp-meta">'+meta+'</span></div>'+body;
  if(t.kind!=='doc') grpInitForms(box);
}
async function openConv(cid){
  if(!cid) return;
  GRP_CID=cid; GRP_LAST=0; GRP_DSEQ=0;
  GRP_EPOCH++; GRP_POLLING=false;
  if(GRP_TIMER){ clearTimeout(GRP_TIMER); GRP_TIMER=null; }
  GRP_VIEW_TAB=''; GRP_PAGE={rev:0,tabs:[]};
  const _vg=$('#view-group'); if(_vg) _vg.classList.add('grp-open');
  const box=$('#grpMsgs'); box.innerHTML='<div class="grp-empty">加载消息…</div>';
  $('#grpPage').classList.add('hidden'); box.classList.remove('hidden');
  $('#grpCompose').classList.remove('hidden');
  grpRenderTabs();
  renderConvList();
  grpLoadPage(true);
  try{
    const r=await api('/api/conv/msgs?cid='+encodeURIComponent(cid)+'&after=0&wait=0');
    const c=GRP_CONVS.find(function(x){return x.id===cid;});
    $('#grpTitle').textContent=(c&&c.title)||'对话';
    GRP_OWNER=!!r.is_owner; GRP_MEM=r.members||[];
    renderGrpActors();
    box.innerHTML='';
    (r.msgs||[]).forEach(function(m){ GRP_LAST=Math.max(GRP_LAST,m.id||0); grpAddMsg(m); });
    if(!(r.msgs||[]).length) box.innerHTML='<div class="grp-empty">还没有消息。说点什么吧。<br>把同事拉进来后，助手会自己找时机参与讨论。</div>';
  }catch(e){ box.innerHTML='<div class="grp-empty">打开失败：'+esc(e.message)+'</div>'; return; }
  grpPoll();
}
function renderGrpActors(){
  const box=$('#grpActors'); if(!box) return;
  const mem=(GRP_MEM||[]).map(function(m){ return esc(m.name||m.username)+(m.online?'<span class="dot"></span>':''); }).join(' · ');
  let h='<span class="gmem">'+mem+'</span>';
  h+='<button class="ghost mini" id="grpAddBtn">+ 加人</button>';
  if(GRP_OWNER) h+='<button class="ghost mini" id="grpDelBtn">删除</button>';
  box.innerHTML=h;
  const ab=$('#grpAddBtn'); if(ab) ab.onclick=openPick;
  const db=$('#grpDelBtn'); if(db) db.onclick=delConv;
}
async function grpPoll(){
  const cid=GRP_CID, ep=GRP_EPOCH;
  if(!cid || VIEW!=='group' || GRP_POLLING) return;
  GRP_POLLING=true;
  try{
    const r=await api('/api/conv/msgs?cid='+encodeURIComponent(cid)+'&after='+GRP_LAST+'&wait=1&dseq='+GRP_DSEQ);
    if(ep!==GRP_EPOCH || cid!==GRP_CID || VIEW!=='group') return;
    (r.msgs||[]).forEach(function(m){ if(m.id>GRP_LAST){ GRP_LAST=m.id; grpAddMsg(m); } });
    GRP_MEM=r.members||[]; GRP_OWNER=!!r.is_owner; renderGrpActors();
    if((r.page_rev||0)!==(GRP_PAGE.rev||0)) grpLoadPage();
    const t=$('#grpMsgs').querySelector('.grp-typing');
    if(r.typing){ if(t) t.textContent='助手正在想…'; else { const d=document.createElement('div'); d.className='grp-typing'; d.textContent='助手正在想…'; $('#grpMsgs').appendChild(d); } }
    else if(t) t.remove();
    if(r.draft && r.draft.seq!==GRP_DSEQ) GRP_DSEQ=r.draft.seq;
  }catch(e){}
  finally{ if(ep===GRP_EPOCH) GRP_POLLING=false; }
  if(ep===GRP_EPOCH && GRP_CID && VIEW==='group') GRP_TIMER=setTimeout(grpPoll, 250);
}
async function sendGrp(){
  if(GRP_BUSY || !GRP_CID) return;
  const inp=$('#grpInp'); const text=inp.value.trim();
  if(!text){ toast('请输入内容'); return; }
  inp.value=''; const priv=$('#grpPriv')?$('#grpPriv').checked:false;
  GRP_BUSY=true;
  const atAi=/@(助手|AI|ai|小太)/.test(text);
  try{
    if(atAi){
      // 群里点名：走完整有界自主循环（能查能改），SSE 流式展示；结果也落进群消息
      // ghost removed: loadConvs will fetch from server
      const resp=await fetch('/api/chat',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({cid:GRP_CID,page:PAGE,message:text})});
      if(!resp.ok){ let m='请求失败'; try{m=(await resp.json()).message||m;}catch(e){} throw new Error(m); }
      const reader=resp.body.getReader(), dec=new TextDecoder(); let buf='';
      while(true){
        const {value,done}=await reader.read(); if(done) break;
        buf+=dec.decode(value,{stream:true}); let idx;
        while((idx=buf.indexOf('\n\n'))>=0){ const chunk=buf.slice(0,idx); buf=buf.slice(idx+2); parseSSE(chunk,function(){}); }
      }
      await loadConvs();
    }else{
      const r=await api('/api/conv/say',{method:'POST',body:JSON.stringify({cid:GRP_CID,text:text,private:priv})});
      await loadConvs();
    }
    grpLoadPage(true);
  }catch(e){ toast('发送失败：'+e.message); }
  GRP_BUSY=false;
  if(!IS_TOUCH) inp.focus();
}
function openPick(){
  const mask=document.createElement('div'); mask.className='pickmask';
  mask.innerHTML='<div class="pickbox"><h3>拉人进对话 <small style="font-size:11px;color:var(--ink-3);font-weight:400">（拉进来后就是群聊，新成员能看到之前的全部消息）</small></h3>'+
    '<div class="psearch"><input id="pickQ" placeholder="搜姓名 / 账号 / 部门"></div>'+
    '<div class="plist" id="pickList"></div>'+
    '<div class="pfoot"><button class="ghost" id="pickCancel">取消</button><button class="btn btn-ok" id="pickOk">拉入选中</button></div></div>';
  document.body.appendChild(mask);
  const picked={};
  async function search(){
    const q=$('#pickQ').value.trim();
    try{
      const r=await api('/api/people?q='+encodeURIComponent(q));
      const have={}; (GRP_MEM||[]).forEach(function(m){ have[(m.username||'').toLowerCase()]=1; });
      const list=(r.people||[]).filter(function(p){ return !have[(p.username||'').toLowerCase()]; });
      $('#pickList').innerHTML=list.length?list.map(function(p){
        return '<label class="prow"><input type="checkbox" data-u="'+esc(p.username)+'" data-n="'+esc(p.name)+'" data-d="'+esc(p.dept)+'">'+
          '<span class="pn">'+esc(p.name)+' <small style="color:var(--ink-3)">@'+esc(p.username)+'</small></span><span class="pd">'+esc(p.dept)+'</span></label>';
      }).join(''):'<div class="grp-empty">没有可加入的人'+(q?'（换个关键词）':'')+'</div>';
      $('#pickList').querySelectorAll('input[type=checkbox]').forEach(function(cb){
        cb.onchange=function(){ if(cb.checked) picked[cb.dataset.u]={username:cb.dataset.u,name:cb.dataset.n,dept:cb.dataset.d}; else delete picked[cb.dataset.u]; };
      });
    }catch(e){ $('#pickList').innerHTML='<div class="grp-empty">搜索失败：'+esc(e.message)+'</div>'; }
  }
  $('#pickQ').oninput=search; search();
  $('#pickCancel').onclick=function(){ mask.remove(); };
  $('#pickOk').onclick=async function(){
    const ms=Object.keys(picked).map(function(k){return picked[k];});
    if(!ms.length){ toast('先选中要拉入的人'); return; }
    try{
      const r=await api('/api/conv/add',{method:'POST',body:JSON.stringify({cid:GRP_CID,members:ms})});
      GRP_MEM=r.members||[]; mask.remove(); toast('已拉入 '+r.added.length+' 人');
      await loadConvs(); renderGrpActors();
    }catch(e){ toast('加人失败：'+e.message); }
  };
}
async function delConv(){
  if(!GRP_CID) return;
  const ok=window.confirm('确定删除这个对话？对话内的所有消息会被清除，不可恢复。');
  if(!ok) return;
  try{
    await api('/api/conv/remove',{method:'POST',body:JSON.stringify({cid:GRP_CID,action:'delete'})});
    GRP_EPOCH++; GRP_POLLING=false;
    if(GRP_TIMER){ clearTimeout(GRP_TIMER); GRP_TIMER=null; }
    GRP_CID=''; GRP_VIEW_TAB=''; GRP_PAGE={rev:0,tabs:[]}; grpRenderTabs();
    $('#grpPage').classList.add('hidden'); $('#grpMsgs').classList.remove('hidden');
    $('#grpCompose').classList.add('hidden');
    $('#grpMsgs').innerHTML='<div class="grp-empty">对话已删除。</div>'; $('#grpTitle').textContent='选择一个对话'; $('#grpActors').innerHTML='';
    await loadConvs(); toast('已删除');
  }catch(e){ toast('删除失败：'+e.message); }
}
document.getElementById('grpNewBtn').addEventListener('click', newConv);
document.getElementById('grpBackBtn').addEventListener('click', grpBackToList);
document.getElementById('grpSendBtn').addEventListener('click', sendGrp);
document.getElementById('grpInp').addEventListener('keydown', function(e){ if(e.key==='Enter' && !e.shiftKey && !IS_TOUCH){ e.preventDefault(); sendGrp(); } });

/* ---------------- 非对话页面的 AI 浮窗（可拖动 / 可放大 / 框选页面元素） ---------------- */
(function(){
  const FAB='#fabBtn', WIN='#fabWin', MSG='#fabMsgs', INP='#fabInp', SEND='#fabSendBtn',
        HD='#fabHd', CROSS='#fabCross', SEL='#fabSel', HINT='#fabHint',
        PICKB='#fabPickBtn';
  const STATE={open:false, picking:false, drag:null, sel:null, busy:false, big:false, x:null, y:null};
  const $f=(s)=>document.querySelector(s);

  function fabSync(){
    const btn=$f(FAB), win=$f(WIN);
    if(!btn||!win) return;
    const show = (typeof VIEW!=='undefined') && VIEW!=='chat';
    btn.classList.toggle('show', !!(show && ME && WIN_VISIBLE()));
    if(!show) { win.classList.remove('show'); STATE.open=false; }
  }
  function WIN_VISIBLE(){ return !!(document.querySelector('#appView') && !document.querySelector('#appView').classList.contains('hidden')); }

  function openWin(){
    $f(WIN).classList.add('show'); STATE.open=true;
    $f(FAB).classList.remove('show');
    setTimeout(()=>{ try{$f(INP).focus();}catch(e){} },60);
  }
  function closeWin(){
    $f(WIN).classList.remove('show'); STATE.open=false; fabSync();
  }
  function addFabMsg(role, text, cls){
    const box=$f(MSG); if(!box) return null;
    const d=document.createElement('div'); d.className='fm '+(cls||(role==='user'?'u':'a'));
    d.textContent=text; box.appendChild(d); box.scrollTop=box.scrollHeight; return d;
  }

  /* ---- 拖动（鼠标 + 触屏） ---- */
  function bindDrag(el){
    let st=null;
    function down(e){
      if(e.target && e.target.tagName==='BUTTON') return;
      if(e.touches && e.touches.length) e = e.touches[0];
      const r=$f(WIN).getBoundingClientRect();
      st={dx:e.clientX-r.left, dy:e.clientY-r.top};
      document.addEventListener('mousemove',move); document.addEventListener('mouseup',up,{once:true});
      document.addEventListener('touchmove',move,{passive:false}); document.addEventListener('touchend',up,{once:true});
      e.preventDefault && e.preventDefault();
    }
    function move(e){
      if(!st) return; if(e.touches && e.touches.length) e=e.touches[0];
      const w=$f(WIN), vw=window.innerWidth, vh=window.innerHeight;
      let left=e.clientX-st.dx, top=e.clientY-st.dy;
      left=Math.max(4, Math.min(left, vw-w.offsetWidth-4));
      top=Math.max(4, Math.min(top, vh-w.offsetHeight-4));
      w.style.left=left+'px'; w.style.top=top+'px'; w.style.right='auto'; w.style.bottom='auto';
      STATE.x=left; STATE.y=top;
      e.preventDefault && e.preventDefault();
    }
    function up(){ st=null; document.removeEventListener('mousemove',move); document.removeEventListener('touchmove',move); }
    el.addEventListener('mousedown',down); el.addEventListener('touchstart',down,{passive:false});
  }

  /* ---- 框选页面元素 ---- */
  function startPick(){
    if(STATE.picking) return;
    STATE.picking=true;
    $f(CROSS).classList.add('on'); $f(SEL).classList.remove('on');
    $f(PICKB).classList.add('on');
    $f(HINT).textContent='在页面上按住拖动，框选你要说的位置（按 Esc 取消）'; $f(HINT).classList.add('on');
    document.addEventListener('keydown', escPick);
  }
  function escPick(e){ if(e.key==='Escape'){ endPick(); } }
  function endPick(){
    STATE.picking=false;
    $f(CROSS).classList.remove('on'); $f(SEL).classList.remove('on');
    $f(PICKB).classList.remove('on'); $f(HINT).classList.remove('on');
    document.removeEventListener('keydown', escPick);
  }
  function elPath(el){
    // 生成一个简短可读的选择器路径（供 AI 定位）
    const parts=[];
    let e=el, n=0;
    while(e && e!==document.body && n<6){
      let s=e.tagName.toLowerCase();
      if(e.id) s+='#'+e.id;
      else if(e.className && typeof e.className==='string') s+='.'+e.className.trim().split(/\s+/)[0];
      parts.unshift(s); e=e.parentElement; n++;
    }
    return parts.join(' > ');
  }
  function descRect(r){
    return Math.round(r.left)+','+Math.round(r.top)+' '+Math.round(r.width)+'x'+Math.round(r.height);
  }
  function describeEl(el, r){
    if(!el) return '（未取到元素）';
    const txt=(el.textContent||'').replace(/\s+/g,' ').trim().slice(0,80);
    return '元素 ' + elPath(el) + '（' + el.tagName.toLowerCase()
      + (el.id?' #'+el.id:'') + (el.className && typeof el.className==='string' ? '.'+String(el.className).trim().split(/\s+/).join('.') : '')
      + '；位置 '+descRect(r) + (txt?('；文本「'+txt+'」'):'') + '）';
  }

  function bindPick(){
    const cross=$f(CROSS), sel=$f(SEL);
    let start=null;
    function pt(e){ if(e.touches && e.touches.length) e=e.touches[0]; return {x:e.clientX, y:e.clientY}; }
    function down(e){
      if(!STATE.picking) return;
      const p=pt(e); start=p;
      $f(SEL).classList.add('on');
      e.preventDefault && e.preventDefault();
      document.addEventListener('mousemove',move); document.addEventListener('mouseup',up,{once:true});
      document.addEventListener('touchmove',move,{passive:false}); document.addEventListener('touchend',up,{once:true});
    }
    function move(e){
      if(!start) return; const p=pt(e);
      const x=Math.min(start.x,p.x), y=Math.min(start.y,p.y);
      const w=Math.abs(p.x-start.x), h=Math.abs(p.y-start.y);
      sel.style.left=x+'px'; sel.style.top=y+'px'; sel.style.width=w+'px'; sel.style.height=h+'px';
      e.preventDefault && e.preventDefault();
    }
    function up(e){
      if(!start) return;
      const p=pt(e); const x=Math.min(start.x,p.x), y=Math.min(start.y,p.y);
      const w=Math.abs(p.x-start.x), h=Math.abs(p.y-start.y);
      const cx=x+w/2, cy=y+h/2;
      start=null;
      document.removeEventListener('mousemove',move); document.removeEventListener('touchmove',move);
      if(w<8 || h<8){ endPick(); return; }  // 太小当误触
      // 取框选中心的最上层元素——先临时隐藏遮罩层（否则点到的是遮罩自己）
      let el=null;
      const crossEl=$f(CROSS), selEl=$f(SEL);
      const cOn=crossEl.classList.contains('on'), sOn=selEl.classList.contains('on');
      try{ crossEl.classList.remove('on'); selEl.classList.remove('on'); }catch(e){}
      try{ el=document.elementFromPoint(cx,cy); }catch(e){}
      try{ if(cOn) crossEl.classList.add('on'); if(sOn) selEl.classList.add('on'); }catch(e){}
      STATE.sel={el:el, rect:{left:x,top:y,width:w,height:h}, desc:describeEl(el,{left:x,top:y,width:w,height:h})};
      endPick();
      // 把框选结果作为引用块显示在浮窗里
      const ref=addFabMsg('user','🎯 已框选：'+STATE.sel.desc,'ref');
      if(ref) ref.title='点输入框继续补充说明；发送时会把这段引用一起带给 AI';
      try{ $f(INP).focus(); }catch(e){}
      // 高亮一下选中的元素（提示，不影响操作）
      try{ if(el && el.style){ const prev=el.style.outline; el.style.outline='2px solid #e0b76a';
            setTimeout(()=>{ try{ el.style.outline=prev; }catch(e){} }, 1500); } }catch(e){}
    }
    cross.addEventListener('mousedown',down); cross.addEventListener('touchstart',down,{passive:false});
  }

  /* ---- 发送到同一个 AI（/api/chat，带 page） ---- */
  async function fabSend(){
    if(STATE.busy) return;
    const inp=$f(INP); if(!inp) return;
    const text=(inp.value||'').trim();
    const sel=STATE.sel;
    if(!text && !sel){ toast('说点什么，或先点「框选」圈一个位置'); return; }
    const parts=[];
    if(sel && sel.desc) parts.push('[选中的页面元素：'+sel.desc+']');
    if(text) parts.push(text);
    const message=parts.join('\n');
    inp.value=''; inp.style.height='';
    STATE.sel=null;
    addFabMsg('user', message, 'u');
    const bot=addFabMsg('assistant','正在看…','a');
    STATE.busy=true;
    try{
      const resp=await fetch('/api/chat',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({page:PAGE,view:(typeof VIEW!=='undefined'?VIEW:'chat'),message:message})});
      if(resp.status===401){ showLogin(); throw new Error('登录已过期'); }
      if(!resp.ok || !resp.body){ let m='请求失败'; try{m=(await resp.json()).message||m;}catch(e){} throw new Error(m); }
      const reader=resp.body.getReader(); const dec=new TextDecoder(); let buf=''; let answer='';
      while(true){
        const {value,done}=await reader.read(); if(done) break;
        buf+=dec.decode(value,{stream:true});
        let idx;
        while((idx=buf.indexOf('\n\n'))>=0){
          const chunk=buf.slice(0,idx); buf=buf.slice(idx+2);
          parseSSE(chunk,(ev,data)=>{
            if(ev==='done'){ answer=data.answer||data.judgement||''; }
            else if(ev==='error'){ bot.textContent='⚠ '+(data.message||'出错'); }
          });
        }
      }
      if(bot){ bot.innerHTML = answer ? mdLite(answer) : '（本轮无结果）'; }
    }catch(err){
      if(bot) bot.textContent='⚠ '+(err.message||'出错了');
    }
    STATE.busy=false;
    try{ $f(MSG).scrollTop=$f(MSG).scrollHeight; }catch(e){}
  }

  /* ---- 绑定 ---- */
  function initFab(){
    const btn=$f(FAB); if(!btn) return;
    btn.addEventListener('click', openWin);
    $f('#fabCloseBtn').addEventListener('click', closeWin);
    $f('#fabBigBtn').addEventListener('click', ()=>{
      const w=$f(WIN); w.classList.toggle('small');
    });
    $f(PICKB).addEventListener('click', ()=>{ if(STATE.picking) endPick(); else startPick(); });
    $f(SEND).addEventListener('click', fabSend);
    $f(INP).addEventListener('keydown', (e)=>{ if(e.key==='Enter' && !e.shiftKey && !IS_TOUCH){ e.preventDefault(); fabSend(); } });
    $f(INP).addEventListener('input', ()=>{ const t=$f(INP); t.style.height='auto'; t.style.height=Math.min(t.scrollHeight,90)+'px'; });
    bindDrag($f(HD)); bindPick();
    bindDrag(document.querySelector('#fabHd'));
    // 视图切换时更新显隐：用 setInterval 轻量轮询 VIEW（避免改动所有切换点）
    let lastView=null;
    setInterval(()=>{ if(lastView!==VIEW){ lastView=VIEW; fabSync(); } }, 400);
    fabSync();
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', initFab);
  else initFab();
})();

/* ---------------- 同账号 PC 在线检测（手机/PC 通用） ---------------- */
(function(){
  function devId(){ try{ var id=localStorage.getItem('aoa_dev_id'); if(!id){ id='d_'+Math.random().toString(36).slice(2,10); localStorage.setItem('aoa_dev_id',id);} return id; }catch(e){ return 'd_anon'; } }
  function kind(){ return (/Mobi|Android|iPhone|iPad|MicroMessenger|HarmonyOS/i.test(navigator.userAgent)||window.innerWidth<760) ? 'mobile' : 'pc'; }
  function paint(d){
    var el=document.getElementById('pcChip'); if(!el) return;
    // PC 远程协助不是默认能力：要用的人自己开（features.pc_link=true）；没开就完全不出现，不显示「可远程协助」
    var ON = !!(ME && ME.features && ME.features.pc_link);
    var ab=document.getElementById('pcAuthBtn');
    if(!ON){ el.style.display='none'; if(ab) ab.style.display='none'; return; }
    if(!d||!d.ok){ el.style.display='none'; return; }
    el.style.display='';
    if(ab) ab.style.display='';
    if(d.pc_online){ el.textContent='PC 在线'; el.style.background='#eaf6f0'; el.style.color='#237a4b'; el.style.borderColor='#c9e6d8'; }
    else { el.textContent='PC 未登录'; el.style.background='#f5f5f5'; el.style.color='#999'; el.style.borderColor='#e6e6e6'; }
  }
  function ping(){
    var av=document.getElementById('appView');
    if(!av || av.classList.contains('hidden')) return;
    fetch('/api/presence/ping',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({device_id:devId(),kind:kind()})}).then(function(r){return r.json();}).then(paint).catch(function(){});
  }
  setInterval(ping, 20000);
  setTimeout(ping, 1200);

  /* ---- 「我的电脑」授权面板：员工本人决定允许 ABB 在自己电脑上做哪些操作、动哪些目录 ---- */
  var LABELS={list_dir:'查看文件夹列表',read_file:'读取文件',replace_text:'替换文件内容',write_file:'写入/覆盖文件',create_file:'新建文件'};
  var state=null, ACTS=['list_dir','read_file'], READS=['list_dir','read_file'];
  function esc(x){ return String(x==null?'':x).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];}); }
  function ensureMask(){
    if(document.getElementById('pcAuthMask')) return;
    var m=document.createElement('div'); m.id='pcAuthMask'; m.className='hidden';
    m.style.cssText='position:fixed;inset:0;background:rgba(15,23,42,.35);z-index:9999;display:flex;align-items:center;justify-content:center;padding:12px;';
    m.innerHTML='<div style="background:var(--white);border-radius:14px;width:min(580px,96vw);max-height:88vh;overflow:auto;padding:18px 20px;box-shadow:0 12px 40px rgba(0,0,0,.18);font-size:13px;color:var(--ink);">'
      +'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;"><b style="font-size:15px;">我的电脑</b><button class="ghost" id="pcAuthClose">关闭</button></div>'
      +'<div style="color:#6b7280;line-height:1.65;margin-bottom:10px;">这是你自己的办公电脑，授权由你决定：勾选允许 ABB 做的操作、把要操作的文件夹加进来；保存后几秒内生效，随时可以改。授权只对你本人账号有效。</div>'
      +'<div id="pcAuthBody" style="line-height:1.6;">加载中…</div></div>';
    document.body.appendChild(m);
    m.addEventListener('click',function(e){ if(e.target===m) closeAuth(); });
    var c=document.getElementById('pcAuthClose'); if(c) c.addEventListener('click',closeAuth);
  }
  function closeAuth(){ var m=document.getElementById('pcAuthMask'); if(m) m.classList.add('hidden'); }
  function openAuth(){ ensureMask(); var m=document.getElementById('pcAuthMask'); m.classList.remove('hidden'); loadAuth(); }
  function loadAuth(){
    var b=document.getElementById('pcAuthBody'); if(b) b.textContent='加载中…';
    fetch('/api/pc/agents',{credentials:'same-origin'}).then(function(r){return r.json();}).then(function(d){
      if(!d||!d.ok){ if(b) b.textContent='加载失败'; return; }
      state=d.agents||[]; ACTS=d.actions||ACTS; READS=d.read_actions||READS; renderAuth();
    }).catch(function(){ if(b) b.textContent='加载失败（网络）'; });
  }
  function renderAuth(){
    var b=document.getElementById('pcAuthBody'); if(!b) return;
    if(!state||!state.length){ b.innerHTML='<div style="color:#6b7280;">这个账号还没有配对的电脑。在办公电脑上运行 ABB PC 助手并用配对码配对后，这里就能设置授权。</div>'; return; }
    var h='';
    state.forEach(function(a,ai){
      var pm=a.perm||{}; var acts=pm.actions||[]; var roots=pm.roots||[];
      h+='<div style="border:1px solid #e5e7eb;border-radius:10px;padding:12px 14px;margin-bottom:10px;" data-ai="'+ai+'">';
      h+='<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;"><b>'+esc(a.name)+'</b>'
        +'<span style="font-size:11px;padding:1px 8px;border-radius:10px;'+(a.online?'background:#eaf6f0;color:#237a4b;':'background:#f3f4f6;color:#6b7280;')+'">'+(a.online?'在线':'离线')+'</span>'
        +'<span style="color:#9ca3af;font-size:11px;">最后在线 '+(esc(a.last_seen)||'—')+'</span></div>';
      h+='<div style="font-weight:600;margin:6px 0 4px;">允许 ABB 做的操作</div><div style="display:flex;flex-wrap:wrap;gap:6px 16px;">';
      ACTS.forEach(function(k){
        var isw=READS.indexOf(k)<0;
        h+='<label style="display:flex;align-items:center;gap:5px;cursor:pointer;">'
          +'<input type="checkbox" class="pcAct" data-ai="'+ai+'" value="'+k+'"'+(acts.indexOf(k)>=0?' checked':'')+'>'
          +esc(LABELS[k]||k)+(isw?' <span style="color:#b45309;font-size:11px;">(会改动文件)</span>':'')+'</label>';
      });
      h+='</div><div style="font-weight:600;margin:10px 0 4px;">允许操作的文件夹（目录）</div>';
      if(roots.length){
        h+='<div style="display:flex;flex-direction:column;gap:4px;margin-bottom:6px;">';
        roots.forEach(function(r,ri){
          h+='<div style="display:flex;align-items:center;gap:8px;background:#f9fafb;border:1px solid #eef0f3;border-radius:8px;padding:4px 8px;"><span style="flex:1;word-break:break-all;">'+esc(r)+'</span>'
            +'<button class="ghost pcRootDel" data-ai="'+ai+'" data-ri="'+ri+'" style="padding:2px 8px;font-size:11.5px;">移除</button></div>';
        });
        h+='</div>';
      } else { h+='<div style="color:#9ca3af;margin-bottom:6px;">还没有授权任何文件夹（授权前 ABB 无法读写你电脑上的文件）</div>'; }
      h+='<div style="display:flex;gap:6px;margin-bottom:10px;"><input id="pcRootIn'+ai+'" placeholder="例如 D:/工作日志" style="flex:1;border:1px solid #d1d5db;border-radius:8px;padding:6px 8px;font-size:12.5px;">'
        +'<button class="ghost pcRootAdd" data-ai="'+ai+'">添加文件夹</button></div>';
      h+='<button class="btn btn-ok pcSave" data-ai="'+ai+'">保存这台电脑的授权</button>'
        +'<span class="pcMsg" id="pcMsg'+ai+'" style="margin-left:10px;color:#237a4b;"></span></div>';
    });
    b.innerHTML=h;
    b.querySelectorAll('.pcRootDel').forEach(function(el){ el.addEventListener('click',function(){
      var ai=+el.getAttribute('data-ai'), ri=+el.getAttribute('data-ri');
      state[ai].perm.roots.splice(ri,1); renderAuth();
    });});
    b.querySelectorAll('.pcRootAdd').forEach(function(el){ el.addEventListener('click',function(){
      var ai=+el.getAttribute('data-ai'); var inp=document.getElementById('pcRootIn'+ai); var v=(inp&&inp.value||'').trim();
      if(!v) return; var rs=state[ai].perm.roots=state[ai].perm.roots||[]; if(rs.indexOf(v)<0) rs.push(v); renderAuth();
    });});
    b.querySelectorAll('.pcSave').forEach(function(el){ el.addEventListener('click',function(){
      var ai=+el.getAttribute('data-ai'); var a=state[ai];
      var acts=[]; b.querySelectorAll('.pcAct[data-ai="'+ai+'"]').forEach(function(c){ if(c.checked) acts.push(c.value); });
      var msg=document.getElementById('pcMsg'+ai); if(msg) msg.textContent='保存中…';
      fetch('/api/pc/permissions',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({agent_id:a.agent_id,actions:acts,roots:a.perm.roots||[]})}).then(function(r){return r.json();}).then(function(d){
          if(d&&d.ok){ a.perm=d.perm; if(msg){ msg.style.color='#237a4b'; msg.textContent='已保存，几秒内生效'; } }
          else { if(msg){ msg.style.color='#b91c1c'; msg.textContent=(d&&d.error)||'保存失败'; } }
        }).catch(function(){ if(msg){ msg.style.color='#b91c1c'; msg.textContent='保存失败（网络）'; } });
    });});
  }
  document.addEventListener('click',function(e){
    var t=e.target;
    if(t&&t.id==='pcAuthBtn') openAuth();
  });
})();

/* ---------- 手机端触摸手势与交互（手机专属逻辑统一放这里） ----------
   端侧约定：isMobileUI() 判定手机；IS_TOUCH 判定触屏；桌面端不启用下列手势。 */
(function(){
  var pane=document.getElementById('view-chat'), drawer=document.getElementById('chatDrawer'), mask=document.getElementById('chatDrawerMask');
  if(!pane||!drawer) return;
  function isMobileUI(){ return window.innerWidth<=600 || (IS_TOUCH && window.innerWidth<=900); }
  window.isMobileUI=isMobileUI;
  var IGNORE='input,textarea,select,[contenteditable="true"],.inputbar,.plus-panel,.slashmenu,.fabwin,.fab,.dropmask,.trace';
  function ignored(el){ return !!(el&&el.closest&&el.closest(IGNORE)); }
  var EDGE=32, SWIPE=52, SLOPE=1.2, st=null;
  function onStart(e){
    if(!isMobileUI()||UI_FLAGS.swipe_drawer===false||e.touches.length!==1||ignored(e.target)) return;
    var t=e.touches[0];
    st={x0:t.clientX,y0:t.clientY,target:e.target,open:!drawer.classList.contains('hidden'),locked:false,dx:0,preview:false};
  }
  function onMove(e){
    if(!st||e.touches.length!==1||!isMobileUI()) return;
    var t=e.touches[0], dx=t.clientX-st.x0, dy=t.clientY-st.y0;
    if(!st.locked){
      if(Math.abs(dx)<10&&Math.abs(dy)<10) return;
      if(Math.abs(dy)>=Math.abs(dx)*SLOPE){ st=null; return; }   // 垂直滚动优先，不抢列表滑动
      if((!st.open&&dx<0)||(st.open&&dx>0)){ st=null; return; } // 方向不对，交还浏览器
      st.locked=true;
      drawer.style.transition='none';
      if(mask) mask.style.transition='none';
    }
    e.preventDefault();
    st.dx=dx;
    var w=drawer.offsetWidth||260;
    if(st.open){
      drawer.style.transform='translateX('+Math.max(dx,-w)+'px)';
      if(mask) mask.style.opacity=String(Math.max(0,1+dx/w)*0.42);
    } else if(st.x0<=EDGE || (st.target.closest && st.target.closest('.msgs,.chatbar'))){
      st.preview=true;
      drawer.classList.remove('hidden');
      drawer.style.transform='translateX('+(Math.min(dx,0)-w)+'px)';
      if(mask) mask.style.opacity=String(Math.min(1,Math.max(0,dx/w))*0.42);
    }
  }
  function finish(){
    if(!st) return;
    var s=st; st=null;
    drawer.style.transition=''; drawer.style.transform='';
    if(mask){ mask.style.transition=''; mask.style.opacity=''; }
    if(!s.locked) return;
    if(!s.open&&s.dx>=SWIPE) openChatDrawer();
    else if(s.open&&s.dx<=-SWIPE) closeChatDrawer();
    else if(s.preview) closeChatDrawer();
  }
  pane.addEventListener('touchstart',onStart,{passive:true});
  pane.addEventListener('touchmove',onMove,{passive:false});
  pane.addEventListener('touchend',finish,{passive:true});
  pane.addEventListener('touchcancel',finish,{passive:true});
  if(mask) mask.addEventListener('click',function(){ if(isMobileUI()&&UI_FLAGS.swipe_drawer!==false) closeChatDrawer(); });
  // 手机返回键先收抽屉，不直接退出页面（可关）
  var PUSHED=false;
  var _origOpen=openChatDrawer, _origClose=closeChatDrawer;
  openChatDrawer=function(){ _origOpen(); if(isMobileUI()&&UI_FLAGS.mobile_return_key!==false&&!PUSHED){ try{ history.pushState({abbDrawer:1},''); PUSHED=true; }catch(e){} } };
  closeChatDrawer=function(){ if(PUSHED&&UI_FLAGS.mobile_return_key!==false&&!drawer.classList.contains('hidden')){ PUSHED=false; try{ history.back(); }catch(e){} } _origClose(); };
  window.addEventListener('popstate',function(){
    PUSHED=false;
    if(isMobileUI()&&!drawer.classList.contains('hidden')) _origClose();
  });
})();

/* ---------------- 启动 ---------------- */
(async ()=>{
  try{ await boot(); }catch(e){ showLogin(); }
  try{ startHotWatch(); }catch(e){}
})();
</script>
</body>
</html>
"""

# ---------------------------------------------------------------- 首次配置向导
SETUP_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>首次配置 · ABB</title>
<link rel="icon" href="/assets/favicon.ico">
<link rel="apple-touch-icon" href="/assets/icon-192.png">
<style>
:root{--brand:#3496b3;--brand-d:#2a7a94;--brand-xl:#f0f8f9;--ink:#333;--ink-2:#777;--ink-3:#9a9a9a;
      --line:#e5e7eb;--white:#fff;--bad:#dc2626;--ok:#16a34a;}
*{box-sizing:border-box;}
html,body{height:100%;margin:0;}
body{font-family:"Microsoft YaHei",-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB",sans-serif;
     color:var(--ink);background:radial-gradient(1200px 600px at 20% 0%,#e6f4f8 0%,var(--brand-xl) 55%,#eaf6f8 100%);
     display:flex;align-items:center;justify-content:center;padding:24px;}
.card{width:100%;max-width:520px;background:var(--white);border:1px solid var(--line);border-radius:18px;
      padding:36px 36px 28px;box-shadow:0 18px 50px rgba(52,150,179,.10);}
.logo{text-align:center;margin-bottom:10px;}
.logo b{font:700 24px/1 "Microsoft YaHei",sans-serif;letter-spacing:3px;color:var(--brand);}
h1{font-size:21px;font-weight:600;text-align:center;margin:6px 0 4px;}
.sub{font-size:13px;color:var(--ink-2);text-align:center;margin:0 0 22px;line-height:1.6;}
.steps{display:flex;gap:8px;justify-content:center;margin:0 0 18px;font-size:12px;color:var(--ink-3);}
.step{padding:4px 10px;border-radius:999px;border:1px solid var(--line);}
.step.on{color:var(--brand-d);border-color:var(--brand);background:var(--brand-xl);}
.field{margin-bottom:14px;}
.field label{display:block;font-size:12px;color:var(--ink-2);margin-bottom:6px;}
.field input{width:100%;height:42px;padding:0 14px;border:1px solid var(--line);border-radius:10px;font-size:14px;
             color:var(--ink);background:#fcfdfd;}
.field input:focus{outline:none;border-color:var(--brand);box-shadow:0 0 0 3px rgba(52,150,179,.12);background:#fff;}
.hint{font-size:11.5px;color:var(--ink-3);margin-top:5px;}
.row{display:flex;gap:10px;}
.row .field{flex:1;}
.btn{height:42px;border:0;border-radius:10px;background:var(--brand);color:#fff;font-size:14.5px;font-weight:500;
     cursor:pointer;letter-spacing:.5px;padding:0 18px;}
.btn:hover{background:var(--brand-d);}
.btn:disabled{opacity:.55;cursor:not-allowed;}
.btn.ghost{background:#fff;color:var(--brand-d);border:1px solid var(--line);}
.btn.ghost:hover{background:var(--brand-xl);}
.btn-line{display:block;width:100%;}
.err{color:var(--bad);font-size:12.5px;min-height:18px;margin:6px 0 6px;}
.ok{color:var(--ok);font-size:12.5px;}
.foot{text-align:center;font-size:11.5px;color:var(--ink-3);margin-top:18px;line-height:1.8;}
.ip_ok{border-color:var(--ok)!important;}
.ip_bad{border-color:var(--bad)!important;}
</style>
</head>
<body>
<div class="card">
  <div class="logo"><b>ABB</b></div>
  <h1>首次配置</h1>
  <p class="sub">填好这三步就能开工：第一个账号、接上模型、起个名字。</p>
  <div class="steps">
    <span class="step on" id="s1">① 账号</span>
    <span class="step" id="s2">② 模型</span>
    <span class="step" id="s3">③ 实例</span>
  </div>

  <div id="stepA">
    <div class="field">
      <label>用户名</label>
      <input id="su" placeholder="例如 admin" autocomplete="username">
    </div>
    <div class="row">
      <div class="field">
        <label>密码（至少 6 位）</label>
        <input id="sp" type="password" placeholder="强密码" autocomplete="new-password">
      </div>
      <div class="field">
        <label>再输一遍</label>
        <input id="sp2" type="password" placeholder="确认密码" autocomplete="new-password">
      </div>
    </div>
    <div class="field">
      <label>显示名称（可选）</label>
      <input id="sn" placeholder="例如 张三 / Alex">
    </div>
    <div class="err" id="errA"></div>
    <button class="btn btn-line" id="nextA">下一步：配置模型 →</button>
  </div>

  <div id="stepB" style="display:none;">
    <div class="field">
      <label>接口地址（base，OpenAI 兼容）</label>
      <input id="mb" placeholder="http://127.0.0.1:11434/v1 或 https://api.xxx.com/v1">
      <div class="hint">本机 Ollama / llama.cpp / vLLM / 云端 OpenAI 兼容接口都行</div>
    </div>
    <div class="row">
      <div class="field">
        <label>模型名称（model）</label>
        <input id="mm" placeholder="例如 qwen3.5:4b / gpt-4o-mini">
      </div>
      <div class="field">
        <label>API Key（可空）</label>
        <input id="mk" placeholder="sk-...">
      </div>
    </div>
    <div class="row" style="align-items:center;">
      <button class="btn ghost" id="testBtn" style="height:38px;font-size:13px;">测试连接</button>
      <span id="testOut" class="hint" style="margin:0;"></span>
    </div>
    <div class="err" id="errB"></div>
    <div class="row" style="margin-top:14px;">
      <button class="btn ghost" id="backB" style="flex:0 0 auto;">← 上一步</button>
      <button class="btn" id="nextB" style="flex:1;">下一步：起名字 →</button>
    </div>
  </div>

  <div id="stepC" style="display:none;">
    <div class="field">
      <label>实例名称</label>
      <input id="st" placeholder="ABB">
      <div class="hint">显示在页面顶部和浏览器标题上，之后可以改</div>
    </div>
    <div class="err" id="errC"></div>
    <div class="row" style="margin-top:14px;">
      <button class="btn ghost" id="backC" style="flex:0 0 auto;">← 上一步</button>
      <button class="btn" id="finishBtn" style="flex:1;">完成配置，进入 ABB →</button>
    </div>
  </div>

  <div class="foot">配置只写在本机的 config.local.json；不要提交这个文件到代码仓库。<br>模型连不上也可以先用，之后在配置里改。</div>
</div>

<script>
var ST = {};
var $ = function(s){ return document.querySelector(s); };
function setErr(id, msg){ $(id).textContent = msg || ''; }

async function loadStatus(){
  try{
    var r = await fetch('/api/setup/status', {credentials:'same-origin'});
    var j = await r.json();
    ST = j || {};
    if(ST.initialized){ location.href = '/'; return; }
    $('#st').value = ST.title || 'ABB';
    if(ST.defaults){
      $('#mb').value = ST.defaults.base || '';
      $('#mm').value = ST.defaults.model || '';
    }
    // 不预填账号/叫法：让用户自己填（「管理员」这种称呼是环境给的身份，不是预设）
    $('#su').value = '';
    $('#sn').value = '';
  }catch(e){ setErr('#errA', '读取状态失败：' + e.message); }
}

function stepTo(n){
  ['A','B','C'].forEach(function(k, i){
    $('#step' + k).style.display = (i === n - 1) ? '' : 'none';
    var s = $('#s' + (i + 1));
    s.className = 'step' + (i < n ? ' on' : '');
  });
}

$('#nextA').onclick = function(){
  var u = $('#su').value.trim(), p = $('#sp').value, p2 = $('#sp2').value;
  if(!u){ setErr('#errA', '请填用户名'); return; }
  if(p.length < 6){ setErr('#errA', '密码至少 6 位'); return; }
  if(p !== p2){ setErr('#errA', '两次密码不一致'); return; }
  setErr('#errA', '');
  stepTo(2);
};

$('#backB').onclick = function(){ stepTo(1); };

$('#testBtn').onclick = async function(){
  var btn = $('#testBtn'); btn.disabled = true; $('#testOut').textContent = '测试中…';
  $('#testOut').className = 'hint'; $('#mb').className = ''; $('#mm').className = '';
  try{
    var r = await fetch('/api/setup/test-llm', {method:'POST', credentials:'same-origin',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({base: $('#mb').value.trim(), key: $('#mk').value.trim(), model: $('#mm').value.trim(), think: false})});
    var j = await r.json();
    if(j.ok){
      $('#testOut').textContent = '✓ 连接成功（' + (j.ms||0) + 'ms）' + (j.reply ? '：' + String(j.reply).slice(0,30) : '');
      $('#testOut').className = 'ok';
    }else{
      $('#testOut').textContent = '✗ ' + (j.message || '连接失败');
      $('#testOut').className = 'err';
    }
  }catch(e){
    $('#testOut').textContent = '✗ ' + e.message; $('#testOut').className = 'err';
  }
  btn.disabled = false;
};

$('#nextB').onclick = function(){
  if(!$('#mb').value.trim()){ setErr('#errB', '请填接口地址 base'); return; }
  if(!$('#mm').value.trim()){ setErr('#errB', '请填模型名称 model'); return; }
  setErr('#errB', '');
  stepTo(3);
};

$('#backC').onclick = function(){ stepTo(2); };

$('#finishBtn').onclick = async function(){
  var btn = $('#finishBtn'); btn.disabled = true; btn.textContent = '保存中…';
  try{
    var r = await fetch('/api/setup/complete', {method:'POST', credentials:'same-origin',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({
        username: $('#su').value.trim(),
        password: $('#sp').value,
        display_name: $('#sn').value.trim(),
        title: $('#st').value.trim() || 'ABB',
        llm: {base: $('#mb').value.trim(), key: $('#mk').value.trim(), model: $('#mm').value.trim(), think: false}
      })});
    var j = await r.json();
    if(!r.ok || !j.ok){ setErr('#errC', (j && j.message) || '保存失败'); btn.disabled=false; btn.textContent='完成配置，进入 ABB →'; return; }
    location.href = '/';
  }catch(e){
    setErr('#errC', '保存失败：' + e.message);
    btn.disabled=false; btn.textContent='完成配置，进入 ABB →';
  }
};

loadStatus();
</script>
</body>
</html>
"""
