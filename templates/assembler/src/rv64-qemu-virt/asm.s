# 汇编器，变体 rv64-qemu-virt
#
# 读入汇编源码，输出种子加载器能读的十六进制文本。规格见 ../../README.md。
#
# 这个文件就是用它自己的语言写的。第一次造的时候还没有汇编器，
# 所以用 asm.hex1：同一个程序，每条指令已经翻译成字节，交给标签汇编处理。
#
# 做法：先把输入全部读进内存，然后从头到尾扫描两遍。
# 第一遍记下每个标签的位置，第二遍算出真正的距离。
#
# 内存（从本程序开头算起）：
#   1 MiB 以下   栈，往下长
#   1 MiB        标签表，每项 24 字节：名字的地址、长度、标签的位置
#   16 MiB       成品
#   32 MiB       输入
#
# 全程不变的寄存器分工：
#   s0  串口地址            s5  标签表的末尾
#   s1  正在读的位置        s6  0 是第一遍，1 是第二遍
#   s2  成品的开头          s7  行号
#   s3  成品写到哪里        s8  正在拼的指令
#   s4  标签表的开头        s9  输入的开头
#                           s10 指令表里操作数格式的位置
# 子程序用 a 和 t 寄存器，结果放在 a0。

start: # 准备
    lui s0, 0x10000 # 串口
    la s4, start
    lui t0, 0x100
    add s4, s4, t0 # 程序开头 + 1 MiB
    mv sp, s4
    lui t0, 0xf00
    add s2, s4, t0 # 程序开头 + 16 MiB
    lui t0, 0x1000
    add s9, s2, t0 # 程序开头 + 32 MiB
    mv s5, s4
    li s6, 0
    mv s1, s9

read: # 把输入全部读进内存，包括最后的 EOT
    lbu t0, 5(s0)
    andi t0, t0, 1
    beqz t0, read
    lbu t0, 0(s0)
    sb t0, 0(s1)
    addi s1, s1, 1
    li t1, 4
    bne t0, t1, read

pass: # 开始扫描一遍
    mv s1, s9
    mv s3, s2
    li s7, 1

line: # 一行的开头，或者标签后面
    bgeu s3, s9, error # 成品太大，再写就会盖住输入
    jal ra, blank
    li t1, 4
    beq a0, t1, end
    li t1, '\n'
    beq a0, t1, newline
    li t1, '#'
    beq a0, t1, comment
    jal ra, word
    li t1, ':'
    beq a0, t1, define
    jal ra, pack
    la t0, table
find: # 在指令表里找 a3
    ld t1, 0(t0)
    beqz t1, error # 表结束了，没有这条指令
    beq t1, a3, found
    addi t0, t0, 16
    j find
found: # 找到了，按格式逐个读操作数
    addi s10, t0, 8
    lwu s8, 12(t0)
    j operand

newline: # 换行
    addi s1, s1, 1
    addi s7, s7, 1
    j line

comment: # 跳过注释，停在换行或 EOT 上
    lbu a0, 0(s1)
    li t1, 4
    beq a0, t1, line
    li t1, '\n'
    beq a0, t1, line
    addi s1, s1, 1
    j comment

define: # 名字后面有冒号，是标签
    addi s1, s1, 1
    beqz a2, error # 没有名字
    lbu t0, 0(a1)
    addi t0, t0, -48
    sltiu t0, t0, 10
    bnez t0, error # 不能以数字开头
    bnez s6, line # 第二遍不用再记
    jal ra, lookup
    bnez a0, error # 重复定义
    sd a1, 0(s5)
    sd a2, 8(s5)
    sd s3, 16(s5)
    addi s5, s5, 24
    j line

end: # 一遍扫描结束
    bnez s6, dump
    li s6, 1
    j pass

