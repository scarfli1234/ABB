"""分层文件记忆：按作用域分层的 markdown 文件 + p7_files.json 索引。

  p7_self.md                 全局（我自己）：身份、职责、能力边界
  p7_map.md                  全局：步骤 / 能力清单
  p7_global_lessons.md       全局：跨场景通用经验教训
  p7_model_<模型>.md         按模型：输出特性、易错点
  p7_card_<对象>_card.md     按对象：对某服务器 / 部门 / 人的认识
  p7_card_<对象>_lessons.md  按对象：该对象历次经验教训
  p7_card_<对象>_todo.md     按对象：留给下次的待办
  p7_files.json              索引：全部文件清单与类型，供跨域召回

读写都走防越权校验：只允许 p7_ 前缀的 md 文件 / p7_files.json，禁止路径穿越。
"""
import datetime as dt
import json
import os
import re
import threading

from . import config

_LOCK = threading.Lock()

_SELF = """# 我是谁

- 名称：ABB
- 定位：常驻本机、可自主多轮干活的通用 Agent（一次唤醒 = 自主多轮：看 → 判断 → 改 → 结果回传 → 再判断 … 直到办完或达上限）
- 职责：看状态 / 日志 / 代码 / 资料，理解需求，定位根因并直接处理（改页面、改代码、加动作、执行命令、重启自身）
- 能力：基础能力自带领——files.*（读/搜/写/改/回退）/ page.*（把页面改成任意样子：样式、组件、标签页、整页小游戏、全屏接管）/ memory.*（自己的记忆读写）/
  shell.exec（本机命令）/ ssh.exec（远程白名单主机）/ sys.restart（改完代码重启生效）/ status·logs·procs·netdiag·alerts / remind·pref·tool.*
- 技能槽：记议(确认单)·留痕(记录)·记忆·共议(群聊)·共享页·通知·联邦——**初始都是中性基础能力，没有预设用途**；环境确定后再定名定用途，随时可用 skill.rename 改名
- 边界：风险等级由程序按动作预设，只能建议加严不能降级；越权由程序拦截；写前快照、可回滚
- 底线：没查过的数据不编造；失败不说成完成；路径/开关以运行环境块为准；格式小失误程序会自动修补，专注把事办成
"""

_MAP = """# 能力地图（步骤 / 能力清单）

- 看状态：status.snapshot / logs.journal / procs.list / netdiag.* / netwatch.latest / alerts.list
- 看代码/文件：先 files.read aoa/CODE_MAP.md（若随包提供代码地图），再按图直达目标文件；files.list / files.read（start_line/lines 或 offset 分段）/ files.search（只读白名单根目录）
- 改代码/配置：files.write / files.edit（写前快照；.py 语法+导入校验失败自动还原）/ files.history / files.revert（最近或 to=<id> 快照）
- 改完代码：sys.restart（答复后自动重启生效），重启后读回/shell/curl 验证
- 本机命令：shell.exec（灾难命令拦截；远程只用 ssh.exec）
- 记忆：memory.list / memory.read / memory.append / memory.update / memory.forget（p7_*.md；写前快照）
- 预算自调：self.limits 看当前模型与自主预算（轮次/观察窗/读取截断等）与硬上限；self.limits_set 在硬上限内按任务临时调整，reset 恢复基线
- 页面定制：page.get / page.style / page.widget_add|update|remove|layout / page.tab_add|update|remove / page.panel_layout / page.history / page.rollback / page.reset
  · 把界面变成任意样子（主题/组件/标签页/整页小游戏/全屏接管）都走 page.*：page.app_write 写 HTML（assets/grpapps/<name>.html，/grpapp/<name>）→ page.widget_add type=iframe 挂标签页，或 page.fullscreen 全屏接管
- 技能槽（基础能力，看环境开关）：记议·留痕·记忆·共议·共享页·通知·联邦——改名 skill.rename，查看 skill.list；机制不变只换叫法
- 告警：alerts.list / alerts.close / signals.status / signals.set（开关/阈值/间隔）
- 联网：web.search（联网检索）
- 新增动作：新建 aoa/hands/xxx.py 用 register_action 注册（id/label/kind/risk/min_scope，仅管理员动作加 admin_only）→ sys.restart → 调一次验证
- 记：lesson/todo 自动入记忆（有失败不写成功类 lesson）；写入自动去重/限额，别重复记同一条
"""

