# AOA Core 代码地图（改代码前先读这份）

## 一次请求的数据流

`server.py /api/chat → core.run_round → 召回(memory.recall_items) → 选读(_read_items) → [判断(llm JSON) → 执行(hands 动作) → 观测回传] × ≤max_rounds → 记忆(lesson/todo) → 答复`

每个动作在 `aoa/hands/*.py` 用 `register_action` 注册，内核只读动作目录不感知业务；新增能力 = 加一个 hand，不用改 core。

## 核心模块

- `auth.py`：本地账号 / LDAP 登录 + 无状态签名 token
- `background.py`：后台空闲自学习（默认关；空闲即学/有人来即停/断点续读）
- `cancel.py`：对话/任务取消（用户点停止）
- `chats.py`：多会话（置顶/改名/删除/搜索/相似问法/首答缓存）
- `code_scanner.py`：代码地图扫描（cron 可选）
- `code_self_repair.py`：小步自修（cron 可选，跳过敏感文件）
- `config.py`：配置加载（AAO_CONFIG 覆盖）+ pdir 相对路径解析 + check 体检
- `conv.py`：群聊会话 + 消息 + 成员 + 观察者调度 + 群目标
- `core.py`：自主循环 run_round（每轮注入提示词/环境块/页面快照/进度账本/观察窗）
- `core_prompt.py`：_DESIGN、_sys_a/_sys_b 提示词、_env_block 运行环境块、_phase_block/_ledger_text/_obs_window、答复清洗
- `docread.py`：文档文本抽取（PDF/Word/Excel/PPT/DXF/DWG/文本/压缩包）
- `feedback.py`：回答反馈（赞/踩）
- `group_observe.py`：群聊观察者（不@也能判断说/问/记/静默；冷却/去重/编造校验）
- `grouppage.py`：群共享页签配置（tab doc/board、widgets、goal、rev 历史与回滚）
- `guard.py`：风险分级、写前快照/回滚、文件与命令白名单、脱敏、路径防护
- `idle_review.py`：空闲自省报告（audit/对话/未完成任务/页面体检）
- `ldap.py`：LDAP simple bind（通用）
- `limits.py`：自主预算：config 基线 + data/limits_override.json 覆盖 + CAPS/FLOORS 硬上限
- `llm.py`：OpenAI 兼容 /chat/completions 调用 + 兜底 + health
- `mcp.py`：MCP 客户端（stdio MCP servers/tools/call）
- `memory.py`：分层记忆 p7_*.md + p7_files.json 索引 + 种子 + 体检；recall_items 按权限分级
- `mytools.py`：员工「我的工具」（calc/action/guide，tool.make/run/remove）
- `notices.py`：站内通知（铃铛）
- `org.py`：可选静态人员表（org.people）；接 HR/通讯录替换 _people()
- `pclink.py`：手机↔PC 联动（配对/任务/权限/在线态）
- `prefs.py`：用户长期偏好
- `preview.py`：文件/图片/PDF 预览
- `protocol.py`：严格 JSON 协议 + 兜底解析（代码块/中文引号/尾逗号/截断）
- `rbac.py`：scope(self/dept/all) 推导 + 三级页面权限
- `reminders.py`：提醒调度线程
- `restart.py`：sys.restart 自重启（答复后延迟重启）
- `server.py`：HTTP 门面：静态页/登录/对话 SSE/页面/群聊/审批/记忆/工具/PC联动 路由
- `signals.py`：自建探针线程（磁盘/内存/负载）→ signals 表
- `store.py`：SQLite（audit/tickets/signals/messages/page_configs/page_revs/tools/chats/notices/reminders/feedback/group_pages/group_page_revs）
- `taskstate.py`：未完成任务状态（续作注入）
- `tickets.py`：审批单（pending/approved/rejected/stale）
- `tools.py`：工具资产归属/共享/离职继承（基于 org 状态）
- `trustguard.py`：话题边界固定话术（不调用模型）
- `ui.py`：单文件前端（无 CDN/无构建）：对话、多会话、页面渲染、群聊页签、工具弹窗、暗色、移动端
- `ui_check.py`：页面体检 token 辅助

## 动作清单（80 个，按 id 排序）