operand: # 按格式读一个操作数，填进 s8
    lbu a4, 0(s10)
    addi s10, s10, 1
    li t1, ' '
    beq a4, t1, emit # 没有操作数
    li t1, 'd'
    beq a4, t1, op.d
    li t1, 's'
    beq a4, t1, op.s
    li t1, 't'
    beq a4, t1, op.t
    li t1, 'i'
    beq a4, t1, op.i
    li t1, 'm'
    beq a4, t1, op.m
    li t1, 'n'
    beq a4, t1, op.n
    li t1, 'b'
    beq a4, t1, op.b
    li t1, 'j'
    beq a4, t1, op.j
    li t1, 'h'
    beq a4, t1, op.h
    li t1, 'w'
    beq a4, t1, op.w
    li t1, 'u'
    beq a4, t1, op.u
    li t1, 'c'
    beq a4, t1, op.c
    li t1, 'z'
    beq a4, t1, op.z
    li t1, 'A'
    beq a4, t1, do.la
    li t1, 'L'
    beq a4, t1, do.li
    li t1, 'D'
    beq a4, t1, do.data
    li t1, 'S'
    beq a4, t1, do.ascii
    li t1, 'Z'
    beq a4, t1, do.zero
    j do.balign # 只剩 'G'

op.d: # 目的寄存器，放在第 7 位
    jal ra, reg
    slli a0, a0, 7
    j fill
op.s: # 第一个来源寄存器，放在第 15 位
    jal ra, reg
    slli a0, a0, 15
    j fill
op.t: # 第二个来源寄存器，放在第 20 位
    jal ra, reg
    slli a0, a0, 20
    j fill
op.i: # 12 位有符号数，放在第 20 位
    jal ra, num
    jal ra, check12
    slli a0, a0, 20
    j fill
op.h: # 移位的位数，0 到 63
    jal ra, num
    sltiu t0, a0, 64
    beqz t0, error
    slli a0, a0, 20
    j fill
op.w: # 32 位移位的位数，0 到 31
    jal ra, num
    sltiu t0, a0, 32
    beqz t0, error
    slli a0, a0, 20
    j fill
op.z: # CSR 指令里的小常数，0 到 31，放在第 15 位
    jal ra, num
    sltiu t0, a0, 32
    beqz t0, error
    slli a0, a0, 15
    j fill
op.c: # CSR 编号，0 到 4095，放在第 20 位
    jal ra, num
    srli t0, a0, 12
    bnez t0, error
    slli a0, a0, 20
    j fill
op.u: # 20 位无符号数，放在第 12 位
    jal ra, num
    srli t0, a0, 20
    bnez t0, error
    slli a0, a0, 12
    j fill
op.m: # 读内存的地址：数字(寄存器)
    jal ra, mem
    slli a0, a0, 20
    slli a1, a1, 15
    or a0, a0, a1
    j fill
op.n: # 写内存的地址：数字(寄存器)，数字分成两段
    jal ra, mem
    slli a1, a1, 15
    andi t0, a0, 31
    slli t0, t0, 7 # 低 5 位放在第 7 位
    or a1, a1, t0
    srli a0, a0, 5
    slli a0, a0, 25 # 高 7 位放在第 25 位
    or a0, a0, a1
    j fill
op.b: # 条件跳转的目标，距离要在 ±4 KiB 以内
    jal ra, label
    andi t0, a0, 3
    bnez t0, error
    lui t1, 0x1
    add t0, a0, t1
    slli t1, t1, 1
    bgeu t0, t1, error
    srli t0, a0, 12 # 第 12 位放到第 31 位
    slli t0, t0, 31
    srli t1, a0, 5 # 第 5 到 10 位放到第 25 位
    andi t1, t1, 0x3f
    slli t1, t1, 25
    or t0, t0, t1
    srli t1, a0, 1 # 第 1 到 4 位放到第 8 位
    andi t1, t1, 0xf
    slli t1, t1, 8
    or t0, t0, t1
    srli t1, a0, 11 # 第 11 位放到第 7 位
    andi t1, t1, 1
    slli t1, t1, 7
    or a0, t0, t1
    j fill
op.j: # jal 的目标，距离要在 ±1 MiB 以内
    jal ra, label
    andi t0, a0, 3
    bnez t0, error
    lui t1, 0x100
    add t0, a0, t1
    slli t1, t1, 1
    bgeu t0, t1, error
    srli t0, a0, 20 # 第 20 位放到第 31 位
    slli t0, t0, 31
    srli t1, a0, 1 # 第 1 到 10 位放到第 21 位
    andi t1, t1, 0x3ff
    slli t1, t1, 21
    or t0, t0, t1
    srli t1, a0, 11 # 第 11 位放到第 20 位
    andi t1, t1, 1
    slli t1, t1, 20
    or t0, t0, t1
    lui t1, 0xff # 第 12 到 19 位不用移动
    and t1, a0, t1
    or a0, t0, t1

