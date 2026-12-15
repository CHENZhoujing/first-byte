# 第一份编译器：用汇编写成，只认识 cc.c 用到的那部分语言。
#
# 它只有一个用途：编译 cc.c。之后就由 cc.c 编译它自己，不再需要这个文件。
# 因此它几乎不检查错误：遇到不认识的写法，输出 '?' 和行号，然后停下。
# 前面要接上 start.s。
#
# 支持的语言：enum；long、char *、long * 这几种变量；函数；if、else、while、return；
# = || && | ^ & == != < > <= >= << >> + - * / % 一元的 - 和 !；p[i]；函数调用。
#
# 和 cc.c 一样，从头到尾只读一遍，边读边输出。表达式的结果放在 a0，第一个操作数压在栈上。
#
# 全程不变的寄存器分工：
#   s0  a0 里是地址时，它指向的变量占几个字节（1 或 8）；0 表示 a0 已经是值
#   s1  下一个要读的字符
#   s2  当前符号：单个字符就是它本身，其余见 next
#   s3  当前符号在源码里的位置；如果是数字，则是它的数值
#   s4  当前符号的长度
#   s5  名字表的末尾            s6  名字表的开头
#   s7  行号                    s8  下一个可用的标签编号
#   s9  局部变量一共多少字节    s10 当前函数的返回标签
#   s11 刚读到的变量作为指针时，每个元素占几个字节（1 或 8）
#
# 名字表每项 40 字节：
#   0 名字的位置   8 长度   16 种类（0 全局变量，1 局部变量，2 常数）
#   24 常数的值，或者局部变量的位置   32 每个元素占几个字节

main:
    addi sp, sp, -8
    sd   ra, 0(sp)
    li   a0, 0x1000000
    jal  ra, alloc
    mv   s1, a0
    mv   s2, a0
main.read:                  # 把源码全部读进内存，结尾放一个 0
    jal  ra, read_char
    bltz a0, main.end
    sb   a0, 0(s2)
    addi s2, s2, 1
    j    main.read
main.end:
    sb   zero, 0(s2)
    li   a0, 0x100000
    jal  ra, alloc
    mv   s6, a0
    mv   s5, a0
    li   s7, 1
    li   s8, 1
    jal  ra, next

top:                        # 最外层：enum、全局变量或函数
    beqz s2, top.end
    la   a0, word.enum
    jal  ra, is
    bnez a0, enum
    jal  ra, type
    addi sp, sp, -24
    sd   a0, 16(sp)         # 元素大小
    sd   s3, 0(sp)          # 名字的位置
    sd   s4, 8(sp)          # 名字的长度
    li   a0, 'a'
    jal  ra, expect
    li   t0, '('
    beq  s2, t0, function
    la   a0, text.global
    ld   a2, 0(sp)
    ld   a3, 8(sp)
    jal  ra, emit
    li   a1, 0
    li   a4, 0
    ld   a5, 16(sp)
    addi sp, sp, 24
    jal  ra, define
    li   a0, ';'
    jal  ra, expect
    j    top
top.end:
    li   a0, 0
    ld   ra, 0(sp)
    addi sp, sp, 8
    ret

enum:                       # enum { 名字, 名字 = 数字, … };
    jal  ra, next
    li   a0, '{'
    jal  ra, expect
    addi sp, sp, -8
    sd   zero, 0(sp)        # 下一个常数的值
enum.one:
    addi sp, sp, -16
    sd   s3, 0(sp)
    sd   s4, 8(sp)
    li   a0, 'a'
    jal  ra, expect
    li   t0, '='
    bne  s2, t0, enum.add
    jal  ra, next
    sd   s3, 16(sp)
    li   a0, '0'
    jal  ra, expect
enum.add:
    li   a1, 2
    ld   a2, 0(sp)
    ld   a3, 8(sp)
    addi sp, sp, 16
    ld   a4, 0(sp)
    li   a5, 8
    jal  ra, define
    ld   t0, 0(sp)
    addi t0, t0, 1
    sd   t0, 0(sp)
    li   t0, ','
    bne  s2, t0, enum.end
    jal  ra, next
    j    enum.one
