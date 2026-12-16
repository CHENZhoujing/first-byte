/* 在普通电脑上代替 start.s，让同一份源码能用现有的 C 编译器编译，用来交叉验证。
   编译时加上 -Dmain=program_main，因为标准 C 的 main 必须返回 int。 */
#include <stdio.h>
#include <stdlib.h>
#undef main

long program_main(void);

long read_char(void) { int c = getchar(); return c == 4 ? -1 : c; }
void write_char(long c) { putchar((int)c); }
void *alloc(long size) { return malloc((size_t)size); }
void stop(long code) { fflush(stdout); exit((int)code); }

int main(void) { stop(program_main()); return 0; }
