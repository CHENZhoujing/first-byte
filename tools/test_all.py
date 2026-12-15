#!/usr/bin/env python3
"""运行每个模板的验收测试：python3 tools/test_all.py"""
import pathlib
import subprocess
import sys

from check import check

ROOT = pathlib.Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    templates, errors = check(ROOT)
    if errors:
        sys.exit("\n".join(errors))
    failed = []
    for name, info in sorted(templates.items(), key=lambda item: item[1]["layer"]):
        print(f"== {name}（{info['name']}）", flush=True)
        if subprocess.run(info["test"], shell=True, cwd=ROOT / "templates" / name).returncode:
            failed.append(name)
    sys.exit("没有通过：" + "、".join(failed) if failed else 0)
