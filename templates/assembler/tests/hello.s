# 用汇编写的 hello：输出一行字，然后关机。
start:
    lui  t0, 0x10000        # 串口
    la   t1, text
loop:
    lbu  t2, 0(t1)
    beqz t2, done
wait:
    lbu  t3, 5(t0)          # 等串口空闲
    andi t3, t3, 0x20
    beqz t3, wait
    sb   t2, 0(t0)
    addi t1, t1, 1
    j    loop
done:
    lui  t0, 0x100          # QEMU 的测试设备
    li   t1, 0x5555         # 正常关机
    sw   t1, 0(t0)
hang:
    j    hang
text:
    .ascii "hello, assembler\n"
    .byte 0
