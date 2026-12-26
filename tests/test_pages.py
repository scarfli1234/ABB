#!/usr/bin/env python3
"""pages.py 前端产物兜底函数的单元测试。

锁定核心不变量：
  - _fix_js_body / _fix_js_strings：只把「单引号字符串内的英文撇号」转义，
    不误伤双引号字符串 / 注释 / 正则 / 已转义的撇号；且不丢字符（历史 bug）。
  - _js_syntax_issues：能确定性检测「引号未闭合 / 括号不配对 / 块注释未闭合」这类
    会导致白屏的硬错误，返回 hard=True；正常代码 hard=False。

纯标准库 unittest，零第三方依赖。
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from aoa.hands import pages  # noqa: E402


class TestFixJsBody(unittest.TestCase):
    def _fix(self, js):
        return pages._fix_js_body(js)

    def test_apostrophe_in_single_quote(self):
        new, n = self._fix("var s = 'don't stop';")
        self.assertEqual(n, 1)
        self.assertIn("don\\'t", new)
        # 关键：修复后必须仍是合法 JS（node --check 能过）
        self.assertTrue(self._node_ok(new))

    def test_multiple_apostrophes(self):
        js = "const t = 'I'm here and It's fine';"
        new, n = self._fix(js)
        self.assertGreaterEqual(n, 2)
        self.assertIn("I\\'m", new)
        self.assertIn("It\\'s", new)
        self.assertTrue(self._node_ok(new))

    def test_double_quote_untouched(self):
        js = 'const s = "don\'t touch";'
        new, n = self._fix(js)
        self.assertEqual(n, 0, "双引号字符串里的撇号不应被改")
        self.assertEqual(new, js)

    def test_line_comment_untouched(self):
        js = "// it's a comment\nalert('ok');"
        new, n = self._fix(js)
        self.assertEqual(n, 0, "注释里的撇号不应被改")
        self.assertIn("it's a comment", new)

    def test_block_comment_untouched(self):
        js = "/* don't touch */\nalert('hi');"
        new, n = self._fix(js)
        self.assertEqual(n, 0)

    def test_already_escaped_untouched(self):
        js = "var s = 'don\\'t';"
        new, n = self._fix(js)
        self.assertEqual(n, 0, "已转义的撇号不应重复转义")

    def test_no_char_loss(self):
        # 历史 bug：修撇号时把后续字母吃掉（out[-1] 覆盖导致丢 'n'）
        js = "var a = 'don't'; var b = 42;"
        new, _ = self._fix(js)
        self.assertIn("var b = 42", new, "修复后不能丢后续代码")
        self.assertIn("don\\'t", new)

    def test_no_apostrophe_no_change(self):
        js = "let x = 'hello world';"
        new, n = self._fix(js)
        self.assertEqual(n, 0)
        self.assertEqual(new, js)

    def _node_ok(self, js):
        import shutil
        import subprocess
        import tempfile
        node = shutil.which("node")
        if not node:
            return True  # 无 node 环境则跳过语法断言
        fd, tmp = tempfile.mkstemp(suffix=".js")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(js)
            r = subprocess.run([node, "--check", tmp], capture_output=True, text=True, timeout=20)
            return r.returncode == 0
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass


class TestFixJsStrings(unittest.TestCase):
    def test_fix_only_inside_script(self):
        html = "<div>don't</div><script>var s='don't';</script>"
        new, n = pages._fix_js_strings(html)
        self.assertEqual(n, 1)
        # 标签外的 don't 不改
        self.assertIn("<div>don't</div>", new)
        # script 内的改
        self.assertIn("don\\'t", new)

    def test_multiple_scripts(self):
        html = "<script>var a='I'm';</script><script>var b='It's';</script>"
        new, n = pages._fix_js_strings(html)
        self.assertGreaterEqual(n, 2)

    def test_no_script(self):
        html = "<div>don't worry</div>"
        new, n = pages._fix_js_strings(html)
        self.assertEqual(n, 0)
        self.assertEqual(new, html)


class TestJsSyntaxIssues(unittest.TestCase):
    def _check(self, js):
        return pages._js_syntax_issues(js)

    def test_clean_js(self):
        issues, hard = self._check("function f(){ return 'ok'; } f();")
        self.assertFalse(hard, "正常代码不应判 hard")

    def test_unclosed_string(self):
        issues, hard = self._check("var s = 'unclosed")
        self.assertTrue(hard)

    def test_unclosed_double_quote(self):
        issues, hard = self._check('var s = "unclosed')
        self.assertTrue(hard)

    def test_unbalanced_paren(self):
        issues, hard = self._check("function f( { return 1; ")
        self.assertTrue(hard)

    def test_unbalanced_brace(self):
        issues, hard = self._check("function f(){ if(true){ ")
        self.assertTrue(hard)

    def test_unclosed_block_comment(self):
        issues, hard = self._check("/* never closed")
        self.assertTrue(hard)

    def test_balanced_complex(self):
        js = "const f=(a,b)=>{ if(a){return b;} else {return a;} }; f(1,2);"
        issues, hard = self._check(js)
        self.assertFalse(hard)

    def test_string_with_brackets_ignored(self):
        # 字符串里的括号/引号不应干扰括号配对
        js = "var s = '()[]{}'; function g(){ return '}'; }"
        issues, hard = self._check(js)
        self.assertFalse(hard, "字符串内的括号不应被判为不配对")


class TestUiFlag(unittest.TestCase):
    """交互开关：成熟默认不是枷锁，用户一句话可关；已知键有中文名，开放键也透传。"""

    def test_normalize_keeps_valid_flags(self):
        out = pages._normalize({"ui_flags": {"swipe_drawer": False, "flow_timeline": True,
                                             "custom_gesture": False, "BAD KEY": True}})
        self.assertEqual(out.get("ui_flags"), {"swipe_drawer": False, "flow_timeline": True,
                                                "custom_gesture": False})

    def test_flag_bool(self):
        self.assertFalse(pages._flag_bool(False))
        self.assertTrue(pages._flag_bool(True))
        for v in (0, "false", "off", "关", "不要", "禁用"):
            self.assertFalse(pages._flag_bool(v), v)
        for v in (1, "true", "on", "开", "启用", "默认"):
            self.assertTrue(pages._flag_bool(v), v)
        with self.assertRaises(Exception):
            pages._flag_bool("maybe")

    def test_action_registered_low_risk(self):
        from aoa.hands import resolve
        act = resolve("page.ui_flag")
        self.assertEqual(act["risk"], "low")
        self.assertEqual(act["kind"], "write")


if __name__ == "__main__":
    unittest.main(verbosity=2)