fill: # 把 a0 填进指令，看看还有没有操作数
    or s8, s8, a0
    lbu t0, 0(s10)
    li t1, ' '
    beq t0, t1, emit
    jal ra, comma
    j operand

emit: # 指令拼好了
    mv a0, s8
    jal ra, put
eol: # 一条语句之后只能是注释、换行或 EOT
    jal ra, blank
    li t1, 4
    beq a0, t1, line
    li t1, '\n'
    beq a0, t1, line
    li t1, '#'
    beq a0, t1, line
    j error

do.la: # la 寄存器, 标签：变成 auipc 和 addi
    jal ra, reg
    mv s8, a0
    jal ra, comma
    jal ra, label
    mv s10, a0
    lui t0, 0x1
    srli t0, t0, 1
    add a0, a0, t0 # 低 12 位是有符号数，先补上一半
    srli a0, a0, 12
    slli a0, a0, 12
    slli t0, s8, 7
    or a0, a0, t0
    ori a0, a0, 0x17 # auipc
    jal ra, put
    slli a0, s10, 20
    slli t0, s8, 7
    or a0, a0, t0
    slli t0, s8, 15
    or a0, a0, t0
    ori a0, a0, 0x13 # addi
    jal ra, put
    j eol

do.li: # li 寄存器, 数字：一条 addi，或者 lui 加 addiw
    jal ra, reg
    mv s8, a0
    jal ra, comma
    jal ra, num
    mv s10, a0
    addi t0, a0, 0x7ff
    addi t0, t0, 1
    srli t0, t0, 12
    bnez t0, li.big
    slli a0, a0, 20
    slli t0, s8, 7
    or a0, a0, t0
    ori a0, a0, 0x13 # addi
    jal ra, put
    j eol
li.big: # 12 位放不下
    sext.w t0, a0
    bne t0, a0, error # 32 位也放不下
    lui t0, 0x1
    srli t0, t0, 1
    add a0, a0, t0 # 低 12 位是有符号数，先补上一半
    srli a0, a0, 12
    slli a0, a0, 12
    slli t0, s8, 7
    or a0, a0, t0
    ori a0, a0, 0x37 # lui
    jal ra, put
    slli a0, s10, 20
    sext.w a0, a0
    beqz a0, eol # 低 12 位是 0，不需要第二条
    slli t0, s8, 7
    or a0, a0, t0
    slli t0, s8, 15
    or a0, a0, t0
    ori a0, a0, 0x1b # addiw
    jal ra, put
    j eol

do.data: # .byte .word .dword，s8 是每个数的字节数
    jal ra, num
    li t0, 8
    beq s8, t0, data.put # 8 个字节，什么数都放得下
    slli t0, s8, 3 # 位数
    li t1, 1
    sll t1, t1, t0 # 2 的位数次方
    srli t2, t1, 1
    add t0, a0, t2
    add t1, t1, t2
    bgeu t0, t1, error # 放不下
data.put: # 从低位开始逐个字节写
    mv t0, s8
data.one:
    sb a0, 0(s3)
    addi s3, s3, 1
    srli a0, a0, 8
    addi t0, t0, -1
    bnez t0, data.one
    jal ra, blank
    li t1, ','
    bne a0, t1, eol
    addi s1, s1, 1
    j do.data

do.ascii: # .ascii "文字"
    jal ra, blank
    li t1, '"'
    bne a0, t1, error
    addi s1, s1, 1
ascii.one:
    lbu t0, 0(s1)
    li t1, '"'
    beq t0, t1, ascii.end
    jal ra, char
    sb a0, 0(s3)
    addi s3, s3, 1
    j ascii.one
ascii.end:
    addi s1, s1, 1
    j eol

do.zero: # .zero 个数
    jal ra, num
    srli t0, a0, 23
    bnez t0, error # 超过 8 MiB，多半是写错了
zero.one:
    beqz a0, eol
    bgeu s3, s9, error # 成品太大
    sb zero, 0(s3)
    addi s3, s3, 1
    addi a0, a0, -1
    j zero.one

