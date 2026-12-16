// 把语言的每一种写法都用一遍，输出一串数字。结果要和普通的 C 编译器相同。

long read_char();
void write_char(long c);
void *alloc(long size);
void stop(long code);

void print(char *s) { while (*s) { write_char(*s); s = s + 1; } }

void number(long n) {
    if (n < 0) { write_char('-'); if (n <= -10) number(-(n / 10)); write_char('0' - n % 10); return; }
    if (n >= 10) number(n / 10);
    write_char('0' + n % 10);
}

void show(char *what, long n) { print(what); print(" = "); number(n); write_char('\n'); }

enum { ZERO, ONE, TEN = 10, ELEVEN, MINUS = -5, NEXT, };
enum { ALSO_TEN = TEN };

/* 全局变量 */
long g;
long g5 = 5;
long negative = -7;
long from_enum = ELEVEN;
long big = 0x7fffffffffffffff;
char byte = 200;
char *nothing = 0;
long table[100];
char bytes[10];
char after = 'x';       /* 前面的数组长度不是 8 的倍数 */
char *words[3];

/* 先声明，后定义 */
long is_odd(long n);
long is_even(long n) { if (n == 0) return 1; return is_odd(n - 1); }
long is_odd(long n) { if (n == 0) return 0; return is_even(n - 1); }

long eight(long a, long b, long c, long d, long e, long f, long h, long i) {
    return a + b * 10 + c * 100 + d * 1000 + e * 10000 + f * 100000 + h * 1000000 + i * 10000000;
}
char narrow(long n) { return n; }
long low(char c) { return c; }
long *cell(long i) { return &table[i]; }
long count(long n) { g = g + 1; return n; }
void swap(long *a, long *b) { long t = *a; *a = *b; *b = t; }
void early(long n) { if (n) return; print("early\n"); }

void arithmetic() {
    long a = 17; long b = -5;
    show("add", a + b); show("sub", a - b); show("mul", a * b); show("div", a / b); show("rem", a % b);
    show("rem2", b % a); show("div2", b / 2); show("and", a & b); show("or", a | b); show("xor", a ^ b);
    show("shl", b << 3); show("shr", b >> 1); show("neg", -a); show("not", ~a); show("lnot", !a); show("lnot0", !!a);
    show("big", big); show("big+1", big + 1); show("large", 0x123456789abcdef); show("edge", 2147483647L + 1);
    show("edge2", -2147483648L); show("edge3", 4294967296); show("edge4", 0xfffffffff800L); show("suffix", 1L << 40);
    show("chars", 'a' + '\n' + '\\' + '\'' + '"' + '\t' + ' ');
}

void precedence() {
    show("p1", 2 + 3 * 4 - 10 / 5 % 3); show("p2", (2 + 3) * 4); show("p3", 1 << 2 + 1); show("p4", 10 - 3 - 2);
    show("p5", 7 & 3 == 3); show("p6", 1 | 2 ^ 3 & 2); show("p7", 5 > 3 == 1); show("p8", -3 * -2);
    show("p9", 100 / 10 / 5); show("p10", !0 + 1); show("p11", ~1 & 3); show("p12", 1 || 0 && 0); show("p13", 2 < 3 && 3 < 2 || 1);
}

void comparisons() {
    long values[4]; values[0] = -1; values[1] = 0; values[2] = 1; values[3] = big;
    long bits = 0;
    for (long i = 0; i < 4; i = i + 1)
        for (long j = 0; j < 4; j = j + 1) {
            long a = values[i]; long b = values[j];
            bits = (a < b) + 2 * (a > b) + 4 * (a <= b) + 8 * (a >= b) + 16 * (a == b) + 32 * (a != b);
            number(bits); write_char(' ');
        }
    write_char('\n');
}

void logic() {
    g = 0;
    show("and", count(0) && count(1)); show("calls", g); show("and", count(2) && count(3)); show("calls", g);
    show("or", count(0) || count(4)); show("calls", g); show("or", count(5) || count(6)); show("calls", g);
}