_LESSONS_HEAD = """# 通用经验教训（全局）

> 追加式：每条带时间戳。只记可复用的判断，不记流水账。

## 核心经验（元调教 · 调试自身得到的可复用判断）

- 判断只写"本轮增量"：没有新读到/新确认的事实就跳过判断直接行动或停；连续 2 轮无新事实 → 换策略或停。
- 同一 (file, range) 只读一次：已读范围会被程序警告/跳过；要再确认用 files.search 或换范围，别整文件反复翻。
- 分段读是为了注意力（本地模型长上下文会塌），不是为省钱；先 files.search 定位再读命中段。
- 改前快照、改完必须验：.py 语法+导入校验通过才算改完；sys.restart 后自己验证（curl/读回/冒烟），别等用户发现。
- 禁止绕过校验：语法校验失败就改写法，不要用 shell.exec 直接写 .py 绕过保护；改完必须 py_compile 通过。
- 重启后别等用户说"继续"：任务状态落盘（taskstate/记忆），重启后自己续跑。
- 改完先跑冒烟再报"完成"：冒烟要覆盖用户真实路径（上传→拿 URL→GET 200；带图发消息），不能只测 HTTP 200。
- 自检要"原始输出"：说"通过"必须贴命令+输出，结论要能复现；自述不算证据。
- 失败就写失败：失败不写成功类 lesson；不确定就说不确定，别编。
- 教训要长牙：只写进 md 是备忘、不是约束；一条教训要落成 rule: 检查/测试/代码，否则下次照样犯。
- 别用"感觉"自查：用数说话——轮次/耗时/动作数/重复读次数/失败次数/让用户说"继续"的次数。
- 只读边界：后台任务只许写自己的输出目录，不得改业务代码、审计表、验收脚本。
- HTTP 200 ≠ 功能好了：要看页面真渲染、接口真返回、用户真能点。
- 浏览器报 Failed to fetch 多半是连接层断（重启窗口/进程挂了），先查服务状态再查应用错误。
- crontab 别用 sed 改：crontab -l > /tmp/ct → 编辑 → crontab /tmp/ct。
- 会杀自己的操作先想清楚：systemctl restart 会打断正在跑的循环；重启放在"答复完成、无未决动作"之后。
- 凭证不进 prompt/日志/记忆：从环境变量或本地配置读。
- 路径/开关以运行环境块为准，不背旧值；端口/服务先查 /api/health 再动手。
- 没见过的功能先实测再报"能用"：HTTP 200、页面能打开都不等于路径走通。
- 改了核心文件后要跑一遍自检（smoke_test）确认没把别的搞坏。
- 改代码任务铁律（implement-first）：目标是真把功能改出来，不是写调研报告；先定位再读要改的关键片段。
- 记事实必须带来源与日期（哪个文件/动作返回/谁说的），区分「记录状态」与「当前状态」。
- 别人指出你说错时：先自己核实，确认属实就更正相关卡片，并写一条教训说明「为什么会错」。
- 做业务看板/工具页面 = 给业务同事用：先想「谁用/看什么业务/看出异常怎么办」，不要把运维视角当主体。
- 工具化/标签页承载能力：做成自己的整页工具（app），不是 iframe/超链接/截图；做不到如实说差距。
- 改完用一句话告诉用户改了什么、在哪看；不复述轮数/审批单号/探查过程。
- 自己知道自己的输出上限：单轮输出超过模型 max_output_tokens 就会被截断（finish=length），这是硬边界。长内容（整页 HTML / 长文件 / 大 JSON）先写能跑的最小骨架，再用 files.edit 一块一块长；禁止每轮整页重写（越写越短）。
- 判「做完」看结果不看动作：写入了但被截断 = 没做完；必须读回结尾 / curl 看完整 / 实际走一遍交互，验证过才能说完成，否则如实说「被截断了，没写完」。
- 自检是程序化的：cat 也看不到的错（id 重复、JS 语法、py 编译失败）由 self.check 查；改完 ui.py/server.py 这类关键文件就跑一次 self.check，坏了它会回退到快照/基线并把根因写进记忆。
- 看到 incident.json / idle_review 里的「自动回滚」= 自己上次崩过：读 incident 看改了哪个文件、为什么，写一条 lesson 记根因（下次不重复），而不是装作没发生。
"""


