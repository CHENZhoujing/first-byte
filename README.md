# First Byte · 火种

**软件世界的标准建造模板库。** 告诉它你要什么、手头有什么，它给你一条从零造出来的路径，以及证明你造对了的测试。

需要语言就造语言，需要操作系统就造操作系统，一切从手写的第一个字节开始。

> **English:** First Byte is a library of build-it-from-zero templates for software. Each template states a need, its dependencies, a language-neutral spec, a minimal reference implementation, and acceptance tests. The goal: give it a requirement and your constraints, get back a verifiable path from hand-written bytes to a working system. Docs are in Chinese for now; issues in English are welcome.

> **当前状态：已经有自己的编程语言了。** 从 256 字节的 [种子加载器](templates/seed-loader/README.md) 出发，依次造出了 [标签汇编](templates/label-hex/README.md)、能汇编自己的 [汇编器](templates/assembler/README.md)，以及能编译自己的 [小语言](templates/mini-c/README.md)。下一步是 [M4：小内核](ROADMAP.md#m4小内核)。

## 试一下

装好 `qemu-system-riscv64`，在仓库根目录执行：

```bash
(cat templates/seed-loader/tests/hello.hex0; printf '\004') | qemu-system-riscv64 -machine virt -nographic -bios none -kernel templates/seed-loader/src/rv64-qemu-virt/seed.bin
```

你会看到：

```text
>hello, first byte
```

这台虚拟机里没有操作系统，也没有固件。`>` 是那 256 字节输出的，后面那行字来自一个以文本形式送进去的程序。

## 为什么做这个

《战锤 40,000》里有一种东西叫 STC（标准建造模板）。殖民者带着它去陌生星球，说出需求，它就按当地的材料和条件给出图纸，外行也能照着造。后来完整的 STC 失传了，后人只能满银河寻找残片，会用祖先的机器，却不会重新造一台。

软件也有这个问题。我们每天都在用编译器、内核和网络协议，但很少有人能说清怎样从头把它们造出来。知识其实都在，只是散落在论文、规范、源码和老工程师的脑子里。

这个仓库想把它们整理成**能照着造、造完能验证**的模板。

## 它会怎么工作

下面是设计目标，目前只有前 3 步对应的模板做好了。不看条件、只看依赖的简单版本已经能用：`python3 tools/plan.py mini-c`。

你给出需求和条件：

```text
需求：记录温度，断电后数据不能丢
条件：RISC-V 单片机，64 KB 内存，有 Flash，没有网络，没有操作系统
```

它给出路径：

```text
1. 种子加载器      把第一段程序放进内存
2. 汇编器          不再手写机器码
3. 小语言          用来写后面的所有东西
4. Flash 驱动      能读写存储
5. 追加式日志      断电安全的最简单方案
×  操作系统内核    不需要：只有一个任务
×  SQL 数据库      不需要：没有查询需求
```

每一步都对应一个模板，每个模板都有验收测试。**告诉你什么不用造，和告诉你怎么造一样重要。**

## “零”从哪里算

起点是两样东西：

1. 一颗指令集公开的 CPU。首选 RISC-V 64 位，先在 QEMU 模拟器里跑。
2. 一种把字节写进内存的办法。

再往下是芯片制造，不在范围内。

这个起点并不是绝对的零：你仍然要信任 QEMU、运行它的电脑，以及把十六进制文本转成字节的那个小工具。我们会把要信任的东西列清楚，并让它越来越少。

## 一个模板里有什么

| 部分 | 回答的问题 |
|---|---|
| 需求 | 解决什么问题？什么时候不该用？ |
| 依赖 | 要先造好哪些模板？ |
| 规格 | 它应该有什么行为？不绑定任何语言 |
| 图纸 | 关键设计是什么？为什么这样选，放弃了什么？ |
| 参考实现 | 最小、能读懂、能运行的版本 |
| 验收测试 | 怎么证明造对了？ |
| 变体 | 条件不同时怎么改？例如单片机版、服务器版 |

规格和验收测试最重要。代码会过时，这两样过时得慢得多。完整格式见 [模板规范](docs/TEMPLATE.md)。

## 路线

先打通一条竖线，再横向铺开：

```text
手写字节 → 加载器 → 汇编器 → 小语言 → 小内核 → shell → 在系统里编译它自己
```

最后一步完成时，这个小世界就不再需要外面的工具了。每一步的验收标准、完整的科技树和待定的决定，都在 [路线图](ROADMAP.md) 里。

## 原则

- **依赖闭合。** 模板只能依赖仓库里已有的模板，以及明确列出的起点。
- **没有测试就不算完成。** 能跑的演示不能代替验收测试。
- **不留空目录。** 没开始做的东西只写在路线图里。
- **最小可用。** 参考实现追求能读懂，不追求生产级。生产环境请用成熟方案，密码学尤其如此。
- **离线可读。** 纯文本，不需要联网，不需要 AI，人也能照着造。
- **AI 可以当向导，不能当裁判。** 不管实现是人写的还是 AI 写的，都要通过同一套验收测试。

## 已有的残片

这条路上已经有很多了不起的工作，它们是我们的参考：

| 项目 | 做了什么 |
|---|---|
| [stage0-posix](https://github.com/oriansj/stage0-posix) | 从极小的二进制种子开始自举。它的 [x86 种子](https://github.com/oriansj/bootstrap-seeds/tree/master/POSIX/x86) 只有 181 字节 |
| [live-bootstrap](https://github.com/fosslinux/live-bootstrap) | 从极少的二进制种子出发，自动构建出可用的操作系统 |
| [Nand to Tetris](https://www.nand2tetris.org) | 从与非门开始造一台现代计算机的课程 |
| [Project Oberon](https://www.projectoberon.net) | 一个人就能完整理解的计算机、编译器和操作系统 |
| [Collapse OS](http://collapseos.org) | 为文明崩溃之后准备的操作系统 |
| [Linux From Scratch](https://www.linuxfromscratch.org) | 从源码一步步搭出自己的 Linux |
| [xv6-riscv](https://github.com/mit-pdos/xv6-riscv) | 运行在 RISC-V 上的教学操作系统 |

它们大多各自走通了一条路线。First Byte 想补的是中间那层：**按需求和条件，选出该走哪条路。**

## 参与

现在最需要的是：

- 照着 [种子加载器](templates/seed-loader/README.md) 自己造一遍，告诉我们卡在了哪里
- 科技树缺了什么，或者依赖顺序哪里不对
- [待定的决定](ROADMAP.md#待定的决定) 你会怎么选，为什么
- 模板规范有没有漏掉你照着造时必须知道的信息

直接开 issue 就行，中英文都可以。

## 许可证

[MIT](LICENSE)。拿去用，拿去改，拿去重建世界。

本项目与 Games Workshop 无关，也未获其认可。《战锤 40,000》的名称归其权利人所有，这里只用来说明灵感来源。
