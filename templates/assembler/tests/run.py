#!/usr/bin/env python3
"""汇编器的验收测试。需要 Python 3.11+ 和 qemu-system-riscv64。

  python3 tests/run.py             测试仓库里的实现
  python3 tests/run.py 我的.hex0   测试你自己造的实现（只测行为，不看源文件）

装有 RISC-V 版的 GNU binutils 时，还会和 GNU 汇编器逐条对比；没有就跳过这部分。
"""
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools"))
from chain import ROOT, boot, build, to_bytes

SRC = HERE.parent / "src/rv64-qemu-virt"
SOURCE = (SRC / "asm.s").read_text(encoding="utf-8")
LABEL_HEX = (ROOT / "templates/label-hex/src/rv64-qemu-virt/label-hex.hex0").read_bytes()
OWN = pathlib.Path(sys.argv.pop(1)) if sys.argv[1:] and pathlib.Path(sys.argv[1]).is_file() else None
# 从标签汇编造出汇编器
PROGRAM = OWN.read_bytes() if OWN else build(LABEL_HEX, (SRC / "asm.hex1").read_bytes())

GNU = next((p for p in ("riscv64-linux-gnu-", "riscv64-unknown-elf-", "riscv64-elf-") if shutil.which(p + "as")), None)
REGISTERS = ("zero ra sp gp tp t0 t1 t2 s0 s1 a0 a1 a2 a3 a4 a5 a6 a7 "
             "s2 s3 s4 s5 s6 s7 s8 s9 s10 s11 t3 t4 t5 t6").split()

# 规格里的每条指令和它的操作数格式。字母的含义见 README。
INSTRUCTIONS = {name: form for form, names in {
    "dst": "add sub sll slt sltu xor srl sra or and addw subw sllw srlw sraw mul mulh mulhsu mulhu "
           "div divu rem remu mulw divw divuw remw remuw",
    "dsi": "addi slti sltiu xori ori andi addiw", "dsh": "slli srli srai", "dsw": "slliw srliw sraiw",
    "du": "lui auipc", "dm": "lb lh lw ld lbu lhu lwu jalr", "tn": "sb sh sw sd",
    "stb": "beq bne blt bge bltu bgeu", "sb": "beqz bnez bltz bgez", "dj": "jal", "j": "j", "s": "jr",
    "": "ecall ebreak mret sret wfi fence fence.i nop ret", "dcs": "csrrw csrrs csrrc",
    "dcz": "csrrwi csrrsi csrrci", "ds": "mv not seqz sext.w", "dt": "neg snez", "dc": "csrr", "cs": "csrw",
}.items() for name in names.split()}


def gnu(source):
    """用 GNU 工具汇编同一份源码，返回字节。"""
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder)
        (path / "x.s").write_text(".option norvc\n.option norelax\n" + source, encoding="utf-8")
        run = lambda tool, *args: subprocess.run([GNU + tool, *args], cwd=path, check=True, capture_output=True)
        run("as", "-march=rv64ima_zicsr_zifencei", "-mabi=lp64", "-o", "x.o", "x.s")
        run("ld", "-Ttext=0x80000000", "--no-relax", "-e", "0x80000000", "-o", "x.elf", "x.o")
        run("objcopy", "-O", "binary", "-j", ".text", "x.elf", "x.bin")
        return (path / "x.bin").read_bytes()


def examples(rng, name, form, count):
    """给一条指令生成若干种写法，包括每种操作数的边界值。"""
    small = [0, 1, -1, 2047, -2048]
    for i in range(count):
        pick = lambda edge, low, high: edge[i] if i < len(edge) else rng.randint(low, high)
        values = {
            **{c: lambda: rng.choice(REGISTERS) for c in "dst"},
            "i": lambda: pick(small, -2048, 2047), "h": lambda: pick([0, 63, 31, 32], 0, 63),
            "w": lambda: pick([0, 31], 0, 31), "z": lambda: pick([0, 31], 0, 31),
            "u": lambda: hex(pick([0, 0xfffff, 0x80000], 0, 0xfffff)), "c": lambda: hex(pick([0, 0xfff], 0, 0xfff)),
            "m": lambda: f"{pick(small, -2048, 2047)}({rng.choice(REGISTERS)})",
            "n": lambda: f"{pick(small, -2048, 2047)}({rng.choice(REGISTERS)})",
            "b": lambda: rng.choice(["near", "here", "ahead"]), "j": lambda: rng.choice(["near", "here", "ahead"]),
        }
        yield f"    {name} {', '.join(str(values[c]()) for c in form)}"


