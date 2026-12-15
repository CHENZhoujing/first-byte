#!/usr/bin/env python3
"""种子加载器的验收测试。需要 Python 3.11+ 和 qemu-system-riscv64。

  python3 tests/run.py            测试仓库里的种子
  python3 tests/run.py 我的.bin   测试你自己造的种子（只测行为，不看源文件）
"""
import json
import os
import pathlib
import random
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent / "src" / "rv64-qemu-virt"
SEED_HEX = SRC / "seed.hex0"
SEED_BIN = SRC / "seed.bin"
HELLO_HEX = HERE / "hello.hex0"

OWN_SEED = pathlib.Path(sys.argv.pop(1)).resolve() if sys.argv[1:] and not sys.argv[1].startswith("-") else None
SEED = OWN_SEED or SEED_BIN

BASE = 0x80000000           # QEMU 从这里开始执行
STEP = 0x100000             # 加载地址 = 加载器起始地址 + 1 MiB
EOT = b"\x04"
SPIN = "6f 00 00 00 "       # 原地循环的程序，方便检查加载完的状态
HELLO_TEXT = b"hello, first byte\n"
TIMEOUT = 20


def hex0(text):
    """独立实现的转换：去掉注释和空白，再转成字节。"""
    return bytes.fromhex(re.sub(r"[#;][^\r\n]*", " ", text))