enum.end:
    addi sp, sp, 8
    li   a0, '}'
    jal  ra, expect
    li   a0, ';'
    jal  ra, expect
    j    top

function:                   # 栈上是名字的位置、长度和元素大小
    jal  ra, next
    mv   t0, s5
    addi sp, sp, -8
    sd   t0, 0(sp)          # 函数结束后，名字表恢复到这里
    li   s9, 0
function.param:
    li   t0, ')'
    beq  s2, t0, function.params
    jal  ra, type
    jal  ra, local
    li   t0, ','
    bne  s2, t0, function.param
    jal  ra, next
    j    function.param
function.params:
    jal  ra, next
    li   t0, ';'
    beq  s2, t0, function.declared
    li   a0, '{'
    jal  ra, expect
    mv   s10, s8
    addi s8, s8, 3          # 返回、入口、函数体
    la   a0, text.enter
    addi a1, s10, 1
    ld   a2, 8(sp)
    ld   a3, 16(sp)
    jal  ra, emit
    la   a0, text.label
    addi a1, s10, 2
    jal  ra, emit
    addi sp, sp, -8
    sd   zero, 0(sp)
function.save:              # 把参数存进局部变量
    ld   t0, 0(sp)
    slli t1, t0, 3
    bgeu t1, s9, function.body
    la   a0, text.save
    mv   a1, t0
    jal  ra, emit
    ld   t0, 0(sp)
    addi t0, t0, 1
    sd   t0, 0(sp)
    slli t0, t0, 3
    neg  a1, t0
    la   a0, text.frame
    jal  ra, emit
    j    function.save
function.body:
    addi sp, sp, 8
    jal  ra, block
    la   a0, text.leave
    mv   a1, s10
    jal  ra, emit
    la   a0, text.label
    addi a1, s10, 1
    jal  ra, emit
    la   a0, text.grow      # 到这里才知道局部变量一共多大
    neg  a1, s9
    jal  ra, emit
    la   a0, text.jump
    addi a1, s10, 2
    jal  ra, emit
    j    function.end
function.declared:          # 只有声明，没有函数体
    jal  ra, next
function.end:
    ld   s5, 0(sp)
    addi sp, sp, 32
    j    top

# ---- 语句 ----

block:                      # { 已经读掉了
    addi sp, sp, -16
    sd   ra, 0(sp)
    sd   s5, 8(sp)
block.one:
    li   t0, '}'
    beq  s2, t0, block.end
    jal  ra, is_type
    beqz a0, block.statement
    jal  ra, type
    jal  ra, local
    li   t0, '='
    bne  s2, t0, block.declared
    addi sp, sp, -8
    sd   s9, 0(sp)
    jal  ra, next
    jal  ra, value
    la   a0, text.store
    ld   a1, 0(sp)
    neg  a1, a1
    addi sp, sp, 8
    jal  ra, emit
block.declared:
    li   a0, ';'
    jal  ra, expect
    j    block.one
block.statement:
    jal  ra, statement
    j    block.one
block.end:
    jal  ra, next
    ld   ra, 0(sp)
    ld   s5, 8(sp)
    addi sp, sp, 16
    ret

statement:
    addi sp, sp, -16
    sd   ra, 0(sp)
    li   t0, '{'
    beq  s2, t0, statement.block
    la   a0, word.if
    jal  ra, is
    bnez a0, statement.if
    la   a0, word.while
    jal  ra, is
    bnez a0, statement.while
    la   a0, word.return
    jal  ra, is
    bnez a0, statement.return
    jal  ra, expression
statement.semicolon:
    li   a0, ';'
    jal  ra, expect
statement.end:
    ld   ra, 0(sp)
    addi sp, sp, 16
    ret
statement.block:
    jal  ra, next
    jal  ra, block
    j    statement.end
statement.return:
    jal  ra, next
    li   t0, ';'
    beq  s2, t0, return.jump
    jal  ra, value
