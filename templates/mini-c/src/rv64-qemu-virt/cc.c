// 小语言的编译器：从串口读入源码，输出汇编。语言的规格见 ../../README.md。
//
// 它用自己的语言写成，并且只用到了其中一部分，这样第一份编译器 cc0.s 可以更小：
// 没有 for、break、continue、数组、类型转换，也没有单独的 * 和 &，指针只用 p[i] 的形式。
//
// 做法：从头到尾只读一遍，读到什么就立刻输出对应的汇编，不建语法树。
// 每个表达式的结果都放在 a0；算第二个操作数之前，先把第一个压到栈上。

// 这四个函数由 start.s 提供
long read_char();
void write_char(long c);
void *alloc(long size);
void stop(long code);

// 符号。单个字符的符号用字符本身表示，其余的从 256 开始
enum {
    NUMBER = 256, NAME, STRING, EQUAL, NOT_EQUAL, LESS_EQUAL, GREATER_EQUAL,
    SHIFT_LEFT, SHIFT_RIGHT, AND_AND, OR_OR, END
};

// 类型。每多一层指针就加上 POINTER，例如 char ** 是 CHAR + POINTER + POINTER
enum { CHAR, LONG, VOID, POINTER = 4 };

// 名字代表什么
enum { GLOBAL, GLOBAL_ARRAY, LOCAL, LOCAL_ARRAY, FUNCTION, CONSTANT };

char *text;             // 源码，以 0 结尾
long at;                // 下一个要读的位置
long line;              // at 所在的行号

long token;             // 当前符号
long token_line;        // 它所在的行号
long token_start;       // 它在 text 里的位置
long token_length;      // 它的长度
long number;            // 如果是数字，它的数值

char *out;              // 输出的汇编，全部成功后才送出去
long out_at;
long labels;            // 下一个可用的标签编号

long *name_start;       // 名字表，每个名字占一格
long *name_length;
long *name_kind;
long *name_type;
long *name_value;       // 常量的值、局部变量的位置，或者函数参数在 params 里的位置
long names;
long scope;             // 当前这层大括号里的名字从哪里开始

long *params;           // 每个函数依次存放：参数个数、每个参数的类型、是否已有函数体
long params_at;

long type;              // 刚算完的表达式是什么类型
long lvalue;            // 1 表示 a0 里是地址，还没有取出里面的值
long zero;              // 1 表示刚算完的是数字 0，可以当空指针用

long frame;             // 当前函数的局部变量一共占多少字节
long result;            // 当前函数的返回类型
long return_label;
long break_label;       // 0 表示不在循环里
long continue_label;

void expression();
void statement();
void unary();

// ---- 输出 ----

void emit_char(long c) {
    out[out_at] = c;
    out_at = out_at + 1;
}

void emit_number(long n) {
    if (n < 0) {
        emit_char('-');
        if (n < -9) emit_number(-(n / 10));
        emit_char('0' - n % 10);
        return;
    }
    if (n > 9) emit_number(n / 10);
    emit_char('0' + n % 10);
}

// 输出 s，其中的 % 换成数字 n
void emit(char *s, long n) {
    long i = 0;
    while (s[i]) {
        if (s[i] == '%') emit_number(n);
        else emit_char(s[i]);
        i = i + 1;
    }
}

// 输出源码里的一段文字
void emit_text(long start, long length) {
    long i = 0;
    while (i < length) {
        emit_char(text[start + i]);
        i = i + 1;
    }
}

// 输出 '?'、行号和原因，然后结束。已经生成的汇编全部作废
void error(char *reason) {
    out_at = 0;
    emit("?% ", token_line);
    emit(reason, 0);
    emit_char('\n');
    long i = 0;
    while (i < out_at) {
        write_char(out[i]);
        i = i + 1;
    }
    stop(1);
}

// ---- 读符号 ----

long is_digit(long c) {
    return c >= '0' && c <= '9';
}

