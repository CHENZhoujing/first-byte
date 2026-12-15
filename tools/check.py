#!/usr/bin/env python3
"""检查 templates/ 下的每个模板是否符合 docs/TEMPLATE.md。需要 Python 3.11+。

  python3 tools/check.py [仓库目录]
"""
import pathlib
import sys
import tomllib

FIELDS = {"id": str, "name": str, "layer": int, "status": str, "need": str,
          "depends": list, "trusts": list, "test": str, "variant": list}
STATUSES = ("draft", "works", "verified")


def load(root):
    """读取所有模板，返回 ({id: 描述}, [错误])。"""
    templates, errors = {}, []
    for folder in sorted(p for p in (root / "templates").glob("*") if p.is_dir()):
        name = folder.name
        try:
            info = tomllib.loads((folder / "template.toml").read_text(encoding="utf-8"))
        except FileNotFoundError:
            errors.append(f"{name}：缺少 template.toml")
            continue
        except tomllib.TOMLDecodeError as error:
            errors.append(f"{name}：template.toml 格式错误：{error}")
            continue
        templates[name] = info
        for field, kind in FIELDS.items():
            if field not in info:
                errors.append(f"{name}：缺少字段 {field}")
            elif not isinstance(info[field], kind):
                errors.append(f"{name}：字段 {field} 的类型不对")
        if info.get("id", name) != name:
            errors.append(f"{name}：id 是 {info['id']}，和目录名不一致")
        if info.get("status", "draft") not in STATUSES:
            errors.append(f"{name}：status 只能是 {'、'.join(STATUSES)}")
        if not (folder / "README.md").is_file():
            errors.append(f"{name}：缺少 README.md")
        if not any((folder / "tests").glob("*")):
            errors.append(f"{name}：没有验收测试")
        for variant in as_list(info, "variant"):
            if not (folder / "src" / str(variant.get("id"))).is_dir():
                errors.append(f"{name}：变体 {variant.get('id')} 没有对应的 src 目录")
    return templates, errors


def as_list(info, field):
    value = info.get(field)
    return value if isinstance(value, list) else []


def check_depends(templates):
    """检查依赖是否都存在，以及有没有循环。"""
    errors, done = [], set()
    for name, info in templates.items():
        for need in as_list(info, "depends"):
            if need not in templates:
                errors.append(f"{name}：依赖的模板 {need} 不存在")

    def visit(name, path):
        if name in path:
            errors.append("循环依赖：" + " → ".join(path[path.index(name):] + [name]))
        elif name in templates and name not in done:
            for need in as_list(templates[name], "depends"):
                visit(need, path + [name])
            done.add(name)

    for name in templates:
        visit(name, [])
    return errors


def check(root):
    templates, errors = load(root)
    return templates, errors + check_depends(templates)


if __name__ == "__main__":
    root = pathlib.Path(sys.argv[1]) if sys.argv[1:] else pathlib.Path(__file__).resolve().parent.parent
    templates, errors = check(root)
    for error in errors:
        print(error)
    if not templates and not errors:
        errors = ["没有找到任何模板"]
        print(errors[0])
    if errors:
        sys.exit(1)
    print(f"{len(templates)} 个模板，全部符合规范")