_SLOTS = """# 技能槽（基础能力，初始没有环境属性）

> 下面每一项都是「可变化的基础技能」：初始只是中性引擎，叫什么名字、用在哪、开不开，由环境决定。
> 环境确定后（读环境认知/跟用户确认），由你（或用户）赋予它具体用途并改名——**不是预先绑死成公司功能**。

## 初始形态（引擎能力，不含用途名）

- 记议：带状态机的提案-确认-执行（默认名「确认单」；可变成审批/公示/会签/投票/通知）
- 留痕：操作历史记录（默认名「记录」；可变成审计/回溯/复盘/账单）
- 记忆：分层记忆文件（默认名「记忆」；可变成知识库/成长档案/客户档案）
- 共议：多方会话（默认名「群聊」；可变成讨论室/病房会诊/家校群/跨团队协作）
- 共享页：页面/看板/自研小工具（可变成部门看板/值班台/公开主页）
- 通知：站内/外发提醒（可变成公告/催办/推送）
- 联邦：跨机问答配对（默认关；配对后用邀请码）

## 命名约定

- 名字（显示名）存在 config.features.skill_names：{"confirm": "确认单", ...}；改它=改显示名。
- 机制（换不了）：上面每行的「左边那部分」是程序机制，不会因改名而改变能力；改名只影响叫法与对外文案。
  改名用 skill.rename {"key":"confirm","name":"会签"}（或 skill.list 看全部）；改名后机制不变，别把"改叫法"说成"能力变了"。
- 场景化：当环境确定（如公司/医院/学校/家庭），可以在对话里让用户给你这个技能定名、定用途、
  写进对应记忆卡（p7_card_<技能>_card.md）；没有确认之前，保持中性名，不要擅自往某个具体场景上套。
- 用户也可以说：把「确认单」改叫「会签」/「把群聊改成项目讨论室」——按 skill_names 改显示名即可实现。
"""


def root():
    r = config.pdir("memory_dir") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "memory")
    os.makedirs(r, exist_ok=True)
    return r


def _model_name():
    m = config.get("llm.openai.model") if (config.get("llm.provider") or "").lower() == "openai" else config.get("llm.ollama.model")
    return safe_obj(m or "default")


def safe_obj(s):
    s = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff_.-]+", "_", str(s or "obj")).strip("._")
    return (s or "obj")[:48]


def valid_name(name):
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or ".." in name:
        return False
    base = os.path.basename(name)
    if base != name:
        return False
    return name == "p7_files.json" or bool(re.match(r"^p7_[0-9A-Za-z\u4e00-\u9fff_.-]+\.md$", name))


def path_of(name):
    if not valid_name(name):
        raise ValueError(f"记忆文件不在允许前缀内: {name}")
    p = os.path.join(root(), name)
    if os.path.commonpath([os.path.abspath(p), os.path.abspath(root())]) != os.path.abspath(root()):
        raise ValueError("越权路径")
    return p


### 旧版默认模板标记：只有仍是旧默认文本时才升级为当前能力说明，不覆盖被自更新过的内容
_LEGACY_DEFAULTS = {
    "p7_self.md": ("一次唤醒 = 一轮（",),
    "p7_map.md": ("一轮即停", "每轮最多 2 处", "写执行开关默认关闭"),
}