class Behaviour(unittest.TestCase):
    def good(self, text):
        code, out = boot(PROGRAM, text)
        self.assertEqual(code, 0, out)
        return to_bytes(out)

    def test_itself(self):
        """汇编自己的源码，得到的结果和自己逐字节相同"""
        out = build(PROGRAM, SOURCE)
        if not OWN:
            self.assertEqual(out, PROGRAM)
        self.assertEqual(build(out, SOURCE), out)

    def test_hello(self):
        """汇编 hello，送进种子，能运行"""
        program = build(PROGRAM, (HERE / "hello.s").read_bytes())
        self.assertEqual(boot(program), (0, b"hello, assembler\n"))

    def test_data(self):
        """数据语句"""
        self.assertEqual(self.good(".byte 1, -128, 255 , 0xAb,'a','\\n'\n.word -1, 0xffffffff,-2147483648\n"
                                   ".dword 0x0123456789abcdef, -1, 9223372036854775807\n"),
                         bytes([1, 128, 255, 0xab, 97, 10]) + b"\xff" * 8 + b"\0\0\0\x80"
                         + bytes.fromhex("efcdab8967452301") + b"\xff" * 8 + b"\xff" * 7 + b"\x7f")
        self.assertEqual(self.good('.ascii "a#b, \\"\\\\\\n\\t\\\' 中文"\n.zero 3\n.zero 0'),
                         'a#b, "\\\n\t\' 中文'.encode() + b"\0\0\0")
        self.assertEqual(self.good(".byte 1\n.balign 8, 0\n.byte 2\n.balign 2, 0\n.balign 1, 0\n.byte 3"),
                         b"\x01" + b"\0" * 7 + b"\x02\0\x03")

    def test_layout(self):
        """空白、注释、换行和标签的各种写法"""
        want = self.good("nop\nx: j x")
        self.assertEqual(want, bytes.fromhex("13000000 6f000000"))
        for text in ("\tnop # 注释\r\nx:\n\n   j   x   ", "nop\nx:y: j y#", "# a\nnop\n_x.1:j _x.1\n", "nop\nadd: j add"):
            with self.subTest(text):
                self.assertEqual(self.good(text), want)
        self.assertEqual(self.good(""), b"")

    def test_addresses(self):
        """la 的每一种距离都正确，包括四舍五入的边界"""
        gaps = [0, 4, 2036, 2040, 2044, 4088, 4092, 70000]
        for gap in gaps:
            data = self.good(f"la a0, x\n.zero {gap}\nx: la a1, x\n la a2, start\n.zero {gap}\nstart:")
            for at, target in ((0, 8 + gap), (8 + gap, 8 + gap), (16 + gap, 24 + 2 * gap)):
                high, low = (int.from_bytes(data[at + i:at + i + 4], "little") for i in (0, 4))
                high &= 0xfffff000
                value = at + high - (high >> 31 << 32) + (low >> 20) - (low >> 31 << 12)
                self.assertEqual(value, target)

    def test_far_jumps(self):
        """跳转能到达的最远距离可以用，再远 4 个字节就报错"""
        for name, back, ahead in (("beqz a0,", 4096, 4092), ("j", 0x100000, 0xffffc)):
            self.good(f"a: .zero {back}\n{name} a\n{name} b\n.zero {ahead - 4}\nb:")
            self.assertEqual(boot(PROGRAM, f"a: .zero {back + 4}\n{name} a"), (1, b"?2\n"))
            self.assertEqual(boot(PROGRAM, f"\n{name} b\n.zero {ahead}\nb:"), (1, b"?2\n"))

    def test_errors(self):
        """每种错误都报告行号，并且不输出任何成品"""
        bad = ["foo a0", "addx a0, a1, a2", "ad a0, a1, a2", "abcdefghi", "add a0, a1", "add a0, a1, a2, a3",
               "add a0 a1, a2", "add a0, a1, x9", "add a0, a1, 5", "add a0, a1, spx", "nop nop", "nop ,",
               "addi a0, a1, 2048", "addi a0, a1, -2049", "addi a0, a1, 0x1000000000000000", "addi a0, a1, b",
               "addi a0, a1, 12a", "addi a0, a1, 010", "addi a0, a1, 0x", "addi a0, a1, -", "addi a0, a1, 1+1",
               "slli a0, a0, 64", "slli a0, a0, -1", "slliw a0, a0, 32", "lui a0, 0x100000", "lui a0, -1",
               "csrr a0, 4096", "csrrwi a0, 0, 32", "ld a0, 2048(a1)", "ld a0, (a1)", "ld a0, 0 a1", "ld a0, 0(a1",
               "sd a0, -2049(a1)", "j nowhere", "la a0, nowhere", "j", "li a0, 0x80000000", "li a0, -2147483649",
               ".byte 256", ".byte -129", ".byte", ".byte 1,", ".word 0x100000000", ".word -2147483649",
               ".dword 0x10000000000000000", '.ascii "abc', ".ascii abc", '.ascii "\\q"', "li a0, 'ab'", "li a0, '",
               ".zero -1", ".zero 0x1000000", ".balign 3, 0", ".balign 0, 0", ".balign 8", ".balign 8, 1",
               ".balign 8192, 0", ".byte 1\nnop", ".byte 1\nx: .byte 1, 2, 3\nj x", "x:\nx:", "1:", ":", "a b:", "@"]
        with ThreadPoolExecutor(4) as pool:
            for text, result in zip(bad, pool.map(lambda text: boot(PROGRAM, f"\nnop\n{text}"), bad)):
                with self.subTest(text):
                    self.assertEqual(result, (1, f"?{3 + text.count(chr(10))}\n".encode()))

    def test_too_big(self):
        """成品超过 16 MiB 时报错，而不是覆盖自己的输入"""
        self.assertEqual(boot(PROGRAM, "nop\n.zero 0x7fffff\n.zero 0x7fffff\nnop"), (1, b"?3\n"))

    def test_no_silent_truncation(self):
        """随机抽取的数字，要么原样写进成品，要么报错"""
        rng = random.Random(2)
        for size, name in ((1, ".byte"), (4, ".word"), (8, ".dword")):
            values = [rng.randint(-(1 << 8 * size - 1), (1 << 8 * size) - 1) for _ in range(500)]
            want = b"".join((v % (1 << 8 * size)).to_bytes(size, "little") for v in values)
            self.assertEqual(self.good(f"{name} " + ",".join(
                hex(v) if v > 1 << 60 else str(v) for v in values)), want)


