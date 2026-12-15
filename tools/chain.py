"""在 QEMU 里运行仓库造出来的程序。给各个模板的测试共用。

整条链只有一种运行方式：启动种子，从串口依次送入几段文本，每段以 EOT 结尾。
第一段是程序（十六进制文本），后面的是这个程序要读的输入。
"""
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEED = ROOT / "templates/seed-loader/src/rv64-qemu-virt/seed.bin"
EOT = b"\x04"


def boot(*texts, timeout=60):
    """启动虚拟机并送入 texts，返回 (退出码, 输出)。输出不含种子的提示符 '>'。"""
    data = b"".join((t.encode() if isinstance(t, str) else t) + EOT for t in texts)
    done = subprocess.run(
        ["qemu-system-riscv64", "-machine", "virt", "-bios", "none", "-kernel", str(SEED),
         "-display", "none", "-monitor", "none", "-serial", "stdio"],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if not done.stdout.startswith(b">"):
        raise RuntimeError(f"种子没有启动：{done.stdout!r} {done.stderr!r}")
    return done.returncode, done.stdout[1:]


def build(*texts, timeout=60):
    """和 boot 一样，但要求成功，只返回输出。"""
    code, out = boot(*texts, timeout=timeout)
    if code != 0:
        raise RuntimeError(f"退出码 {code}：{out[:200]!r}")
    return out


def to_bytes(text):
    """把十六进制文本转成字节，用来在宿主机上比较结果。"""
    text = text.decode() if isinstance(text, bytes) else text
    return bytes.fromhex(re.sub(r"[#;][^\r\n]*", " ", text))