do.balign: # .balign 倍数, 0：用 0 补齐
    jal ra, num
    addi t0, a0, -1
    srli t1, t0, 12
    bnez t1, error # 只能是 1 到 4096
    and t1, t0, a0
    bnez t1, error # 只能是 2 的幂
    mv s8, t0
    jal ra, comma
    jal ra, num
    bnez a0, error # 只能用 0 补
balign.one:
    sub t0, s3, s2
    and t0, t0, s8
    beqz t0, eol
    sb zero, 0(s3)
    addi s3, s3, 1
    j balign.one

put: # 把 a0 作为一条指令写进成品
    andi t0, s3, 3
    bnez t0, error # 指令必须从 4 的倍数开始
    sw a0, 0(s3)
    addi s3, s3, 4
    ret

blank: # 跳过空格、制表符和 CR。a0 = 后面的字符，还没有读走
    lbu a0, 0(s1)
    li t1, ' '
    beq a0, t1, blank.1
    li t1, '\t'
    beq a0, t1, blank.1
    li t1, 13
    beq a0, t1, blank.1
    ret
blank.1:
    addi s1, s1, 1
    j blank

comma: # 必须有一个逗号
    addi sp, sp, -8
    sd ra, 0(sp)
    jal ra, blank
    li t1, ','
    bne a0, t1, error
    addi s1, s1, 1
    ld ra, 0(sp)
    addi sp, sp, 8
    ret

isname: # t0 能出现在名字里吗？t1 = 1 或 0
    ori t1, t0, 0x20
    addi t1, t1, -97
    sltiu t1, t1, 26 # 字母
    bnez t1, isname.1
    addi t1, t0, -48
    sltiu t1, t1, 10 # 数字
    bnez t1, isname.1
    addi t1, t0, -46
    seqz t1, t1 # 点
    bnez t1, isname.1
    addi t1, t0, -95
    seqz t1, t1 # 下划线
isname.1:
    ret

word: # 读一个名字。a1 = 地址，a2 = 长度，a0 = 后面的字符
    addi sp, sp, -8
    sd ra, 0(sp)
    jal ra, blank
    mv a1, s1
word.1:
    lbu t0, 0(s1)
    jal ra, isname
    beqz t1, word.2
    addi s1, s1, 1
    j word.1
word.2:
    mv a0, t0
    sub a2, s1, a1
    ld ra, 0(sp)
    addi sp, sp, 8
    ret

pack: # 把名字变成 8 个字符，不足的用空格补齐，放进 a3
    beqz a2, error
    sltiu t0, a2, 9
    beqz t0, error # 太长了
    li a3, 0
    li t0, 8
pack.1: # 从最后一个字符开始
    addi t0, t0, -1
    li t1, ' '
    bgeu t0, a2, pack.2
    add t1, a1, t0
    lbu t1, 0(t1)
pack.2:
    slli a3, a3, 8
    or a3, a3, t1
    bnez t0, pack.1
    ret

reg: # 读一个寄存器，a0 = 编号
    addi sp, sp, -8
    sd ra, 0(sp)
    jal ra, word
    sltiu t0, a2, 5
    beqz t0, error # 寄存器的名字最多 4 个字符
    jal ra, pack
    slli a3, a3, 32 # 只看前 4 个字符
    srli a3, a3, 32
    la t0, regs
    li a0, 0
reg.1:
    lwu t1, 0(t0)
    beq t1, a3, reg.2
    addi t0, t0, 4
    addi a0, a0, 1
    sltiu t1, a0, 32
    bnez t1, reg.1
    j error
reg.2:
    ld ra, 0(sp)
    addi sp, sp, 8
    ret

lookup: # 在标签表里找 a1、a2 表示的名字。a0 = 找到的项，或者 0
    mv a0, s4
lookup.1:
    beq a0, s5, lookup.4
    ld t0, 8(a0)
    bne t0, a2, lookup.3 # 长度不同
    ld t0, 0(a0)
    mv t1, a1
    add t2, a1, a2
lookup.2: # 逐个字符比较
    beq t1, t2, lookup.5 # 全都相同
    lbu t3, 0(t0)
    lbu t4, 0(t1)
    addi t0, t0, 1
    addi t1, t1, 1
    beq t3, t4, lookup.2
lookup.3:
    addi a0, a0, 24
    j lookup.1
lookup.4:
    li a0, 0
lookup.5:
    ret

