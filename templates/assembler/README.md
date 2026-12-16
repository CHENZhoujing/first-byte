# 汇编器

写 `addi t0, t0, 1`，而不是 `93 82 12 00`。

## 需求

有了 [标签汇编](../label-hex/README.md)，跳转距离不用手算了，但每条指令仍然要查表、拼二进制。写几千条指令的程序，例如编译器，需要能直接写指令的名字。

## 什么时候不该用

- 手边有 GNU 汇编器或 LLVM。它们支持宏、链接、调试信息和全部扩展，生产环境请用它们。
- 想写大程序。等小语言做好后用小语言写，汇编只留给必须控制每条指令的地方。

## 规格

### 运行方式

和 [标签汇编](../label-hex/README.md#运行方式) 相同：从串口读入源码直到 EOT，成功时输出成品的十六进制文本，退出码 0；失败时只输出 `?行号`，退出码 1。

语法是 GNU 汇编器的一个子集：**本汇编器接受的源码，GNU 汇编器也接受，而且得到的字节相同**（关闭压缩指令和链接时优化）。

### 一行的写法

```text
标签: 指令 操作数, 操作数    # 注释
```

每一部分都可以省略，一行最多一条指令。标签后面可以再接标签。

- **名字**：字母、数字、`_` 和 `.`，标签不能以数字开头。
- **寄存器**：只认 ABI 名字，`zero`、`ra`、`sp`、`gp`、`tp`、`t0`–`t6`、`s0`–`s11`、`a0`–`a7`。
- **数字**：十进制、`0x` 十六进制，前面可以有 `-`；或者用单引号括起来的一个字符，例如 `'a'`。十进制不能以 0 开头，因为 GNU 会当成八进制。
- **转义**：`\n`、`\t`、`\\`、`\'`、`\"`，用在字符和文字里。

### 指令

| 操作数 | 指令 |
|---|---|
| `rd, rs1, rs2` | `add` `sub` `sll` `slt` `sltu` `xor` `srl` `sra` `or` `and` `addw` `subw` `sllw` `srlw` `sraw` `mul` `mulh` `mulhsu` `mulhu` `div` `divu` `rem` `remu` `mulw` `divw` `divuw` `remw` `remuw` |
| `rd, rs1, 数字`，−2048 到 2047 | `addi` `slti` `sltiu` `xori` `ori` `andi` `addiw` |
| `rd, rs1, 位数`，0 到 63 | `slli` `srli` `srai` |
| `rd, rs1, 位数`，0 到 31 | `slliw` `srliw` `sraiw` |
| `rd, 数字`，0 到 0xfffff | `lui` `auipc` |
| `rd, 数字(rs1)` | `lb` `lh` `lw` `ld` `lbu` `lhu` `lwu` `jalr` |
| `rs2, 数字(rs1)` | `sb` `sh` `sw` `sd` |
| `rs1, rs2, 标签`，±4 KiB | `beq` `bne` `blt` `bge` `bltu` `bgeu` |
| `rd, 标签`，±1 MiB | `jal` |
| 没有 | `ecall` `ebreak` `mret` `sret` `wfi` `fence` `fence.i` |
| `rd, csr, rs1` | `csrrw` `csrrs` `csrrc` |
| `rd, csr, 数字`，0 到 31 | `csrrwi` `csrrsi` `csrrci` |

CSR 用编号表示，例如 `0x342`。

### 别名

| 写法 | 实际的指令 | 写法 | 实际的指令 |
|---|---|---|---|
| `nop` | `addi zero, zero, 0` | `beqz rs, 标签` | `beq rs, zero, 标签` |
| `mv rd, rs` | `addi rd, rs, 0` | `bnez rs, 标签` | `bne rs, zero, 标签` |
| `not rd, rs` | `xori rd, rs, -1` | `bltz rs, 标签` | `blt rs, zero, 标签` |
| `neg rd, rs` | `sub rd, zero, rs` | `bgez rs, 标签` | `bge rs, zero, 标签` |
| `seqz rd, rs` | `sltiu rd, rs, 1` | `j 标签` | `jal zero, 标签` |
| `snez rd, rs` | `sltu rd, zero, rs` | `jr rs` | `jalr zero, 0(rs)` |
| `sext.w rd, rs` | `addiw rd, rs, 0` | `ret` | `jalr zero, 0(ra)` |
| `csrr rd, csr` | `csrrs rd, csr, zero` | `csrw csr, rs` | `csrrw zero, csr, rs` |

| 写法 | 变成 |
|---|---|
| `la rd, 标签` | `auipc` 加 `addi`，得到标签的地址 |
| `li rd, 数字` | 12 位放得下时是一条 `addi`，否则是 `lui`，低 12 位不为 0 时再加一条 `addiw`。只支持 32 位有符号数 |

### 数据

| 写法 | 含义 |
|---|---|
| `.byte 数字, …` | 每个数字占 1 个字节，−128 到 255 |
| `.word 数字, …` | 每个数字占 4 个字节，低位在前 |
| `.dword 数字, …` | 每个数字占 8 个字节，低位在前 |
| `.ascii "文字"` | 原样放入文字，结尾不加 0 |
| `.zero 个数` | 放入若干个 0，一次最多 8 MiB |
| `.balign 倍数, 0` | 用 0 补齐到倍数。倍数是 1 到 4096 之间的 2 的幂 |

### 错误

凡是不符合上面规定的输入都是错误：不认识的指令或寄存器、数字超出范围、操作数多了或少了、标签重复或没有定义、跳转太远、指令没有从 4 的倍数开始、成品超过 16 MiB。

### 限制

- 一个源文件得到一个成品，没有链接，也不能引用别的文件。
- 数字的位置不能写算式或标签。
- 十进制数字太大时会报错，大约从 1.15 × 10¹⁹ 开始。更大的数请写成十六进制。
- 输入不能超过 64 MiB，标签不能超过 60 万个。超过了不会检查。

## 图纸

### 两份源文件

| 文件 | 是什么 | 用在哪里 |
|---|---|---|
| [asm.s](src/rv64-qemu-virt/asm.s) | 用汇编器自己的语言写的源码 | 阅读、修改，以后每次重新造 |
| [asm.hex1](src/rv64-qemu-virt/asm.hex1) | 同一个程序，每条指令已经翻译成字节 | 只在第一次造的时候用 |

这是所有“自己编译自己”的工具都要面对的问题：第一份从哪里来。很多项目的办法是下载一份别人编译好的程序。这里的办法是留下一份人能逐行核对的翻译，验收测试保证两份文件是同一个程序。

### 指令表

指令的差别都写在表里，代码里没有任何一条普通指令的名字。每一项 16 字节：

```text
"addi    "  "dsi "  0x00000013
  名字       格式     固定的位
```

格式里的每个字母代表一个操作数，以及它该填到哪几位。读到 `addi t0, t1, 5` 时，先取出固定的位，再按 `d`、`s`、`i` 依次填入三个操作数。大多数别名也只是表里的一行，例如 `mv` 就是格式为 `ds` 的 `addi`。

### 关键选择

| 选择 | 放弃了什么 | 为什么 |
|---|---|---|
| 语法和 GNU 兼容 | 更简单、更统一的自创语法 | 可以和独立的、经过多年考验的实现逐字节对比 |
| 指令用表描述 | 每条指令写一段代码 | 加一条指令只要加一行，出错的地方也少 |
| 名字打包成 8 个字节 | 逐个字符比较 | 查表只要比较一次。代价是指令名不能超过 8 个字符 |
| `.balign` 必须写明用 0 补 | 可以省略 | 省略时 GNU 会根据位置补不同的内容 |
| 不支持表达式 | `标签+4` 之类的写法 | 会让解析器变大，先用两条指令代替 |

## 建造步骤

需要先有 [种子](../seed-loader/README.md) 和 [标签汇编](../label-hex/README.md)。以下命令都在本目录执行。

### 1. 造出第一份汇编器

```bash
(cat ../label-hex/src/rv64-qemu-virt/label-hex.hex0; printf '\004'; cat src/rv64-qemu-virt/asm.hex1; printf '\004') | qemu-system-riscv64 -machine virt -nographic -bios none -kernel ../seed-loader/src/rv64-qemu-virt/seed.bin | tr -d '>' > asm.hex0
```

看到的结果：`asm.hex0` 里全是十六进制数字。`tr` 去掉了种子的提示符。

### 2. 让它汇编自己

```bash
(cat asm.hex0; printf '\004'; cat src/rv64-qemu-virt/asm.s; printf '\004') | qemu-system-riscv64 -machine virt -nographic -bios none -kernel ../seed-loader/src/rv64-qemu-virt/seed.bin | tr -d '>' > asm2.hex0
```

```bash
cmp asm.hex0 asm2.hex0 && echo 相同
```

看到的结果：`相同`。从现在起，要改汇编器只需要改 `asm.s`。

### 3. 汇编并运行一个程序

```bash
(cat asm.hex0; printf '\004'; cat tests/hello.s; printf '\004') | qemu-system-riscv64 -machine virt -nographic -bios none -kernel ../seed-loader/src/rv64-qemu-virt/seed.bin | tr -d '>' > hello.hex0
```

```bash
(cat hello.hex0; printf '\004') | qemu-system-riscv64 -machine virt -nographic -bios none -kernel ../seed-loader/src/rv64-qemu-virt/seed.bin
```

看到的结果：`>hello, assembler`。

### 4. 验收

```bash
python3 tests/run.py
```

装有 RISC-V 版的 GNU binutils 时，会自动加上和 GNU 汇编器的对比。测试自己造的实现：`python3 tests/run.py 我的.hex0`。

## 参考表

每条指令的固定位都在 [asm.s](src/rv64-qemu-virt/asm.s) 结尾的指令表里。操作数按格式填到这些位置：

| 字母 | 操作数 | 填到哪里 |
|---|---|---|
| `d` | 目的寄存器 | 7–11 位 |
| `s` | 第一个来源寄存器 | 15–19 位 |
| `t` | 第二个来源寄存器 | 20–24 位 |
| `i` | 12 位有符号数 | 20–31 位 |
| `h`、`w` | 移位的位数，6 位或 5 位 | 从第 20 位开始 |
| `m` | 读内存的地址 | 数字在 20–31 位，寄存器在 15–19 位 |
| `n` | 写内存的地址 | 数字的低 5 位在 7–11 位，高 7 位在 25–31 位，寄存器在 15–19 位 |
| `b`、`j` | 跳转目标 | 见 [编码表](../seed-loader/README.md#编码表) 的 B 和 J 格式 |
| `u` | 20 位无符号数 | 12–31 位 |
| `c` | CSR 编号 | 20–31 位 |
| `z` | 0 到 31 的数字 | 15–19 位 |

## 常见错误

| 现象 | 多半是因为 |
|---|---|
| `addi` 报错，数字看起来没问题 | 超出了 −2048 到 2047。先用 `li` 放进寄存器 |
| 条件跳转报错 | 目标超过 4 KiB。把条件反过来，跳过一条 `j` |
| 数据后面的第一条指令报错 | 没有对齐。加一行 `.balign 4, 0` |
| `ld a0, (a1)` 报错 | 必须写出数字：`0(a1)` |
| 用 `x5` 报错 | 只认 ABI 名字，`x5` 写成 `t0` |

## 测试测不到什么

- **发送前的等待**：QEMU 的串口总是可以发送，和种子加载器一样。
- **没有 GNU 工具时的编码错误**：如果指令表里某一项写错了，只有和 GNU 对比才能发现。仓库的自动测试每次都会对比。
- **真实硬件**：只在 QEMU 上验证过。

## 来源

- [RISC-V 指令集手册](https://github.com/riscv/riscv-isa-manual)：指令编码
- [RISC-V 汇编手册](https://github.com/riscv-non-isa/riscv-asm-manual)：语法和别名
- [GNU 汇编器手册](https://sourceware.org/binutils/docs/as/)：数据语句
