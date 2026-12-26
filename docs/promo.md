# ABB 传播素材（发帖草稿）

> 线下改写用，别整段照抄。

## X / Twitter（英文，140~280 字）

I made an AI agent that rewrites itself.

Say "turn yourself into a tavern" — it reads its own code, generates a full page, and takes over the UI.
Say "make it a video site with QR-pay VIP" — it builds login, cards, plans, pay modal.

Self-hosted, pure Python stdlib, local Qwen 35B on one RTX 3090. No cloud.

github.com/scarfli1234/ABB

## Reddit r/LocalLLaMA（标题 + 正文）

Title: I let a local 35B model turn an app into a tavern, a video site, and a neon UI — by editing its own code

Body:
- ABB is a self-hosted agent that can modify itself (one sentence → read code → edit → restart → verify → rollback on failure)
- All three demos ran through the real /api/chat loop on a single RTX 3090 with Qwen4-35B-A3B (131K ctx)
- No cloud API, no framework — Python stdlib only, single-file frontend
- Safety: risk only-escalates, write-ahead snapshots, semantic guardrails, "escape hatch" /rescue page + external watchdog
- Repo: github.com/scarfli1234/ABB (MIT)
Screenshots and honest post-mortem (6 real bugs fixed after tests) in README.

## 即刻 / 少数派风格（中文短帖）

一句话让 AI 把自己改成酒馆、改成带扫码会员的视频站、改成赛博朋克霓虹界面——
它自己读代码、自己改、自己重启、改坏了还会回滚。

一台 3090 + 本地 Qwen 35B，纯 Python 标准库，不接云 API。
我把极限测试里翻出来的 6 个真 bug 和修复也一起写了进去。

github.com/scarfli1234/ABB

## V2EX / 知乎（技术向）

在 RTX 3090 + 本地 Qwen4-35B-A3B 上，让一个 Agent 通过一句话修改自身代码并完成 UI 改造。
实测：把 ABB 改成酒馆 / 视频平台（登录注册 + 会员扫码支付）/ 赛博朋克霓虹风三组，全部经真实 /api/chat 链路跑通；
另附自我修复（heal 分层、/rescue 恢复控制台、外部看门狗）与安全护栏的设计取舍。
纯 Python 标准库 + 单文件前端，无云依赖。代码 MIT：github.com/scarfli1234/ABB

## 配图

- docs/showcase/images/before.png
- docs/showcase/images/after-tavern.png
- docs/showcase/images/after-video-vip.png
- docs/showcase/images/after-cyber.png