label: # 读一个标签，a0 = 从当前位置到它的距离
    addi sp, sp, -8
    sd ra, 0(sp)
    jal ra, word
    beqz a2, error
    li a0, 0
    beqz s6, label.1 # 第一遍还不知道位置
    jal ra, lookup
    beqz a0, error # 没有这个标签
    ld a0, 16(a0)
    sub a0, a0, s3
label.1:
    ld ra, 0(sp)
    addi sp, sp, 8
    ret

check12: # a0 必须放得进 12 位有符号数
    addi t0, a0, 0x7ff
    addi t0, t0, 1
    srli t0, t0, 12
    bnez t0, error
    ret

mem: # 读 数字(寄存器)。a0 = 数字的低 12 位，a1 = 寄存器
    addi sp, sp, -16
    sd ra, 0(sp)
    jal ra, num
    jal ra, check12
    slli a0, a0, 52
    srli a0, a0, 52
    sd a0, 8(sp)
    jal ra, blank
    li t1, '('
    bne a0, t1, error
    addi s1, s1, 1
    jal ra, reg
    mv a1, a0
    jal ra, blank
    li t1, ')'
    bne a0, t1, error
    addi s1, s1, 1
    ld a0, 8(sp)
    ld ra, 0(sp)
    addi sp, sp, 16
    ret

char: # 读一个字符，可以是转义。a0 = 字符
    lbu a0, 0(s1)
    addi s1, s1, 1
    li t1, 4
    beq a0, t1, error # 还没写完就结束了
    li t1, '\n'
    beq a0, t1, error
    li t1, '\\'
    bne a0, t1, char.1
    lbu t0, 0(s1)
    addi s1, s1, 1
    li a0, '\n'
    li t1, 'n'
    beq t0, t1, char.1
    li a0, '\t'
    li t1, 't'
    beq t0, t1, char.1
    mv a0, t0 # 剩下的三种代表它自己
    li t1, '\\'
    beq t0, t1, char.1
    li t1, '\''
    beq t0, t1, char.1
    li t1, '"'
    bne t0, t1, error
char.1:
    ret

num: # 读一个数字：十进制、0x 十六进制、负数，或者 '字符'。a0 = 数值
    addi sp, sp, -8
    sd ra, 0(sp)
    jal ra, blank
    li t1, '\''
    beq a0, t1, num.char
    li a3, 0 # 是负数吗
    li t1, '-'
    bne a0, t1, num.1
    li a3, 1
    addi s1, s1, 1
num.1: # 判断进制
    li a4, 10
    lbu t0, 0(s1)
    li t1, '0'
    bne t0, t1, num.2
    lbu t0, 1(s1)
    addi t1, t0, -48
    sltiu t1, t1, 10
    bnez t1, error # 不接受 0 开头的十进制，别的汇编器会当成八进制
    li t1, 'x'
    bne t0, t1, num.2
    li a4, 16
    addi s1, s1, 2
num.2:
    li a0, 0
    mv a5, s1
num.3: # 一位数字
    lbu t0, 0(s1)
    addi t1, t0, -48
    sltiu t2, t1, 10
    bnez t2, num.4
    li t2, 10
    beq a4, t2, num.5 # 十进制没有字母
    ori t1, t0, 0x20
    addi t1, t1, -97
    sltiu t2, t1, 6
    beqz t2, num.5
    addi t1, t1, 10
num.4:
    srli t2, a0, 60
    bnez t2, error # 太大了
    mul a0, a0, a4
    add a0, a0, t1
    addi s1, s1, 1
    j num.3
num.5: # 数字结束
    beq s1, a5, error # 一位都没有
    jal ra, isname
    bnez t1, error # 后面紧跟着字母
    beqz a3, num.6
    neg a0, a0
num.6:
    ld ra, 0(sp)
    addi sp, sp, 8
    ret
num.char:
    addi s1, s1, 1
    jal ra, char
    lbu t0, 0(s1)
    li t1, '\''
    bne t0, t1, error
    addi s1, s1, 1
    j num.6

dump: # 把成品输出成十六进制文本
    mv s1, s2
dump.1:
    beq s1, s3, dump.2
    lbu a1, 0(s1)
    srli a0, a1, 4
    jal ra, puthex
    andi a0, a1, 15
    jal ra, puthex
    addi s1, s1, 1
    sub t1, s1, s2
    andi t1, t1, 31 # 每 32 个字节换一行
    bnez t1, dump.1
    li a0, '\n'
    jal ra, putc
    j dump.1