return.jump:
    la   a0, text.jump
    mv   a1, s10
    jal  ra, emit
    j    statement.semicolon
statement.if:
    sd   s8, 8(sp)          # 两个标签：条件不成立、全部结束
    addi s8, s8, 2
    jal  ra, next
    ld   a0, 8(sp)
    jal  ra, condition
    jal  ra, statement
    la   a0, word.else
    jal  ra, is
    beqz a0, if.end
    jal  ra, next
    la   a0, text.jump
    ld   a1, 8(sp)
    addi a1, a1, 1
    jal  ra, emit
    la   a0, text.label
    ld   a1, 8(sp)
    jal  ra, emit
    jal  ra, statement
    ld   a1, 8(sp)
    addi a1, a1, 1
    j    if.label
if.end:
    ld   a1, 8(sp)
if.label:
    la   a0, text.label
    jal  ra, emit
    j    statement.end
statement.while:
    sd   s8, 8(sp)          # 两个标签：全部结束、回到开头
    addi s8, s8, 2
    jal  ra, next
    la   a0, text.label
    ld   a1, 8(sp)
    addi a1, a1, 1
    jal  ra, emit
    ld   a0, 8(sp)
    jal  ra, condition
    jal  ra, statement
    la   a0, text.jump
    ld   a1, 8(sp)
    addi a1, a1, 1
    jal  ra, emit
    j    if.end

condition:                  # 读 (条件)，不成立就跳到标签 a0
    addi sp, sp, -16
    sd   ra, 0(sp)
    sd   a0, 8(sp)
    li   a0, '('
    jal  ra, expect
    jal  ra, value
    li   a0, ')'
    jal  ra, expect
    la   a0, text.if
    mv   a1, s8
    jal  ra, emit
    la   a0, text.jump
    ld   a1, 8(sp)
    jal  ra, emit
    la   a0, text.label
    mv   a1, s8
    jal  ra, emit
    addi s8, s8, 1
    ld   ra, 0(sp)
    addi sp, sp, 16
    ret

# ---- 表达式 ----

value:                      # 读一个表达式，值放进 a0
    addi sp, sp, -8
    sd   ra, 0(sp)
    jal  ra, expression
    jal  ra, load
    ld   ra, 0(sp)
    addi sp, sp, 8
    ret

load:                       # 如果 a0 里是地址，就取出里面的值
    beqz s0, load.end
    la   a0, text.load1
    li   t0, 1
    beq  s0, t0, load.emit
    la   a0, text.load8
load.emit:
    li   s0, 0
    j    emit
load.end:
    ret

expression:
    addi sp, sp, -16
    sd   ra, 0(sp)
    li   a0, 1
    jal  ra, binary
    li   t0, '='
    bne  s2, t0, expression.end
    beqz s0, fail           # 左边不能赋值
    sd   s0, 8(sp)
    la   a0, text.push
    jal  ra, emit
    jal  ra, next
    jal  ra, value
    la   a0, text.pop
    jal  ra, emit
    la   a0, text.set1
    ld   t1, 8(sp)
    li   t0, 1
    beq  t1, t0, expression.set
    la   a0, text.set8
expression.set:
    jal  ra, emit
    li   s0, 0
expression.end:
    ld   ra, 0(sp)
    addi sp, sp, 16
    ret

binary:                     # 读表达式，运算符的优先级都不低于 a0
    addi sp, sp, -32
    sd   ra, 0(sp)
    sd   a0, 8(sp)
    jal  ra, unary
binary.one:
    jal  ra, operator
    ld   t0, 8(sp)
    bltu a0, t0, binary.end # 0 表示不是运算符，也会在这里结束
    sd   a0, 16(sp)
    sd   a1, 24(sp)
    jal  ra, load
    ld   t0, 16(sp)
    sltiu t0, t0, 3
    bnez t0, binary.short   # 优先级 1 和 2 是 || 和 &&
    la   a0, text.push
    jal  ra, emit
    jal  ra, next
    ld   a0, 16(sp)
    addi a0, a0, 1
    jal  ra, binary
    jal  ra, load
    la   a0, text.pop
    jal  ra, emit
    ld   a0, 24(sp)
    jal  ra, emit
    j    binary.one