long is_letter(long c) {
    return c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c == '_';
}

// 十六进制数字的数值，不是的话返回 16
long digit_value(long c) {
    if (is_digit(c)) return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return 16;
}

void skip_blanks() {
    long again = 1;
    while (again) {
        again = 0;
        while (text[at] == ' ' || text[at] == '\t' || text[at] == 13 || text[at] == '\n') {
            if (text[at] == '\n') line = line + 1;
            at = at + 1;
        }
        if (text[at] == '/' && text[at + 1] == '/') {
            while (text[at] && text[at] != '\n') at = at + 1;
            again = 1;
        }
        if (text[at] == '/' && text[at + 1] == '*') {
            token_line = line;
            at = at + 2;
            while (text[at] != '*' || text[at + 1] != '/') {
                if (!text[at]) error("注释没有结束");
                if (text[at] == '\n') line = line + 1;
                at = at + 1;
            }
            at = at + 2;
            again = 1;
        }
    }
}

void read_number() {
    long base = 10;
    if (text[at] == '0') {
        if (is_digit(text[at + 1])) error("数字不能以 0 开头");
        if (text[at + 1] == 'x') {
            base = 16;
            at = at + 2;
            if (digit_value(text[at]) == 16) error("0x 后面没有数字");
        }
    }
    number = 0;
    while (digit_value(text[at]) < base) {
        if (number >> 59) error("数字太大");
        number = number * base + digit_value(text[at]);
        at = at + 1;
    }
    if (text[at] == 'L') at = at + 1;
    if (is_letter(text[at]) || is_digit(text[at])) error("数字后面紧跟着字母");
}

// 读引号里的一个字符，返回它的数值
long read_quoted() {
    long c = text[at];
    if (!c || c == '\n') error("引号没有结束");
    at = at + 1;
    if (c != '\\') return c;
    c = text[at];
    at = at + 1;
    if (c == 'n') return '\n';
    if (c == 't') return '\t';
    if (c != '\\' && c != '\'' && c != '"') error("不认识的转义");
    return c;
}

// 如果后面是字符 c，就把它并进当前符号，返回 1
long follow(long c) {
    if (text[at] != c) return 0;
    at = at + 1;
    return 1;
}

// 读下一个符号
void next() {
    skip_blanks();
    long c = text[at];
    token_line = line;
    token_start = at;
    token = c;
    if (!c) token = END;
    else if (is_digit(c)) {
        token = NUMBER;
        read_number();
    } else if (is_letter(c)) {
        token = NAME;
        while (is_letter(text[at]) || is_digit(text[at])) at = at + 1;
    } else if (c == '\'') {
        token = NUMBER;
        at = at + 1;
        if (text[at] == '\'') error("引号里没有字符");
        number = read_quoted();
        if (!follow('\'')) error("单引号里只能有一个字符");
    } else if (c == '"') {
        token = STRING;
        at = at + 1;
        while (text[at] != '"') read_quoted();
        at = at + 1;
    } else {
        at = at + 1;
        if (c == '=' && follow('=')) token = EQUAL;
        else if (c == '!' && follow('=')) token = NOT_EQUAL;
        else if (c == '<' && follow('=')) token = LESS_EQUAL;
        else if (c == '>' && follow('=')) token = GREATER_EQUAL;
        else if (c == '<' && follow('<')) token = SHIFT_LEFT;
        else if (c == '>' && follow('>')) token = SHIFT_RIGHT;
        else if (c == '&' && follow('&')) token = AND_AND;
        else if (c == '|' && follow('|')) token = OR_OR;
        else {
            char *known = "+-*/%&|^!~<>=(){}[],;";
            long i = 0;
            while (known[i] && known[i] != c) i = i + 1;
            if (!known[i]) error("不认识的字符");
        }
    }
    token_length = at - token_start;
}

// 如果当前符号是 t，就读掉它，返回 1
long accept(long t) {
    if (token != t) return 0;
    next();
    return 1;
}

