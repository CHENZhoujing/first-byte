#!/usr/bin/env python3
"""模板检查器和路径生成的测试：python3 tools/test_check.py"""
import pathlib
import tempfile
import unittest

from check import check
from plan import plan

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Check(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)

    def template(self, name, depends=(), tests=True, **changes):
        folder = self.root / "templates" / name
        (folder / "src" / "v").mkdir(parents=True)
        (folder / "tests").mkdir()
        (folder / "README.md").write_text("说明", encoding="utf-8")
        if tests:
            (folder / "tests" / "run.py").write_text("")
        fields = {"id": f'"{name}"', "name": '"名字"', "layer": "1", "status": '"draft"', "need": '"需求"',
                  "depends": str(list(depends)), "trusts": "[]", "test": '"true"', **changes}
        lines = [f"{k} = {v}" for k, v in fields.items() if v is not None]
        (folder / "template.toml").write_text("\n".join(lines + ["[[variant]]", 'id = "v"']), encoding="utf-8")

    def errors(self):
        return check(self.root)[1]

    def test_good(self):
        self.template("a")
        self.template("b", depends=["a"])
        self.template("c", depends=["a", "b"])
        self.assertEqual(self.errors(), [])

    def test_missing_dependency(self):
        self.template("a", depends=["nothing"])
        self.assertEqual(self.errors(), ["a：依赖的模板 nothing 不存在"])

    def test_cycle(self):
        self.template("a", depends=["c"])
        self.template("b", depends=["a"])
        self.template("c", depends=["b"])
        self.assertEqual(self.errors(), ["循环依赖：a → c → b → a"])

    def test_depends_on_itself(self):
        self.template("a", depends=["a"])
        self.assertEqual(self.errors(), ["循环依赖：a → a"])

    def test_no_tests(self):
        self.template("a", tests=False)
        self.assertEqual(self.errors(), ["a：没有验收测试"])

    def test_bad_fields(self):
        self.template("a", need=None, layer='"1"', status='"done"', id='"b"')
        self.assertEqual(self.errors(), ["a：字段 layer 的类型不对", "a：缺少字段 need",
                                         "a：id 是 b，和目录名不一致",
                                         "a：status 只能是 draft、works、verified"])

    def test_missing_files(self):
        self.template("a")
        (self.root / "templates/a/README.md").unlink()
        (self.root / "templates/a/src/v").rmdir()
        (self.root / "templates/empty").mkdir()
        self.assertEqual(self.errors(), ["a：缺少 README.md", "a：变体 v 没有对应的 src 目录",
                                         "empty：缺少 template.toml"])

    def test_broken_toml(self):
        self.template("a", layer="?")
        self.assertIn("a：template.toml 格式错误", self.errors()[0])

    def test_this_repository(self):
        self.assertEqual(check(ROOT)[1], [])

    def test_plan_order(self):
        """依赖排在前面，只出现一次，不相关的模板不出现"""
        self.template("goal", depends=["right", "left"])
        self.template("left", depends=["base"])
        self.template("right", depends=["base"])
        self.template("base")
        self.template("other", depends=["base"])
        self.assertEqual(plan(check(self.root)[0], "goal"), ["base", "right", "left", "goal"])

    def test_plan_this_repository(self):
        self.assertEqual(plan(check(ROOT)[0], "mini-c"), ["seed-loader", "label-hex", "assembler", "mini-c"])


if __name__ == "__main__":
    unittest.main()