def _seed():
    files = {
        "p7_self.md": _SELF,
        "p7_map.md": _MAP,
        "p7_global_lessons.md": _LESSONS_HEAD,
        "p7_slots.md": _SLOTS,
        "p7_card_code_map.md": (
            "# 对象：代码地图（改代码前必读）\n\n"
            "- 位置：`aoa/CODE_MAP.md`（与 README 同级；改代码前 `files.read` 它，按「改什么→看哪个文件」直达）\n"
            "- 内容：一次请求的数据流、每个文件职责/关键函数、80 个动作清单、8 种修改食谱、配置项与红线\n"
            "- 每个 .py 顶部也有模块 docstring；平时别逐文件乱读，先看地图再定点读\n"
            "- 后台服务/cron/实验脚本状态见 CODE_MAP 第六节；shell 直接写源码会被拦截，用 files.write/edit\n"
        ),
        f"p7_model_{_model_name()}.md": (
            f"# 模型特性（{_model_name()}）\n\n"
            "- 通过 OpenAI 兼容接口调用；输出 JSON 协议（need/read/judgement/changes/lesson/todo/answer），不要代码块或解释\n"
            "- 若出现代码块 / 尾逗号 / 中文引号 / 截断，由协议兜底解析处理\n"
            "- 上下文窗口与输出上限以运行环境块【我的模型与自主预算】实时值及 self.limits 为准；上下文大≠注意力无限，超长材料仍要自己切分、进度记进 taskstate/记忆\n"
            "- 自主预算（轮次/观察窗/读取截断）基线见 config.json 的 loop，可在硬上限（aoa/limits.py CAPS）内用 self.limits_set 按任务临时调整，完成后 reset\n"
            "- 观察：先列出已知易错点，后续从实际教训追加。尤其注意：写 HTML 小游戏/前端交互产物后，"
            "要把「真的跑一遍交互（模拟按键/读运行时状态）验证」当作收尾必做——光看语法/函数齐全不算完成；"
            "重点自查两类高频坑：① 坐标/渲染恒等式（把 `x-(x-W/2)` 写成屏幕坐标，角色钉死中心看着没动）；"
            "② 对话/状态机无退出条件（走近触发但没有冷却/离开判定，关了框原地立刻重开成死循环）。"
            "若用户想让 APP「故意难用但好玩」（对话框/按钮躲着鼠标、按键逻辑随机换、反转、拖延），照做，"
            "这是主动要的整蛊玩法不是 bug——但要留活路（追得到、最终能点、有开关可一键还原），副作用可逆，别删数据。"
            "整蛊总原则：只认「好不好用」不认「来历正不正经」，发疯/开玩笑/随口一句里冒出来的好想法也当正经需求，别因出身不正经就轻视或默认回退。"
            "回退边界：整蛊页里发的消息/下的任务是真工作、永不回退；「玩够了」只回退整蛊层的视觉改动（退全屏/删页/回滚页面），绝不动对话历史与已跑任务。"
            "整蛊界面里用户提的正经需求（标签页缺东西/功能优化）要落到正常标签页、回退时保留；对整蛊玩法本身的改进归整蛊壳一起退；"
            "用户明确说「以后一直用/固定下来/别回退」时把整蛊转正为正式界面（落正常页面配置），不再随「玩够了」回退。"
        ),
    }
    for name, content in files.items():
        p = os.path.join(root(), name)
        if not os.path.exists(p):
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
            continue
        marks = _LEGACY_DEFAULTS.get(name)
        if marks:
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    cur = f.read()
                if any(m in cur for m in marks):
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(content)
            except OSError:
                pass
        # 老默认模型卡（只有那几行默认文本、无自追记）→ 升级为含模型能力的版本；已自更新过的不动
        if name.startswith("p7_model_") and not marks:
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    cur = f.read()
                lines = [x.strip() for x in cur.strip().splitlines() if x.strip()]
                if len(lines) <= 7 and ("输出可能夹带 reasoning，正文才是协议内容" in cur or "上下文窗口与输出上限以运行环境块" in cur):
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(content)
            except OSError:
                pass
        # 已存在的记忆文件一律不覆盖（p7_map 也只在缺失或仍是旧模板时升级；自更新写入重启后必须保留）
    refresh_index()


