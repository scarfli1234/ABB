# -*- coding: utf-8 -*-
"""「ABB 改自己更方便」的回归：files.edit 批量、page.app_patch 补丁。"""
import os
import shutil
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in __import__("sys").path:
    __import__("sys").path.insert(0, ROOT)

from aoa.hands import files, pages  # noqa: E402


class TestFilesEditBatch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.snap = tempfile.mkdtemp()
        self.fp = os.path.join(self.tmp, "demo.py")
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write("A = 1\nB = 2\nC = 3\n")
        self.ctx = {"user": {"username": "admin", "scope": "all"}}
        self.env = mock.patch.dict(os.environ, {"AAO_FILES_ROOTS": self.tmp, "AAO_SNAPSHOT_DIR": self.snap,
                                                "AAO_DATA_DIR": os.path.join(self.tmp, "data")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)
        shutil.rmtree(self.snap, ignore_errors=True)

    def test_apply_edits_multiple(self):
        out, notes = files._apply_edits("A = 1\nB = 2\n", [{"old": "A = 1", "new": "A = 10"}, {"old": "B = 2", "new": "B = 20"}], "demo.py")
        self.assertEqual(out, "A = 10\nB = 20\n")
        self.assertEqual(len(notes), 2)

    def test_apply_edits_missing_raises(self):
        with self.assertRaises(Exception) as cm:
            files._apply_edits("A = 1\n", [{"old": "ZZZ", "new": "x"}], "demo.py")
        self.assertIn("未在", str(cm.exception))

    def test_run_edit_batch(self):
        # 注意：_safe_write 对 .py 做导入校验，临时目录里没有 aoa 包会失败 → 用 .txt 验证批量逻辑
        fp = os.path.join(self.tmp, "demo.txt")
        with open(fp, "w", encoding="utf-8") as f:
            f.write("one\ntwo\nthree\n")
        r = files._run_edit(self.ctx, {"path": "demo.txt", "edits": [{"old": "one", "new": "ONE"}, {"old": "three", "new": "THREE"}]})
        self.assertIn("2 处", r)
        with open(fp, encoding="utf-8") as f:
            self.assertEqual(f.read(), "ONE\ntwo\nTHREE\n")

    def test_run_edit_single_still_works(self):
        fp = os.path.join(self.tmp, "demo.txt")
        with open(fp, "w", encoding="utf-8") as f:
            f.write("hello world\n")
        r = files._run_edit(self.ctx, {"path": "demo.txt", "old": "world", "new": "ABB"})
        self.assertIn("已修改", r)
        with open(fp, encoding="utf-8") as f:
            self.assertEqual(f.read(), "hello ABB\n")


class TestAppPatch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.apps = os.path.join(self.tmp, "grpapps")
        os.makedirs(self.apps)
        with open(os.path.join(self.apps, "demo.html"), "w", encoding="utf-8") as f:
            f.write('<html><body><div id="a">old</div></body></html>')
        self.ctx = {"user": {"username": "admin", "scope": "all"}}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_patch_single_and_append(self):
        with mock.patch.object(pages, "_apps_dir", return_value=self.apps):
            r = pages._run_app_patch(self.ctx, {"name": "demo", "append": "<p>hi</p>"})
        self.assertIn("已补丁", r)
        with open(os.path.join(self.apps, "demo.html"), encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("<p>hi</p>", txt)
        self.assertLess(txt.index("<p>hi</p>"), txt.index("</body>"))

    def test_patch_rejects_bad_js(self):
        with mock.patch.object(pages, "_apps_dir", return_value=self.apps):
            with self.assertRaises(Exception) as cm:
                pages._run_app_patch(self.ctx, {"name": "demo", "append": "<script>var x = ;</script>"})
        self.assertIn("语法错误", str(cm.exception))
        # 原文件不应被写坏
        with open(os.path.join(self.apps, "demo.html"), encoding="utf-8") as f:
            self.assertNotIn("var x = ;", f.read())

    def test_patch_nonexistent(self):
        with mock.patch.object(pages, "_apps_dir", return_value=self.apps):
            with self.assertRaises(Exception) as cm:
                pages._run_app_patch(self.ctx, {"name": "nope", "append": "x"})
        self.assertIn("不存在", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