binary.short:               # 左边已经决定了结果时，跳过右边
    ld   a0, 24(sp)
    mv   a1, s8
    jal  ra, emit
    la   a0, text.jump
    addi a1, s8, 1
    sd   a1, 24(sp)
    jal  ra, emit
    la   a0, text.label
    mv   a1, s8
    jal  ra, emit
    addi s8, s8, 2
    jal  ra, next
    ld   a0, 16(sp)
    addi a0, a0, 1
    jal  ra, binary
    jal  ra, load
    la   a0, text.truth
    ld   a1, 24(sp)
    jal  ra, emit
    j    binary.one
binary.end:
    ld   ra, 0(sp)
    addi sp, sp, 32
    ret

operator:                   # 在运算符表里找当前符号。a0 = 优先级或 0，a1 = 对应的汇编
    la   a1, operators
operator.one:
    lbu  t0, 0(a1)
    lbu  a0, 1(a1)
    addi a1, a1, 2
    beq  t0, s2, operator.end
    beqz a0, operator.end   # 表结束了
operator.skip:
    lbu  t0, 0(a1)
    addi a1, a1, 1
    bnez t0, operator.skip
    j    operator.one
operator.end:
    ret

unary:
    addi sp, sp, -16
    sd   ra, 0(sp)
    la   a0, text.neg
    li   t0, '-'
    beq  s2, t0, unary.prefix
    la   a0, text.not
    li   t0, '!'
    beq  s2, t0, unary.prefix
    li   t0, '0'
    beq  s2, t0, unary.number
    li   t0, '"'
    beq  s2, t0, unary.string
    li   t0, 'a'
    beq  s2, t0, unary.name
    li   a0, '('
    jal  ra, expect
    jal  ra, expression
    li   a0, ')'
    jal  ra, expect
unary.index:                # 后面可能有 [下标]
    li   t0, '['
    bne  s2, t0, unary.end
    jal  ra, load
    sd   s11, 8(sp)         # 下标里也可能有变量，先记下来
    la   a0, text.push
    jal  ra, emit
    jal  ra, next
    jal  ra, value
    li   a0, ']'
    jal  ra, expect
    ld   s0, 8(sp)
    li   t0, 1
    beq  s0, t0, unary.add
    la   a0, text.times8
    jal  ra, emit
unary.add:
    la   a0, text.pop
    jal  ra, emit
    la   a0, text.add
    jal  ra, emit
    j    unary.index
unary.end:
    ld   ra, 0(sp)
    addi sp, sp, 16
    ret
unary.prefix:
    sd   a0, 8(sp)
    jal  ra, next
    jal  ra, unary
    jal  ra, load
    ld   a0, 8(sp)
    jal  ra, emit
    j    unary.end
unary.number:
    la   a0, text.number
    mv   a1, s3
    jal  ra, emit
    li   s0, 0
    jal  ra, next
    j    unary.end
unary.string:               # 文字放在代码中间，跳过去
    la   a0, text.string
    mv   a1, s8
    mv   a2, s3
    mv   a3, s4
    addi s8, s8, 1
    jal  ra, emit
    li   s0, 0
    jal  ra, next
    j    unary.end
unary.name:
    addi sp, sp, -16
    sd   s3, 0(sp)
    sd   s4, 8(sp)
    jal  ra, next
    ld   a2, 0(sp)
    ld   a3, 8(sp)
    li   t0, '('
    beq  s2, t0, unary.call
    addi sp, sp, 16
    jal  ra, find
    beqz a0, fail           # 没有这个名字
    ld   s11, 32(a0)
    li   s0, 8
    ld   a1, 24(a0)
    ld   t0, 16(a0)
    la   a0, text.address
    beqz t0, unary.emit     # 全局变量
    la   a0, text.local
    li   t1, 1
    beq  t0, t1, unary.emit # 局部变量
    la   a0, text.number
    li   s0, 0              # 常数
unary.emit:
    jal  ra, emit
    j    unary.index
