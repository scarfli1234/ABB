# ABB

**一个能听你说、能改自己、还记得改了之后有没有用的 Agent。**

对它哪里不满意，直接说，它改。改了会拍快照、会记教训、会验证这次改动到底有没有用——
这是「自适应」，也是整个项目的主轴。护栏、自检、记忆都是为了让「敢让它改自己」这件事成立。

**不预设任何环境**：初始只有对话，你是公司还是个人、它该叫什么、能干什么，都由使用过程中长出来。

## 自适应是怎么工作的

| 环节 | 它做什么 | 护栏（让它敢做） |
|---|---|---|
| **听你说** | 一句话就能叫它动，不用填表、不用格式："正文还是偏短，你看看" | 用户的话优先级高于自动信号 |
| **自己判断** | 一次唤醒 = 自主多轮循环：看（按需取 ≤6 样材料）→ 判断要做不要做 → 改（每轮 ≤4 个动作）→ 把结果回传下一轮 → 直到办完或到轮次上限。**"不需要动"是完全正常的结论**，不会硬改点什么交差 | 轮次、读取、上下文都有预算；超时强制停；说不清下一步就收束 |
| **改** | 改配置 / 改方法 / 改代码 / 改自己的记忆，都能自己动（Python 改完会自动重启） | 风险分级（低/中/高/危）、改前快照、改后留账、`files.revert` 一键回滚；高风险与「身份」类改动先出确认单，人点了才落 |
| **验证** | 改完重启后，下一轮自动进入「待验证续作」：程序记录上轮写了哪些文件，要求它读回 / 调动作 / 跑命令确认改得到底生效没——生效了就收尾，没生效才继续改 | 失败不写「已完成」类教训（防止没生效的经验污染记忆） |
| **记** | 分层记忆落文件：`p7_self`（我是谁）/ `p7_map`（我能改什么）/ `p7_model_<模型>`（这个模型的脾气）/ `p7_card_<对象>`（对某对象/某人的认识）/ `p7_global_lessons`（通用教训） | 跨会话、跨模型；按模型/按对象分桶，不混成一坨 |

这套做法来自真实项目验证（原先是给一套文字生成流水线做的自适应模块，后来长成了独立 Agent），不是纸面设计。

## 除此之外它还有什么

- **能自己干活，但不失控**：一轮跑 `max_rounds` 次「判断→动作→观测」，轮次/读取/上下文都有预算；还能在硬上限内自调预算（`self.limits` / `self.limits_set`）。
- **动作是插件**：内核不感知业务。`aoa/hands/` 下每个 `.py` 用 `register_action` 注册，重启自动发现，不用改核心。
- **写操作有护栏**：风险分级（低/中/高/危）、写前快照、失败自动还原、`.py` 语法+导入校验、命令/文件白名单、密钥脱敏、外部系统只读红线。
- **能知道自己崩了**：`selfcheck` 程序化体检（页面关键元素/JS 语法/全量 py 编译/记忆种子/健康接口），发现就回退到快照或基线并把根因写进经验——每 5 分钟自动跑，也能用 `self.check` 手动调。
- **能把自己长成任何样子**：个人页数据驱动（样式/组件/标签页），还有 `page.app_write`（整页 HTML、小游戏）+ `page.fullscreen`（全屏接管）；技能槽（记议/留痕/记忆/共议/共享页/通知/联邦）是可改名、可定用途的基础能力。

## 包里有什么

| 层 | 内容 |
|---|---|
| 内核 | `core.py`（自主循环 run_round）/ `core_prompt.py`（判断提示词 + 规则）/ `protocol.py`（JSON 协议 + 兜底解析） |
| 自适应 | `core.py`：改前快照 → 高风险/身份类出确认单 → 改动落账 → 重启后自动「待验证续作」（读回/调动作确认生效）→ 教训写进分层记忆 |
| 安全 | `guard.py`（风险/护栏/快照回滚/白名单）/ `tickets.py`（确认单状态机，公司环境叫审批单）/ `rbac.py`（self/dept/all） |
| 自检 | `selfcheck.py`（体检 + 自愈 + 基线快照 + 教训） |
| 记忆 | `memory.py`（分层记忆 p7_* + 索引 + 体检） |
| 预算 | `limits.py`（基线 + 覆盖层 + 硬上限）+ 动作 `self.limits*` |
| 模型 | `llm.py`（OpenAI 兼容 `/chat/completions`；本地或云端都行） |
| 服务 | `server.py`（HTTP + SSE `/api/chat` + 各种 API）+ `ui.py`（单文件前端，无 CDN/无构建） |
| 账号 | `auth.py`（本地账号或 LDAP/AD）+ `org.py`（可选静态人员表） |
| 技能 | `aoa/hands/`：files.* / memory.* / page.* / grp.* / shell / ssh / status·logs·procs·netdiag / alerts / self.check / self.review / self.limits* / remind·pref·tool / mcp / pc / web.search / federation / skill.* / deliver |
| 后台 | `background.py`（空闲自主学习 + 自检 tick；默认只开自检）；`idle_review.py` / `code_scanner.py` / `code_self_repair.py` |

