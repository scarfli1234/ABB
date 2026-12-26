#!/usr/bin/env python3
"""逃生舱（恢复控制台）测试：主界面坏掉时仍能切旧版 → 对话修新版 → 切回新版。"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from aoa import rescue, store  # noqa: E402
from aoa.hands import files  # noqa: E402

ADMIN = {"username": "admin", "name": "管理员", "scope": "all"}
USER = {"username": "bob", "name": "bob", "scope": "self"}


class TestRescue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        store.init()
        self.patch = mock.patch.object(store, "_data_dir", return_value=self.tmp)
        self.patch.start()
        store.init()

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_console_is_self_contained(self):
        h = rescue.RESCUE_HTML
        self.assertIn("/api/chat", h)
        self.assertIn("/api/rescue/action", h)
        self.assertIn("fullscreen_off", h)
        self.assertIn("page_rollback", h)
        self.assertIn("revert_ui", h)
        self.assertIn("version_latest", h)
        self.assertNotIn("ui.py", h.split("<script>")[0].split("</style>")[0])

    def test_anchors_protected(self):
        self.assertIn("aoa/rescue.py", files._CORE_PROTECTED)
        for a in ("RESCUE_HTML", "def handle_action("):
            self.assertIn(a, files._CORE_ANCHORS["aoa/rescue.py"])
        self.assertIn('"/rescue"', files._CORE_ANCHORS["aoa/server.py"])

    def test_non_admin_rejected(self):
        r = rescue.handle_action("fullscreen_off", USER)
        self.assertFalse(r["ok"])

    def test_fullscreen_off_and_version_switch(self):
        cfg = {"fullscreen": {"url": "/grpapp/tavern", "title": "Tavern"}, "tabs": []}
        store.page_cfg_set("personal", "admin", cfg, actor="admin", summary="新版出事")
        rev_bad = int(store.page_cfg_get("personal", "admin")["rev"])
        self.assertEqual(rescue.rescue_info(ADMIN)["info"]["fullscreen"], "/grpapp/tavern")

        r = rescue.handle_action("fullscreen_off", ADMIN)
        self.assertTrue(r["ok"])
        self.assertFalse(store.page_cfg_get("personal", "admin")["config"].get("fullscreen"))
        rev_old = int(store.page_cfg_get("personal", "admin")["rev"])

        # 回到旧版之后，可以切回最新版本（恢复的是新版内容，并生成新版本）
        r = rescue.handle_action("version_latest", ADMIN)
        self.assertTrue(r["ok"])
        self.assertEqual(store.page_cfg_get("personal", "admin")["config"].get("fullscreen"),
                         {"url": "/grpapp/tavern", "title": "Tavern"})
        self.assertGreater(int(store.page_cfg_get("personal", "admin")["rev"]), rev_bad)

        # 也能按上一版回退
        r = rescue.handle_action("page_rollback", ADMIN)
        self.assertTrue(r["ok"])
        self.assertFalse(store.page_cfg_get("personal", "admin")["config"].get("fullscreen"))

    def test_unknown_action(self):
        r = rescue.handle_action("nonexistent", ADMIN)
        self.assertFalse(r["ok"])
        self.assertIn("未知", r["message"])


if __name__ == "__main__":
    unittest.main()