unary.call:                 # 逐个算出参数，压在栈上，最后一起取出来
    jal  ra, next
    addi sp, sp, -8
    sd   zero, 0(sp)        # 参数个数
call.one:
    li   t0, ')'
    beq  s2, t0, call.load
    jal  ra, value
    la   a0, text.push
    jal  ra, emit
    ld   t0, 0(sp)
    addi t0, t0, 1
    sd   t0, 0(sp)
    li   t0, ','
    bne  s2, t0, call.one
    jal  ra, next
    j    call.one
call.load:                  # 栈顶是最后一个参数
    jal  ra, next
call.pop:
    ld   t0, 0(sp)
    beqz t0, call.emit
    addi t0, t0, -1
    sd   t0, 0(sp)
    la   a0, text.argument
    mv   a1, t0
    jal  ra, emit
    j    call.pop
call.emit:
    la   a0, text.call
    ld   a2, 8(sp)
    ld   a3, 16(sp)
    jal  ra, emit
    addi sp, sp, 24
    li   s0, 0
    j    unary.index

# ---- 名字和类型 ----

is_type:                    # 当前符号是类型吗
    addi sp, sp, -8
    sd   ra, 0(sp)
    la   a0, word.long
    jal  ra, is
    bnez a0, is_type.end
    la   a0, word.char
    jal  ra, is
    bnez a0, is_type.end
    la   a0, word.void
    jal  ra, is
is_type.end:
    ld   ra, 0(sp)
    addi sp, sp, 8
    ret

type:                       # 读一个类型。a0 = 作为指针时每个元素的大小
    addi sp, sp, -16
    sd   ra, 0(sp)
    jal  ra, is_type
    beqz a0, fail
    la   a0, word.char
    jal  ra, is
    li   t0, 8
    beqz a0, type.size
    li   t0, 1
type.size:
    sd   t0, 8(sp)
type.star:
    jal  ra, next
    li   t0, '*'
    beq  s2, t0, type.star
    ld   a0, 8(sp)
    ld   ra, 0(sp)
    addi sp, sp, 16
    ret

local:                      # 当前符号是新的局部变量，a0 = 元素大小
    addi sp, sp, -32
    sd   ra, 0(sp)
    sd   a0, 8(sp)
    sd   s3, 16(sp)
    sd   s4, 24(sp)
    li   a0, 'a'
    jal  ra, expect
    addi s9, s9, 8
    li   a1, 1
    ld   a2, 16(sp)
    ld   a3, 24(sp)
    neg  a4, s9
    ld   a5, 8(sp)
    ld   ra, 0(sp)
    addi sp, sp, 32

define:                     # 记下名字 a2、a3。a1 = 种类，a4 = 值，a5 = 元素大小
    sd   a2, 0(s5)
    sd   a3, 8(s5)
    sd   a1, 16(s5)
    sd   a4, 24(s5)
    sd   a5, 32(s5)
    addi s5, s5, 40
    ret

find:                       # 从最新的开始，找 a2、a3 表示的名字。a0 = 找到的项或 0
    mv   a0, s5
find.one:
    beq  a0, s6, find.none
    addi a0, a0, -40
    ld   t0, 8(a0)
    bne  t0, a3, find.one
    ld   t0, 0(a0)
    mv   t1, a2
    add  t2, a2, a3
find.compare:
    beq  t1, t2, find.end
    lbu  t3, 0(t0)
    lbu  t4, 0(t1)
    addi t0, t0, 1
    addi t1, t1, 1
    beq  t3, t4, find.compare
    j    find.one
find.none:
    li   a0, 0
find.end:
    ret

is:                         # 当前符号是 a0 指向的词吗（以 0 结尾）
    li   t0, 'a'
    bne  s2, t0, is.no
    mv   t1, s3
    add  t2, s3, s4
is.one:
    lbu  t3, 0(a0)
    beq  t1, t2, is.end
    lbu  t4, 0(t1)
    bne  t3, t4, is.no
    addi a0, a0, 1
    addi t1, t1, 1
    j    is.one
