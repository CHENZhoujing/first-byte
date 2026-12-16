#!/usr/bin/env python3
"""标签汇编的验收测试。需要 Python 3.11+ 和 qemu-system-riscv64。

  python3 tests/run.py             测试仓库里的实现
  python3 tests/run.py 我的.hex0   测试你自己造的实现（只测行为，不看源文件）
"""
import pathlib
import random
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools"))
import listing
from chain import boot, to_bytes

SOURCE = HERE.parent / "src/rv64-qemu-virt/label-hex.hex0"
OWN = pathlib.Path(sys.argv.pop(1)) if sys.argv[1:] and pathlib.Path(sys.argv[1]).is_file() else None
PROGRAM = (OWN or SOURCE).read_bytes()

JAL, BEQ = "6f 00 00 00 ", "63 00 00 00 "
AUIPC, ADDI, LOAD, JALR = "17 05 00 00 ", "13 05 05 00 ", "03 35 05 00 ", "e7 00 05 00 "


def branch_distance(word):
    """从 B 格式的指令里取出距离。"""
    value = (word >> 31 & 1) << 12 | (word >> 7 & 1) << 11 | (word >> 25 & 63) << 5 | (word >> 8 & 15) << 1
    return value - (value >> 12 << 13)


def jump_distance(word):
    """从 J 格式的指令里取出距离。"""
    value = (word >> 31 & 1) << 20 | (word >> 12 & 255) << 12 | (word >> 20 & 1) << 11 | (word >> 21 & 1023) << 1
    return value - (value >> 20 << 21)


def signed(value, bits):
    return value - (value >> (bits - 1) << bits)


# 能跳到的距离：每一位各一种，再加上最远的
DISTANCES = [1 << bit for bit in range(7, 20)] + [0xffffc]