void expect(long t, char *reason) {
    if (!accept(t)) error(reason);
}

// 当前符号是不是 word 这个词
long is(char *word) {
    if (token != NAME) return 0;
    long i = 0;
    while (i < token_length) {
        if (text[token_start + i] != word[i]) return 0;
        i = i + 1;
    }
    return word[i] == 0;
}

long accept_word(char *word) {
    if (!is(word)) return 0;
    next();
    return 1;
}

// ---- 名字 ----

// 查找当前符号代表的名字，从最里层开始，一直找到 from。找不到返回 -1
long find(long from) {
    long i = names - 1;
    while (i >= from) {
        if (name_length[i] == token_length) {
            long k = 0;
            while (k < token_length && text[name_start[i] + k] == text[token_start + k]) k = k + 1;
            if (k == token_length) return i;
        }
        i = i - 1;
    }
    return -1;
}

long is_keyword() {
    return is("long") || is("char") || is("void") || is("enum") || is("if") || is("else") || is("while")
        || is("for") || is("return") || is("break") || is("continue");
}

// 当前符号必须是一个新名字。记下它，然后读掉
long define(long kind, long name_is, long value) {
    if (token != NAME || is_keyword()) error("这里需要一个名字");
    if (find(scope) >= 0) error("名字重复定义");
    if (names == 10000) error("名字太多");
    name_start[names] = token_start;
    name_length[names] = token_length;
    name_kind[names] = kind;
    name_type[names] = name_is;
    name_value[names] = value;
    names = names + 1;
    next();
    return names - 1;
}

void emit_name(long i) {
    emit_text(name_start[i], name_length[i]);
}

// ---- 类型 ----

long is_type() {
    return is("long") || is("char") || is("void");
}

long read_type() {
    long t = VOID;
    if (accept_word("long")) t = LONG;
    else if (accept_word("char")) t = CHAR;
    else if (!accept_word("void")) error("这里需要一个类型");
    while (accept('*')) t = t + POINTER;
    return t;
}

long size_of(long t) {
    if (t == VOID) error("void 没有大小");
    if (t == CHAR) return 1;
    return 8;
}

// 刚算完的值，能放进 to 类型吗
void must_fit(long to) {
    if (type == to && type != VOID) return;
    if (type < POINTER && to < POINTER && type != VOID && to != VOID) return;
    if (type >= POINTER && to >= POINTER && (type == VOID + POINTER || to == VOID + POINTER)) return;
    if (to >= POINTER && zero) return;
    error("类型不符");
}

void must_be_number(long t) {
    if (t != LONG && t != CHAR) error("这里需要一个数字");
}

// ---- 表达式 ----

void set(long t, long is_lvalue) {
    type = t;
    lvalue = is_lvalue;
    zero = 0;
}

void push() {
    emit("\taddi sp, sp, -8\n\tsd a0, 0(sp)\n", 0);
}

void pop() {
    emit("\tld t0, 0(sp)\n\taddi sp, sp, 8\n", 0);
}

// 如果 a0 里是地址，就取出里面的值
void load() {
    if (lvalue) {
        if (type == CHAR) emit("\tlbu a0, 0(a0)\n", 0);
        else emit("\tld a0, 0(a0)\n", 0);
        lvalue = 0;
    }
    if (type == VOID) error("这里需要一个值");
}

// 读一个表达式，把它的值放进 a0
void value() {
    expression();
    load();
}

// a0 = n。汇编器的 li 只支持 32 位，更大的数要拼起来
void constant(long n) {
    if (n >> 31 == 0 || n >> 31 == -1) {
        emit("\tli a0, %\n", n);
        return;
    }
    long low = n & 4095;
    if (low > 2047) low = low - 4096;
    constant((n - low) >> 12);
    emit("\tslli a0, a0, 12\n\taddi a0, a0, %\n", low);
}

// a0 乘以 t 类型的大小
void scale(long t) {
    if (size_of(t) == 8) emit("\tslli a0, a0, 3\n", 0);
}

