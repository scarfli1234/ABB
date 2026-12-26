#!/usr/bin/env python3
"""guard.py 安全护栏的单元测试。

锁定核心不变量（安全红线，不可回归）：
  - escalate：风险只能由模型「加严」，不能「降级」；降级尝试要被标记出来。
  - external_write_allowed：external 动作只能 read，写一律拒绝（唯一窄例外 lib_update）。
  - policy_for：读免审批；开发期 dev_no_approval 直改；低危个人页直改；中危起走审批；危险二次确认。
  - path_hash：绝对路径区分，不同目录同名文件不串快照。

纯标准库 unittest。
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from aoa import guard  # noqa: E402


class TestEscalate(unittest.TestCase):
    def test_no_suggest_keeps_preset(self):
        self.assertEqual(guard.escalate("low", "")[0], "low")
        self.assertEqual(guard.escalate("high", "")[0], "high")

    def test_upgrade_allowed(self):
        r, escalated, downgraded = guard.escalate("low", "high")
        self.assertEqual(r, "high")
        self.assertTrue(escalated)
        self.assertFalse(downgraded)

    def test_downgrade_blocked_and_flagged(self):
        r, escalated, downgraded = guard.escalate("high", "low")
        self.assertEqual(r, "high", "降级必须被拒，保持预设高风险")
        self.assertFalse(escalated)
        self.assertTrue(downgraded, "降级尝试必须被标记")

    def test_invalid_preset_defaults_high(self):
        self.assertEqual(guard.escalate("bogus", "")[0], "high")

    def test_invalid_suggest_ignored(self):
        r, _, downgraded = guard.escalate("low", "bogus")
        self.assertEqual(r, "low")
        self.assertFalse(downgraded)


class TestExternalWriteAllowed(unittest.TestCase):
    def test_read_allowed(self):
        self.assertTrue(guard.external_write_allowed({"external": True, "kind": "read"}))

    def test_non_external_write_allowed(self):
        self.assertTrue(guard.external_write_allowed({"external": False, "kind": "write"}))

    def test_external_write_blocked(self):
        self.assertFalse(guard.external_write_allowed({"external": True, "kind": "write"}))

    def test_lib_update_narrow_exception(self):
        self.assertTrue(guard.external_write_allowed(
            {"external": True, "kind": "write", "external_write_allow": "lib_update"}))

    def test_external_write_other_exception_blocked(self):
        self.assertFalse(guard.external_write_allowed(
            {"external": True, "kind": "write", "external_write_allow": "something_else"}))


class TestPolicyFor(unittest.TestCase):
    def _cfg(self, dev_no_approval=False, company_req=True):
        return {"approval": {"dev_no_approval": dev_no_approval, "company_requires_approval": company_req}}

    def test_read_is_direct(self):
        p = guard.policy_for("personal", "high", kind="read")
        self.assertEqual(p["mode"], "direct")

    def test_external_write_blocked_mode(self):
        p = guard.policy_for("personal", "low", kind="write", external=True)
        self.assertEqual(p["mode"], "blocked")

    def test_risk_normalise(self):
        # 非法风险默认 high
        p = guard.policy_for("personal", "bogus", kind="write")
        # 无法直接断言 mode（依赖 config），至少不崩且返回 dict
        self.assertIsInstance(p, dict)
        self.assertIn("mode", p)

    def test_danger_second_confirm(self):
        # danger 风险：非 dev 模式下走审批且二次确认
        p = guard.policy_for("personal", "danger", kind="write")
        if p["mode"] == "approval":
            self.assertTrue(p["second_confirm"])


class TestPathHash(unittest.TestCase):
    def test_same_path_stable(self):
        self.assertEqual(guard.path_hash("/a/b/c.py"), guard.path_hash("/a/b/c.py"))

    def test_different_dir_same_name(self):
        self.assertNotEqual(guard.path_hash("/x/__init__.py"), guard.path_hash("/y/__init__.py"))

    def test_win_sep_normalise(self):
        self.assertEqual(guard.path_hash("C:/a/b.py"), guard.path_hash("C:\\a\\b.py"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
