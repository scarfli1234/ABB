# -*- coding: utf-8 -*-
"""run_round 抽出的小函数回归：stop 判定 / 观察文本 / lesson 过滤 / 写成功判定。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aoa import core  # noqa: E402


class TestStopShouldPush(unittest.TestCase):
    def test_no_push_when_message_done(self):
        want, info = core._stop_should_push(
            results=[], answer0="已经改完了，刷新页面即可看到。", judgement="完成", task_text="改一下按钮颜色",
            guard_active=False, wrote_attempt_any=False, pushes=0, max_stop_pushes=2, rnd=1, max_rounds=8, changes=[])
        self.assertFalse(want)
        self.assertFalse(info["writes_ok"])

    def test_push_when_internal_or_incomplete(self):
        # 答案像内部独白/半截 → 督促继续
        want, info = core._stop_should_push(
            results=[], answer0="我先看看代码，准备动手改", judgement="", task_text="改一下按钮颜色",
            guard_active=True, wrote_attempt_any=False, pushes=0, max_stop_pushes=2, rnd=1, max_rounds=8, changes=[])
        self.assertTrue(want)

    def test_no_push_after_ok_write(self):
        want, info = core._stop_should_push(
            results=[{"status": "executed", "kind": "write", "what": "files.edit"}],
            answer0="", judgement="", task_text="改一下按钮颜色",
            guard_active=True, wrote_attempt_any=True, pushes=0, max_stop_pushes=2, rnd=1, max_rounds=8, changes=[])
        self.assertFalse(want)
        self.assertTrue(info["writes_ok"])

    def test_no_push_at_limit(self):
        want, _ = core._stop_should_push(
            results=[], answer0="我先看看", judgement="", task_text="改一下按钮颜色",
            guard_active=True, wrote_attempt_any=False, pushes=2, max_stop_pushes=2, rnd=1, max_rounds=8, changes=[])
        self.assertFalse(want)


class TestObsBlock(unittest.TestCase):
    def test_executed_and_error_lines(self):
        txt = core._obs_block([
            {"what": "files.read", "label": "读文件", "status": "executed", "kind": "read", "risk": "low", "output": "内容"},
            {"what": "files.edit", "status": "error", "error": "没找到 old"},
        ], 2, 1000, False)
        self.assertIn("第2轮动作结果", txt)
        self.assertIn("[files.read 返回]", txt)
        self.assertIn("[files.edit 错误] 没找到 old", txt)

    def test_truncation_note(self):
        txt = core._obs_block([], 1, 1000, True)
        self.assertIn("长度上限", txt)

    def test_impact_alert(self):
        txt = core._obs_block([
            {"what": "self.config_set", "label": "改配置", "status": "executed", "kind": "write", "risk": "medium", "impact": {"level": "critical", "text": "大事提醒"}},
        ], 1, 1000, False)
        self.assertIn(":::danger", txt)
        self.assertIn("大事提醒", txt)


class TestFilterLessonTodo(unittest.TestCase):
    def test_error_clears_lesson(self):
        lesson, todo = core._filter_lesson_todo(["已生效经验"], ["待办"], "model_stop", True, True)
        self.assertEqual(lesson, "")
        self.assertEqual(todo, "待办")

    def test_no_write_strips_claims(self):
        lesson, _ = core._filter_lesson_todo(["已修改了文件", "以后记得先备份"], [], "model_stop", False, False)
        self.assertNotIn("已修改", lesson)
        self.assertIn("以后记得先备份", lesson)

    def test_cancelled_clears_both(self):
        lesson, todo = core._filter_lesson_todo(["x"], ["y"], "cancelled", False, True)
        self.assertEqual((lesson, todo), ("", ""))


class TestHasWriteOk(unittest.TestCase):
    def test_excludes_restart(self):
        self.assertFalse(core._has_write_ok([{"status": "executed", "kind": "write", "what": "sys.restart"}]))
        self.assertTrue(core._has_write_ok([{"status": "executed", "kind": "write", "what": "files.edit"}]))
        self.assertTrue(core._has_write_ok([{"status": "ticket", "kind": "write", "what": "files.write"}]))


if __name__ == "__main__":
    unittest.main()
