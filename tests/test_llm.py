#!/usr/bin/env python3
"""llm.py 模型调用兜底链的单元测试。

锁定核心不变量：
  - chat 主 provider 不可用时，按配置兜底到 ollama（或反之），并带 fallback/errors 标记。
  - 全部失败时抛 RuntimeError，错误信息汇总（含 HTTP 详情）。
  - 无 key 的 openai 配置被跳过，不空跑。
  - 超时/网络错误不崩溃，被捕获汇总。

不依赖真实网络：mock 掉 _openai/_ollama。
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from aoa import llm, config  # noqa: E402


class _FakeCfg:
    """直接替换 config.get 用，避免动真实 config。"""

    def __init__(self, data):
        self._d = data

    def __call__(self, dotted, default=None):
        node = self._d
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


def _patch_cfg(data):
    orig = config.get
    config.get = _FakeCfg(data)
    return orig


class TestChatFallback(unittest.TestCase):
    def tearDown(self):
        llm._openai = self._orig_openai
        llm._ollama = self._orig_ollama
        config.get = self._orig_get

    def setUp(self):
        self._orig_openai = llm._openai
        self._orig_ollama = llm._ollama
        self._orig_get = config.get

    def test_openai_ok_no_fallback(self):
        llm._openai = lambda *a, **k: {"content": "hi", "model": "m", "provider": "openai", "finish": "stop"}
        config.get = _FakeCfg({"llm": {"provider": "openai",
                                       "openai": {"base": "http://x", "key": "k", "model": "m"},
                                       "ollama": {"fallback": False}}})
        os.environ["AAO_LLM_KEY"] = "k"
        r = llm.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(r["provider"], "openai")
        self.assertFalse(r.get("fallback"))
        os.environ.pop("AAO_LLM_KEY", None)

    def test_openai_fail_fallback_ollama(self):
        def boom(*a, **k):
            raise RuntimeError("down")
        llm._openai = boom
        llm._ollama = lambda *a, **k: {"content": "ok", "model": "q", "provider": "ollama", "finish": "stop"}
        config.get = _FakeCfg({"llm": {"provider": "openai",
                                       "openai": {"base": "http://x", "key": "k", "model": "m"},
                                       "ollama": {"base": "http://o", "model": "q", "fallback": True}}})
        os.environ["AAO_LLM_KEY"] = "k"
        r = llm.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(r["provider"], "ollama", "openai 挂了应兜底到 ollama")
        self.assertTrue(r.get("fallback"))
        self.assertIn("errors", r)
        os.environ.pop("AAO_LLM_KEY", None)

    def test_all_fail_raises_with_summary(self):
        llm._openai = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("oops"))
        llm._ollama = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("also down"))
        config.get = _FakeCfg({"llm": {"provider": "openai",
                                       "openai": {"base": "http://x", "key": "k", "model": "m"},
                                       "ollama": {"base": "http://o", "model": "q", "fallback": True}}})
        os.environ["AAO_LLM_KEY"] = "k"
        with self.assertRaises(RuntimeError) as cm:
            llm.chat([{"role": "user", "content": "hi"}])
        self.assertIn("模型不可用", str(cm.exception))
        self.assertIn("oops", str(cm.exception))
        os.environ.pop("AAO_LLM_KEY", None)

    def test_openai_without_key_skipped(self):
        # 无 key 的 openai 应被跳过（config.get 返回 base 但 key 空，且无 AAO_LLM_KEY）
        llm._openai = lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应被调用"))
        llm._ollama = lambda *a, **k: {"content": "ok", "model": "q", "provider": "ollama", "finish": "stop"}
        config.get = _FakeCfg({"llm": {"provider": "openai",
                                       "openai": {"base": "http://x", "key": "", "model": "m"},
                                       "ollama": {"base": "http://o", "model": "q", "fallback": True}}})
        os.environ.pop("AAO_LLM_KEY", None)
        r = llm.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(r["provider"], "ollama", "无 key 的 openai 应被跳过，直接 ollama")


class TestOpenaiParse(unittest.TestCase):
    """_openai 响应解析的健壮性（mock urllib）。"""

    def test_empty_choices(self):
        # choices 为空时不应崩，返回空 content
        import urllib.request
        orig = llm._OPENER
        class FakeResp:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def read(self):
                import json as j
                return j.dumps({"choices": []}).encode()
        class FakeOpener:
            def open(self, *a, **k):
                return FakeResp()
        llm._OPENER = FakeOpener()
        try:
            r = llm._openai({"base": "http://x", "key": "k", "model": "m"}, [])
            self.assertEqual(r["content"], "")
        finally:
            llm._OPENER = orig


if __name__ == "__main__":
    unittest.main(verbosity=2)