// 当前符号是文字。把它放在代码中间，跳过去，a0 = 它的地址
void string() {
    emit("\tj .L%\n", labels);
    emit(".L%:\t.ascii ", labels + 1);
    emit_text(token_start, token_length);
    emit("\n\t.byte 0\n\t.balign 4, 0\n.L%:\n", labels);
    emit("\tla a0, .L%\n", labels + 1);
    labels = labels + 2;
    next();
    set(CHAR + POINTER, 0);
}

void call(long function) {
    long expected = name_value[function];
    long count = 0;
    while (token != ')') {
        if (count == params[expected]) error("参数太多");
        value();
        must_fit(params[expected + 1 + count]);
        push();
        count = count + 1;
        if (token != ')') {
            expect(',', "参数之间需要逗号");
            if (token == ')') error("逗号后面没有参数");
        }
    }
    next();
    if (count < params[expected]) error("参数太少");
    long i = 0;
    while (i < count) {
        emit("\tld a%, ", i);
        emit("%(sp)\n", 8 * (count - 1 - i));
        i = i + 1;
    }
    if (count) emit("\taddi sp, sp, %\n", 8 * count);
    emit("\tjal ra, ", 0);
    emit_name(function);
    emit_char('\n');
    set(name_type[function], 0);
}

void name() {
    if (is_keyword()) error("这里需要一个值");
    long i = find(0);
    if (i < 0) error("没有定义这个名字");
    next();
    long kind = name_kind[i];
    if (accept('(')) {
        if (kind != FUNCTION) error("这不是函数");
        call(i);
        return;
    }
    if (kind == FUNCTION) error("函数后面需要括号");
    if (kind == CONSTANT) {
        constant(name_value[i]);
        set(LONG, 0);
        return;
    }
    if (kind == LOCAL || kind == LOCAL_ARRAY) {
        if (name_value[i] <= 2048) emit("\taddi a0, s0, %\n", -name_value[i]);
        else emit("\tli a0, %\n\tadd a0, a0, s0\n", -name_value[i]);
    } else {
        emit("\tla a0, ", 0);
        emit_name(i);
        emit_char('\n');
    }
    if (kind == LOCAL_ARRAY || kind == GLOBAL_ARRAY) set(name_type[i] + POINTER, 0);
    else set(name_type[i], 1);
}

// 括号里是类型时，是类型转换；否则是普通的括号
void parenthesis() {
    if (is_type()) {
        long t = read_type();
        expect(')', "类型后面需要 )");
        unary();
        load();
        if (t == VOID) error("不能转换成 void");
        if (t == CHAR) emit("\tandi a0, a0, 255\n", 0);
        set(t, 0);
        return;
    }
    expression();
    expect(')', "这里需要 )");
}

void unary() {
    if (accept('-')) {
        unary();
        load();
        must_be_number(type);
        emit("\tneg a0, a0\n", 0);
        set(LONG, 0);
        return;
    }
    if (accept('~')) {
        unary();
        load();
        must_be_number(type);
        emit("\tnot a0, a0\n", 0);
        set(LONG, 0);
        return;
    }
    if (accept('!')) {
        unary();
        load();
        emit("\tseqz a0, a0\n", 0);
        set(LONG, 0);
        return;
    }
    if (accept('*')) {
        unary();
        load();
        if (type < POINTER) error("* 后面需要一个指针");
        size_of(type - POINTER);
        set(type - POINTER, 1);
        return;
    }
    if (accept('&')) {
        unary();
        if (!lvalue) error("& 后面需要一个变量");
        set(type + POINTER, 0);
        return;
    }
    if (token == NUMBER) {
        constant(number);
        set(LONG, 0);
        zero = number == 0;
        next();
    } else if (token == STRING) string();
    else if (token == NAME) name();
    else if (accept('(')) parenthesis();
    else error("这里需要一个值");
    while (accept('[')) {
        load();
        long t = type;
        if (t < POINTER) error("[ 前面需要一个指针或数组");
        push();
        value();
        must_be_number(type);
        expect(']', "这里需要 ]");
        scale(t - POINTER);
        pop();
        emit("\tadd a0, t0, a0\n", 0);
        set(t - POINTER, 1);
    }
}

