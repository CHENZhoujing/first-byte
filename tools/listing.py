"""检查带注释的十六进制源文件：注释里的指令必须和旁边的字节一致。

判断的依据是 QEMU 自带的反汇编器，它和这个仓库没有关系。
"""
import pathlib
import re
import subprocess
import tempfile

from chain import to_bytes

BASE = 0x80000000           # QEMU 从这里开始执行

# 一行源码：字节、地址、指令、操作数、说明。操作数和说明之间至少隔两个空格。
LINE = re.compile(r"(?P<data>(?:[0-9a-f]{2} )*[0-9a-f]{2}) +# (?P<address>[0-9a-f]+)  "
                  r"(?P<name>\S+) +(?:(?P<operands>\S+(?:, \S+)*)  +)?(?P<note>.*)")

# QEMU 会用更短的别名显示一些指令，这里还原成注释里用的基本指令。
ALIASES = {
    "mv": lambda d, s: ("addi", d, s, 0),
    "j": lambda to: ("jal", "zero", to),
    "jr": lambda s: ("jalr", "zero", (0, s)),
    "ret": lambda: ("jalr", "zero", (0, "ra")),
    "beqz": lambda s, to: ("beq", s, "zero", to),
    "bnez": lambda s, to: ("bne", s, "zero", to),
    "bltz": lambda s, to: ("blt", s, "zero", to),
    "bgez": lambda s, to: ("bge", s, "zero", to),
    "bgt": lambda a, b, to: ("blt", b, a, to),
    "ble": lambda a, b, to: ("bge", b, a, to),
    "bgtu": lambda a, b, to: ("bltu", b, a, to),
    "bleu": lambda a, b, to: ("bgeu", b, a, to),
}


def operand(text):
    """寄存器保持原样，数字变成整数，5(s0) 变成 (5, "s0")。"""
    if match := re.fullmatch(r"(.+)\((\w+)\)", text):
        return int(match[1], 0), match[2]
    try:
        return int(text, 0)
    except ValueError:
        return text


def disassemble(code):
    """让 QEMU 反汇编，返回 {地址: (指令, 操作数...)}，跳转目标换算成从开头算起的地址。"""
    with tempfile.NamedTemporaryFile(suffix=".bin") as image:
        image.write(code)
        image.flush()
        text = subprocess.run(
            ["qemu-system-riscv64", "-machine", "virt", "-bios", "none", "-kernel", image.name, "-S",
             "-display", "none", "-serial", "none", "-monitor", "stdio"],
            input=f"x /{len(code) // 4}i {BASE:#x}\nquit\n", capture_output=True, text=True, timeout=60).stdout
    result = {}
    for line in text.splitlines():
        if not re.match(r"0x[0-9a-f]{8,}: ", line):
            continue
        fields, _, target = line.partition("#")
        address, _, name, *rest = fields.split()
        offset = int(address.rstrip(":"), 16) - BASE
        operands = [operand(x) for x in rest[0].split(",")] if rest else []
        if target and name != "auipc":
            operands[-1] = int(target, 16) - BASE
        if name in ("lui", "auipc"):
            operands[-1] &= 0xfffff
        result[offset] = ALIASES[name](*operands) if name in ALIASES else (name, *operands)
    return result


def check(test, path):
    """test 是 unittest.TestCase，用来报告错误。"""
    path = pathlib.Path(path)
    text = path.read_text(encoding="utf-8")
    code = to_bytes(text)
    listing = disassemble(code)
    offset = 0
    for number, line in enumerate(text.splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        where = f"{path.name} 第 {number} 行"
        match = LINE.fullmatch(line)
        test.assertTrue(match, f"{where} 缺少注释或格式不对：{line}")
        test.assertEqual(int(match["address"], 16), offset, f"{where} 的地址不对")
        test.assertTrue(match["note"], f"{where} 没有说明")
        data = bytes.fromhex(match["data"])
        if match["name"] == ".byte":
            shown = match["note"].strip("「」").replace("\\n", "\n").replace("\\0", "\0")
            test.assertEqual(shown.encode(), data, f"{where} 的文字和字节不符")
        else:
            operands = match["operands"].split(", ") if match["operands"] else []
            test.assertEqual((match["name"], *map(operand, operands)), listing.get(offset),
                             f"{where} 的注释和指令不符")
        offset += len(data)
    test.assertEqual(offset, len(code), "有字节没有注释")