is.end:
    seqz a0, t3
    ret
is.no:
    li   a0, 0
    ret

# ---- 读符号 ----

expect:                     # 当前符号必须是 a0，读掉它
    bne  s2, a0, fail

next:                       # 读下一个符号
    lbu  s2, 0(s1)
    mv   s3, s1
    beqz s2, next.end       # 0 表示源码结束
    addi s1, s1, 1
    li   t0, '\n'
    bne  s2, t0, next.1
    addi s7, s7, 1
next.1:
    sltiu t0, s2, 33
    bnez t0, next           # 空白
    li   t0, '"'
    beq  s2, t0, next.string
    li   t0, '\''
    beq  s2, t0, next.char
    addi t0, s2, -48
    sltiu t0, t0, 10
    bnez t0, next.number
    ori  t0, s2, 0x20
    addi t0, t0, -97
    sltiu t0, t0, 26
    bnez t0, next.name
    lbu  t1, 0(s1)          # 后面的一个字符
    li   t0, '/'
    bne  s2, t0, next.double
    bne  t1, t0, next.end
next.comment:               # 注释到换行为止
    lbu  t1, 0(s1)
    beqz t1, next
    li   t0, '\n'
    beq  t1, t0, next
    addi s1, s1, 1
    j    next.comment
next.double:                # 两个相同的字符：<< >> && || ==，编号加 128
    bne  s2, t1, next.equal
    li   t0, '<'
    beq  s2, t0, next.two
    li   t0, '>'
    beq  s2, t0, next.two
    li   t0, '&'
    beq  s2, t0, next.two
    li   t0, '|'
    beq  s2, t0, next.two
    li   t0, '='
    beq  s2, t0, next.two
    ret
next.equal:                 # 后面是等号：!= <= >=，编号加 100
    li   t0, '='
    bne  t1, t0, next.end
    li   t0, '!'
    beq  s2, t0, next.with
    li   t0, '<'
    beq  s2, t0, next.with
    li   t0, '>'
    beq  s2, t0, next.with
    ret
next.with:
    addi s2, s2, 100
    addi s1, s1, 1
    ret
next.two:
    addi s2, s2, 128
    addi s1, s1, 1
next.end:
    ret
next.name:                  # 名字，编号是 'a'
    li   s2, 'a'
name.one:
    lbu  t1, 0(s1)
    addi t0, t1, -48
    sltiu t0, t0, 10
    bnez t0, name.more
    li   t0, '_'
    beq  t1, t0, name.more
    ori  t0, t1, 0x20
    addi t0, t0, -97
    sltiu t0, t0, 26
    bnez t0, name.more
    sub  s4, s1, s3
    ret
name.more:
    addi s1, s1, 1
    j    name.one
next.string:                # 文字，编号是 '"'，连同引号一起原样交给汇编器
    lbu  t1, 0(s1)
    addi s1, s1, 1
    beq  t1, s2, string.end
    li   t0, '\\'
    bne  t1, t0, next.string
    addi s1, s1, 1
    j    next.string
string.end:
    sub  s4, s1, s3
    ret
next.char:                  # 单引号里的字符，当作数字
    lbu  s3, 0(s1)
    addi s1, s1, 1
    li   t0, '\\'
    bne  s3, t0, char.end
    lbu  s3, 0(s1)
    addi s1, s1, 1
    li   t0, 'n'
    li   t1, '\n'
    beq  s3, t0, char.set
    li   t0, 't'
    li   t1, '\t'
    beq  s3, t0, char.set
    j    char.end
char.set:
    mv   s3, t1
char.end:
    addi s1, s1, 1          # 后面的单引号
    li   s2, '0'
    ret
next.number:                # 数字，编号是 '0'
    li   t2, 10
    lbu  t1, 0(s1)
    li   t0, 'x'
    bne  t1, t0, number.start
    li   t2, 16
    addi s1, s1, 1
    mv   s3, s1
number.start:
    mv   t3, s3             # 从这里开始读
    li   s3, 0
    li   s2, '0'