// 运算符的优先级，数字越大越先算。0 表示不是运算符
long priority(long t) {
    if (t == OR_OR) return 1;
    if (t == AND_AND) return 2;
    if (t == '|') return 3;
    if (t == '^') return 4;
    if (t == '&') return 5;
    if (t == EQUAL || t == NOT_EQUAL) return 6;
    if (t == '<' || t == '>' || t == LESS_EQUAL || t == GREATER_EQUAL) return 7;
    if (t == SHIFT_LEFT || t == SHIFT_RIGHT) return 8;
    if (t == '+' || t == '-') return 9;
    if (t == '*' || t == '/' || t == '%') return 10;
    return 0;
}

// 比较 t0 和 a0，结果是 0 或 1
void compare(long operator, long left, long left_zero) {
    if (left >= POINTER || type >= POINTER) {
        if (!left_zero) must_fit(left);
        else if (type < POINTER) error("类型不符");
    }
    // 指针按无符号比较，数字按有符号比较
    char *less = "\tslt a0, t0, a0\n";
    char *greater = "\tslt a0, a0, t0\n";
    if (left >= POINTER || type >= POINTER) {
        less = "\tsltu a0, t0, a0\n";
        greater = "\tsltu a0, a0, t0\n";
    }
    if (operator == EQUAL) emit("\tsub a0, t0, a0\n\tseqz a0, a0\n", 0);
    if (operator == NOT_EQUAL) emit("\tsub a0, t0, a0\n\tsnez a0, a0\n", 0);
    if (operator == '<' || operator == GREATER_EQUAL) emit(less, 0);
    if (operator == '>' || operator == LESS_EQUAL) emit(greater, 0);
    if (operator == LESS_EQUAL || operator == GREATER_EQUAL) emit("\txori a0, a0, 1\n", 0);
    set(LONG, 0);
}

// 左边在 t0，右边在 a0，算出结果
void operate(long operator, long left, long left_zero) {
    long level = priority(operator);
    if (level == 6 || level == 7) {
        compare(operator, left, left_zero);
        return;
    }
    if (left >= POINTER && (operator == '+' || operator == '-')) {
        if (operator == '-' && type == left) {
            emit("\tsub a0, t0, a0\n", 0);
            if (size_of(left - POINTER) == 8) emit("\tsrai a0, a0, 3\n", 0);
            set(LONG, 0);
            return;
        }
        must_be_number(type);
        scale(left - POINTER);
        if (operator == '+') emit("\tadd a0, t0, a0\n", 0);
        else emit("\tsub a0, t0, a0\n", 0);
        set(left, 0);
        return;
    }
    must_be_number(left);
    must_be_number(type);
    if (operator == '+') emit("\tadd", 0);
    if (operator == '-') emit("\tsub", 0);
    if (operator == '*') emit("\tmul", 0);
    if (operator == '/') emit("\tdiv", 0);
    if (operator == '%') emit("\trem", 0);
    if (operator == '&') emit("\tand", 0);
    if (operator == '|') emit("\tor", 0);
    if (operator == '^') emit("\txor", 0);
    if (operator == SHIFT_LEFT) emit("\tsll", 0);
    if (operator == SHIFT_RIGHT) emit("\tsra", 0);
    emit(" a0, t0, a0\n", 0);
    set(LONG, 0);
}

// 左边已经在 a0。&& 左边是 0、|| 左边不是 0 时，跳过右边
void shortcut(long operator) {
    long right = labels;
    long done = labels + 1;
    labels = labels + 2;
    emit("\tsnez a0, a0\n", 0);
    if (operator == AND_AND) emit("\tbnez a0, .L%\n", right);
    else emit("\tbeqz a0, .L%\n", right);
    emit("\tj .L%\n", done);
    emit(".L%:\n", right);
    next();
}

