# -*- coding: utf-8 -*-
"""可选回复项（choices）回归：内核收集、trace 透传、page.choices 开关。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aoa import core  # noqa: E402


class TestChoicesCollection(unittest.TestCase):
    def test_trace_has_choices(self):
        from aoa import server
        tr = server._trace_of({"answers": "", "choices": ["看下我能做什么", "帮我改个东西"]})
        self.assertEqual(tr.get("choices"), ["看下我能做什么", "帮我改个东西"])

    def test_trace_without_choices(self):
        from aoa import server
        tr = server._trace_of({"answer": "hi"})
        self.assertEqual(tr.get("choices"), [])


class TestAskUser(unittest.TestCase):
    def test_action_registered(self):
        from aoa import hands
        hands.load_all()
        a = hands.resolve("ask.user")
        self.assertIsNotNone(a)
        self.assertEqual(a["kind"], "read")
        self.assertEqual(a["risk"], "low")

    def test_run_ask_returns_text(self):
        from aoa.hands import ask as ask_mod
        r = ask_mod._run_ask(None, {"question": "要哪种风格？", "options": ["简洁", "花哨"]})
        self.assertIn("要哪种风格", r)
        self.assertIn("简洁", r)

    def test_run_ask_requires_question(self):
        from aoa.hands import ask as ask_mod
        with self.assertRaises(Exception) as cm:
            ask_mod._run_ask(None, {"options": ["a"]})
        self.assertIn("question", str(cm.exception))

    def test_trace_carries_ask(self):
        from aoa import server
        tr = server._trace_of({"answer": "x", "ask": {"question": "q", "options": ["a", "b"]}})
        self.assertEqual(tr.get("ask"), {"question": "q", "options": ["a", "b"]})

    def test_prompt_mentions_ask(self):
        with open(os.path.join(ROOT, "aoa", "core_prompt.py"), encoding="utf-8") as f:
            s = f.read()
        self.assertIn("ask.user", s)
        self.assertIn("5c-3", s)


class TestPageChoicesAction(unittest.TestCase):
    def test_action_registered(self):
        from aoa import hands
        hands.load_all()
        a = hands.resolve("page.choices")
        self.assertIsNotNone(a)
        self.assertEqual(a["kind"], "write")
        self.assertEqual(a["risk"], "low")

    def test_ui_flag_desc_mentions_choices(self):
        from aoa import hands
        hands.load_all()
        self.assertIn("choices", hands.resolve("page.ui_flag")["desc"])

    def test_prompt_mentions_choices(self):
        with open(os.path.join(ROOT, "aoa", "core_prompt.py"), encoding="utf-8") as f:
            s = f.read()
        self.assertIn("5c-2. 可选回复项", s)
        self.assertIn("page.choices", s)


if __name__ == "__main__":
    unittest.main()
