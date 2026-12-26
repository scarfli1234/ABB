#!/usr/bin/env python3
"""protocol.tolerant_parse 兜底解析的单元测试。

锁定核心不变量：无论模型输出多乱（代码块 / 尾逗号 / 中文引号 / 单引号 /
截断 / 夹散文 / 缺花括号 / 枚举别称），tolerant_parse 都要：
  1) 不抛异常（永远返回 dict）；
  2) 尽量抽回真实字段（need/judgement/answer/changes），而不是把原文当回复；
  3) 最终兜底时 fallback=True 且 judgement 有值。

纯标准库 unittest，零第三方依赖，与项目一致。
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from aoa import protocol  # noqa: E402


class TestTolerantParse(unittest.TestCase):
    """各种模型格式噪声下，tolerant_parse 的健壮性。"""

    def assert_parsed(self, text):
        out = protocol.tolerant_parse(text)
        self.assertIsInstance(out, dict, "解析结果必须是 dict")
        return out

    # ---- 标准格式 ----
    def test_clean_json(self):
        out = self.assert_parsed('{"need":"stop","judgement":"好","answer":"回答内容"}')
        self.assertEqual(out["need"], "stop")
        self.assertEqual(out["answer"], "回答内容")
        self.assertEqual(out["judgement"], "好")
        self.assertFalse(out["fallback"])

    # ---- 代码块包裹 ----
    def test_code_fence(self):
        out = self.assert_parsed('```json\n{"need":"act","answer":"hi"}\n```')
        self.assertEqual(out["need"], "act")
        self.assertEqual(out["answer"], "hi")

    # ---- 夹在散文中 ----
    def test_embedded_in_prose(self):
        out = self.assert_parsed('好的，以下是结果：\n{"need":"stop","answer":"完成"}\n以上。')
        self.assertEqual(out["need"], "stop")
        self.assertEqual(out["answer"], "完成")

    # ---- 尾逗号 ----
    def test_trailing_comma(self):
        out = self.assert_parsed('{"need":"stop","answer":"好",}')
        self.assertEqual(out["need"], "stop")
        self.assertEqual(out["answer"], "好")

    # ---- 中文引号 ----
    def test_chinese_quotes(self):
        out = self.assert_parsed('{"need":"stop","answer":"他说“你好”"}')
        self.assertEqual(out["answer"], '他说“你好”')

    # ---- 单引号 ----
    def test_single_quotes(self):
        out = self.assert_parsed("{'need':'stop','answer':'好'}")
        self.assertEqual(out["need"], "stop")
        self.assertEqual(out["answer"], "好")

    # ---- 截断 ----
    def test_truncated(self):
        out = self.assert_parsed('{"need":"stop","judgement":"正在处理')
        self.assertEqual(out["need"], "stop")
        self.assertTrue(out["judgement"], "截断后应尽量抽回 judgement")

    # ---- 缺外层花括号 ----
    def test_missing_braces(self):
        out = self.assert_parsed('"need":"stop","answer":"好"')
        self.assertEqual(out["need"], "stop")
        self.assertEqual(out["answer"], "好")

    # ---- 枚举别称 ----
    def test_need_alias(self):
        for raw in ("改", "需要", "要改", "执行", "change", "1", "yes", "true"):
            out = self.assert_parsed('{"need":"%s"}' % raw)
            self.assertEqual(out["need"], "act", "need=%r 应归一为 act" % raw)
        for raw in ("停", "否", "不改", "结束", "0", "no", "false", ""):
            out = self.assert_parsed('{"need":"%s"}' % raw)
            self.assertEqual(out["need"], "stop", "need=%r 应归一为 stop" % raw)

    # ---- 字段别名 ----
    def test_key_alias(self):
        out = self.assert_parsed('{"action_needed":"stop","reply":"别名回答","analysis":"别名判断"}')
        self.assertEqual(out["need"], "stop")
        self.assertEqual(out["answer"], "别名回答")
        self.assertEqual(out["judgement"], "别名判断")

    # ---- 风险词归一 ----
    def test_risk_normalise(self):
        for raw, want in (("高", "high"), ("中风险", "medium"), ("低", "low"), ("危险", "danger"), ("3", "high")):
            out = self.assert_parsed('{"need":"stop","risk_suggest":"%s"}' % raw)
            self.assertEqual(out["risk_suggest"], want)

    # ---- changes 归一 ----
    def test_changes_dict(self):
        out = self.assert_parsed('{"need":"act","changes":[{"what":"files.write","how":{"path":"a.py"}}]}')
        self.assertEqual(len(out["changes"]), 1)
        self.assertEqual(out["changes"][0]["what"], "files.write")
        self.assertIn("a.py", out["changes"][0]["how"])

    def test_changes_str(self):
        out = self.assert_parsed('{"need":"act","changes":["files.write"]}')
        self.assertEqual(out["changes"][0]["what"], "files.write")

    # ---- 多行 answer（裸换行） ----
    def test_multiline_answer(self):
        out = self.assert_parsed('{"need":"stop","answer":"第一行\n第二行\n第三行"}')
        self.assertIn("第一行", out["answer"])
        self.assertIn("第二行", out["answer"])

    # ---- 完全乱的文本：最终兜底 ----
    def test_total_garbage_fallback(self):
        out = self.assert_parsed("我完全不是 JSON，就是一句大白话")
        self.assertTrue(out["fallback"])
        self.assertTrue(out["judgement"], "兜底时 judgement 应回填原文")

    def test_empty_input(self):
        out = self.assert_parsed("")
        self.assertIsInstance(out, dict)
        self.assertEqual(out["need"], "stop")

    def test_none_input(self):
        out = self.assert_parsed(None)
        self.assertIsInstance(out, dict)

    # ---- 不抛异常（模糊测试：各种畸形输入） ----
    def test_no_crash_on_malformed(self):
        cases = [
            "{",
            "}",
            "{{{",
            '{"need":"act",',
            '{"need":"act","changes":["a","b"',
            '{"answer":"未闭合字符串',
            "[1,2,3",
            '{"need":123,"answer":null}',
            '{"need":"act","changes":{"what":"x"}}',
            "```json",
            '{"need":"stop"}extra garbage',
            '{"need":"act","answer":"包含 \\u 转义"}',
            "a" * 5000,
            '{"need":"stop","judgement":"' + "长" * 2000 + '"}',
        ]
        for c in cases:
            out = protocol.tolerant_parse(c)
            self.assertIsInstance(out, dict, "输入 %r 不应崩溃" % c[:40])

    # ---- 判断字段与 answer 都不丢 ----
    def test_both_fields_preserved(self):
        out = self.assert_parsed('{"need":"stop","judgement":"判断正文","answer":"回答正文","lesson":"教训","todo":"待办"}')
        self.assertEqual(out["judgement"], "判断正文")
        self.assertEqual(out["answer"], "回答正文")
        self.assertEqual(out["lesson"], "教训")
        self.assertEqual(out["todo"], "待办")


class TestHelpers(unittest.TestCase):
    """内部辅助函数的行为锁定。"""

    def test_strip_fence(self):
        self.assertEqual(protocol._strip_fence("```json\nx\n```"), "x")
        self.assertEqual(protocol._strip_fence("  plain  "), "plain")

    def test_close_truncated(self):
        self.assertEqual(protocol._close_truncated('{"a":'), '{"a":}')
        self.assertEqual(protocol._close_truncated('{"a":[1,'), '{"a":[1,]}')

    def test_escape_ctrl_keeps_valid_json(self):
        import json as _json
        s = protocol._escape_ctrl('{"a":"line1\nline2"}')
        _json.loads(s)  # 不应抛

    def test_loads_lenient_unquoted_keys(self):
        v = protocol.loads_lenient('{need: stop, answer: 好}')
        self.assertIsInstance(v, dict)


if __name__ == "__main__":
    unittest.main(verbosity=2)