// 读一个表达式，其中的运算符优先级都不低于 lowest
void binary(long lowest) {
    unary();
    while (priority(token) >= lowest) {
        long operator = token;
        load();
        long left = type;
        long left_zero = zero;
        if (operator == AND_AND || operator == OR_OR) {
            long done = labels + 1;
            shortcut(operator);
            binary(priority(operator) + 1);
            load();
            emit("\tsnez a0, a0\n", 0);
            emit(".L%:\n", done);
            set(LONG, 0);
        } else {
            push();
            next();
            binary(priority(operator) + 1);
            load();
            pop();
            operate(operator, left, left_zero);
        }
    }
}

void expression() {
    binary(1);
    if (token != '=') return;
    if (!lvalue) error("= 左边不能赋值");
    long t = type;
    push();
    next();
    value();
    must_fit(t);
    pop();
    if (t == CHAR) emit("\tandi a0, a0, 255\n\tsb a0, 0(t0)\n", 0);
    else emit("\tsd a0, 0(t0)\n", 0);
    set(t, 0);
}

// ---- 语句 ----

// 读一个常数：数字、负数，或者 enum 里的名字
long read_constant() {
    long negative = accept('-');
    long n = number;
    if (token == NAME) {
        long i = find(0);
        if (i < 0) error("没有定义这个名字");
        if (name_kind[i] != CONSTANT) error("这里需要一个常数");
        n = name_value[i];
    } else if (token != NUMBER) error("这里需要一个常数");
    next();
    if (negative) return -n;
    return n;
}

// 读 [个数]，返回个数。已经读掉了 [
long read_count() {
    long count = read_constant();
    if (count < 1 || count > 0x1000000) error("数组大小不对");
    expect(']', "这里需要 ]");
    return count;
}

void local() {
    long t = read_type();
    size_of(t);
    long i = define(LOCAL, t, 0);
    long size = 8;
    if (accept('[')) {
        name_kind[i] = LOCAL_ARRAY;
        size = (read_count() * size_of(t) + 7) / 8 * 8;
    }
    frame = frame + size;
    name_value[i] = frame;
    if (name_kind[i] == LOCAL && accept('=')) {
        value();
        must_fit(t);
        char *store = "\tsd a0, ";
        if (t == CHAR) store = "\tsb a0, ";
        if (frame > 2048) {
            emit("\tli t0, %\n\tadd t0, t0, s0\n", -frame);
            emit(store, 0);
            emit("0(t0)\n", 0);
        } else {
            emit(store, 0);
            emit("%(s0)\n", -frame);
        }
    }
    expect(';', "这里需要 ;");
}

void block() {
    long outer_scope = scope;
    long outer_names = names;
    scope = names;
    while (token != '}') {
        if (token == END) error("缺少 }");
        if (is_type()) local();
        else statement();
    }
    next();
    names = outer_names;
    scope = outer_scope;
}

// 读一个条件。成立就继续往下，不成立就跳到 target
void condition(long target) {
    value();
    emit("\tbnez a0, .L%\n", labels);
    emit("\tj .L%\n", target);
    emit(".L%:\n", labels);
    labels = labels + 1;
}

// 循环体。里面的 break 和 continue 分别跳到这两个标签
void body(long on_break, long on_continue) {
    long outer_break = break_label;
    long outer_continue = continue_label;
    break_label = on_break;
    continue_label = on_continue;
    statement();
    break_label = outer_break;
    continue_label = outer_continue;
}

void if_statement() {
    long otherwise = labels;
    long done = labels + 1;
    labels = labels + 2;
    expect('(', "if 后面需要 (");
    condition(otherwise);
    expect(')', "这里需要 )");
    statement();
    if (accept_word("else")) {
        emit("\tj .L%\n", done);
        emit(".L%:\n", otherwise);
        statement();
        emit(".L%:\n", done);
    } else emit(".L%:\n", otherwise);
}