dump.2:
    li a0, '\n'
    jal ra, putc
    li a1, 0x5555 # 正常关机
off: # 关机，a1 是关机代码
    lui t0, 0x100 # QEMU 的测试设备
    sw a1, 0(t0)
halt:
    j halt

error: # 输出 '?' 和行号，然后以失败状态关机
    li a0, '?'
    jal ra, putc
    mv t3, s4 # 数字从后往前写，借用栈的位置
error.1:
    li t1, 10
    remu t2, s7, t1
    divu s7, s7, t1
    addi t2, t2, 48
    addi t3, t3, -1
    sb t2, 0(t3)
    bnez s7, error.1
error.2:
    lbu a0, 0(t3)
    jal ra, putc
    addi t3, t3, 1
    bne t3, s4, error.2
    li a0, '\n'
    jal ra, putc
    li a1, 0x13333 # 失败，退出码 1
    j off

puthex: # 输出 a0 代表的一个十六进制数字，然后返回
    addi a0, a0, 48
    sltiu t0, a0, 58
    bnez t0, putc
    addi a0, a0, 39 # 变成 a 到 f
putc: # 等待并输出 a0，只改动 t0
    lbu t0, 5(s0)
    andi t0, t0, 0x20
    beqz t0, putc
    sb a0, 0(s0)
    ret

regs: # 寄存器的名字，每个 4 个字符，按编号排列
    .ascii "zerora  sp  gp  tp  t0  t1  t2  "
    .ascii "s0  s1  a0  a1  a2  a3  a4  a5  "
    .ascii "a6  a7  s2  s3  s4  s5  s6  s7  "
    .ascii "s8  s9  s10 s11 t3  t4  t5  t6  "

    .balign 8, 0
