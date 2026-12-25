"""手：员工「我的偏好」（pref.get / pref.set / pref.clear）。

- 每个账号只能读写自己的偏好（p7_kb_pref_<账号>.md），别人看不到也改不了；
- 员工在对话里说「以后回答简短点」「称呼我小李」「默认按 XX 流程」等长期偏好时，AOA 用 pref.set 记下；
- 员工也可在界面「偏好」面板自己看/改/清空（走同一份文件）。
"""
from .. import prefs
from . import register_action
from .util import HandError, clip, parse_args, pick_any


def _d(args):
    return parse_args(args) if not isinstance(args, dict) else dict(args)


def _user(ctx):
    return (ctx or {}).get("user") or {}


def _run_get(ctx, args):
    t = prefs.get(_user(ctx).get("username") or "")
    return ("我的偏好（当前设置）：\n" + clip(t, 3000)) if t else "还没有设置个人偏好。"


def _run_set(ctx, args):
    uname = _user(ctx).get("username") or ""
    if not uname:
        raise HandError("未识别当前账号")
    d = _d(args)
    text = pick_any(d, "text", "content", "偏好", "内容")
    if text is None or not str(text).strip():
        raise HandError('需要 text（要记住的偏好），例如 {"text":"回答尽量简短，先给结论"}')
    r = prefs.set(uname, str(text))
    if not r.get("ok"):
        raise HandError(r.get("error") or "保存失败")
    return f"已记下你的偏好（{r.get('chars')} 字），以后回答会按这个来；可随时说「改掉偏好」或去「偏好」面板修改。"


def _run_clear(ctx, args):
    r = prefs.clear(_user(ctx).get("username") or "")
    if not r.get("ok"):
        raise HandError(r.get("error") or "清空失败")
    return "已清空你的个人偏好。" if r.get("removed") else "你还没有设置个人偏好，无需清空。"


register_action({
    "id": "pref.get", "label": "查看我的偏好", "aliases": ["我的偏好", "看看偏好", "偏好设置"],
    "hand": "pref", "kind": "read", "risk": "low", "min_scope": "self",
    "desc": "查看当前账号自己设置的个人偏好（回答风格、称呼等）", "params": "无需参数", "run": _run_get,
})

register_action({
    "id": "pref.set", "label": "记下我的偏好", "aliases": ["设置偏好", "记住我的偏好", "以后都这样", "我的习惯"],
    "hand": "pref", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "保存当前账号自己的长期偏好（如「回答简短些，先给结论」「称呼我小李」「报销类问题先列材料清单」）："
            "只在员工自己提出这类长期要求时调用；只写本人偏好，不能改别人的；保存后会进入你服务该员工时的上下文。",
    "params": 'how 用 JSON：{"text":"回答尽量简短，先给结论；称呼我小李"}',
    "run": _run_set,
})

register_action({
    "id": "pref.clear", "label": "清空我的偏好", "aliases": ["清除偏好", "删除偏好", "取消偏好"],
    "hand": "pref", "kind": "write", "risk": "low", "min_scope": "self",
    "desc": "清空当前账号自己的个人偏好（员工明确说不要了/清空时调用）", "params": "无需参数", "run": _run_clear,
})
