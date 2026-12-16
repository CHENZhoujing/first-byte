#!/usr/bin/env python3
"""给出目标模板，输出从零开始的建造顺序。

  python3 tools/plan.py mini-c         只看顺序
  python3 tools/plan.py mini-c --run   按顺序逐个验收，遇到第一个不通过的就停下
"""
import pathlib
import subprocess
import sys

from check import check

ROOT = pathlib.Path(__file__).resolve().parent.parent


def plan(templates, target):
    """返回要造的模板，依赖总是排在前面。templates 必须已经通过检查。"""
    order = []

    def visit(name):
        if name not in order:
            for need in templates[name]["depends"]:
                visit(need)
            order.append(name)

    visit(target)
    return order


def main(args):
    names = [a for a in args if a != "--run"]
    templates, errors = check(ROOT)
    if errors:
        return "\n".join(errors)
    if len(names) != 1 or names[0] not in templates:
        return "用法：python3 tools/plan.py 模板 [--run]\n可用的模板：" + "、".join(sorted(templates))
    order = plan(templates, names[0])
    trusts = dict.fromkeys(t for name in order for t in templates[name]["trusts"])
    print("起点，需要信任的东西：")
    for trust in trusts:
        print(f"   - {trust}")
    for number, name in enumerate(order, 1):
        print(f"{number}. {templates[name]['name']}：{templates[name]['need']}\n   templates/{name}/README.md", flush=True)
        if "--run" in args and subprocess.run(templates[name]["test"], shell=True, cwd=ROOT / "templates" / name).returncode:
            return f"第 {number} 步没有通过验收：{name}"
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
