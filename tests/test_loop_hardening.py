"""针对极限测试暴露的底层机制缺陷的回归测试（不是页面成品测试）。"""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from aoa import core, restart
from aoa.core_prompt import _looks_internal
from aoa.hands import files, pages
from aoa.hands.util import HandError

ADMIN = {"username": "admin", "name": "管理员", "scope": "all", "dept": ""}


class TestJsSyntaxCheck(unittest.TestCase):
    """HTML 与 Python 的 JS 校验必须统一标准，不误判合法模板字符串。"""

    def test_template_literal_with_apostrophe_is_valid(self):
        js = "const t = `It's fine ${1 + 2}`;\nfunction ok(){ return t; }\n"
        issues, hard = pages._js_syntax_issues(js)
        self.assertFalse(hard, issues)
        self.assertEqual(issues, [])

    def test_real_syntax_error_is_hard(self):
        issues, hard = pages._js_syntax_issues("function bad( { return 1; }\n")
        self.assertTrue(hard)
        self.assertTrue(issues)

    def test_fix_js_body_does_not_touch_template_literal(self):
        js = "const t = `don't stop`;\nconst s = 'It's ok';\n"
        fixed, n = pages._fix_js_body(js)
        self.assertEqual(n, 1)
        self.assertIn("`don't stop`", fixed)
        self.assertIn("'It\\'s ok'", fixed)


class TestProtoLeak(unittest.TestCase):
    """输出截断后，后续动作协议 JSON 绝不能混进源码落盘。"""

    def test_detect_leaked_protocol_json(self):
        leaked = ("print('done')\n"
                  "\"}}]},\"{\"what\":\"shell.exec\",\"why\":\"run\",\"how\":{\"command\":\"python x.py\"}}],\"lesson\":\"\"")
        with self.assertRaises(HandError):
            files._check_proto_leak(leaked, "aoa/_fix_video.py")

    def test_normal_code_passes(self):
        code = "def f():\n    return {'what': 'files.edit', 'why': '说明'}\n"
        files._check_proto_leak(code, "aoa/demo.py")

    def test_write_rejects_leaked_content(self):
        tmp = tempfile.mkdtemp()
        try:
            with mock.patch.dict(os.environ, {"AAO_FILES_ROOTS": tmp,
                                              "AAO_SNAPSHOT_DIR": os.path.join(tmp, "snapshots"),
                                              "AAO_DATA_DIR": os.path.join(tmp, "data")}):
                ctx = {"user": ADMIN, "scope": "all"}
                with self.assertRaises(HandError):
                    files._run_write(ctx, {"path": "a.py", "content":
                                           "x=1\n\"}},{\"what\":\"shell.exec\",\"why\":\"run\"}"})
                self.assertFalse(os.path.exists(os.path.join(tmp, "a.py")))
        finally:
            shutil.rmtree(tmp)


class TestAnswerGuard(unittest.TestCase):
    """内部动作汇报不能当最终答复吐给用户。"""

    def test_action_report_is_internal(self):
        self.assertTrue(_looks_internal("🛠️ 本轮动作执行结果（第 11 轮，共 10 个）：\n- 动作 files.search ✅ 成功"))
        self.assertTrue(_looks_internal("第3轮动作结果：\n- 动作 page.set 已执行"))
        self.assertFalse(_looks_internal("已经把主界面改成深黑紫霓虹风，刷新即可看到，全部功能保留。"))


class TestRestartPlatformText(unittest.TestCase):
    """重启文案必须跟随平台，Windows 上不再说 systemctl。"""

    def test_windows_text(self):
        with mock.patch.object(restart.os, "name", "nt"):
            self.assertNotIn("systemctl", restart.how_text())
            self.assertIn("ABB", restart.how_text())

    def test_linux_text(self):
        with mock.patch.object(restart.os, "name", "posix"):
            self.assertIn("systemctl restart aoa", restart.how_text())


class TestDupReadGuard(unittest.TestCase):
    """重复读检测仍有效，但主循环已带 edit 失败豁免与连续跳过放行。"""

    def test_dup_read_detects_overlap(self):
        cache = {"lines": {}, "chars": {}, "keys": {}, "dups": 0, "displays": []}
        core._remember_read(cache, "files.read", {"path": "a.py", "start_line": 10, "lines": 30}, 1)
        self.assertIsNotNone(core._dup_read(cache, "files.read", {"path": "a.py", "start_line": 15, "lines": 30}, 2))
        self.assertIsNone(core._dup_read(cache, "files.read", {"path": "a.py", "start_line": 80, "lines": 30}, 3))

    def test_loop_has_deadlock_escape(self):
        with open(os.path.join(os.path.dirname(core.__file__), "core.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("guard.read_dup_exempt", src)
        self.assertIn("edit_failed_paths", src)
        self.assertIn("guard.trunc_blocked", src)


class TestTruncationBlocksChanges(unittest.TestCase):
    """finish=length 时，哪怕 tolerant_parse 抽出了动作，也不许执行半截参数。"""

    def test_truncated_round_executes_nothing(self):
        tmp = tempfile.mkdtemp()
        try:
            env = {"AAO_DATA_DIR": os.path.join(tmp, "data"),
                   "AAO_FILES_ROOTS": os.path.join(tmp, "root"),
                   "AAO_SNAPSHOT_DIR": os.path.join(tmp, "snaps")}
            for p in env.values():
                os.makedirs(p, exist_ok=True)
            calls = []

            def fake_llm(messages, max_tokens, temperature=0.1):
                calls.append(1)
                if len(calls) == 2:  # 第 1 次是召回阶段，第 2 次才是判断阶段
                    return {"content": json.dumps({"need": "act", "judgement": "半截输出",
                                                   "changes": [{"what": "files.write", "why": "x",
                                                                "how": {"path": "a.py", "content": "x=1"}}]}),
                            "finish": "length", "model": "qwen"}
                return {"content": json.dumps({"need": "stop", "judgement": "完成",
                                               "answer": "已经完成了。", "changes": []}),
                        "finish": "stop", "model": "qwen"}

            with mock.patch.dict(os.environ, env), \
                 mock.patch("aoa.core._llm_json", side_effect=fake_llm), \
                 mock.patch("aoa.core.store.audit") as audit:
                r = core.run_round("帮我写个文件", ADMIN, "personal")
            self.assertEqual(len(r["changes"]), 0)
            self.assertFalse(os.path.exists(os.path.join(env["AAO_FILES_ROOTS"], "a.py")))
            audited = [str(c) for c in audit.call_args_list]
            self.assertTrue(any("guard.trunc_blocked" in s for s in audited), audited)
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