void while_statement() {
    long again = labels;
    long done = labels + 1;
    labels = labels + 2;
    expect('(', "while 后面需要 (");
    emit(".L%:\n", again);
    condition(done);
    expect(')', "这里需要 )");
    body(done, again);
    emit("\tj .L%\n", again);
    emit(".L%:\n", done);
}

// for (开始; 条件; 步进) 循环体。步进写在循环体前面，却要在它后面执行，所以多跳几次
void for_statement() {
    long test = labels;
    long step = labels + 1;
    long inside = labels + 2;
    long done = labels + 3;
    labels = labels + 4;
    long outer_scope = scope;
    long outer_names = names;
    scope = names;
    expect('(', "for 后面需要 (");
    if (is_type()) local();
    else if (!accept(';')) {
        expression();
        expect(';', "这里需要 ;");
    }
    emit(".L%:\n", test);
    if (token != ';') condition(done);
    expect(';', "这里需要 ;");
    emit("\tj .L%\n", inside);
    emit(".L%:\n", step);
    if (token != ')') expression();
    expect(')', "这里需要 )");
    emit("\tj .L%\n", test);
    emit(".L%:\n", inside);
    body(done, step);
    emit("\tj .L%\n", step);
    emit(".L%:\n", done);
    names = outer_names;
    scope = outer_scope;
}

void statement() {
    if (accept('{')) block();
    else if (accept(';')) return;
    else if (accept_word("if")) if_statement();
    else if (accept_word("while")) while_statement();
    else if (accept_word("for")) for_statement();
    else if (accept_word("return")) {
        if (result == VOID) {
            if (token != ';') error("void 函数不能返回值");
        } else {
            value();
            must_fit(result);
            if (result == CHAR) emit("\tandi a0, a0, 255\n", 0);
        }
        emit("\tj .L%\n", return_label);
        expect(';', "这里需要 ;");
    } else if (accept_word("break")) {
        if (!break_label) error("break 不在循环里");
        emit("\tj .L%\n", break_label);
        expect(';', "这里需要 ;");
    } else if (accept_word("continue")) {
        if (!break_label) error("continue 不在循环里");
        emit("\tj .L%\n", continue_label);
        expect(';', "这里需要 ;");
    } else {
        if (is_type()) error("声明要放在大括号里");
        expression();
        expect(';', "这里需要 ;");
    }
}

// ---- 最外层 ----

// 函数已经声明过时，新的声明必须和原来的相同
void same_function(long old, long new, long t) {
    if (name_kind[old] != FUNCTION || name_type[old] != t) error("和前面的声明不同");
    long a = name_value[old];
    long b = name_value[new];
    long i = 0;
    while (i <= params[a]) {
        if (params[a + i] != params[b + i]) error("和前面的声明不同");
        i = i + 1;
    }
}