number.one:
    lbu  t1, 0(t3)
    addi t0, t1, -48
    sltiu t4, t0, 10
    bnez t4, number.add
    li   t4, 10
    beq  t2, t4, number.end
    addi t0, t1, -97        # 只认小写的 a 到 f
    sltiu t4, t0, 6
    beqz t4, number.end
    addi t0, t0, 10
number.add:
    mul  s3, s3, t2
    add  s3, s3, t0
    addi t3, t3, 1
    j    number.one
number.end:
    mv   s1, t3
    ret

fail:                       # 输出 '?' 和行号，然后结束
    la   a0, text.fail
    mv   a1, s7
    jal  ra, emit
    li   a0, 1
    j    stop

# ---- 输出 ----

emit:                       # 输出 a0 指向的文字，% 换成数字 a1，@ 换成 a2、a3 表示的名字
    addi sp, sp, -40
    sd   ra, 0(sp)
    sd   a0, 8(sp)
    sd   a1, 16(sp)
    sd   a2, 24(sp)
    sd   a3, 32(sp)
emit.one:
    ld   t0, 8(sp)
    lbu  a0, 0(t0)
    beqz a0, emit.end
    addi t0, t0, 1
    sd   t0, 8(sp)
    li   t0, '%'
    beq  a0, t0, emit.number
    li   t0, '@'
    beq  a0, t0, emit.name
    jal  ra, write_char
    j    emit.one
emit.number:
    ld   a0, 16(sp)
    jal  ra, number
    j    emit.one
emit.name:
    ld   t2, 24(sp)
    ld   t3, 32(sp)
    add  t3, t2, t3
name.char:
    beq  t2, t3, emit.one
    lbu  a0, 0(t2)
    addi t2, t2, 1
    jal  ra, write_char
    j    name.char
emit.end:
    ld   ra, 0(sp)
    addi sp, sp, 40
    ret

number:                     # 输出数字 a0
    addi sp, sp, -32        # 最多 20 位数字，从后往前写在栈上
    sd   ra, 24(sp)
    mv   t2, a0
    bgez t2, number.digits
    li   a0, '-'
    jal  ra, write_char
    neg  t2, t2
number.digits:
    addi t3, sp, 24
number.digit:
    li   t0, 10
    remu t1, t2, t0
    divu t2, t2, t0
    addi t1, t1, 48
    addi t3, t3, -1
    sb   t1, 0(t3)
    bnez t2, number.digit
number.write:
    lbu  a0, 0(t3)
    jal  ra, write_char
    addi t3, t3, 1
    addi t0, sp, 24
    bne  t3, t0, number.write
    ld   ra, 24(sp)
    addi sp, sp, 32
    ret

# ---- 文字 ----

word.enum:
    .ascii "enum"
    .byte 0
word.long:
    .ascii "long"
    .byte 0
word.char:
    .ascii "char"
    .byte 0
word.void:
    .ascii "void"
    .byte 0
word.if:
    .ascii "if"
    .byte 0
word.else:
    .ascii "else"
    .byte 0
word.while:
    .ascii "while"
    .byte 0
word.return:
    .ascii "return"
    .byte 0

text.fail:
    .ascii "?%\n"
    .byte 0
text.global:
    .ascii "\t.balign 8, 0\n@:\t.dword 0\n"
    .byte 0
text.enter:
    .ascii "\t.balign 4, 0\n@:\n\taddi sp, sp, -16\n\tsd ra, 8(sp)\n\tsd s0, 0(sp)\n\tmv s0, sp\n\tj .L%\n"
    .byte 0
text.leave:
    .ascii ".L%:\n\tmv sp, s0\n\tld ra, 8(sp)\n\tld s0, 0(sp)\n\taddi sp, sp, 16\n\tret\n"
    .byte 0
text.grow:
    .ascii "\tli t0, %\n\tadd sp, sp, t0\n"
    .byte 0
text.save:
    .ascii "\tsd a%, "
    .byte 0
text.frame:
    .ascii "%(s0)\n"
    .byte 0
text.store:
    .ascii "\tsd a0, %(s0)\n"
    .byte 0
