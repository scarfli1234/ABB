#!/usr/bin/env python3
"""一键跑全部单元测试。

用法：
    python tests/run_all.py            # 跑全部
    python tests/run_all.py protocol   # 只跑 protocol
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

if __name__ == "__main__":
    loader = unittest.TestLoader()
    if len(sys.argv) > 1:
        # 按名字前缀过滤
        names = sys.argv[1:]
        suite = unittest.TestSuite()
        for n in names:
            try:
                suite.addTests(loader.loadTestsFromName(f"tests.test_{n}"))
            except Exception as e:  # noqa: BLE001
                print(f"警告：找不到测试模块 tests.test_{n}：{e}")
    else:
        suite = loader.discover(os.path.join(ROOT, "tests"), pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
