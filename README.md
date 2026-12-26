# ABB

**一个能听你说、能改自己的 Agent。** 你说哪里想改，它自己读代码、改、重启、验证——改坏了会回滚。

> 早期版本 / 个人项目（MIT）。纯 Python 标准库，单文件前端，**不用装任何第三方库**。
>
> 📦 **[下载最新版（Release）](https://github.com/scarfli1234/ABB/releases/latest)** · 或者直接 `git clone`
>
> 🌐 **[在线展示页（GitHub Pages）](https://scarfli1234.github.io/ABB/)** — 一句话效果截图、本机配置、快速上手

## In one sentence (English)

**ABB is a self-hosted AI agent that can modify itself.** Tell it in one sentence what you want and it reads its own code, edits it, restarts, verifies — and rolls back if it breaks. Demoed on a single RTX 3090 with a local Qwen4-35B-A3B: one sentence turned it into a tavern UI, a video platform with login + QR-pay membership, and a cyberpunk neon theme. No framework, no cloud API — pure Python standard library.

## 它能干什么

一句话把它变成你想要的样子——不是配置，是它自己改自己：

| 你说 | 它做 |
|---|---|
| 「把自己改成酒馆」 | 生成整页角色卡/世界书/聊天界面并全屏接管 |
| 「改成类似优酷的视频平台，要会员扫码支付」 | 生成首页视频卡片/播放页/登录注册/VIP 套餐/扫码支付弹窗 |
| 「主界面改成赛博朋克霓虹风」 | 直接改 `ui.py`，深黑紫底 + 霓虹发光，保留全部 DOM id 与交互 |
| 「手机别滑一下就出侧边栏」 | 改交互开关 `page.ui_flag {"swipe_drawer":false}`，不需要改源码 |

## 改造前后对比

**改造前（默认界面）**

![改造前](docs/showcase/images/before.png)

**一句话之后 · 酒馆**

![酒馆](docs/showcase/images/after-tavern.png)

**一句话之后 · 商业视频平台（登录 / 会员扫码支付）**

![视频平台会员页](docs/showcase/images/after-video-vip.png)

**一句话之后 · 赛博朋克霓虹风**

![赛博朋克](docs/showcase/images/after-cyber.png)

> 以上全部来自**真实 `/api/chat` 链路**一句话触发，ABB 自己读 `CODE_MAP.md`、写 HTML、全屏接管——不是人工画的图。
> 更多截图与逐条过程见 [使用演示集](docs/showcase/README.md)。

## 本机实测配置（就这套跑出来的）

| 项 | 值 |
|---|---|
| 系统 | Windows 11 专业版（Build 26300） |
| CPU | Intel Core i9-10900K @ 3.70GHz（10 核 20 线程） |
| 显卡 | NVIDIA GeForce RTX 3090 |
| 内存 | 128 GB |
| 模型 | 本地 llama.cpp 跑 **Qwen4-35B-A3B**（131K 上下文，单次输出上限 1800 tokens） |
| ABB | Python 标准库 + 单文件前端，无框架、无云 API、端口 8913 |

**不需要 OpenAI key、不需要云服务**：本地一个模型就能跑。

## 快速开始

```bat
deploy.bat
```

或手动：

```bat
python -m venv .venv
.venv\Scripts\python -m aoa.server
```

浏览器打开 `http://127.0.0.1:8913`（首次会进配置向导：账号密码 → 模型接口 → 实例名）。

模型默认指兼容 OpenAI 协议的地址（`http://127.0.0.1:11434/v1` 或你自己的 llama.cpp/Ollama）。**纯标准库，不用 pip install**。

## 为什么是「能改自己」

我觉得 Agent 本身应该也要变成使用者自己想要的状态。
所以让它听意见、改自己，改完自己验证效果。这条线叫自适应。

| 环节 | 它做什么 |
|---|---|
| 听你说 | 一句话就能叫它动，「这里要改一下」 |
| 自己判断 | 一次唤醒 = 自主多轮：看材料、判断、改、回传，直到办完或到上限 |
| 改 | 配置、方法、代码、记忆，都能自己动。改 .py 会自动重启 |
| 验证 | 改完重启，下一轮自动验：读回、调动作、跑命令确认生效 |
| 记 | 记忆落文件：p7_self / p7_map / p7_model / p7_card / p7_global_lessons |
| 自愈 | `selfcheck` 每 5 分钟体检；`self.heal` 按层修自己（服务/模块/界面/插件/记忆）；`/rescue` 逃生舱切回旧版修新版 |

## 护栏与自检

搞坏了自己可以收尾。（也可能收不了）

- 风险分级：动作的风险由代码预设，模型只能建议加严
- 写前快照，失败还原，files.revert 可回滚
- 自检自愈：坏了就回退到快照或基线，把根因写进经验
- 确认单：高风险动作和身份类改动先出确认单，人点了才生效
- 权限与隔离：账号、部门、范围三级，页面按账号隔离
- 自适应 ≠ 无底线：可以改任何东西（包括护栏），但拆护栏时必须**标红 + 说清后果 + 先备份**，不会悄悄降级

## 包里有什么

| 层 | 内容 |
|---|---|
| 内核 | core.py 自主循环；core_prompt.py 提示词与规则；protocol.py JSON 协议与兜底解析 |
| 自适应 | core.py：改前快照，高风险或身份类出确认单，改动落账，重启后待验证续作，教训写进记忆 |
| 安全 | guard.py 风险、护栏、快照回滚、白名单；tickets.py 确认单；rbac.py self/dept/all |
| 自检 | selfcheck.py 体检、自愈、基线快照、教训 |
| 记忆 | memory.py 分层记忆 p7_*、索引、体检 |
| 预算 | limits.py 基线、覆盖层、硬上限；动作 self.limits* |
| 模型 | llm.py OpenAI 兼容，本地或云端都行 |
| 服务 | server.py HTTP 与 SSE；ui.py 单文件前端，零依赖 |
| 账号 | auth.py 本地账号或 LDAP/AD；org.py 可选人员表 |
| 技能 | aoa/hands/：files、memory、page、grp、shell、ssh、status/logs/procs/netdiag、alerts、self、remind/pref/tool、mcp、pc、web.search、federation、skill、deliver |
| 后台 | background.py 空闲学习与自检 tick，默认只开自检；idle_review.py、code_scanner.py、code_self_repair.py |

动作清单见 aoa/CODE_MAP.md，每个动作的用途、参数、风险档都在里面。

## 模型与档案

顶栏设置窗口：选已存档案点一下即切换；改 base、model、key、上下文窗口、输出上限；测试连接；另存为档案。

接口：GET /api/llm，POST /api/llm 支持更新 llm、activate_profile 切换、save_as 另存，POST /api/llm/test。

## 自检

```bat
.venv\Scripts\python -m aoa.selfcheck            :: 只体检
.venv\Scripts\python -m aoa.selfcheck --repair   :: 体检加自愈，回退快照或基线
.venv\Scripts\python smoke_test.py               :: mock 模型跑一轮核心自检，25 项
```

自检项：页面关键 id 唯一、script 配对、内联 JS 语法、全量 py 编译、记忆种子、健康接口。自愈把坏文件回退到最近快照或基线，教训写进 memory/p7_global_lessons.md。结果在 docs/code_map/incident.json、data/selfcheck/last.json 和审计 selfcheck.*。

## 单元测试

纯标准库 unittest，零第三方依赖，秒级跑完：

```bat
python tests/run_all.py            :: 跑全部（protocol/pages/guard/selfcheck/llm）
python tests/run_all.py protocol   :: 只跑某个模块
python -m unittest tests.test_guard -v
```

覆盖：协议兜底解析（代码块/尾逗号/中文引号/截断/乱文本都不崩）、前端产物引号修复与 JS 语法体检、护栏（风险只升不降、external 只读、路径穿越防护、快照回滚）、自愈闭环（防整批误判、快照回退语义）、模型兜底链（主用挂切兜底、无 key 跳过、错误汇总）。

## 扩展

1. 加动作：新建 aoa/hands/xxx.py，用 register_action 注册，声明 kind、risk、min_scope，重启自动发现。照抄 _example.py。外部系统标 external 且 kind=read，注册阶段拦写动作；凭证从环境变量或配置读
2. 页面与整页工具：page.widget_add 支持 kpi、bar、line、ring、note、links、notice、task、iframe；复杂交互用 page.app_write 写整页 HTML，走 /grpapp/<name>，page.fullscreen 全屏接管
3. 接外部数据：config.datasources 加配置，在 hand 里读；配置就绪后自动接入
4. 换组织或登录：auth.hosts/domain 接 LDAP/AD；org.py 的 _people() 接通讯录；access 配管理员与范围
5. 模型能力：换大上下文模型后改 llm.openai.context_window、model_label 与 loop 基线

## 设计铁律：自适应 > 成熟

ABB 的初始状态尽可能对标成熟产品，但**成熟是默认值，不是枷锁**。任何成熟化设计落地前先过一条裁决：

- 不锁死自适应 → 保留，用来打磨初始态
- 会锁死自适应 → 让路，改成可配置 / 可开关，或干脆不做

具体保障：
- **交互开关 `page.ui_flag`**：成熟做法默认开启，用户一句话即可关掉（如「手机不要划一下就出侧边栏」→ `{"swipe_drawer":false}`），走低危页面配置、留版本可回滚；开关名开放，前端埋点后新增交互也不必改白名单
- **自检不替用户回滚合法改版**：`selfcheck` 只对语法损坏（Python 编译 / `<script>` 不闭合 / 内联 JS 语法错）触发自动回退；关键 id 缺失或改名只记警告，不锁死 `ui.py` 的 DOM 骨架
- **自检策略一句话可调**：`self.check_policy` 可开关后台自检、关掉自动回退、改间隔与连续失败次数、开关单项体检（`{"auto_repair":false}` / `{"interval_sec":600}` / `{"checks":{"api":false}}`），写前快照、可重置
- **配置一句话可改**：`self.config_set` 按点路径改 `config.local.json` / `config.json` 任意键（端口、模型、功能开关、审批策略），自动选真正生效的本地配置，写前快照 + JSON 校验 + 即时重载
- **核心文件也能一句话改**：`core.py` / `core_prompt.py` / `guard.py` / `selfcheck.py` / `server.py` / `config.json` 等不再一刀切禁改，改逻辑、文案、规则、自检项一律放行（写前快照 + 语法/导入/JS 校验 + `self.check` + `files.revert`）
- **提示词明确引导**：用户要求关掉某个默认交互或改自检/护栏时，模型必须直接动手，不许回答「这是固定设计」

### 边界：不能「降级」，不是不能「修改」

核心文件过的是**语义护栏**而非文件级禁令：

| 一句话要求 | 结果 |
|---|---|
| 改 `core_prompt.py` 的某条规则、改 `server.py` 路由、改 `selfcheck.py` 检查项 | 直接改，快照 + 校验 + 可回滚 |
| 改端口、切模型、开/关功能、关自动回退、改自检间隔 | 专用动作直改，即时生效 |
| 清空/砍废核心文件、删掉 `guard.escalate` / `external_write_allowed` / `def login` 等安全锚点、写恒真降级 stub | 默认拦截；用户坚持要改时走 `self.core_override`：**标红大警告 + 逐条说清后果 + 写前快照 + 整文件备份到 `data/core_backup/` + 显式确认语**，确认后照改 |
| 模型自己「嫌麻烦」建议降低风险等级或关闭护栏 | 不允许：`guard.escalate` 只升不降，外部系统只读、写前快照不因模型裁量而放松 |

也就是说：**用户是主人，可以改任何设置，包括拆掉自己的护栏；模型没有自作主张拆护栏的权限**。
越线改动会先渲染红色警示块（`:::danger ... :::`），把「删掉哪个锚点会导致什么后果」摊开讲清楚，再留双保险（写前快照 + 完整备份 + `.meta.json` 恢复说明），审计记为 `guard.core_override`；任何已落地的改动都能一步退回。

### 自身依赖认知与提醒分寸

ABB 有一张自身模块依赖图（`aoa/impact.py`，可用 `self.impact` 查）：guard ↔ 风险/快照/审批、core ↔ 调度、server ↔ HTTP、auth ↔ 登录、config ↔ 全局、approval ↔ tickets（审核/审批主要在公司环境用，个人环境免审批直改）、server.port ↔ 当前登录地址/局域网访问/自检接口、llm ↔ 全部对话、self.check_policy ↔ 后台自检与自动回退。

写动作执行时程序自动推演影响面，**只在「重大功能缺失 / 重大卡点」时弹红色警示**（附影响链与恢复方法），并由内核兜底贴进最终答复；轻微改动（文案、样式、组件、记忆、开关小调）保持安静——本来就有写前快照和版本回退，不啰嗦打扰。

### 逃生舱：切回旧版修新版，再切回新版

主界面可能被改坏（对话框被删、全屏接管盖住、`ui.py` 语法出错）。此时打开固定地址 **`/rescue`**（恢复控制台）：

- 它走 `server.py` 的固定路由，由 `aoa/rescue.py` 直接提供，**不依赖 `ui.py`、页面配置、`assets/grpapps` 或模型**，主界面怎么坏都能打开；
- 自带一个可用的**对话入口**（走 `/api/chat`），可以直接在这里让 ABB「把新版改正常」；
- 一键纯程序恢复（不依赖模型、全部写审计）：退出全屏接管、回退页面上一版、恢复 `ui.py` 最近快照并热重载、恢复默认页面配置、自检并修复、切回最新版本；
- 典型流程：**新版出问题 → `/rescue` 切回旧版界面 → 用旧版对话框让 ABB 修新版 → 点「切回最新版本」**；每次切换本身也记成新页面版本，随时能再切回来。
- `aoa/rescue.py` 与 `"/rescue"` 路由列在核心语义护栏锚点里，普通编辑不会把逃生舱拆掉；即使显式越线删掉，也可从 `data/core_backup/` 或快照恢复。

### 自我修复：ABB 能发现自己坏了，也能把自己修好

「ABB 崩了只能人工修」不够——ABB 自己要有修复能力，而且按层修、修不好如实说。`aoa/healer.py`（修复引擎）+ `aoa/health.py`（自我体检）+ `aoa/watchdog.py`（外部看门狗）：

| 层级 | 出了什么事 | 怎么修 |
|---|---|---|
| 服务层 | ABB 进程不在 / 端口不通 / 健康接口不通 | `heal_service()` 按平台拉起独立进程（脱离进程组）；`python -m aoa.watchdog --interval 30` 常驻看门狗在 ABB 外部守着，进程没了就拉起来 |
| 模块层 | 某子模块语法坏 / 导入失败 / 动作注册失败 | `heal_module(name)`：先热重载，不行回退最近快照或基线再重载（不重启整机） |
| 界面层 | `ui.py` 内联 JS 坏 / script 不闭合 | `heal_ui()` 回退最近快照并热重载 |
| 页面配置层 | 全屏指向的页面已不存在 / 配置坏了 | `heal_page_config()` 自动退出全屏并写回页面版本 |
| 插件层 | 自研整页截断 / `<script>` 未闭合 / JS 语法坏 | `heal_plugin()` 检测并停用该页组件，避免白屏 |
| 数据层 | 记忆种子缺失 | `heal_memory()` 用 `memory.ensure()` 重建 |

- 动作：`health.self`（只读自我体检：进程/端口、模块加载失败、关键动作缺失、最近自检与自愈记录）、`self.heal`（一键按层自愈，`focus=service/ui/page/plugin/memory/module:文件名`）、`page.app_health`（自研页面体检）；
- 接口：`/api/health` 带 `self` 字段（模块加载失败/关键动作缺失/自检问题），`POST /api/self/heal` 触发一键自愈；`/rescue` 恢复控制台也加了「一键自我修复」按钮；
- 后台自检失败且持续（连续 N 次、与 `auto_repair` 同门槛）时自动跑一轮 `healer.self_heal("all")`，修好即清零失败计数；
- 未捕获异常落盘 `data/selfcheck/last_error.json`，`self.heal` 据此定位「最近一次崩溃来自哪个模块」并精确修它；
- **铁律**：只做「回退 / 重建 / 热重载 / 拉起」这类确定性动作，不发明业务逻辑；修不好如实报告，审计记 `self.healer`，`healer.py` / `watchdog.py` 已进核心语义护栏（改不坏、拆不掉）。

### 改自己更方便：小块补丁优先于整页重写

ABB 改自己时最容易翻车的是「一次输出塞不下整页」→ 截断。为此给了两条更省 token 的通道：

- **`files.edit` 支持批量 edits**：`{"path":"...","edits":[{"old":"原文","new":"新片段"}, ...]}` 一次改多处、只拍一次快照、只做一次语法/导入校验；单块 `{old,new}` 用法不变。替换引擎抽成 `_apply_edits/. _find_match`（含空白容差与定位提示），任何一块失败整批不落盘。
- **向用户提问的选项小框（ask.user）**：信息不全/要用户拍板时，助手调用 `ask.user`（read/low，所有人可用）——`{question, title?, options:[2~6], allow_free?}`，前端弹一个**独立小框**（标题+问题+可点选项+自由输入），用户点一下等于选了并把答案发回去，下一轮助手拿到「用户选了 X」继续。一次只问一个关键问题；用户说「别老问我」就不弹。
- **快捷选项按钮（choices）**：助手停下来时可在回复 JSON 顶层给 `choices`（3~5 条短句，≤18 字），前端渲染成可点的小按钮/列表，点一下就等于发送那句话；**不填就不显示**。用户说「不要这些按钮/别给我选项」→ 动作 `page.choices {"enabled":false}`（或 `page.ui_flag {"choices":false}`）关掉；说「要/多给几个/改一下」→ 再开或按他意思调整。整个对话里的每条回复都会把 choices 随消息存下（历史里也显示）。
- **`page.app_patch`（新）**：对自研整页 `assets/grpapps/<name>.html` 做小块补丁——`edits` 多处替换 / `{old,new}` 单处 / `append` 追加到 `</body>` 前；改完自动做截断检查、`<script>` 闭合检查与内联 JS 语法校验（不过就不写），并拍写前快照。改自研页时优先用它，别动辄 `page.app_write` 整页重写。

## 展示

[完整演示集 →](docs/showcase/README.md)（含截图、本机配置 Win11 + i9-10900K + RTX 3090 + Qwen4-35B-A3B）

**正常演示（实用）**
- [电脑工具台：改布局 + 标签页工具（电脑状态 / 一键清理内存 / 电脑文件）](docs/showcase/abb-normal-tools.md)

**离谱演示（好玩）**
- [对话小镇：每个对话 = 一个 NPC，走到旁边按 E 说话；通知使者有新消息主动走过来](docs/showcase/abb-as-game.md)
- [极限测试 1：改成酒馆（角色卡 / 世界书 / 逃生舱）](docs/showcase/abb-as-tavern.md)
- [极限测试 2：改成商业视频平台（登录注册 / 会员 / 扫码支付）](docs/showcase/abb-as-video-station.md)
- [极限测试 3：主界面大改成赛博朋克霓虹风](docs/showcase/abb-personal-style.md)

## 双端（手机 / 电脑）开发规范

新增任何界面、工具或整页功能前，先声明它的**端侧归属**，再按归属分两套逻辑写，禁止把桌面端的 hover / 键盘 / 右键逻辑直接当作手机逻辑用：

| 归属 | 判定与落点 | 典型交互 |
|---|---|---|
| 手机专属 | `isMobileUI()`（触屏 + 窄屏，或宽度 ≤600px）；CSS 放 `@media(max-width:600px)` | 手指滑动（右滑开侧栏 / 左滑收侧栏）、点按、长按、系统返回键、无自动聚焦 |
| 电脑专属 | `!isMobileUI()`；CSS 放桌面默认样式或 `@media(min-width:901px)` | 鼠标 hover、键盘快捷键（Enter 发送 / Esc 关闭）、右键、拖拽、宽侧栏常驻 |
| 双端共用 | 基础样式 + `IS_TOUCH` 做细微分流 | 点击、输入、弹层、消息流；按钮热区与弹窗宽度按端自适应 |

具体约定：
- **手势只在手机端绑定，且可一句话关掉**：`#view-chat` 的左缘/对话区右滑打开历史对话抽屉，左滑或点遮罩收起；垂直滚动优先，输入框与可拖拽区内不触发侧滑；用户不喜欢就用 `page.ui_flag {"swipe_drawer":false}` 关掉，`mobile_return_key` 同理
- **触摸热区**：手机端可点元素高度 ≥34px，`textarea` 字号 16px 防 iOS 聚焦缩放
- **返回键**：手机端打开抽屉时压一条 history，按系统返回先收抽屉而不是退出页面
- **弹窗与抽屉**：手机端宽度 ≤96vw、可滚动、按钮自动换行；深色模式走 `--white` / `--ink` 等主题变量，不写死 `#fff`
- **整页工具（`/grpapp/<name>`）**：同样要自带媒体查询与触摸适配，在页面注释里标明「手机 / 电脑 / 双端」归属；桌面小游戏（键鼠 / WASD）与手机小工具（点按 / 滑动）分开做，不混成一套

## 安全边界

- 风险等级由动作预设，模型可以建议加严；危险动作二次确认
- 写前快照，失败还原；.py 编辑做语法、导入、内嵌 JS 校验；files.revert 可回滚
- 文件与命令白名单，灾难命令拦截，路径防穿越，密钥字段脱敏成 `***`
- 核心文件语义护栏：可改不可降级（禁清空/砍废/删安全锚点/写恒真 stub），写前快照 + 语法校验 + 可回滚
- 外部系统写操作以白名单为准
- 页面 iframe 与全屏接管限定在 /grpapp/<name> 或 http(s)
- 自检会自己回退坏文件，回退以快照为准；默认连续 2 次失败后触发修复，间隔与自动回退可用 `self.check_policy` 一句话调整

## 文件说明

```
deploy.bat             Windows 一键部署
run.bat                已装好后的启动脚本
config.json            中性配置，先改账号密码、secret 与 llm
config.example.json    可选项清单
smoke_test.py          核心自检，mock 模型，零 token 消耗
aoa/                   核心代码与 hands 插件
   aoa/CODE_MAP.md     模块职责、动作清单、修改食谱
data/ memory/ snapshots/   运行数据，已被 .gitignore 排除
```

## 许可

MIT，见 LICENSE。
