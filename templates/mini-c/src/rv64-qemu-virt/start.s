# 小语言的运行环境：准备好栈，调用 main，再提供四个基本函数。
# 把它放在编译结果的前面，一起交给汇编器。
#
#   long  read_char()          从串口读一个字符；输入结束时返回 -1
#   void  write_char(long c)   向串口写一个字符
#   void *alloc(long size)     取一块内存，不能归还，内容不保证是 0
#   void  stop(long code)      关机，code 是退出码，0 表示成功
#
# 内存（从程序开头算起）：16 MiB 以下是程序和往下长的栈，以上由 alloc 分配。

start:
    la   sp, start
    lui  t0, 0x1000         # 16 MiB
    add  sp, sp, t0
    la   t0, start.free
    sd   sp, 0(t0)
    jal  ra, main           # main 的返回值就是退出码

stop:
    lui  t0, 0x100          # QEMU 的测试设备
    li   t1, 0x5555         # 正常关机
    beqz a0, stop.1
    slli t1, a0, 16         # 失败，退出码放在高 16 位
    li   t2, 0x3333
    or   t1, t1, t2
stop.1:
    sw   t1, 0(t0)
stop.2:
    j    stop.2

read_char:
    lui  t0, 0x10000        # 串口
read_char.1:
    lbu  t1, 5(t0)
    andi t1, t1, 1          # 有数据吗
    beqz t1, read_char.1
    lbu  a0, 0(t0)
    li   t1, 4              # EOT
    bne  a0, t1, read_char.2
    li   a0, -1
read_char.2:
    ret

write_char:
    lui  t0, 0x10000        # 串口
write_char.1:
    lbu  t1, 5(t0)
    andi t1, t1, 0x20       # 可以发送吗
    beqz t1, write_char.1
    sb   a0, 0(t0)
    ret

alloc:
    la   t0, start.free
    ld   t1, 0(t0)
    addi a0, a0, 7          # 大小补齐到 8 的倍数
    andi a0, a0, -8
    add  a0, a0, t1
    sd   a0, 0(t0)
    mv   a0, t1
    ret

    .balign 8, 0
start.free:
    .dword 0                # 下一块空闲内存
