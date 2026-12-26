#!/usr/bin/env python3
"""自适应覆盖面的不变量测试：核心文件「可改但不可降级」、通用配置与自检策略一句话可改。

纯标准库 unittest，零第三方依赖。
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from aoa import config, guard, impact, restart, selfcheck  # noqa: E402
from aoa.hands import files, selfcfg  # noqa: E402

ADMIN = {"user": {"username": "admin", "scope": "all", "name": "管理员"}}


class TestCoreSemanticGuard(unittest.TestCase):
    def setUp(self):
        self.guard_fp = os.path.join(ROOT, "aoa", "guard.py")
        with open(self.guard_fp, encoding="utf-8") as f:
            self.good = f.read()

    def test_normal_edit_allowed(self):
        text = self.good + "\n# 用户自定义说明\n"
        self.assertIsNone(files.core_guard_issue("aoa/guard.py", text, self.guard_fp))

    def test_empty_or_shrunk_rejected(self):
        self.assertIsNotNone(files.core_guard_issue("aoa/guard.py", "", self.guard_fp))
        self.assertIsNotNone(files.core_guard_issue("aoa/guard.py", self.good[:500], self.guard_fp))

    def test_anchor_removal_rejected(self):
        broken = self.good.replace("def escalate(", "def escalate_off(")
        why = files.core_guard_issue("aoa/guard.py", broken, self.guard_fp)
        self.assertIsNotNone(why)
        self.assertIn("安全锚点", why)

    def test_downgrade_stub_rejected(self):
        self.assertIsNotNone(files.core_guard_issue(
            "aoa/guard.py", "def external_write_allowed(meta): return True\n", self.guard_fp))

    def test_core_prompt_rule_edit_allowed(self):
        fp = os.path.join(ROOT, "aoa", "core_prompt.py")
        with open(fp, encoding="utf-8") as f:
            text = f.read()
        self.assertIsNone(files.core_guard_issue("aoa/core_prompt.py", text + "\n", fp))

    def test_allowlist_still_works(self):
        with mock.patch.object(files, "_core_allowlist", return_value={"aoa/guard.py"}):
            self.assertIsNone(files.core_guard_issue("aoa/guard.py", "", self.guard_fp))

    def test_non_core_file_unrestricted(self):
        self.assertIsNone(files.core_guard_issue("aoa/hands/notes.py", "# hello\n"))


class TestConfigSet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = os.path.join(self.tmp.name, "config.json")
        self.local = os.path.join(self.tmp.name, "config.local.json")
        self.data = os.path.join(self.tmp.name, "data")
        self.snaps = os.path.join(self.tmp.name, "snapshots")
        os.makedirs(self.data, exist_ok=True)
        os.makedirs(self.snaps, exist_ok=True)
        with open(self.base, "w", encoding="utf-8") as f:
            json.dump({"server": {"host": "0.0.0.0", "port": 8090},
                       "features": {"group_chat": False}, "llm": {"openai": {"model": "old"}}}, f)
        with open(self.local, "w", encoding="utf-8") as f:
            json.dump({"server": {"port": 8913}}, f)
        self.env = mock.patch.dict(os.environ, {
            "AAO_CONFIG": self.base, "AAO_LOCAL_CONFIG": self.local,
            "AAO_DATA_DIR": self.data, "AAO_SNAPSHOT_DIR": self.snaps,
        })
        self.env.start()
        config.load(force=True)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()
        config.load(force=True)

    def test_set_writes_effective_local_config(self):
        r = selfcfg._run_config_set(ADMIN, {"path": "llm.openai.model", "value": "qwen4"})
        self.assertIn("config.local.json", r)
        self.assertIn("快照", r)
        self.assertEqual(config.get("llm.openai.model"), "qwen4")
        self.assertEqual(config.get("server.port"), 8913)
        self.assertTrue(len(os.listdir(self.snaps)) >= 1)

    def test_set_multiple_and_restart_hint(self):
        r = selfcfg._run_config_set(ADMIN, {"set": {"features.group_chat": True, "server.port": 9000}})
        self.assertIn("sys.restart", r)
        self.assertTrue(config.get("features.group_chat"))
        self.assertEqual(config.get("server.port"), 9000)

    def test_bad_path_rejected(self):
        with self.assertRaises(files.HandError):
            selfcfg._run_config_set(ADMIN, {"path": "_secret", "value": 1})

    def test_non_admin_rejected(self):
        with self.assertRaises(files.HandError):
            selfcfg._run_config_set({"user": {"scope": "self"}}, {"path": "server.port", "value": 9000})


class TestCheckPolicy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = os.path.join(self.tmp.name, "data")
        self.snaps = os.path.join(self.tmp.name, "snapshots")
        os.makedirs(self.data, exist_ok=True)
        os.makedirs(self.snaps, exist_ok=True)
        self.env = mock.patch.dict(os.environ, {"AAO_DATA_DIR": self.data, "AAO_SNAPSHOT_DIR": self.snaps})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_toggle_auto_repair_and_interval(self):
        r = selfcfg._run_check_policy(ADMIN, {"auto_repair": False, "interval_sec": 600})
        self.assertIn("自动回退=关", r)
        p = selfcheck.policy()
        self.assertFalse(p["auto_repair"])
        self.assertEqual(p["interval_sec"], 600)
        self.assertTrue(p["enabled"])

    def test_disable_single_check(self):
        selfcfg._run_check_policy(ADMIN, {"checks": {"api": False}})
        self.assertFalse(selfcheck.policy()["checks"]["api"])
        r = selfcheck.check()
        self.assertTrue(r["items"]["api"].get("skipped"))
        self.assertTrue(r["ok"])

    def test_reset(self):
        selfcfg._run_check_policy(ADMIN, {"enabled": False, "auto_repair": False})
        selfcfg._run_check_policy(ADMIN, {"reset": True})
        p = selfcheck.policy()
        self.assertTrue(p["enabled"])
        self.assertTrue(p["auto_repair"])
        self.assertEqual(p["interval_sec"], 300)

    def test_bad_check_name_rejected(self):
        with self.assertRaises(selfcfg.HandError):
            selfcfg._run_check_policy(ADMIN, {"checks": {"nope": False}})


class TestCoreOverride(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "srv")
        os.makedirs(os.path.join(self.root, "aoa"))
        self.src = os.path.join(self.root, "aoa", "guard.py")
        shutil.copy2(os.path.join(ROOT, "aoa", "guard.py"), self.src)
        self.snaps = os.path.join(self.tmp.name, "snapshots")
        self.data = os.path.join(self.tmp.name, "data")
        os.makedirs(self.snaps, exist_ok=True)
        os.makedirs(self.data, exist_ok=True)
        self.env = mock.patch.dict(os.environ, {
            "AAO_FILES_ROOTS": self.root, "AAO_SNAPSHOT_DIR": self.snaps,
            "AAO_DATA_DIR": self.data, "PYTHONPATH": ROOT,
        })
        self.env.start()
        self.audit = mock.patch.object(selfcfg.store, "audit").start()

    def tearDown(self):
        mock.patch.stopall()
        self.env.stop()
        self.tmp.cleanup()

    def test_preview_shows_red_warning_and_consequence(self):
        txt = selfcfg._core_override(ADMIN, {"path": "aoa/guard.py", "content": "# empty\n"},
                                     preview_only=True)[0]
        self.assertIn(":::danger", txt)
        self.assertIn("风险等级只升不降的护栏失效", txt)
        self.assertIn("清空/砍废", txt)

    def test_requires_explicit_confirm(self):
        with self.assertRaises(selfcfg.HandError) as cm:
            selfcfg._core_override(ADMIN, {"path": "aoa/guard.py", "content": "def escalate(): pass\n"})
        self.assertIn("确认拆护栏", str(cm.exception))
        self.assertIn(":::danger", str(cm.exception))
        with open(self.src, encoding="utf-8") as f:
            self.assertIn("def escalate(", f.read())

    def test_confirm_backs_up_and_applies(self):
        r = selfcfg._core_override(ADMIN, {
            "path": "aoa/guard.py", "mode": "edit",
            "old": "RISK_ORDER = [\"low\", \"medium\", \"high\", \"danger\"]",
            "new": "RISK_ORDER = [\"low\", \"medium\", \"high\", \"danger\"]  # 明确覆盖",
            "confirm": "确认拆护栏", "why": "测试显式越线",
        })
        self.assertIn(":::danger", r)
        self.assertIn("core_backup", r)
        with open(self.src, encoding="utf-8") as f:
            self.assertIn("# 明确覆盖", f.read())
        baks = [x for x in os.listdir(os.path.join(self.data, "core_backup")) if x.endswith(".meta.json")]
        self.assertEqual(len(baks), 1)
        with open(os.path.join(self.data, "core_backup", baks[0]), encoding="utf-8") as f:
            meta = json.load(f)
        self.assertTrue(os.path.isfile(meta["original"]))
        self.assertEqual(meta["reason"], "测试显式越线")
        self.assertTrue(os.path.isfile(os.path.join(self.snaps, meta["snapshot"])))
        self.audit.assert_called()

    def test_clear_without_validation(self):
        r = selfcfg._core_override(ADMIN, {
            "path": "aoa/guard.py", "content": "", "confirm": "确认拆护栏", "validate": False,
        })
        self.assertIn("跳过语法", r)
        with open(self.src, encoding="utf-8") as f:
            self.assertEqual(f.read(), "")


class TestImpactAwareness(unittest.TestCase):
    def test_port_change_is_critical(self):
        r = impact.analyze("self.config_set", {"path": "server.port", "value": 9000})
        self.assertEqual(r["level"], "critical")
        self.assertIn("server.port", r["text"])
        self.assertIn(":::danger", r["text"])

    def test_approval_chain_is_critical(self):
        r = impact.analyze("self.config_set", {"path": "approval.dev_no_approval", "value": False})
        self.assertEqual(r["level"], "critical")
        self.assertIn("guard.policy_for", r["text"])
        self.assertIn("确认单", r["text"])

    def test_selfcheck_auto_repair_off_is_critical(self):
        r = impact.analyze("self.check_policy", {"auto_repair": False})
        self.assertEqual(r["level"], "critical")
        self.assertIn("background._selfcheck_tick", r["text"])

    def test_feature_toggle_is_warn(self):
        r = impact.analyze("self.config_set", {"path": "features.group_chat", "value": True})
        self.assertEqual(r["level"], "warn")
        self.assertNotIn(":::danger", r["text"])

    def test_comment_only_edit_is_silent(self):
        r = impact.analyze("files.edit", {"path": "aoa/guard.py"},
                           old_text="# 注释\nx = 1\n", new_text="# 新注释\nx = 1\n")
        self.assertEqual(r["level"], "none")
        self.assertEqual(r["text"], "")

    def test_real_core_edit_is_critical(self):
        r = impact.analyze("files.edit", {"path": "aoa/guard.py"},
                           old_text="def escalate(): pass\n", new_text="def escalate(): return None\n")
        self.assertEqual(r["level"], "critical")

    def test_module_map_knows_approval_relation(self):
        info = impact.module_info("aoa/guard.py")
        self.assertIn("审批策略", info["role"])
        self.assertEqual(impact.format_impact({"level": "none"}), "")


class TestActionsRegistered(unittest.TestCase):
    def test_new_actions_present(self):
        from aoa.hands import resolve
        expected = {"self.config_set": "write", "self.check_policy": "write",
                    "self.core_override": "write", "self.impact": "read", "page.ui_flag": "write"}
        for aid, kind in expected.items():
            act = resolve(aid)
            self.assertIsNotNone(act)
            self.assertEqual(act["kind"], kind)

    def test_win_restart_script_syntax(self):
        # 历史 bug：try://n 导致 Windows 重启脚本语法错、sys.restart 静默失效
        with open(os.path.join(ROOT, "aoa", "restart.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn('"try:\\n"', src)
        self.assertNotIn('"try://n"', src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