# 指令表。每项 16 字节：
#   8 个字符的名字，4 个字符的操作数格式，4 个字节的固定位。
#
# 操作数格式：
#   d 目的寄存器        i 12 位有符号数       b 条件跳转的标签
#   s 第一个来源        h 移位 0 到 63        j jal 的标签
#   t 第二个来源        w 移位 0 到 31        c CSR 编号
#   m 读内存的地址      u 20 位无符号数       z 小常数 0 到 31
#   n 写内存的地址
# 大写字母是需要单独处理的语句：
#   A la   L li   D 数据   S 文字   Z 填 0   G 对齐
table:
    # 计算
    .ascii "add     dst "
    .word 0x00000033
    .ascii "sub     dst "
    .word 0x40000033
    .ascii "sll     dst "
    .word 0x00001033
    .ascii "slt     dst "
    .word 0x00002033
    .ascii "sltu    dst "
    .word 0x00003033
    .ascii "xor     dst "
    .word 0x00004033
    .ascii "srl     dst "
    .word 0x00005033
    .ascii "sra     dst "
    .word 0x40005033
    .ascii "or      dst "
    .word 0x00006033
    .ascii "and     dst "
    .word 0x00007033
    # 32 位计算
    .ascii "addw    dst "
    .word 0x0000003b
    .ascii "subw    dst "
    .word 0x4000003b
    .ascii "sllw    dst "
    .word 0x0000103b
    .ascii "srlw    dst "
    .word 0x0000503b
    .ascii "sraw    dst "
    .word 0x4000503b
    # 乘除（M 扩展）
    .ascii "mul     dst "
    .word 0x02000033
    .ascii "mulh    dst "
    .word 0x02001033
    .ascii "mulhsu  dst "
    .word 0x02002033
    .ascii "mulhu   dst "
    .word 0x02003033
    .ascii "div     dst "
    .word 0x02004033
    .ascii "divu    dst "
    .word 0x02005033
    .ascii "rem     dst "
    .word 0x02006033
    .ascii "remu    dst "
    .word 0x02007033
    .ascii "mulw    dst "
    .word 0x0200003b
    .ascii "divw    dst "
    .word 0x0200403b
    .ascii "divuw   dst "
    .word 0x0200503b
    .ascii "remw    dst "
    .word 0x0200603b
    .ascii "remuw   dst "
    .word 0x0200703b
    # 带常数的计算
    .ascii "addi    dsi "
    .word 0x00000013
    .ascii "slti    dsi "
    .word 0x00002013
    .ascii "sltiu   dsi "
    .word 0x00003013
    .ascii "xori    dsi "
    .word 0x00004013
    .ascii "ori     dsi "
    .word 0x00006013
    .ascii "andi    dsi "
    .word 0x00007013
    .ascii "slli    dsh "
    .word 0x00001013
    .ascii "srli    dsh "
    .word 0x00005013
    .ascii "srai    dsh "
    .word 0x40005013
    .ascii "addiw   dsi "
    .word 0x0000001b
    .ascii "slliw   dsw "
    .word 0x0000101b
    .ascii "srliw   dsw "
    .word 0x0000501b
    .ascii "sraiw   dsw "
    .word 0x4000501b
    .ascii "lui     du  "
    .word 0x00000037
    .ascii "auipc   du  "
    .word 0x00000017
    # 读内存
    .ascii "lb      dm  "
    .word 0x00000003
    .ascii "lh      dm  "
    .word 0x00001003
    .ascii "lw      dm  "
    .word 0x00002003
    .ascii "ld      dm  "
    .word 0x00003003
    .ascii "lbu     dm  "
    .word 0x00004003
    .ascii "lhu     dm  "
    .word 0x00005003
    .ascii "lwu     dm  "
    .word 0x00006003
    # 写内存
    .ascii "sb      tn  "
    .word 0x00000023
    .ascii "sh      tn  "
    .word 0x00001023
    .ascii "sw      tn  "
    .word 0x00002023
    .ascii "sd      tn  "
    .word 0x00003023
    # 跳转
    .ascii "beq     stb "
    .word 0x00000063
    .ascii "bne     stb "
    .word 0x00001063
    .ascii "blt     stb "
    .word 0x00004063
    .ascii "bge     stb "
    .word 0x00005063
    .ascii "bltu    stb "
    .word 0x00006063
    .ascii "bgeu    stb "
    .word 0x00007063
    .ascii "jal     dj  "
    .word 0x0000006f
    .ascii "jalr    dm  "
    .word 0x00000067
    # 系统
    .ascii "ecall       "
    .word 0x00000073
    .ascii "ebreak      "
    .word 0x00100073
    .ascii "mret        "
    .word 0x30200073
    .ascii "sret        "
    .word 0x10200073
    .ascii "wfi         "
    .word 0x10500073
    .ascii "fence       "
    .word 0x0ff0000f
    .ascii "fence.i     "
    .word 0x0000100f
    .ascii "csrrw   dcs "
    .word 0x00001073
    .ascii "csrrs   dcs "
    .word 0x00002073
    .ascii "csrrc   dcs "
    .word 0x00003073
    .ascii "csrrwi  dcz "
    .word 0x00005073
    .ascii "csrrsi  dcz "
    .word 0x00006073
    .ascii "csrrci  dcz "
    .word 0x00007073
    # 别名：换一种写法的基本指令
    .ascii "nop         "
    .word 0x00000013
    .ascii "mv      ds  "
    .word 0x00000013
    .ascii "not     ds  "
    .word 0xfff04013
    .ascii "neg     dt  "
    .word 0x40000033
    .ascii "seqz    ds  "
    .word 0x00103013
    .ascii "snez    dt  "
    .word 0x00003033
    .ascii "sext.w  ds  "
    .word 0x0000001b
    .ascii "beqz    sb  "
    .word 0x00000063
    .ascii "bnez    sb  "
    .word 0x00001063
    .ascii "bltz    sb  "
    .word 0x00004063
    .ascii "bgez    sb  "
    .word 0x00005063
    .ascii "j       j   "
    .word 0x0000006f
    .ascii "jr      s   "
    .word 0x00000067
    .ascii "ret         "
    .word 0x00008067
    .ascii "csrr    dc  "
    .word 0x00002073
    .ascii "csrw    cs  "
    .word 0x00001073
    # 需要单独处理的语句
    .ascii "la      A   "
    .word 0
    .ascii "li      L   "
    .word 0
    .ascii ".byte   D   "
    .word 1
    .ascii ".word   D   "
    .word 4
    .ascii ".dword  D   "
    .word 8
    .ascii ".ascii  S   "
    .word 0
    .ascii ".zero   Z   "
    .word 0
    .ascii ".balign G   "
    .word 0
    .dword 0 # 表结束