void control() {
    long total = 0;
    long i = 0;
    while (1) {
        i = i + 1;
        if (i == 3) continue;
        if (i > 6) break;
        for (long j = 0; ; j = j + 1) { if (j == 2) continue; if (j >= i) break; total = total + j; }
    }
    show("loops", total); show("i", i);
    for (i = 10; i; i = i - 1) ;
    show("empty", i);
    for (;;) break;
    if (i) print("no\n"); else if (i == 0) print("else if\n"); else print("no\n");
    if (1) if (0) print("no\n"); else print("inner else\n");
    { long i = 99; { long i = 100; show("inner", i); } show("middle", i); }
    show("outer", i);
    early(1); early(0);
    ;
}

void pointers() {
    long a = 1; long b = 2; swap(&a, &b); show("a", a); show("b", b);
    long *p = table; long i;
    for (i = 0; i < 100; i = i + 1) p[i] = i * i;
    show("index", table[9]); show("deref", *(p + 7)); show("star", *&table[3]); show("move", *(p + 50 - 45));
    p = &table[20]; show("diff", p - table); show("back", p[-1]); show("less", table < p); show("same", p - 20 == table);
    *cell(4) = 1234; show("cell", table[4]); cell(5)[1] = 77; show("cell6", table[6]);
    long **pp = &p; **pp = 5; *pp = *pp + 1; show("pp", table[20] + p[0]);
    words[0] = "zero"; words[1] = "one\ttab \"quote\" \\ 中文"; words[2] = words[0] + 2;
    print(words[1]); write_char('\n'); print(words[2]); write_char('\n'); show("wp", words[1][2]);
    char *s = "abc"; show("s1", s[1]); show("literal", "xyz"[2]); show("length", &s[3] - s);
    void *v = p; long *q = v; show("void", q == p); show("null", nothing == 0); show("null2", !nothing); show("null3", 0 != s);
    if (s) print("pointer is true\n");
    long address = (long)p; show("cast", *(long *)address == *p); show("cast2", *((char *)&g5)); show("cast3", (char)511);
    s = alloc(3); s[0] = 'h'; s[1] = 'i'; s[2] = 0; print(s); write_char('\n');
}

void characters() {
    char c = 300; show("c", c); c = c - 45; show("wrap", c); show("value", c = 513); show("byte", byte); show("narrow", narrow(1000));
    show("low", low(258)); char d; char e = 1; d = 255; e = e + 1; show("d", d); show("e", e);
    for (long i = 0; i < 10; i = i + 1) bytes[i] = i * 30;
    show("bytes", bytes[9]); show("after", after); bytes[0] = bytes[1] = 7; show("chain", bytes[0] + bytes[1]);
}

void frames() {
    char small[3]; long large[400]; char tail = 9; long last = 8;
    small[0] = 1; small[1] = 2; small[2] = 3; large[0] = 4; large[399] = 5;
    show("frame", small[0] + small[1] * 10 + small[2] * 100 + large[0] * 1000 + large[399] * 10000 + tail * 100000 + last * 1000000);
}

long main() {
    show("enum", ZERO + ONE * 10 + ELEVEN * 100 + ALSO_TEN * 10000); show("enum2", MINUS); show("enum3", NEXT);
    show("g", g); show("g5", g5); show("negative", negative); show("from_enum", from_enum);
    arithmetic(); precedence(); comparisons(); logic(); control(); pointers(); characters(); frames();
    show("recursion", is_even(10) * 10 + is_odd(7)); show("eight", eight(1, 2, 3, 4, 5, 6, 7, 8));
    show("nested", eight(1, eight(0, 0, 0, 0, 0, 0, 0, 0), 3, eight(1, 0, 0, 0, 0, 0, 0, 0), 5, 6, 7, 8));
    long c; long sum = 0;
    while ((c = read_char()) >= 0) sum = sum * 7 + c;
    show("input", sum);
    return 3;
}
