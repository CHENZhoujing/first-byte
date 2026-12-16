#!/usr/bin/env python3
"""小语言的验收测试。需要 Python 3.11+ 和 qemu-system-riscv64。

  python3 tests/run.py             测试仓库里的编译器
  python3 tests/run.py 我的.hex0   测试你自己造的编译器（只测行为，不看源文件）

电脑上有普通的 C 编译器（cc）时，还会用它编译同样的源码，对比结果；没有就跳过这部分。
"""
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools"))
from chain import ROOT, boot, build

SRC = HERE.parent / "src/rv64-qemu-virt"
START = (SRC / "start.s").read_bytes()
COMPILER_SOURCE = (SRC / "cc.c").read_bytes()
OWN = pathlib.Path(sys.argv.pop(1)) if sys.argv[1:] and pathlib.Path(sys.argv[1]).is_file() else None
HOST = shutil.which("cc")

# 从种子开始，依次造出标签汇编、汇编器、第一份编译器，再让编译器编译自己
ASSEMBLER = build((ROOT / "templates/label-hex/src/rv64-qemu-virt/label-hex.hex0").read_bytes(),
                  (ROOT / "templates/assembler/src/rv64-qemu-virt/asm.hex1").read_bytes())


def assemble(text):
    return build(ASSEMBLER, START + text)


if OWN:
    COMPILER = OWN.read_bytes()
else:
    FIRST = build(assemble((SRC / "cc0.s").read_bytes()), COMPILER_SOURCE)     # 第一代，由 cc0.s 编译
    SECOND = build(assemble(FIRST), COMPILER_SOURCE)                           # 第二代，由第一代编译
    COMPILER = assemble(SECOND)

PROTOTYPES = "long read_char(); void write_char(long c); void *alloc(long size); void stop(long code);\n"
PRINT = PROTOTYPES + """void number(long n) {
    if (n < 0) { write_char('-'); if (n <= -10) number(-(n / 10)); write_char('0' - n % 10); return; }
    if (n >= 10) number(n / 10);
    write_char('0' + n % 10);
}
void show(long n) { number(n); write_char('\\n'); }
"""


def run(source, text=b""):
    """用小语言编译并运行，返回 (退出码, 输出)。"""
    return boot(assemble(build(COMPILER, source)), text)


def host_build(source, folder):
    """用普通的 C 编译器编译，返回可执行文件的路径。"""
    folder = pathlib.Path(folder)
    (folder / "x.c").write_bytes(source.encode() if isinstance(source, str) else source)
    subprocess.run([HOST, "-std=c17", "-funsigned-char", "-fwrapv", "-w", "-Werror=int-conversion",
                    "-Werror=incompatible-pointer-types", "-Dmain=program_main", "-o", folder / "x",
                    folder / "x.c", HERE / "host.c"], check=True)
    return folder / "x"


def host_run(source, text=b""):
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run([host_build(source, folder)], input=text, stdout=subprocess.PIPE, timeout=60)
        return done.returncode, done.stdout


@unittest.skipIf(OWN, "测试的是你自己的编译器")
class Bootstrap(unittest.TestCase):
    def test_fixed_point(self):
        """第二代和第三代编译器逐字节相同"""
        self.assertEqual(build(COMPILER, COMPILER_SOURCE), SECOND)

    @unittest.skipUnless(HOST, "没有普通的 C 编译器")
    def test_same_as_host(self):
        """用普通的 C 编译器编译 cc.c，它的输出和自举得到的编译器一字不差"""
        self.assertEqual(host_run(COMPILER_SOURCE, COMPILER_SOURCE), (0, SECOND))


