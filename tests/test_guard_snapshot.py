#!/usr/bin/env python3
"""guard.py 快照/回滚的隔离测试（文件系统 + 环境变量隔离）。

锁定安全红线：
  - snapshot_file：源不存在（非 new_file）必须抛错，绝不「没快照就写」。
  - new_file 快照：写入 NEW_FILE_MARK，回滚 = 删除新建文件。
  - rollback_file：拒绝路径穿越（..、/、\\），只允许回滚记忆目录内的 p7_ 文件。
  - snapshots_for：能按路径 hash 找回历史快照，不同目录同名文件不串。
"""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _iso(tmp):
    """隔离快照/记忆目录到临时目录。"""
    os.environ["AAO_SNAPSHOT_DIR"] = os.path.join(tmp, "snapshots")
    os.environ["AAO_MEMORY_DIR"] = os.path.join(tmp, "memory")
    os.makedirs(os.path.join(tmp, "memory"), exist_ok=True)


from aoa import guard  # noqa: E402


class TestSnapshotRollback(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="aoa_guard_test_")
        _iso(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        for k in ("AAO_SNAPSHOT_DIR", "AAO_MEMORY_DIR"):
            os.environ.pop(k, None)

    def test_snapshot_missing_source_raises(self):
        with self.assertRaises(FileNotFoundError):
            guard.snapshot_file(os.path.join(self.tmp, "nope.txt"))

    def test_snapshot_new_file_mark(self):
        target = os.path.join(self.tmp, "memory", "p7_new.md")
        sid = guard.snapshot_file(target, new_file=True)
        snap_path = os.path.join(guard.snap_dir(), sid)
        self.assertTrue(os.path.isfile(snap_path))
        with open(snap_path, "rb") as f:
            self.assertEqual(f.read(), guard.NEW_FILE_MARK)

    def test_snapshot_real_file_and_rollback(self):
        target = os.path.join(self.tmp, "memory", "p7_self.md")
        with open(target, "w", encoding="utf-8") as f:
            f.write("原始内容")
        sid = guard.snapshot_file(target)
        # 改坏
        with open(target, "w", encoding="utf-8") as f:
            f.write("坏内容")
        guard.rollback_file(sid, target)
        with open(target, encoding="utf-8") as f:
            self.assertEqual(f.read(), "原始内容")

    def test_rollback_rejects_path_traversal(self):
        target = os.path.join(self.tmp, "memory", "p7_self.md")
        with open(target, "w", encoding="utf-8") as f:
            f.write("x")
        sid = guard.snapshot_file(target)
        for bad in ("../etc/passwd", "a/b", "a\\b", ".."):
            with self.assertRaises(ValueError, msg=f"应拒绝非法快照 id: {bad!r}"):
                guard.rollback_file(bad, target)

    def test_rollback_rejects_non_p7_target(self):
        target = os.path.join(self.tmp, "memory", "not_p7.md")
        with open(target, "w", encoding="utf-8") as f:
            f.write("x")
        sid = guard.snapshot_file(target)
        with self.assertRaises(ValueError):
            guard.rollback_file(sid, target)  # 非 p7_ 前缀应拒绝

    def test_rollback_rejects_outside_memory_dir(self):
        mem_target = os.path.join(self.tmp, "memory", "p7_self.md")
        with open(mem_target, "w", encoding="utf-8") as f:
            f.write("x")
        sid = guard.snapshot_file(mem_target)
        outside = os.path.join(self.tmp, "p7_self.md")
        with self.assertRaises(ValueError):
            guard.rollback_file(sid, outside)  # 目标不在记忆目录内

    def test_snapshots_for_dedup_by_path(self):
        a = os.path.join(self.tmp, "memory", "p7_a.md")
        b = os.path.join(self.tmp, "memory", "p7_b.md")
        with open(a, "w", encoding="utf-8") as f:
            f.write("a")
        with open(b, "w", encoding="utf-8") as f:
            f.write("b")
        guard.snapshot_file(a)
        guard.snapshot_file(b)
        self.assertEqual(len(guard.snapshots_for(a)), 1)
        self.assertEqual(len(guard.snapshots_for(b)), 1)
        self.assertNotEqual(guard.snapshots_for(a)[0], guard.snapshots_for(b)[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
