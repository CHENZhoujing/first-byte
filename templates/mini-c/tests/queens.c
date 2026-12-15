// 八皇后：在 8×8 的棋盘上放 8 个皇后，互相不能攻击。输出第一种放法和放法总数。

long read_char();
void write_char(long c);
void *alloc(long size);
void stop(long code);

enum { SIZE = 8 };

long column[SIZE];      // 每一行的皇后放在第几列
long solutions;

void print(char *s) {
    for (; *s; s = s + 1) write_char(*s);
}

void print_number(long n) {
    if (n > 9) print_number(n / 10);
    write_char('0' + n % 10);
}

void print_board() {
    for (long row = 0; row < SIZE; row = row + 1) {
        for (long i = 0; i < SIZE; i = i + 1) {
            if (column[row] == i) print("Q ");
            else print(". ");
        }
        print("\n");
    }
}

// 放在 row 行 c 列，会不会和上面的皇后互相攻击
long safe(long row, long c) {
    for (long r = 0; r < row; r = r + 1) {
        long gap = column[r] - c;
        if (gap == 0 || gap == row - r || gap == r - row) return 0;
    }
    return 1;
}

void place(long row) {
    if (row == SIZE) {
        if (solutions == 0) print_board();
        solutions = solutions + 1;
        return;
    }
    for (long c = 0; c < SIZE; c = c + 1) {
        if (!safe(row, c)) continue;
        column[row] = c;
        place(row + 1);
    }
}

long main() {
    place(0);
    print_number(solutions);
    print("\n");
    return 0;
}