text.label:
    .ascii ".L%:\n"
    .byte 0
text.jump:
    .ascii "\tj .L%\n"
    .byte 0
text.if:
    .ascii "\tbnez a0, .L%\n"
    .byte 0
text.load1:
    .ascii "\tlbu a0, 0(a0)\n"
    .byte 0
text.load8:
    .ascii "\tld a0, 0(a0)\n"
    .byte 0
text.set1:
    .ascii "\tandi a0, a0, 255\n\tsb a0, 0(t0)\n"
    .byte 0
text.set8:
    .ascii "\tsd a0, 0(t0)\n"
    .byte 0
text.push:
    .ascii "\taddi sp, sp, -8\n\tsd a0, 0(sp)\n"
    .byte 0
text.pop:
    .ascii "\tld t0, 0(sp)\n\taddi sp, sp, 8\n"
    .byte 0
text.truth:
    .ascii "\tsnez a0, a0\n.L%:\n"
    .byte 0
text.neg:
    .ascii "\tneg a0, a0\n"
    .byte 0
text.not:
    .ascii "\tseqz a0, a0\n"
    .byte 0
text.times8:
    .ascii "\tslli a0, a0, 3\n"
    .byte 0
text.add:
    .ascii "\tadd a0, t0, a0\n"
    .byte 0
text.number:
    .ascii "\tli a0, %\n"
    .byte 0
text.local:
    .ascii "\taddi a0, s0, %\n"
    .byte 0
text.address:
    .ascii "\tla a0, @\n"
    .byte 0
text.string:
    .ascii "\tjal a0, .L%\n\t.ascii @\n\t.byte 0\n\t.balign 4, 0\n.L%:\n"
    .byte 0
text.argument:
    .ascii "\tld a%, 0(sp)\n\taddi sp, sp, 8\n"
    .byte 0
text.call:
    .ascii "\tjal ra, @\n"
    .byte 0

operators:                  # 符号、优先级、对应的汇编。两个字符的符号见 next
    .byte 252, 1            # ||
    .ascii "\tsnez a0, a0\n\tbeqz a0, .L%\n"
    .byte 0
    .byte 166, 2            # &&
    .ascii "\tsnez a0, a0\n\tbnez a0, .L%\n"
    .byte 0
    .byte '|', 3
    .ascii "\tor a0, t0, a0\n"
    .byte 0
    .byte '^', 4
    .ascii "\txor a0, t0, a0\n"
    .byte 0
    .byte '&', 5
    .ascii "\tand a0, t0, a0\n"
    .byte 0
    .byte 189, 6            # ==
    .ascii "\tsub a0, t0, a0\n\tseqz a0, a0\n"
    .byte 0
    .byte 133, 6            # !=
    .ascii "\tsub a0, t0, a0\n\tsnez a0, a0\n"
    .byte 0
    .byte '<', 7
    .ascii "\tslt a0, t0, a0\n"
    .byte 0
    .byte '>', 7
    .ascii "\tslt a0, a0, t0\n"
    .byte 0
    .byte 160, 7            # <=
    .ascii "\tslt a0, a0, t0\n\txori a0, a0, 1\n"
    .byte 0
    .byte 162, 7            # >=
    .ascii "\tslt a0, t0, a0\n\txori a0, a0, 1\n"
    .byte 0
    .byte 188, 8            # <<
    .ascii "\tsll a0, t0, a0\n"
    .byte 0
    .byte 190, 8            # >>
    .ascii "\tsra a0, t0, a0\n"
    .byte 0
    .byte '+', 9
    .ascii "\tadd a0, t0, a0\n"
    .byte 0
    .byte '-', 9
    .ascii "\tsub a0, t0, a0\n"
    .byte 0
    .byte '*', 10
    .ascii "\tmul a0, t0, a0\n"
    .byte 0
    .byte '/', 10
    .ascii "\tdiv a0, t0, a0\n"
    .byte 0
    .byte '%', 10
    .ascii "\trem a0, t0, a0\n"
    .byte 0
    .byte 0, 0              # 表结束