// 读函数的声明或定义。已经读掉了名字和 (
void function(long this, long old, long t) {
    long signature = params_at;
    name_kind[this] = FUNCTION;
    name_value[this] = signature;
    params[signature] = 0;
    long outer_names = names;
    scope = names;
    frame = 0;
    while (token != ')') {
        long p = read_type();
        if (p == VOID) error("参数不能是 void");
        if (params[signature] == 8) error("最多 8 个参数");
        params[signature] = params[signature] + 1;
        params[signature + params[signature]] = p;
        frame = frame + 8;
        define(LOCAL, p, frame);
        if (token != ')') {
            expect(',', "参数之间需要逗号");
            if (token == ')') error("逗号后面没有参数");
        }
    }
    next();
    long count = params[signature];
    params[signature + count + 1] = 0;
    params_at = signature + count + 2;
    if (params_at > 99980) error("函数太多");
    if (old >= 0) {
        same_function(old, this, t);
        this = old;
        signature = name_value[old];
    }
    if (!accept(';')) {
        expect('{', "这里需要 { 或 ;");
        if (params[signature + count + 1]) error("函数重复定义");
        params[signature + count + 1] = 1;
        result = t;
        return_label = labels;
        long enter = labels + 1;
        long inside = labels + 2;
        labels = labels + 3;
        emit("\t.balign 4, 0\n", 0);
        emit_name(this);
        emit(":\n\taddi sp, sp, -16\n\tsd ra, 8(sp)\n\tsd s0, 0(sp)\n\tmv s0, sp\n\tj .L%\n", enter);
        emit(".L%:\n", inside);
        long i = 0;
        while (i < count) {
            emit("\tsd a%, ", i);
            emit("%(s0)\n", -8 * (i + 1));
            i = i + 1;
        }
        // 函数体和参数在同一层，所以不能重新定义参数的名字
        while (token != '}') {
            if (token == END) error("缺少 }");
            if (is_type()) local();
            else statement();
        }
        next();
        emit(".L%:\n\tmv sp, s0\n\tld ra, 8(sp)\n\tld s0, 0(sp)\n\taddi sp, sp, 16\n\tret\n", return_label);
        // 读完函数体才知道局部变量一共多大，所以入口处先跳到这里
        emit(".L%:\n", enter);
        emit("\tli t0, %\n\tadd sp, sp, t0\n", -frame);
        emit("\tj .L%\n", inside);
    }
    names = outer_names;
    if (old >= 0) names = names - 1;
    scope = 0;
}

void global(long this, long t) {
    size_of(t);
    emit("\t.balign 8, 0\n", 0);
    emit_name(this);
    if (accept('[')) {
        name_kind[this] = GLOBAL_ARRAY;
        emit(":\t.zero %\n", read_count() * size_of(t));
    } else if (accept('=')) {
        long n = read_constant();
        if (t >= POINTER && n) error("类型不符");
        if (t == CHAR) emit(":\t.byte %\n", n & 255);
        else emit(":\t.dword %\n", n);
    } else emit(":\t.dword 0\n", 0);
    expect(';', "这里需要 ;");
}

void constants() {
    expect('{', "enum 后面需要 {");
    long n = 0;
    while (token != '}') {
        long i = define(CONSTANT, LONG, 0);
        if (accept('=')) n = read_constant();
        name_value[i] = n;
        n = n + 1;
        if (token != '}') expect(',', "这里需要逗号");
    }
    next();
    expect(';', "这里需要 ;");
}

void program() {
    while (token != END) {
        if (accept_word("enum")) constants();
        else {
            long t = read_type();
            long old = -1;
            if (token == NAME) old = find(0);
            // 先当作新名字记下来；如果是重复声明的函数，后面会去掉
            if (old >= 0) scope = names;
            long this = define(GLOBAL, t, 0);
            scope = 0;
            if (accept('(')) function(this, old, t);
            else {
                if (old >= 0) error("名字重复定义");
                global(this, t);
            }
        }
    }
}

long main() {
    text = alloc(0x1000000);
    out = alloc(0x2000000);
    name_start = alloc(80000);
    name_length = alloc(80000);
    name_kind = alloc(80000);
    name_type = alloc(80000);
    name_value = alloc(80000);
    params = alloc(800000);
    token_line = 1;
    long size = 0;
    long c = read_char();
    while (c >= 0) {
        if (!c) error("源码里有 0 字节");
        if (size == 0xfffff0) error("源码太长");
        text[size] = c;
        size = size + 1;
        if (c == '\n') token_line = token_line + 1;
        c = read_char();
    }
    text[size] = 0;
    at = 0;
    line = 1;
    names = 0;
    scope = 0;
    params_at = 0;
    out_at = 0;
    labels = 1;
    break_label = 0;
    next();
    program();
    long i = 0;
    while (i < out_at) {
        write_char(out[i]);
        i = i + 1;
    }
    return 0;
}
