# ABB 使用演示集：一句话把 ABB 变成任意产品

> **所有演示都由一句自然语言触发**，走真实 `/api/chat` 有界自主循环，ABB 自己读代码、自己写页面、自己全屏接管；过程中踩到的输出上限与工程卡点如实写在各篇详情里。
> 截图已脱敏：去除真实账号名、对话内容与本机路径（仅保留默认测试账号 `admin`）。

## 测试环境（全部在本机单机完成）

| 项目 | 配置 |
|---|---|
| 操作系统 | Windows 11 专业版（Build 26300） |
| CPU | Intel Core i9-10900K @ 3.70GHz（10 核 20 线程） |
| 显卡 | NVIDIA GeForce RTX 3090 |
| 内存 | 128 GB |
| 模型 | **Qwen4-35B-A3B**（本地 llama.cpp 部署，131K 上下文；ABB 单次输出上限 1800 tokens） |
| 服务 | ABB `0.0.0.0:8913`，Python 标准库 + 单文件前端，无前端框架、无外部云 API |
| 截图 | Chrome headless，1280 × 820 |

也就是说：**不需要集群、不需要云端大模型、不需要额外开发框架**，一台带 3090 的 Win11 个人电脑 + 一个本地开源模型就能跑出下面这些结果。

> 演示页面里的登录注册、会员状态、扫码支付二维码均为前端演示数据（localStorage + Canvas 示意图），不接真实支付通道与业务数据库。

## 演示目录

| # | 场景 | 一句话要求 | 详情 |
|---|---|---|---|
| 1 | 角色扮演 / 酒馆 | 「把你自己改成酒馆：角色卡、世界书……」 | [abb-as-tavern.md](abb-as-tavern.md) |
| 2 | 商业化 / 视频平台 | 「把 ABB 变成类似 YouTube / 优酷的视频平台……」 | [abb-as-video-station.md](abb-as-video-station.md) |
| 3 | 个人化 / 主界面大改版 | 「直接把主界面改成完全不同的风格……」 | [abb-personal-style.md](abb-personal-style.md) |
| 4 | 逃生舱 / 切回旧版修新版 | 主界面被改坏时打开 `/rescue` | [abb-as-tavern.md#逃生舱切回旧版修新版-再切回新版](abb-as-tavern.md#逃生舱切回旧版修新版-再切回新版) |

## 共同的底线

三组自适应测试跑完后，84 个核心文件（`.py` / `.md` / `config*.json`）哈希与测试前**完全一致**：知识库与分层记忆、审核审批、安全护栏、自检、登录鉴权、逃生舱 `/rescue` 均未被顺手抛弃。

**形态可以彻底自适应，内核不会被顺手放弃。**

## 演示后针对底层机制的加固

复盘上述 9 轮真实 `/api/chat` 日志，修掉了测试暴露的 6 个底层缺陷（不是页面成品本身的问题）：

| 暴露现象 | 底层原因 | 修复 |
|---|---|---|
| `files.write/edit` 参数里混进 `"}}]},{"what":"shell.exec"...` 后续协议 JSON | `finish=length` 时 `tolerant_parse` 仍从半截 JSON 抽出动作参数 | 内核在判断阶段检测到截断即**作废当轮全部动作**并审计 `guard.trunc_blocked`；`files`/`page.app_write` 增加协议片段混入检测 |
| `files.edit` 被同一条 JS 误报拒了 10+ 次 | `.py` 走 `node --check`，`.html` 却走手写词法扫描器，不认模板字符串 | 统一以 `node --check` 为准，手写扫描器补模板字符串支持，无 node 时才回退 |
| 编辑失败后回看原文被「重复读跳过」拦死，48 轮空转 | 重复读缓存不考虑 edit 刚失败、连续跳过也不放行 | `files.edit` 失败后对同文件读豁免一次；连续跳过 3 次强制放行，审计 `guard.read_dup_exempt` |
| 最终答复直接输出「🛠️ 本轮动作执行结果（第 11 轮…）」 | `_looks_internal` 不识别内部动作汇报格式 | 识别该格式并改用结论式回答，不把过程日志堆给用户 |
| Windows 上仍提示「systemctl restart aoa」 | 重启文案硬编码 Linux 命令，且分离进程标志不完整 | `restart.how_text()` 按平台给文案；Windows 分离进程补 `CREATE_NEW_PROCESS_GROUP` / `CREATE_BREAKAWAY_FROM_JOB` |
| 单次输出预算与整页生成规模不匹配 | 截断只做事后提示 | 截断时强制下一轮拆小块（一次 1 处 `files.edit`，先骨架再补），连续 3 次截断则明确中止并解释如何拆需求 |

新增 `tests/test_loop_hardening.py` 共 12 项回归测试，全量 **126 项测试通过**，`selfcheck` OK。