def far_jumps():
    """开头放一排 jal，各自跳到 DISTANCES 里的一种距离；结尾再放一条，往回正好跳 1 MiB。"""
    count = len(DISTANCES)
    text = [f"{JAL}~t{i}" for i in range(count)]
    text[-1] = f":s {text[-1]}"
    at = 4 * count
    for mark, i in sorted((4 * i + d, i) for i, d in enumerate(DISTANCES)):
        text.append(f"{'00' * (mark - at)} :t{i}")
        at = mark
    text.append(f"{'00' * (4 * (count - 1) + 0x100000 - at)} {JAL}~s")
    return "\n".join(text)


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 这几项各要送入 200 万个字符，放在后台和别的测试同时进行
        pool = ThreadPoolExecutor(3)
        run = lambda text: pool.submit(boot, PROGRAM, text, timeout=600)
        cls.far = run(far_jumps())
        cls.too_far_back = run(":a " + "00" * 0x100004 + f"\n{JAL}~a")
        cls.too_far_ahead = run(f"{JAL}~a " + "00" * 0xffffc + " :a")
        pool.shutdown(wait=False)

    def good(self, text):
        code, out = boot(PROGRAM, text, timeout=300)
        self.assertEqual(code, 0, out)
        return to_bytes(out)

    def bad(self, text, line):
        self.assertEqual(boot(PROGRAM, text), (1, f"?{line}\n".encode()))

    def words(self, text):
        data = self.good(text)
        return [int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4)]

    def test_itself(self):
        """处理自己的带标签版本，得到的结果和手算距离的版本相同"""
        want = to_bytes(SOURCE.read_text(encoding="utf-8"))
        self.assertEqual(self.good((HERE / "self.hex1").read_bytes()), want)

    def test_plain(self):
        """没有标签的输入原样通过，包括注释、空白、大小写和拆开的数字"""
        want = random.Random(1).randbytes(5000)
        self.assertEqual(self.good(want.hex(" ")), want)
        self.assertEqual(self.good("# 注释 00\n0\t1;zz\r\n A b # 最后没有换行"), b"\x01\xab")

    def test_output_format(self):
        """输出是小写十六进制，每行 32 个字节，以换行结尾"""
        code, out = boot(PROGRAM, "AB" * 33)
        self.assertEqual((code, out), (0, b"ab" * 32 + b"\nab\n"))

    def test_empty(self):
        """空输入得到空输出"""
        self.assertEqual(self.good(""), b"")

    def test_branch(self):
        """条件跳转：向前、向后、原地，以及能跳到的最远距离"""
        self.assertEqual([branch_distance(w) for w in self.words(f":a {BEQ}~b {BEQ}~a {BEQ}~c :c {BEQ}~c :b")],
                         [16, -4, 4, 0])
        self.assertEqual(branch_distance(self.words(":a " + "00" * 4096 + BEQ + "~a")[-1]), -4096)
        self.assertEqual(branch_distance(self.words(BEQ + "~a" + " 00" * 4088 + ":a")[0]), 4092)

    def test_branch_every_distance(self):
        """条件跳转的每一种距离都正确"""
        n = 1023
        words = self.words("".join(f"{BEQ}~m\n" for _ in range(n)) + f":m {BEQ}~m\n" + f"{BEQ}~m\n" * n)
        self.assertEqual([branch_distance(w) for w in words], [4 * (n - i) for i in range(2 * n + 1)])
        self.assertEqual({w & 0x01fff07f for w in words}, {0x63})

    def test_jump(self):
        """jal：向前和向后"""
        self.assertEqual([jump_distance(w) for w in self.words(f":a {JAL}~b {JAL}~a :b")], [8, -4])
    def test_jump_far(self):
        """jal：距离里的每一位，以及能跳到的最远距离"""
        code, out = self.far.result()
        self.assertEqual(code, 0, out[:100])
        data = to_bytes(out)
        words = [int.from_bytes(data[i:][:4], "little") for i in (*range(0, 4 * len(DISTANCES), 4), -4)]
        self.assertEqual([jump_distance(w) for w in words], DISTANCES + [-0x100000])
        self.assertEqual({w & 0xfff for w in words}, {0x6f})

    def test_jump_too_far(self):
        """jal 的目标超出 ±1 MiB 时报错"""
        self.assertEqual(self.too_far_back.result(), (1, b"?2\n"))
        self.assertEqual(self.too_far_ahead.result(), (1, b"?1\n"))

    def test_address(self):
        """auipc 加 addi、读内存或 jalr，合起来正好是标签的位置"""
        for gap in (0, 4, 2036, 2040, 2044, 4096, 70000):
            for low in (ADDI, LOAD, JALR):
                with self.subTest(gap=gap, low=low):
                    words = self.words(f"{AUIPC}~a {low}~a {'00' * gap} :a 00000000 {AUIPC}~a {low}~a")
                    for at in (0, 8 + gap + 4):
                        high, rest = words[at // 4], words[at // 4 + 1]
                        target = at + signed(high & 0xfffff000, 32) + signed(rest >> 20, 12)
                        self.assertEqual(target, 8 + gap)
                        self.assertEqual((high & 0xfff, rest & 0xfffff),
                                         tuple(int.from_bytes(bytes.fromhex(x), "little") for x in (AUIPC, low)))

    def test_names(self):
        """名字可以是任何非空白字符，长短和前缀都能区分"""
        self.assertEqual([jump_distance(w) for w in
                          self.words(f":a 00000000 :ab 00000000 :循环#1 {JAL}~a {JAL}~ab {JAL}~循环#1")],
                         [0, 0, -8, -8, -8])

    def test_many_labels(self):
        """几千个标签也没问题"""
        text = "".join(f":L{i} {JAL}~L{(i * 7) % 3000}\n" for i in range(3000))
        self.assertEqual([jump_distance(w) for w in self.words(text)],
                         [4 * ((i * 7) % 3000 - i) for i in range(3000)])

    def test_errors(self):
        """每种错误都报告行号，并且不输出任何成品"""
        cases = [
            ("不认识的字符", "00\n\nxy", 3),
            ("半个字节", "00 0\n", 2),
            ("标签夹在半个字节中间", "0:a 0", 1),
            ("引用夹在半个字节中间", f":a {JAL}\n0~a 0", 2),
            ("没有名字的标签", "\n: a", 2),
            ("没有名字的引用", f"{JAL}~\n", 1),
            ("重复定义", ":a\n00\n:a", 3),
            ("没有定义", f"{JAL}~a\n", 1),
            ("前面没有指令", ":a ~a", 1),
            ("前面不足一条指令", ":a 00 00 ~a", 1),
            ("指令没有对齐", f":a 00 {JAL}~a", 1),
            ("jal 的目标没有对齐", f"{JAL}~a 00 :a", 1),
            ("条件跳转的目标没有对齐", f"{BEQ}~a 00 00 :a", 1),
            ("不能用标签的指令", ":a\n33 00 00 00 ~a", 2),
            ("条件跳转太远，向后", ":a" + " 00" * 4100 + f"\n{BEQ}~a", 2),
            ("条件跳转太远，向前", f"{BEQ}~a" + " 00" * 4092 + " :a", 1),
            ("addi 前面不是 auipc", f":a {ADDI}{ADDI}~a", 1),
            ("addi 前面什么都没有", f":a {ADDI}~a", 1),
        ]
        with ThreadPoolExecutor(4) as pool:
            results = pool.map(lambda case: boot(PROGRAM, case[1], timeout=300), cases)
            for (name, _, line), result in zip(cases, results):
                with self.subTest(name):
                    self.assertEqual(result, (1, f"?{line}\n".encode()))

    def test_error_line_number(self):
        """行号有很多位时也正确"""
        self.bad("# 注释\n" * 12344 + "?", 12345)


@unittest.skipIf(OWN, "测试的是你自己的实现")
class Source(unittest.TestCase):
    def test_annotations(self):
        """源文件的每个字节都有注释，指令和 QEMU 反汇编的结果一致"""
        listing.check(self, SOURCE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