- `alerts.close`（write / medium）：手动关闭未关闭的告警信号（按 kind 或 all=true）；只是把信号标记关闭，探针条件未恢复会再次生成；彻底停探针用 signals.set
- `alerts.list`（read / low）：查看探针产生、尚未关闭的告警信号（只读；同时显示探针是否启用/巡检间隔）
- `approvals.list`（read / low）：查看当前页面可见的审批单与状态（只读；发起/通过与拒绝走审批流状态机）
- `audit.inspect`（read / low）：（仅管理员）统计最近 N 天自己的动作/失败/重复读/风险拦截，并给出改进提示；只读审计表
- `files.edit`（write / high）：（仅管理员）在部署根目录下的文件里把 old 片段替换为 new（默认只替换唯一一处，多处须 replace_all=true）；程序容忍空白/换行差异并兼容 from/to、find/replace 等别名；写前快照，.py 语法+导入+
- `files.history`（read / low）：列出某文件的历史快照（id/大小/时间/是否新建标记），用于 files.revert 指定 to=<id>；按完整路径隔离，不会串同名文件
- `files.list`（read / low）：列出部署根目录（部署根目录）下的文件与子目录（只读；data/snapshots 等数据目录禁止读取）
- `files.publish`（write / low）：（仅管理员）把已生成好的文档/表格/PPT/PDF/CSV/图片/压缩包（允许根目录内，≤20MB，扩展名白名单）发布到对话里成为可下载的文件卡片：返回 [file:/uploads/...|原名|大小] 标记，把它原样放进最终 answe
- `files.read`（read / low）：读取部署根目录内的文本文件（只读；密钥/口令字段自动脱敏）。单次输出最多约 12000 字符（仅单次窗口，不限总量/位置）：超长会截断并返回 offset 续读提示，可改用 start_line/lines 或 offset/limit 任
- `files.revert`（write / medium）：（仅管理员）把文件恢复为最近一次写前快照（或指定 to=<快照id>）；新建文件按新建标记回退=删除；.py 回退后导入校验失败自动保持原样；需 sys.restart 生效
- `files.search`（read / low）：在部署根目录内按正则/关键词搜索文本文件并返回 文件:行号:内容（只读，最多 40 条）
- `files.write`（write / high）：（仅管理员）整文件写入部署根目录下的代码或配置（含核心文件，如 core_prompt.py / guard.py / config.json；核心文件过语义护栏，只拦清空/砍废/删安全锚点/降级 stub）；写前自动快照，.py 做语法+导入校验失败自动还原；改完用 sys.restart 生效（本轮答复后重启）
- `grp.goal_set`（write / low）：（群聊内）写入/更新本群的目标卡：who 给谁用 / what 这个群或页面要解决什么 / rules 口径与约束。群聊里做看板/工具/长期任务前必须先有群目标（程序实时注入上下文，长期有效）
- `grp.history`（read / low）：（群聊内）读取本群最近的公开讨论消息（姓名：内容），用于整理纪要/汇总方案/做工具前核对讨论内容。
- `grp.page`（read / low）：（群聊内）查看本群共享页签现状：有哪些页签、每页内容/组件摘要。建/改页签前先看一眼。
- `grp.revs`（read / low）：（群聊内）查看本群共享页签的修改历史（rev/时间/谁改的/摘要），配合 grp.rollback 用。
- `grp.rollback`（write / low）：（群聊内）把本群共享页签回滚到某个历史版本（生成新版本，不丢历史）。
- `grp.tab_add`（write / low）：（群聊内）给本群新建一个共享页签（全群成员可见）。kind=doc 文档型：md 写 Markdown（纪要/方案/清单）；kind=board 工具看板型：可带 widgets 初始组件（note/kpi/table/list/links
- `grp.tab_remove`（write / low）：（群聊内）删除本群某个共享页签（可 grp.rollback 找回）。
- `grp.tab_update`（write / low）：（群聊内）改本群共享页签：改标题（title/new_title）、整篇替换文档内容（md）、或在文档末尾追加（append）；只传要改的字段。文档型页签（doc）用这个改正文。
- `grp.widget_add`（write / low）：（群聊内）往本群的 board 类页签（工具看板）里加一个组件。type：note 说明文本 / kpi 指标卡(items) / table 表格(cols,rows) / list 清单(items[{label,value,done}
- `grp.widget_remove`（write / low）：（群聊内）从某个 board 页签删掉一个组件。
- `grp.widget_update`（write / low）：（群聊内）修改某 board 页签里的组件：只传要改的字段（title/text/items/items_add/cols/rows/rows_add/fields/formula/result_label/desc 等）；改动小步做，不要
- `logs.journal`（read / low）：读取指定 systemd 单元的最近日志（只读，敏感字段自动脱敏）
- `mcp.call`（write / high）：（仅管理员）调用已登记 MCP 服务器的某个工具；风险按高处理，正式审批模式下会生成审批单，通过后才执行；不确定参数先 mcp.tools 看 inputSchema
- `mcp.servers`（read / low）：（仅管理员）列出 config.datasources.mcp.servers 里登记的 MCP 服务器（stdio）与用法
- `mcp.tools`（read / low）：（仅管理员）列出某个/全部已登记 MCP 服务器提供的工具（名称/说明/参数）
- `memory.append`（write / medium）：向分层记忆追加一条（写前快照）；管理员可写全部 p7_*.md，普通账号仅自己的 p7_card_<账号>_*；只记已验证的事实/可复用经验
- `memory.forget`（write / medium）：删除一条分层记忆文件（删除前快照；基础文件 self/map/global_lessons/33card 不允许删，可 update）
- `memory.health`（read / low）：（只读，程序只提示不改内容）检查自己的 p7 记忆卡片：体积/条目数是否接近或超过上限、是否有过长条目、是否缺日期来源；提示后由你自己决定怎么合并精简（memory.update）
- `memory.list`（read / low）：列出 AI 自己的分层记忆文件（p7_*.md：self/map/lessons/model/card）及标题、大小、更新时间
- `memory.read`（read / low）：读取一条分层记忆（自己的 p7_*.md；可按 name 或 key=self/map/lessons/model/card:<对象>）
- `memory.update`（write / medium）：整文件改写一条分层记忆（写前快照；管理员可改全部，普通账号仅自己的 p7_card_<账号>_*）
- `netdiag.dns`（read / low）：用本机解析器解析白名单后缀域名（只读）
- `netdiag.ping`（read / low）：对白名单主机做 2 次 ICMP ping 连通性与时延（只读诊断）
- `netdiag.tcp`（read / low）：对白名单主机的白名单端口做一次 TCP 连接测试（只读，非扫描）
- `netwatch.latest`（read / low）：读取 netwatch 采集器最新一轮站点链路健康（健康状态/丢包/时延/会话数，只读）
- `page.get`（read / low）：查看当前页面的定制配置（样式 + 已加组件）与可用组件类型；个人页只看自己的，部门页看本部门，公司页看全公司
- `page.history`（read / low）：查看当前页面配置的历史版本（rev 列表）
- `page.panel_layout`（write / low）：调整页面内置面板（pageinfo 当前页面 / scope 数据范围 / signals 告警信号 / pending 待审批 / memory 分层记忆）的位置、标题或隐藏：pos=side 左侧栏（默认）/ main 聊天区上方 / 
- `page.reset`（write / low）：把当前页面配置重置为默认（清空样式与组件；个人页只影响自己；可回滚）
- `page.rollback`（write / low）：把当前页面配置回滚到指定 rev 历史版本（回滚本身也生成新版本）
- `page.style`（write / low）：修改当前页面样式（美化）：主色/背景色/横幅标题/副标题/密度；个人页只影响自己，部门页仅部门负责人，公司页仅管理员（开发期低危直改）
- `page.tab_add`（write / low）：在当前页面顶部新增一个自定义专用标签页（如「工作台」「值班台」），之后用 page.widget_layout/page.widget_add 把组件放进去（position=tab:<id>）；个人页只影响自己，部门页部门负责人，公司页管
- `page.tab_remove`（write / low）：删除当前页面的一个自定义标签页；标签页内组件移回 main（不丢组件）
- `page.tab_update`（write / low）：重命名当前页面的一个自定义标签页
- `page.widget_add`（write / low）：给当前页面加一个组件：kpi 指标卡 / bar 条形图 / line 折线图 / ring 环形进度 / note 便签文本 / links 常用工具链接；可指定 position=main（聊天区上方，默认）/ sidebar（右侧工具
- `page.widget_layout`（write / low）：一次把多个组件调到 main（聊天区上方）/ sidebar（右侧工具栏）/ tab:<标签页id>（专用标签页，先 page.tab_add）；可混排；个人页只影响自己
- `page.widget_remove`（write / low）：按组件 id 或 title 删除当前页面上的一个组件
- `page.widget_update`（write / low）：按组件 id 或 title 更新已有组件的标题/数据/列宽/位置 position（main|sidebar|tab:<标签页id>）；只改位置不需要删除重建
- `pc.grant`（write / medium）：【仅在员工本人明确要求时调用】员工是办公电脑的主人：用这个动作给自己的 PC 助手授权允许的动作（list_dir/read_file/write_file/replace_text/create_file）与工作目录（roots），或收回
- `pc.remote`（write / medium）：让同账号在线的 PC 助手执行文件操作（只能做员工本人已在这台电脑上授权的动作、在已授权目录内）：list_dir 列目录 / read_file 读文件 / replace_text 替换文本 / write_file 写文件 / cre
- `pc.status`（read / low）：查看当前账号下有哪些设备在线（PC 浏览器 / PC 助手 / 手机），以及各台 PC 已授权的动作和目录（授权由员工本人决定）
- `pref.clear`（write / low）：清空当前账号自己的个人偏好（员工明确说不要了/清空时调用）
- `pref.get`（read / low）：查看当前账号自己设置的个人偏好（回答风格、称呼等）
- `pref.set`（write / low）：保存当前账号自己的长期偏好（如「回答简短些，先给结论」「称呼我小李」「报销类问题先列材料清单」）：只在员工自己提出这类长期要求时调用；只写本人偏好，不能改别人的；保存后会进入你服务该员工时的上下文。
- `procs.list`（read / low）：关键服务状态、CPU 占用 Top 进程、运行中的服务（只读）
- `procs.restart`（write / medium）：重启白名单内的非关键服务（中危写：需审批，批准后受写执行开关约束）
- `remind.add`（write / low）：给当前账号设一个到点提醒（站内通知）：员工说「下午5点提醒我交周报」「30分钟后提醒我回电话」「每天9点提醒我看看审批单」时调用。when 可直接填员工原话（支持：N分钟后 / N小时后 / 今天17:30 / 下午5点 / 明天9点 / 
- `remind.cancel`（write / low）：取消当前账号的一条待触发提醒（需要先 remind.list 拿编号）
- `remind.list`（read / low）：列出当前账号还没触发的定时提醒（编号、时间、内容）
- `self.check`（read / low）：（仅管理员）程序化自检；传 repair=true 自动回退坏文件到快照/基线并写教训
- `self.check_policy`（write / low）：（仅管理员）一句话调整自检/自愈策略：enabled、auto_repair、interval_sec、fail_streak、checks.{html,compile,memory,api}、reset
- `self.core_override`（write / danger）：（仅管理员）越线改核心文件：先出红色大警告与逐条后果，写前快照 + 完整备份 data/core_backup/，必须带 confirm="确认拆护栏" 等确认语才执行；validate=false 可跳过语法校验
- `self.config_set`（write / medium）：（仅管理员）按点路径改 config.local.json / config.json 任意键（自动选生效的本地配置），写前快照 + JSON 校验 + 即时重载
- `self.limits`（read / low）：查看当前模型能力（上下文窗口/输出上限）与自己当前生效的自主预算（轮次/每轮动作/观察窗口/读取截断/历史条数）、基线、覆盖值与程序硬上限
- `self.limits_set`（write / medium）：在程序硬上限内临时调整 AOA 自己的自主预算（写覆盖层 data/limits_override.json，重启保持；不动 config.json）：max_rounds/hard_max_rounds/conv_max_rounds/group_max_rounds/（hard_max_rounds 是轮次总闸，可抬到 CAPS 上限 60）
- `self.impact`（read / low）：（仅管理员）查自身模块依赖图，或推演「改某文件/配置/动作会引发什么后果」；只标重大功能缺失与重大卡点
- `self.review`（read / low）：（仅管理员）查看空闲自省报告：近期做过什么、对话有什么、未完成任务、改进建议（只读）
- `health.self`（read / low）：自我体检：进程/端口、模块加载失败、关键动作缺失、最近自检与自愈记录；回答「你自己还好吗」「有没有东西坏了」
- `self.heal`（write / medium，仅管理员）：一键按层自我修复——服务拉起、界面回退热重载、页面配置修正、自研页面停用、模块热重载、记忆重建；修不好如实报告，审计记 self.healer
- `page.app_health`（read / low）：体检 assets/grpapps 下自研整页：截断、script 未闭合、内联 JS 语法
- `ask.user`（read / low，所有人）：向用户提问的结构化选项框（question/title/options/allow_free）；前端渲染成独立小框，用户点选后把答案发回，下一轮继续
- `page.app_patch`（write / medium，仅管理员）：对自研整页做小块补丁（edits 多处替换 / 单处 old-new / append 追加到 </body> 前）；改完自动校验（截断/script 闭合/JS 语法），写前快照
- `files.edit` 支持批量 `edits:[{old,new},...]`，一次改多处只拍一次快照、只做一次校验
- `shell.exec`（write / high）：（仅管理员）在宿主机用 bash 执行任意命令并返回 stdout/stderr/exit（如 systemctl status、docker、ps、curl 本机端口、安装包）；默认 cwd=部署根目录（见运行环境块）；关机/格式化/删数
- `signals.set`（write / medium）：（仅管理员）修改 config.json 的 hands.signals：enabled=true/false（彻底开关探针巡检）、interval_sec、disk_warn_pct、mem_avail_warn_pct、load_war
- `signals.status`（read / low）：查看自建探针配置（是否启用、巡检间隔、磁盘/内存/负载阈值）与启用状态
- `ssh.dryrun`（read / low）：对远程命令做白名单/危险模式校验并输出执行预案；不连远端、不执行
- `ssh.exec`（write / high）：远程执行白名单命令（高危写；危险命令自动升为危险级；强制审批；写执行开关默认关闭）
- `status.snapshot`（read / low）：本机 CPU / 内存 / 磁盘 / 负载 / 关键服务 / Top 进程快照（只读）
- `sys.restart`（write / medium）：（仅管理员）登记在本轮答复完成后自动 systemctl restart aoa：files.write/files.edit 改完代码或 config.json 后调用，使改动生效；重启后刷新页面
- `tool.add`（write / low）：新增一个归属于我的工具（工具化资产，可被继承）；参数 name/kind/spec（url 或 items 等）
- `tool.inherit`（write / low）：认领离职同事的工具（复制到我或指定人名下，原记录保留追溯）
- `tool.inheritable`（read / low）：查看离职同事的工具（可认领）——部门负责人可看本部门离职者的，管理员可看全部
- `tool.list`（read / low）：查看自己名下的工具（归属于账号，可继承）
- `tool.make`（write / low）：把反复要办的事沉淀成我自己的可执行工具（mode=calc 计算器 / action 一键只读查询 / guide 做法说明）；同名会更新
- `tool.remove`（write / low）：删除我名下的某个工具（只能删自己的）
- `tool.run`（read / low）：直接执行我名下的工具（0 算力：calc 算结果、action 调只读动作、guide 返回做法）。员工提到某件重复事项且我的工具里有对应的，直接调它，不要重新推流程
- `tool.share`（write / low）：在职授权：把自己的工具共享给部门负责人只读可见
- `web.search`（read / medium）：（仅管理员）联网查公开资料（DuckDuckGo/Bing 兜底），返回标题/链接/摘要；外网不通会返回中文提示

## 常见修改食谱

- 改行为/规则：`core_prompt.py` 对应规则文本（注意保留 JSON 协议约束与安全红线）。
- 加动作：`aoa/hands/xxx.py` 写 `register_action`；外部系统加 `external: True` 且 `kind: read`。
- 改页面组件类型：`grouppage.py` WIDGET_TYPES/_norm_widget + `ui.py` grpWidgetHtml；个人页：`hands/pages.py` _widget_from + `ui.py` renderWidgetBody。
- 改预算/轮次：`config.json loop`（基线）与 `limits.py CAPS`（硬上限）；不要绕过 limits。
- 改模型：`config.json llm.openai`（base/key/model/context_window/max_output_tokens）。
- 改记忆结构/种子：`memory.py`（种子只在文件不存在时写入，不覆盖已自更新的内容）。
- 改前端：`ui.py` 单文件 HTML/CSS/JS；改完跑 `python3 smoke_test.py` 确认服务起来且无公司词/脚本错误。