@unittest.skipUnless(GNU, "没有安装 RISC-V 版的 GNU binutils")
class CompareWithGnu(unittest.TestCase):
    def same(self, source):
        source += "\n    .balign 4, 0\n"         # GNU 总会把结尾补齐到 4 的倍数，这里让两边都补
        ours, theirs = to_bytes(build(PROGRAM, source)), gnu(source)
        if ours != theirs:
            at = next((i for i, (a, b) in enumerate(zip(ours, theirs)) if a != b), min(len(ours), len(theirs))) // 4 * 4
            self.fail(f"第 {at} 个字节开始不同：{ours[at:at + 8].hex(' ')}，GNU 是 {theirs[at:at + 8].hex(' ')}")

    def test_every_instruction(self):
        """每条指令的多种写法，都和 GNU 汇编器的结果相同"""
        rng = random.Random(40000)
        for name, form in INSTRUCTIONS.items():
            with self.subTest(name):
                lines = list(examples(rng, name, form, 25 if form else 1))
                self.same("\n".join(["near:", *lines[:12], "here:", *lines[12:], "ahead:", ""]))

    def test_li(self):
        """li 的各种大小，都和 GNU 汇编器的结果相同"""
        rng = random.Random(7)
        edge = [0, 1, -1, 2047, 2048, 2049, -2048, -2049, 4095, 4096, 0x7ffff7ff, 0x7ffff800, 0x7fffffff, -0x80000000]
        values = edge + [rng.randint(-1 << 31, (1 << 31) - 1) for _ in range(300)]
        self.same("".join(f"    li {rng.choice(REGISTERS[1:])}, {v}\n" for v in values))

    def test_whole_programs(self):
        """完整的程序也和 GNU 汇编器的结果相同"""
        self.same(SOURCE)
        self.same((HERE / "hello.s").read_text(encoding="utf-8"))
        self.same(".byte 'a', '\\n', '#', ' ', '\\\\', '\\'', '\"', -1\n"
                  '.ascii "x\\n\\t\\"\\\\ # ; y"\n.balign 8, 0\n.dword -5, 0xffffffffffffffff\n')


@unittest.skipIf(OWN, "测试的是你自己的实现")
class Source(unittest.TestCase):
    def test_annotations(self):
        """把 asm.hex1 的注释当作源码来汇编，结果和旁边的字节相同"""
        lines = []
        for line in (SRC / "asm.hex1").read_text(encoding="utf-8").splitlines():
            if line.startswith("#"):
                continue
            code, _, comment = line.partition("# ")
            if code.startswith(":"):
                lines.append(code[1:].strip() + ":")
            elif code.strip() and comment != "（同上）":
                # 一段文字占好几行，注释只写在第一行
                self.assertTrue(comment or lines[-1].startswith(".ascii"), f"缺少注释：{line}")
                if comment:
                    lines.append(comment)
        self.assertEqual(build(PROGRAM, "\n".join(lines)), PROGRAM)

    def test_table(self):
        """指令表和测试覆盖的指令完全一致"""
        table = re.findall(r'\.ascii "(.{8})(.{4})"\n', SOURCE[SOURCE.index("\ntable:"):])
        special = {"la", "li", ".byte", ".word", ".dword", ".ascii", ".zero", ".balign"}
        self.assertEqual({n.strip(): f.strip() for n, f in table if n.strip() not in special}, INSTRUCTIONS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