class Language(unittest.TestCase):
    def test_queens(self):
        """八皇后"""
        code, out = run((HERE / "queens.c").read_bytes())
        self.assertEqual(code, 0)
        self.assertEqual(out.decode().splitlines()[0], "Q . . . . . . . ")
        self.assertEqual(out.decode().splitlines()[-1], "92")

    def test_features(self):
        """每一种写法的结果都和 features.out 相同"""
        code, out = run((HERE / "features.c").read_bytes(), b"hello")
        self.assertEqual(code, 3)
        self.assertEqual(out.decode(), (HERE / "features.out").read_text(encoding="utf-8"))

    @unittest.skipUnless(HOST, "没有普通的 C 编译器")
    def test_features_on_host(self):
        """features.out 和普通 C 编译器的结果相同"""
        self.assertEqual(host_run((HERE / "features.c").read_bytes(), b"hello"),
                         (3, (HERE / "features.out").read_bytes()))

    def test_random_expressions(self):
        """随机生成的算式，结果和 Python 算出来的相同"""
        rng = random.Random(40000)
        wrap = lambda n: (n + (1 << 63)) % (1 << 64) - (1 << 63)
        names = {"a": 5, "b": -3, "c": 0, "d": 1 << 40, "e": -(1 << 62) - 12345}

        def make(depth):
            """返回 (算式, 数值)。"""
            if depth == 0 or rng.random() < 0.15:
                if rng.random() < 0.5:
                    name = rng.choice(list(names))
                    return name, names[name]
                n = rng.choice([0, 1, 2, 7, 255, 4096, 2147483647, 2147483648, rng.randrange(1 << 62)])
                return f"{hex(n)}L", n
            kind = rng.random()
            x, p = make(depth - 1)
            if kind < 0.15:
                op = rng.choice("-~!")
                return f"({op}{x})", wrap({"-": -p, "~": ~p, "!": int(p == 0)}[op])
            y, q = make(depth - 1)
            op = rng.choice(["+", "-", "*", "/", "%", "&", "|", "^", "<<", ">>", "<", ">", "<=", ">=", "==", "!=", "&&", "||"])
            if op in "/%" and q in (0, -1):
                y, q = "7L", 7
            if op in ("<<", ">>"):
                q = rng.randrange(63)
                y = f"{q}L"
            quotient = lambda: abs(p) // abs(q) * (1 if (p < 0) == (q < 0) else -1)
            value = {"+": lambda: p + q, "-": lambda: p - q, "*": lambda: p * q, "/": quotient,
                     "%": lambda: p - q * quotient(), "&": lambda: p & q, "|": lambda: p | q, "^": lambda: p ^ q,
                     "<<": lambda: p << q, ">>": lambda: p >> q, "<": lambda: p < q, ">": lambda: p > q,
                     "<=": lambda: p <= q, ">=": lambda: p >= q, "==": lambda: p == q, "!=": lambda: p != q,
                     "&&": lambda: p != 0 and q != 0, "||": lambda: p != 0 or q != 0}[op]()
            return f"({x} {op} {y})", wrap(int(value))

        cases = [make(rng.randint(1, 5)) for _ in range(400)]
        variables = "".join(f"    long {name} = {value};\n" for name, value in names.items())
        functions = "".join(f"void f{i}() {{\n{variables}" + "".join(f"    show({x});\n" for x, _ in cases[i:i + 50])
                            + "}\n" for i in range(0, 400, 50))
        calls = "".join(f" f{i}();" for i in range(0, 400, 50))
        code, out = run(f"{PRINT}{functions}long main() {{{calls} return 0; }}")
        self.assertEqual(code, 0)
        for (text, want), got in zip(cases, out.split(), strict=True):
            self.assertEqual(int(got), want, text)

    def test_long_bodies(self):
        """if 和循环里的代码超过 4 KiB 时，跳转仍然正确"""
        lines = "    n = n + 1;\n" * 500
        code, out = run(f"{PRINT}long main() {{ long n = 0; long i = 0;\n while (i < 3) {{ i = i + 1;\n if (i != 2) {{\n{lines}"
                        f"}} else {{\n{lines}{lines}}} }}\n show(n); return 0; }}")
        self.assertEqual((code, out), (0, b"2000\n"))

    def test_comments_and_blanks(self):
        """注释和空白可以出现在任何符号之间"""
        code, out = run(PRINT + "/* 一 * 二 / 三\n*/long/**/main(/***/)//\r\n{\tshow/* */(1/*/ 2 /*/+/**/2);//{\nreturn 0;}// 没有换行")
        self.assertEqual((code, out), (0, b"3\n"))

    def test_assembly_functions(self):
        """声明过的函数可以由汇编实现"""
        text = build(COMPILER, PRINT + "long twice(long n); long main() { show(twice(21)); return 0; }")
        self.assertEqual(boot(assemble(text + b"twice:\n\tadd a0, a0, a0\n\tret\n")), (0, b"42\n"))

    def test_errors(self):
        """每种错误都报告行号和原因，并且不输出任何汇编"""
        inside = ["x = 1;", "1 = 2;", "long a; long a;", "return;;}", "break;", "continue;", "if 1 ;", "if (1 ;", "while (1 {",
                  "for (;;", "for (long i = 0; i < 1) ;", "if (1) long a;", "else ;", "long a = 1", "long;", "void v;", "long a[0];",
                  "long a[n];", "long a[2] = 1;", "long a[2]; a = 0;", "long if;", "f(1, 2);", "f();", "f(1,);", "f 1;", "f;", "long f2; f2(1);",
                  "g(1);", "v() + 1;", "long a = v();", "long *p = 5;", "long *p; p = n;", "long *p; char *q = p;", "long *p; n = p;",
                  "long *p; p = p + p;", "long *p; n = p * 2;", "long *p; n = 1 + p;", "long *p; char *q; n = p == q;", "long *p; n = p < 5;",
                  "n[0];", "*n;", "&1;", "&(n + 1);", "void *p; *p;", "void *p; p + 1;", "long *p; -p;", "long *p; ~p;", "f(&n);",
                  "n = 08;", "n = 0x;", "n = 0xfffffffffffffffff;", "n = 12ab;", "n = 'ab';", "n = '';", "n = 'a;", 'char *s = "abc;',
                  "n = '\\q';", "n = 1 +;", "n = (1;", "n + ;", "n = @;", "n = #1;", "n.x;", "n = 1 ? 2 : 3;", "n++;", "/* 没有结束", "{",
                  "(void)n;", "E = 1;", "&E;", "long a; a b;", "return 1 2;", "return v();", "\"a\" = 1;", "for ;;", "while 1 ;",
                  "f(1 2);", "n = (long n;", "long a[2;"]
        outside = ["long", "long x", "x;", "long x x;", "enum { A, A };", "enum { A = n };", "enum { A B };", "enum { A }", "void x;", "long x = 1 + 1;",
                   "long x[2] = 1;", "long *p = 5;", "long x; long x;", "long h(long a, long a) { }", "long h(void) { }", "long h(long) { }",
                   "long h(long a,) { }", "long h(long a, long b, long c, long d, long e, long i, long j, long k, long l);",
                   "long h() { } long h() { }", "long h(); char h();", "long h(); long h(long a);", "long h(long a); long h(char *a) { }",
                   "long h; long h();", "long h(); long h;", "void h() { return 1; }", "char *h() { return 1; }", "long h() { return; }",
                   "long h(long a) { long a; }", "long h() { ", "long h() }", "int x;", "long f(long a) { return 1; }", "\x01", "\0",
                   "enum X { A };", "enum {" + ",".join(f"A{i}" for i in range(10000)) + "};"]
        head = "enum { E };\nlong f(long a) { return a; } void v() { }\n"
        cases = [f"{head}long m(long n) {{\n{text}\n}}" for text in inside] + [f"{head}\n{text}" for text in outside]
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            for source, (code, out) in zip(cases, pool.map(lambda source: boot(COMPILER, source), cases)):
                with self.subTest(source[len(head):][:60]):
                    self.assertEqual(code, 1, out[:200])
                    # 有些错误要读到下一行才能发现
                    self.assertRegex(out.decode(), r"\A\?[45] .+\n\Z")


if __name__ == "__main__":
    unittest.main(verbosity=2)