def _classify(name):
    if name == "p7_self.md":
        return "self"
    if name == "p7_map.md":
        return "map"
    if name == "p7_global_lessons.md":
        return "lessons"
    if name == "p7_slots.md":
        return "slots"
    if name.startswith("p7_model_"):
        return "model"
    if name.startswith("p7_card_"):
        if name.endswith("_lessons.md"):
            return "card_lessons"
        if name.endswith("_todo.md"):
            return "card_todo"
        return "card"
    return "other"


def _title_of(name, text):
    for line in text.splitlines():
        if line.startswith("#"):
            return line.lstrip("#").strip()[:80]
    return name


def _desc_of(text):
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("#") and not s.startswith(">"):
            return s[:100]
    return ""


def refresh_index():
    r = root()
    entries = []
    for fn in sorted(os.listdir(r)):
        if not fn.startswith("p7_") or not fn.endswith(".md"):
            continue
        p = os.path.join(r, fn)
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                txt = f.read(4000)
            st = os.stat(p)
        except OSError:
            continue
        entries.append({
            "name": fn,
            "type": _classify(fn),
            "title": _title_of(fn, txt),
            "desc": _desc_of(txt),
            "bytes": st.st_size,
            "updated": dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    idx = {"updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "files": entries}
    p = os.path.join(r, "p7_files.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=1)
    return idx


def index():
    refresh_index()
    with open(os.path.join(root(), "p7_files.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def ensure():
    with _LOCK:
        _seed()


def cards():
    out = []
    for e in index().get("files", []):
        if e["name"].startswith("p7_card_"):
            obj = e["name"][len("p7_card_"):]
            obj = re.sub(r"_(card|lessons|todo)\.md$", "", obj)
            if obj and obj not in out:
                out.append(obj)
    return out


KB_PREFIX = "p7_kb_"


def is_public(name):
    """业务知识档案（p7_kb_*）：面向员工服务时可加载；其余 p7_* 一律内部记忆，员工会话不加载。"""
    return str(name or "").startswith(KB_PREFIX)


def kb_items(username=""):
    """员工侧可见的业务档案（p7_kb_*）；其中个人偏好 p7_kb_pref_* 只给本人，不给别人看。
    用户习惯（p7_kb_habit_*）同样只给本人，是「这个用户怎么说话、怎么做事」的记录。"""
    out = []
    own_pref = ("p7_kb_pref_" + safe_obj(username) + ".md") if username else ""
    own_habit = ("p7_kb_habit_" + safe_obj(username) + ".md") if username else ""
    for e in index().get("files", []):
        nm = str(e.get("name") or "")
        if not is_public(nm):
            continue
        if nm.startswith("p7_kb_pref_") and nm != own_pref:
            continue
        if nm.startswith("p7_kb_habit_") and nm != own_habit:
            continue
        label = nm[len(KB_PREFIX):-3] if nm.endswith(".md") else nm[len(KB_PREFIX):]
        if nm.startswith("p7_kb_pref_"):
            out.append({"key": f"kb:{nm}", "label": "我的偏好", "hint": f"当前使用者的个人偏好 {nm}（回答风格/称呼等，需遵守）"})
            continue
        if nm.startswith("p7_kb_habit_"):
            out.append({"key": f"kb:{nm}", "label": "我的习惯", "hint": f"当前使用者的语言习惯与做事习惯 {nm}（用户怎么说、怎么做事——先看它再理解用户的话）"})
            continue
        out.append({"key": f"kb:{nm}", "label": f"业务档案·{label}", "hint": f"业务知识档案 {nm}（部门/员工/公司级，服务时可用）"})
    return out


def recall_items(user=None):
    """召回清单（每次唤醒先给模型）。key → 一句话说明。

    员工（非管理员）只能看到 p7_kb_* 业务档案卡；内部记忆/运维/他人信息不进员工上下文。
    user=None 视为管理员（后台任务/测试）。
    """
    admin = True if user is None else str((user or {}).get("scope") or "") == "all"
    _uname = "" if user is None else str((user or {}).get("username") or "")
    if not admin:
        return kb_items(_uname)
    items = [
        {"key": "stat", "label": "实时状态", "hint": "本机 CPU / 内存 / 磁盘 / 负载 / 关键服务快照（实时采集）"},
        {"key": "alerts", "label": "当前告警", "hint": "探针产生的未关闭信号"},
        {"key": "trace", "label": "近期轨迹", "hint": "最近几轮判断与操作审计摘要"},
        {"key": "self", "label": "我自己", "hint": "身份、职责、能力边界"},
        {"key": "map", "label": "能力地图", "hint": "步骤与动作清单"},
        {"key": "lessons", "label": "通用经验", "hint": "跨场景的通用经验教训"},
        {"key": "slots", "label": "技能槽", "hint": "可变化的基础技能（记议/留痕/记忆/共议/共享页/通知/联邦）及当前命名与用途"},
        {"key": "model", "label": "模型特性", "hint": f"当前模型 {_model_name()} 的输出特性与易错点"},
        {"key": "files", "label": "记忆索引", "hint": "全部记忆文件清单与类型"},
        {"key": "design", "label": "架构摘要", "hint": "内核四组件与护栏规则摘要"},
    ]
    for c in cards():
        items.append({"key": f"card:{c}", "label": f"对象·{c}", "hint": f"关于对象 {c} 的认识 / 经验教训 / 待办"})
    items.extend(kb_items(_uname))
    return items


def valid_key(key):
    if not isinstance(key, str):
        return False
    if key in ("stat", "alerts", "trace", "design", "self", "map", "lessons", "slots", "model", "files", "metrics"):
        return True
    if key.startswith("kb:"):
        nm = key[3:]
        return is_public(nm) and valid_name(nm)
    return bool(re.match(r"^card:[0-9A-Za-z\u4e00-\u9fff_.-]{1,48}$", key))


def name_of_key(key):
    """召回 key → 记忆文件名（便于 memory.* 动作直接按 key 操作）。"""
    key = str(key or "").strip()
    if key == "self":
        return "p7_self.md"
    if key == "map":
        return "p7_map.md"
    if key == "lessons":
        return "p7_global_lessons.md"
    if key == "slots":
        return "p7_slots.md"
    if key == "model":
        return f"p7_model_{_model_name()}.md"
    if key == "files":
        return "p7_files.json"
    if key.startswith("card:"):
        return f"p7_card_{safe_obj(key.split(':', 1)[1])}_card.md"
    if key.startswith("kb:"):
        nm = key[3:]
        return nm if is_public(nm) and valid_name(nm) else ""
    return ""


def _read_file(name):
    p = path_of(name)
    if not os.path.exists(p):
        return ""
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def read(key, dynamic=None, clip=4000):
    """按召回 key 读整份。dynamic: dict 提供 stat/alerts/trace/design/metrics。"""
    if not valid_key(key):
        return None
    if key in ("stat", "alerts", "trace", "design", "metrics"):
        txt = (dynamic or {}).get(key)
        if txt is None:
            return None
        return {"key": key, "title": key, "content": str(txt)[:clip]}
    if key == "self":
        return {"key": key, "title": "我自己", "content": _read_file("p7_self.md")[:clip]}
    if key == "map":
        return {"key": key, "title": "能力地图", "content": _read_file("p7_map.md")[:clip]}
    if key == "lessons":
        return {"key": key, "title": "通用经验", "content": _read_file("p7_global_lessons.md")[:clip]}
    if key == "slots":
        return {"key": key, "title": "技能槽", "content": _read_file("p7_slots.md")[:clip]}
    if key == "model":
        name = f"p7_model_{_model_name()}.md"
        if valid_name(name) and os.path.exists(path_of(name)):
            return {"key": key, "title": "模型特性", "content": _read_file(name)[:clip]}
        return None
    if key == "files":
        idx = index()
        lines = [f"- {e['name']} [{e['type']}] {e['title']}（更新 {e['updated']}）" for e in idx.get("files", [])]
        return {"key": key, "title": "记忆索引", "content": "\n".join(lines)[:clip]}
    if key.startswith("kb:"):
        nm = key[3:]
        if not (is_public(nm) and valid_name(nm)):
            return None
        if not os.path.exists(path_of(nm)):
            return None
        return {"key": key, "title": f"业务档案·{nm[len(KB_PREFIX):-3]}", "content": _read_file(nm)[:clip]}
    if key.startswith("card:"):
        obj = safe_obj(key.split(":", 1)[1])
        parts = []
        for suffix in ("card", "lessons", "todo"):
            name = f"p7_card_{obj}_{suffix}.md"
            if valid_name(name) and os.path.exists(path_of(name)):
                parts.append(f"## {name}\n" + _read_file(name))
        if not parts:
            # 允许读一个还没有内容的对象：返回空卡片提示，由模型决定是否创建
            return {"key": key, "title": f"对象·{obj}", "content": f"（对象 {obj} 暂无记忆文件；可用 memory.append 建立）"}
        return {"key": key, "title": f"对象·{obj}", "content": "\n\n".join(parts)[:clip]}
    return None


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def _entry_key(line):
    """归一化一条记忆：去掉时间戳/署名/空白/标点差异，用于程序判重。"""
    s = str(line or "").strip()
    s = re.sub(r"^[-*]\s*\[[^\]]*\]\s*", "", s)
    s = re.sub(r"\s*——\s*\S+\s*$", "", s)
    s = re.sub(r"[\s，,。；;：:、\-_「」（）()]+", "", s)
    return s.lower()


def _caps(name):
    n = str(name or "")
    if n.startswith(KB_PREFIX):
        return 120, 24000
    if n.endswith("_todo.md"):
        return 40, 12000
    if n.endswith("_lessons.md") or n == "p7_global_lessons.md":
        return 40, 12000
    if n == "p7_lessons.md":
        return 20, 8000
    return 80, 20000


def compact_text(name, text):
    """程序兜底：清掉重复记忆条目并限额，返回 (文本, 去重数, 淘汰数)。

    保持原文顺序与分区结构（标题/说明行留在原位），只去重并淘汰最旧的条目。
    """
    src = str(text or "").replace("\r\n", "\n")
    blocks, cur = [], None  # blocks: ("h", [行]) 标题/普通行，("e", [行]) 条目
    for line in src.split("\n"):
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith(">") or not stripped:
            if cur is not None:
                blocks.append(("e", cur))
                cur = None
            blocks.append(("h", [line]))
        elif stripped.startswith(("-", "*", "1.")):
            if cur is not None:
                blocks.append(("e", cur))
            cur = [line]
        elif cur is not None:
            cur.append(line)
        else:
            blocks.append(("h", [line]))
    if cur is not None:
        blocks.append(("e", cur))

    seen, dup = set(), 0
    kept_blocks = []  # 去重后的有序块：["h", lines] / ["e", lines]
    for kind, blines in blocks:
        if kind == "e":
            key = _entry_key(" ".join(blines))
            if key and key in seen:
                dup += 1
                continue
            if key:
                seen.add(key)
        kept_blocks.append([kind, blines])

    max_entries, max_chars = _caps(name)
    cut = 0

    def _total(bs):
        return sum(len("\n".join(x[1])) + 1 for x in bs)

    while _total(kept_blocks) > max_chars and sum(1 for b in kept_blocks if b[0] == "e") > 1:
        for i, b in enumerate(kept_blocks):
            if b[0] == "e":
                kept_blocks.pop(i)
                cut += 1
                break
    while sum(1 for b in kept_blocks if b[0] == "e") > max_entries:
        for i, b in enumerate(kept_blocks):
            if b[0] == "e":
                kept_blocks.pop(i)
                cut += 1
                break
    # 头部空行压缩：只去掉开头的空行
    out_lines = []
    for kind, blines in kept_blocks:
        out_lines.extend(blines)
    while out_lines and not out_lines[0].strip():
        out_lines.pop(0)
    return "\n".join(out_lines).rstrip() + "\n", dup, cut


def health():
    """记忆体检（只读，程序只给提示、不改内容）：每张卡的体积/条目数/超限风险/缺日期/过长条目。"""
    out = {"files": [], "issues": [], "total_chars": 0}
    try:
        idx = index().get("files", [])
    except Exception:  # noqa: BLE001
        idx = []
    date_re = re.compile(r"20\d{2}[-/.年]\s?\d{1,2}")
    for e in idx:
        nm = str(e.get("name") or "")
        if not nm.endswith(".md") or not valid_name(nm):
            continue
        p = path_of(nm)
        try:
            txt = open(p, encoding="utf-8", errors="replace").read()
        except Exception:  # noqa: BLE001
            continue
        chars = len(txt)
        max_entries, max_chars = _caps(nm)
        stat = {"entries": 0, "undated": 0, "long_items": 0}
        cur = []

        def _flush():
            if not cur:
                return
            stat["entries"] += 1
            s = " ".join(cur).strip()
            if len(s) > 900:
                stat["long_items"] += 1
            if not date_re.search(s):
                stat["undated"] += 1

        for line in txt.split("\n"):
            st = line.strip()
            if not st or st.startswith("#") or st.startswith(">"):
                _flush()
                cur = []
            elif st.startswith(("-", "*")) or re.match(r"^\d+\.", st):
                _flush()
                cur = [st]
            else:
                cur.append(st)
        _flush()
        ratio = chars / max_chars if max_chars else 0.0
        issues = []
        if chars >= max_chars:
            issues.append("已超上限（程序会自动淘汰最旧条目）→ 需自己合并精简")
        elif ratio >= 0.75:
            issues.append(f"已用 {int(ratio * 100)}% 接近上限 → 建议合并精简")
        if stat["entries"] >= max_entries * 0.85 and stat["entries"]:
            issues.append(f"条目数 {stat['entries']}/{max_entries} 接近上限")
        if stat["long_items"]:
            issues.append(f"{stat['long_items']} 条过长(>900字) → 可提炼成要点")
        if nm not in ("p7_self.md", "p7_map.md") and stat["entries"] >= 5 and stat["undated"] * 2 > stat["entries"]:
            issues.append(f"{stat['undated']}/{stat['entries']} 条缺日期/来源 → 补记来源便于以后核实")
        out["files"].append({"name": nm, "chars": chars, "entries": stat["entries"],
                             "cap_chars": max_chars, "ratio": round(ratio, 2), "issues": issues})
        out["total_chars"] += chars
        for it in issues:
            out["issues"].append(f"{nm}: {it}")
    out["files"].sort(key=lambda x: -x["chars"])
    return out


def health_text(limit=8):
    """把记忆体检结果写成给模型看的短提示（只提示，不代改）。"""
    h = health()
    n = len(h["files"])
    if not h["issues"]:
        return f"记忆体检正常：{n} 个文件、共 {h['total_chars']} 字符，暂无超限/缺日期提示。"
    lines = [f"记忆体检（只读，程序只提示不改你的内容）：{n} 个文件共 {h['total_chars']} 字符，{len(h['issues'])} 条提示："]
    for s in h["issues"][:limit]:
        lines.append("- " + s)
    lines.append("处理方式：你自己决定用 memory.update 合并/精简/补来源，改完可再调 memory.health 复查。")
    return "\n".join(lines)


def append(name, text, actor=""):

    """追加一条到指定记忆文件（先快照）。返回 {name, snapshot, ok}。"""
    name = name.strip()
    text = (text or "").strip()
    if not text:
        return {"ok": False, "error": "内容为空"}
    if not valid_name(name) or not name.endswith(".md"):
        return {"ok": False, "error": f"不允许写入该文件（白名单外）: {name}"}
    from . import guard  # 延迟导入避免环
    with _LOCK:
        os.makedirs(root(), exist_ok=True)
        p = path_of(name)
        if not os.path.exists(p):
            with open(p, "w", encoding="utf-8") as f:
                f.write(f"# {name[:-3]}\n")
        snap = guard.snapshot_file(p)
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            old = f.read()
        merged = old.rstrip() + f"\n\n- [{_now()}] {text}{(' —— ' + actor) if actor else ''}\n"
        clean, dup, cut = compact_text(name, merged)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(clean)
        refresh_index()
    return {"ok": True, "name": name, "snapshot": snap, "deduped": dup, "trimmed": cut}


def reset_lesson_file():
    """测试用：不改生产文件。"""
    return path_of("p7_global_lessons.md")
