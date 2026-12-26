# -*- coding: utf-8 -*-
"""自我修复能力回归测试：体检 → 定位 → 修复 → 复验，以及「修不好要如实报告」。"""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in __import__("sys").path:
    __import__("sys").path.insert(0, ROOT)

from aoa import healer, health  # noqa: E402


class TestSelfHealth(unittest.TestCase):
    """自我体检：能看见自己是不是健康。"""

    def test_snapshot_ok_when_everything_registered(self):
        s = health.snapshot()
        self.assertTrue(s["ok"], s.get("problems"))
        self.assertEqual(s["missing_actions"], [])
        self.assertGreaterEqual(s["modules_loaded"], 100)

    def test_no_launch_env(self):
        # heal_service 在服务在线时直接返回 ok，不依赖拉起
        with mock.patch.dict(os.environ, {"AOA_NO_LAUNCH": "1"}):
            r = healer.heal_service()
        self.assertTrue(r["ok"])
        self.assertEqual(r["action"], "service")


class TestHealModule(unittest.TestCase):
    """模块层：坏了的模块能被重载/回退修好。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.srv = os.path.join(self.tmp, "mod_ok.py")
        with open(self.srv, "w", encoding="utf-8") as f:
            f.write("VALUE = 42\n")

    def tearDown(self):
        import sys
        sys.modules.pop("aoa.test_mod_tmp", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_reload_ok_module(self):
        import sys
        sys.path.insert(0, self.tmp)
        try:
            sys.modules["aoa.test_mod_tmp"] = __import__("mod_ok")
            r = healer._safe_reload("test_mod_tmp")
            self.assertTrue(r[0], r[1])
        finally:
            sys.path.remove(self.tmp)

    def test_broken_module_reports_error(self):
        # 在真实 aoa 包下放一个语法坏的临时模块，验证「有错时能被看见」
        bad = os.path.join(ROOT, "aoa", "_broken_heal_test.py")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("def broken(:\n")
        try:
            r = healer._safe_reload("_broken_heal_test")
            self.assertFalse(r[0])
            self.assertTrue(r[1])
        finally:
            os.remove(bad)
            import sys
            sys.modules.pop("aoa._broken_heal_test", None)


class TestHealPlugin(unittest.TestCase):
    """插件层：截断/脚本未闭合的自研页会被识别并停用。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.apps = os.path.join(self.tmp, "grpapps")
        os.makedirs(self.apps)
        self._env = mock.patch.dict(os.environ, {"AAO_DATA_DIR": os.path.join(self.tmp, "data")})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_truncated_page_detected(self):
        from aoa.hands import pages
        with open(os.path.join(self.apps, "bad.html"), "w", encoding="utf-8") as f:
            f.write("<html><body><script>var x=1;</body>")
        with mock.patch.object(pages, "_apps_dir", return_value=self.apps):
            r = healer.heal_plugin()
        self.assertTrue(r["ok"])
        self.assertTrue(any(x["name"] == "bad" for x in r.get("bad") or []))

    def test_good_page_passes(self):
        from aoa.hands import pages
        with open(os.path.join(self.apps, "ok.html"), "w", encoding="utf-8") as f:
            f.write("<html><body><script>var x=1;</script></body></html>")
        with mock.patch.object(pages, "_apps_dir", return_value=self.apps):
            r = healer.heal_plugin()
        self.assertTrue(r["ok"])
        self.assertNotIn("bad", [x["name"] for x in r.get("bad") or []])


class TestSelfHealEntry(unittest.TestCase):
    """统一入口：按层跑，修不好如实报告。"""

    def test_self_heal_reports_steps(self):
        # 服务在线时 heal_service 返回 ok；focus=service 只跑服务层
        r = healer.self_heal("service")
        self.assertEqual(r["focus"], "service")
        self.assertTrue(r["steps"])
        self.assertIn("layer", r["steps"][0])

    def test_self_heal_module_missing_reports_not_ok(self):
        # 不存在的模块名 → 明确报告失败，而不是假装成功
        r = healer.self_heal("module:definitely_missing_module_xyz")
        self.assertFalse(r["ok"])

    def test_heal_module_no_target(self):
        # 没有出错模块时，heal_module 明确说没有目标
        with mock.patch.object(healer, "_key_error_module", return_value=""):
            r = healer.heal_module()
        self.assertFalse(r["ok"])
        self.assertIn("没有", r["detail"])


class TestWatchdog(unittest.TestCase):
    """看门狗：ABB 不在了能被看到、被拉起（拉起动作可替换）。"""

    def test_alive_true_against_live_server(self):
        import urllib.request
        try:
            urllib.request.urlopen("http://127.0.0.1:8913/api/health", timeout=2)
        except Exception:
            self.skipTest("服务未运行")
        self.assertTrue(healer._health_ok()[0])

    def test_run_once_launches_when_dead(self):
        from aoa import watchdog
        with mock.patch.object(watchdog, "alive", side_effect=[False, True, True, True]), \
                mock.patch.object(watchdog, "start_server", return_value=(True, "fake")), \
                mock.patch.object(watchdog, "time") as fake_time, \
                mock.patch.object(watchdog, "_write_state"):
            fake_time.sleep = lambda *_a, **_k: None
            r = watchdog.run_once()
        self.assertTrue(r["ok"])
        self.assertEqual(r["action"], "launch")

    def test_run_once_reports_failure(self):
        from aoa import watchdog
        with mock.patch.object(watchdog, "alive", return_value=False), \
                mock.patch.object(watchdog, "start_server", return_value=(False, "nope")), \
                mock.patch.object(watchdog, "_write_state"):
            r = watchdog.run_once()
        self.assertFalse(r["ok"])
        self.assertEqual(r["action"], "launch_failed")

    def test_run_once_noop_when_alive(self):
        from aoa import watchdog
        with mock.patch.object(watchdog, "alive", return_value=True), \
                mock.patch.object(watchdog, "_write_state"):
            r = watchdog.run_once()
        self.assertTrue(r["ok"])
        self.assertEqual(r["action"], "none")


class TestHealthEndpointShape(unittest.TestCase):
    def test_health_module_has_expected_actions(self):
        self.assertIn("health.self", health.EXPECTED_ACTIONS)
        self.assertIn("self.heal", health.EXPECTED_ACTIONS)


if __name__ == "__main__":
    unittest.main()