动作清单见 `aoa/CODE_MAP.md`（每个动作的用途、参数、风险档）。

## 快速开始（Windows）

```bat
deploy.bat            :: 一键：建虚拟环境 + 装依赖 + 启动 + 打开浏览器
```

或手动：

```bat
python -m venv .venv
.venv\Scripts\python -m aoa.server      :: 默认 http://127.0.0.1:8090
```

首次打开首页会进入配置向导：**账号密码 → 模型接口 → 实例名称**。完成后写 `config.local.json` 并生成 `data/.initialized`。

- 模型默认指向本机 Ollama 兼容地址 `http://127.0.0.1:11434/v1`；换云端只改 `llm.openai.base/key/model`（key 也可用环境变量 `AAO_LLM_KEY`）。
- 默认是「安全优先」：`auth.dev_bypass=false`、密码/secret 是占位符 `CHANGE-ME-*`；**写动作不落地**（`hands.write_execute_enabled=false`），个人试用在向导或 ⚙ 设置里打开。

## 模型与档案

- 顶栏 **⚙ 设置**：模型设置窗口——选已存档案（点一下即切换）、改 base/model/key/上下文窗口/单次输出上限、测试连接、另存为档案。
- 接口：`GET /api/llm`、`POST /api/llm`（`llm{...}` 更新 / `activate_profile` 切换 / `save_as` 另存）、`POST /api/llm/test`。

## 自检（坏了会自己发现）

```bat
.venv\Scripts\python -m aoa.selfcheck            :: 只体检
.venv\Scripts\python -m aoa.selfcheck --repair   :: 体检 + 自愈（回退到快照或基线）
.venv\Scripts\python smoke_test.py               :: mock 模型跑一轮核心自检（25 项）
```

- 自检项：页面关键 id 唯一（防登录后空白）、`<script>` 配对、内联 JS 语法、全量 py 编译、记忆种子、健康接口。
- 自愈：坏文件回退到最近快照 → 基线副本（`data/selfcheck/baseline/`）；教训写入 `memory/p7_global_lessons.md`。
- 结果：`docs/code_map/incident.json`、`data/selfcheck/last.json`、审计 `selfcheck.*`。

## 扩展：给核心接新能力（不改内核）

1. **加动作**：新建 `aoa/hands/xxx.py`（不以 `_` 开头），用 `register_action({... "run": fn})` 注册，声明 `kind`(read/write)、`risk`、`min_scope`；重启后自动发现。照抄 `aoa/hands/_example.py`。
   - 外部系统：标 `"external": True` 且只能 `kind="read"`（注册阶段硬拦截写动作）；凭证只从环境变量/配置读，不进 prompt。
2. **页面/整页工具**：`page.widget_add`（kpi/bar/line/ring/note/links/notice/task/iframe）；复杂交互用 `page.app_write` 写整页 HTML（`/grpapp/<name>`）+ `page.fullscreen` 全屏接管。
3. **接外部数据**：`config.datasources` 加配置，在 hand 里读；没配就静默「未配置」。
4. **换组织/登录**：`auth.hosts/domain` 接 LDAP/AD；`org.py::_people()` 接通讯录；`access` 配管理员与范围。
5. **模型能力**：换大上下文模型后改 `llm.openai.context_window/model_label` 与 `loop.*` 基线。

## 安全边界（随内核自带，别拆）

> 护栏不是限制它，是**让"敢让它改自己"这件事成立的前提**——没有下面这些，没人敢让一个 Agent 改自己的代码。

- 风险等级由动作预设，模型只能建议加严不能降级；危险动作二次确认。
- 写前快照 + 失败还原；`.py` 编辑做语法+导入+内嵌 JS 校验；`files.revert` 可回滚。
- 文件/命令白名单、灾难命令拦截、路径防穿越、密钥字段脱敏（`***`）。
- 外部系统写操作在注册阶段即拒绝（除非显式授权白名单）。
- 页面 iframe 只允许 `/grpapp/<name>` 或 `http(s)`；全屏接管也只允许这两类。
- 自检会自己回退坏文件，但**只回退、不改逻辑**；连续 2 次失败才触发修复。

## 文件说明

```
deploy.bat             Windows 一键部署（建 venv + 装依赖 + 启动 + 打开浏览器）
run.bat                已经装好后的启动脚本
config.json            中性配置（可跑；先改账号密码/secret 与 llm）
config.example.json    可选项清单
smoke_test.py          核心自检（mock 模型，不烧 token）
aoa/                   核心代码 + hands 插件
   aoa/CODE_MAP.md     模块职责 + 动作清单 + 修改食谱
data/  memory/  snapshots/   运行数据（已被 .gitignore 排除，不要提交）
```

## 许可

MIT（见 LICENSE）。
