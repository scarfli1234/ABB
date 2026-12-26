#!/usr/bin/env python3
"""selfcheck 自愈闭环的单元测试。

锁定安全不变量：
  - repair 的「防整批误判」：坏文件超半数时拒绝回退（避免环境异常把整批正常代码退成旧版）。
  - _restore_from_snapshot：新建标记快照 → 回退 = 删除该新建文件；普通快照 → 回退 = 复制覆盖。
  - repair 只做「回退/重建」，不发明逻辑；复检后 still_bad 反映真实残留。

纯标准库 unittest。文件系统相关用临时目录 + 环境变量隔离。
"""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _iso(tmp):
    os.environ["AAO_SNAPSHOT_DIR"] = os.path.join(tmp, "snapshots")
    os.environ["AAO_MEMORY_DIR"] = os.path.join(tmp, "memory")
    os.environ["AAO_DATA_DIR"] = os.path.join(tmp, "data")
    os.makedirs(os.path.join(tmp, "memory"), exist_ok=True)
    os.makedirs(os.path.join(tmp, "data", "selfcheck"), exist_ok=True)


from aoa import selfcheck, guard  # noqa: E402


class TestRepairBulkGuard(unittest.TestCase):
    """repair 的防整批误判决策。"""

    def _result(self, bad_files, total_py):
        return {
            "ok": False,
            "issues": [f"[compile] 语法失败：{b}" for b in bad_files],
            "items": {
                "compile": {"bad": bad_files},
                "html": {"ok": True},
                "memory": {"ok": True},
            },
        }

    def test_bulk_bad_refuses_revert(self):
        # 坏文件超过一半 → 拒绝回退
        tmp = tempfile.mkdtemp(prefix="aoa_sc_test_")
        aoa_dir = os.path.join(ROOT, "aoa")
        total = len([x for x in os.listdir(aoa_dir) if x.endswith(".py")])
        fake_bad = ["x%d.py" % i for i in range(total // 2 + 1)]
        res = self._result(fake_bad, total)
        # monkeypatch 掉复检的 check()，避免触发真实全量编译（慢）
        _orig_check = selfcheck.check
        selfcheck.check = lambda *a, **k: {"ok": True, "issues": [], "items": {}}
        try:
            rep = selfcheck.repair(res)
        finally:
            selfcheck.check = _orig_check
        actions = rep.get("actions", [])
        self.assertTrue(any(a.get("action") == "skip_revert" for a in actions),
                        "坏文件超半数应触发 skip_revert")
        self.assertFalse(any(a.get("action") == "revert_code" for a in actions),
                         "超半数坏文件不应逐个回退")
        shutil.rmtree(tmp, ignore_errors=True)


class TestRestoreFromSnapshot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="aoa_sc_restore_")
        _iso(self.tmp)
        self.mem = os.path.join(self.tmp, "memory")
        os.makedirs(self.mem, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        for k in ("AAO_SNAPSHOT_DIR", "AAO_MEMORY_DIR", "AAO_DATA_DIR"):
            os.environ.pop(k, None)

    def test_new_file_snapshot_rollback_deletes_file(self):
        target = os.path.join(self.mem, "p7_new.md")
        with open(target, "w", encoding="utf-8") as f:
            f.write("内容")
        sid = guard.snapshot_file(target, new_file=True)
        ret = selfcheck._restore_from_snapshot(target)
        self.assertEqual(ret, sid)
        self.assertFalse(os.path.isfile(target), "新建标记快照回退 = 删除该文件")

    def test_normal_snapshot_rollback_restores(self):
        target = os.path.join(self.mem, "p7_self.md")
        with open(target, "w", encoding="utf-8") as f:
            f.write("好内容")
        sid = guard.snapshot_file(target)
        with open(target, "w", encoding="utf-8") as f:
            f.write("坏内容")
        ret = selfcheck._restore_from_snapshot(target)
        self.assertEqual(ret, sid)
        with open(target, encoding="utf-8") as f:
            self.assertEqual(f.read(), "好内容")

    def test_no_snapshot_returns_none(self):
        target = os.path.join(self.mem, "p7_never_snap.md")
        with open(target, "w", encoding="utf-8") as f:
            f.write("x")
        ret = selfcheck._restore_from_snapshot(target)
        self.assertIsNone(ret, "没有快照时应返回 None（不破坏现状）")


class TestLessonDedup(unittest.TestCase):
    def test_lesson_writes_and_dedups(self):
        tmp = tempfile.mkdtemp(prefix="aoa_sc_lesson_")
        os.environ["AAO_MEMORY_DIR"] = os.path.join(tmp, "memory")
        mem = os.path.join(tmp, "memory")
        os.makedirs(mem, exist_ok=True)
        with open(os.path.join(mem, "p7_global_lessons.md"), "w", encoding="utf-8") as f:
            f.write("# 教训\n")
        try:
            actions = [{"action": "revert_code"}]
            r1 = selfcheck._lesson_for(actions, ["问题A"])
            r2 = selfcheck._lesson_for(actions, ["问题A"])
            self.assertTrue(r1, "首次应写入")
            self.assertFalse(r2, "相同动作组合应去重")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            os.environ.pop("AAO_MEMORY_DIR", None)


class TestHtmlCheckAdaptive(unittest.TestCase):
    """自适应优先：关键 id 缺失/改名只警告，不触发自动回退 ui.py。"""

    def test_missing_key_id_is_warning_not_issue(self):
        import aoa.ui as _ui
        orig = _ui.HTML
        try:
            _ui.HTML = orig.replace('id="setModal"', 'id="modelSettings"')
            r = selfcheck._check_html()
            self.assertTrue(r["ok"])
            self.assertEqual(r["issues"], [])
            self.assertTrue(any("setModal" in w for w in r["warnings"]))
        finally:
            _ui.HTML = orig

    def test_unclosed_script_is_still_fatal(self):
        import aoa.ui as _ui
        orig = _ui.HTML
        try:
            _ui.HTML = orig.replace("</script>", "", 1)
            r = selfcheck._check_html()
            self.assertFalse(r["ok"])
            self.assertTrue(r["issues"])
        finally:
            _ui.HTML = orig


if __name__ == "__main__":
    unittest.main(verbosity=2)