class Machine:
    """一台运行种子的 QEMU 虚拟机。"""

    def __init__(self, *extra, kernel=SEED):
        self.dir = tempfile.TemporaryDirectory(prefix="fb")
        path = os.path.join(self.dir.name, "q")
        self.proc = subprocess.Popen(
            ["qemu-system-riscv64", "-machine", "virt", "-bios", "none", "-kernel", str(kernel),
             "-display", "none", "-monitor", "none", "-serial", "stdio",
             "-qmp", f"unix:{path},server=on,wait=off", *extra],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.out = b""
        self.cond = threading.Condition()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        self.qmp = self._connect(path)
        self.qmp.readline()
        self.command("qmp_capabilities")

    def _connect(self, path):
        end = time.time() + TIMEOUT
        while True:
            s = socket.socket(socket.AF_UNIX)
            try:
                s.connect(path)
                with s:     # makefile 会保持连接，直到它自己关闭
                    return s.makefile("rw")
            except OSError:
                s.close()
                if time.time() > end or self.proc.poll() is not None:
                    raise RuntimeError(f"QEMU 没有启动：{self.out!r}")
                time.sleep(0.02)

    def _read(self):
        while chunk := os.read(self.proc.stdout.fileno(), 4096):
            with self.cond:
                self.out += chunk
                self.cond.notify_all()

    def command(self, name, **args):
        self.qmp.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        self.qmp.flush()
        while True:
            reply = json.loads(self.qmp.readline())
            if "error" in reply:
                raise RuntimeError(reply["error"])
            if "return" in reply:
                return reply["return"]

    def monitor(self, line):
        return self.command("human-monitor-command", **{"command-line": line}).replace("\r", "")

    def send(self, data):
        self.proc.stdin.write(data.encode() if isinstance(data, str) else data)
        self.proc.stdin.flush()

    def expect(self, want):
        """等到输出的长度足够，然后要求它和 want 完全一致。"""
        with self.cond:
            self.cond.wait_for(lambda: len(self.out) >= len(want), TIMEOUT)
            got = self.out
        if got != want:
            raise AssertionError(f"串口输出应为 {want!r}，实际为 {got!r}")

    def registers(self, cpu=0):
        text = self.monitor("info registers -a").split("CPU#")[cpu + 1]
        regs = {k: int(v, 16) for k, v in re.findall(r"x\d+/(\w+)\s+([0-9a-f]{16})", text)}
        regs["pc"] = int(re.search(r"\bpc\s+([0-9a-f]+)", text)[1], 16)
        return regs

    def wait_pc(self, pc):
        end = time.time() + TIMEOUT
        while (now := self.registers()["pc"]) != pc:
            if time.time() > end:
                raise AssertionError(f"程序没有运行：pc 应为 {pc:#x}，实际为 {now:#x}，输出为 {self.out!r}")
            time.sleep(0.02)

    def memory(self, addr, size):
        path = os.path.join(self.dir.name, "mem")
        self.command("pmemsave", val=addr, size=size, filename=path)
        return pathlib.Path(path).read_bytes()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.qmp.close()
        self.proc.kill()
        self.proc.wait()
        self.reader.join()
        self.proc.stdin.close()
        self.proc.stdout.close()
        self.dir.cleanup()


class Behaviour(unittest.TestCase):
    """只检查规格。换一种实现也应该全部通过。"""

    def load(self, text, want):
        """送入 text，要求程序开始运行，并且内存里的内容是 want。"""
        with Machine() as m:
            m.expect(b">")
            m.send(text)
            m.send(EOT)
            m.wait_pc(BASE + STEP)
            self.assertEqual(m.memory(BASE + STEP, len(want)), want)
            m.expect(b">")

    def test_size(self):
        """种子不超过 512 字节"""
        self.assertLessEqual(SEED.stat().st_size, 512)

    def test_hello(self):
        """送入 hello 程序，看到预期输出，然后正常关机"""
        with Machine() as m:
            m.expect(b">")
            m.send(HELLO_HEX.read_bytes() + EOT)
            self.assertEqual(m.proc.wait(TIMEOUT), 0)
            m.reader.join(TIMEOUT)
            m.expect(b">" + HELLO_TEXT)

    def test_loads_itself(self):
        """把种子的源文件送给种子，得到一模一样的种子，而且新种子还能继续加载"""
        source, want = SEED_HEX.read_bytes(), SEED_BIN.read_bytes()
        if OWN_SEED:
            want = SEED.read_bytes()
            source = want.hex(" ").encode()
        with Machine() as m:
            for generation in range(1, 4):
                m.expect(b">" * generation)
                m.send(source + EOT)
                m.expect(b">" * (generation + 1))
                self.assertEqual(m.memory(BASE + STEP * generation, len(want)), want)
            m.send(HELLO_HEX.read_bytes() + EOT)
            self.assertEqual(m.proc.wait(TIMEOUT), 0)
            m.reader.join(TIMEOUT)
            m.expect(b">>>>" + HELLO_TEXT)

    def test_any_aligned_address(self):
        """放在别的 4 字节对齐地址也能工作"""
        nop = "13 00 00 00 "
        with Machine() as m:
            m.expect(b">")
            m.send((nop + SEED.read_bytes().hex()).encode() + EOT)
            m.expect(b">>")
            m.send(SPIN.encode() + EOT)
            m.wait_pc(BASE + STEP + 4 + STEP)

    def test_digits(self):
        """大小写数字都认识，高位在前"""
        self.load(SPIN + "01 23 45 67 89 ab cd ef AB CD EF aB Cd",
                  bytes.fromhex("6f0000000123456789abcdefabcdefabcd"))

    def test_whitespace(self):
        """0x00–0x20 除 EOT 外都忽略，数字之间也可以有"""
        blanks = bytes(b for b in range(0x21) if b != 4)
        self.load(b"6" + blanks + b"f" + blanks + b"000000" + blanks + b"5a", bytes.fromhex("6f0000005a"))

    def test_comments(self):
        """两种注释、两种换行、中文、夹在数字中间、注释里的特殊字符"""
        self.load("# 注释 00\n6f; zz # 11\r00 0# 22 ; 33\r\n0 00;\n#\n5a", bytes.fromhex("6f0000005a"))

    def test_comment_any_byte(self):
        """注释里可以有换行和 EOT 之外的任何字节"""
        junk = bytes(b for b in range(256) if b not in (4, 10, 13))
        self.load(b"#" + junk + b"\n" + SPIN.encode(), bytes.fromhex("6f000000"))

    def test_end_inside_comment(self):
        """注释里的 EOT 也能结束输入"""
        self.load(SPIN + "# 没有换行", bytes.fromhex("6f000000"))

    def test_large_program(self):
        """连续送入 64 KiB 随机内容，一个字节都不错"""
        want = bytes.fromhex(SPIN) + random.Random(40000).randbytes(65536)
        self.load(want.hex(), want)

    def test_every_illegal_byte(self):
        """每一个不认识的字节都会报错"""
        legal = set(b"0123456789abcdefABCDEF#;") | set(range(0x21))
        illegal = [b for b in range(256) if b not in legal]
        self.assertEqual(len(illegal), 256 - 24 - 33)
        with Machine() as m:
            want = b">"
            for b in illegal:
                # 送两次：如果它被误当成数字，个数是偶数，就不会碰巧因为奇数而报错
                m.send(SPIN.encode() + bytes([b, b]) + EOT)
                want += b"?>"
                m.expect(want)

    def test_recovers_after_error(self):
        """出错后丢弃到 EOT 为止的输入，作废已读内容，然后可以重新发送"""
        with Machine() as m:
            m.expect(b">")
            m.send(b"11 22 33 xyz " + HELLO_HEX.read_bytes() + EOT)
            m.expect(b">?>")
            m.send(SPIN.encode() + b"5a" + EOT)
            m.wait_pc(BASE + STEP)
            self.assertEqual(m.memory(BASE + STEP, 5), bytes.fromhex("6f0000005a"))

    def test_odd_digits(self):
        """数字个数是奇数时报错，多出的那个数字不会留到下一次"""
        with Machine() as m:
            m.send(SPIN.encode() + b"5" + EOT)
            m.expect(b">?>")
            m.send(SPIN.encode() + b"5a" + EOT)
            m.wait_pc(BASE + STEP)
            self.assertEqual(m.memory(BASE + STEP, 5), bytes.fromhex("6f0000005a"))

    def test_empty(self):
        """没有任何字节时报错"""
        with Machine() as m:
            m.send(EOT)
            m.expect(b">?>")
            m.send(" \n# 只有注释\n".encode() + EOT)
            m.expect(b">?>?>")

    def test_registers(self):
        """a0 和 a1 原样交给被加载的程序，并且仍在 M 模式"""
        with Machine() as m:
            m.expect(b">")
            before = m.registers()
            self.assertEqual(m.memory(before["a1"], 4), bytes.fromhex("d00dfeed"), "a1 应指向设备树")
            m.send(SPIN.encode() + EOT)
            m.wait_pc(BASE + STEP)
            after = m.registers()
            self.assertEqual((after["a0"], after["a1"]), (0, before["a1"]))
            self.assertRegex(m.monitor("info registers"), r"priv\s+M\b")

    def test_other_cores_sleep(self):
        """多核时只有 0 号核心工作，其他核心留在种子里休眠"""
        with Machine("-smp", "4") as m:
            m.expect(b">")
            m.send(SPIN.encode() + EOT)
            m.wait_pc(BASE + STEP)
            m.expect(b">")
            for cpu in (1, 2, 3):
                self.assertIn(m.registers(cpu)["pc"], range(BASE, BASE + SEED.stat().st_size))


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
        with Machine("-S", kernel=image.name) as m:
            text = m.monitor(f"x /{len(code) // 4}i {BASE:#x}")
    result = {}
    for line in text.splitlines():
        fields, _, target = line.partition("#")
        address, _, name, *rest = fields.split()
        offset = int(address.rstrip(":"), 16) - BASE
        operands = [operand(x) for x in rest[0].split(",")] if rest else []
        if target and name != "auipc":
            operands[-1] = int(target, 16) - BASE
        result[offset] = ALIASES[name](*operands) if name in ALIASES else (name, *operands)
    return result


@unittest.skipIf(OWN_SEED, "测试的是你自己的种子")
class Source(unittest.TestCase):
    """检查仓库里的源文件。"""

    def test_source_matches_binary(self):
        """源文件去掉注释、转成字节后，和种子二进制完全一致"""
        self.assertEqual(hex0(SEED_HEX.read_text()), SEED_BIN.read_bytes())

    def test_seed_annotations(self):
        """种子的每个字节都有注释，指令和 QEMU 反汇编的结果一致"""
        self.check_annotations(SEED_HEX)

    def test_hello_annotations(self):
        """hello 的每个字节都有注释，指令和 QEMU 反汇编的结果一致"""
        self.check_annotations(HELLO_HEX)

    def check_annotations(self, path):
        code = hex0(path.read_text())
        listing = disassemble(code)
        offset = 0
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if not line or line.startswith("#"):
                continue
            where = f"{path.name} 第 {number} 行"
            match = LINE.fullmatch(line)
            self.assertTrue(match, f"{where} 缺少注释或格式不对：{line}")
            self.assertEqual(int(match["address"], 16), offset, f"{where} 的地址不对")
            self.assertTrue(match["note"], f"{where} 没有说明")
            data = bytes.fromhex(match["data"])
            if match["name"] == ".byte":
                shown = match["note"].strip("「」").replace("\\n", "\n").replace("\\0", "\0")
                self.assertEqual(shown.encode(), data, f"{where} 的文字和字节不符")
            else:
                operands = match["operands"].split(", ") if match["operands"] else []
                self.assertEqual((match["name"], *map(operand, operands)), listing[offset],
                                 f"{where} 的注释和指令不符")
            offset += len(data)
        self.assertEqual(offset, len(code), "有字节没有注释")


if __name__ == "__main__":
    unittest.main(verbosity=2)
