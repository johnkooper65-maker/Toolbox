// Spider solitaire solver (development tool). Reads a deal on stdin, writes the moves of a win on stdout.
// input: nodes_limit \n 10 lines "hid n c1 .. cn" \n 50 stock cards in the order they are dealt (column 0 first)
// output: "W" then moves "M a idx b" / "D", or "F" when no win was found within the limit.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#define NC 10
#define MAXL 110
typedef struct { uint8_t c[NC][MAXL]; uint8_t len[NC]; uint8_t hid[NC]; uint8_t sp; uint8_t done; } State;
static uint8_t stock[50];
static long long limit, nodes = 0, attempt_limit, attempt_nodes = 0;
static uint64_t *table; static uint64_t tmask;
#define RK(x) ((x) % 13)
#define SU(x) ((x) / 13)
typedef struct { int a, idx, b, score; } Move;
static int noise = 0; static uint64_t rng_s = 88172645463325252ULL;
static inline int rnd(int n) { rng_s ^= rng_s << 13; rng_s ^= rng_s >> 7; rng_s ^= rng_s << 17; return (int)(rng_s % (uint64_t)n); }
static Move path[5000]; static int path_n = 0;

static inline uint64_t mix(uint64_t x) { x ^= x >> 33; x *= 0xff51afd7ed558ccdULL; x ^= x >> 33; x *= 0xc4ceb9fe1a85ec53ULL; x ^= x >> 33; return x; }
static uint64_t hash_state(const State *s) {
    uint64_t h = mix(s->sp * 131 + s->done * 7 + 1);
    for (int i = 0; i < NC; i++) {
        uint64_t x = 1469598103934665603ULL ^ (s->len[i] * 977 + s->hid[i]);
        for (int j = 0; j < s->len[i]; j++) { x ^= s->c[i][j]; x *= 1099511628211ULL; }
        h += mix(x);
    }
    return h | 1;
}
static int seen(uint64_t h) {
    uint64_t i = h & tmask;
    for (int k = 0; k < 4; k++) {
        uint64_t j = (i + k) & tmask;
        if (table[j] == h) return 1;
        if (table[j] == 0) { table[j] = h; return 0; }
    }
    table[i] = h; return 0;
}
static void flip(State *s, int a) { if (s->len[a] > 0 && s->hid[a] >= s->len[a]) s->hid[a] = s->len[a] - 1; }
static void settle(State *s, int b) {
    int n = s->len[b];
    if (n < 13 || n - 13 < s->hid[b]) return;
    int su = SU(s->c[b][n - 1]);
    for (int i = 0; i < 13; i++) { int x = s->c[b][n - 13 + i]; if (SU(x) != su || RK(x) != 12 - i) return; }
    s->len[b] = n - 13; s->done++; flip(s, b);
}
static void apply(State *s, int a, int idx, int b) {
    int n = s->len[a], k = n - idx;
    memcpy(&s->c[b][s->len[b]], &s->c[a][idx], k);
    s->len[b] += k; s->len[a] = idx;
    flip(s, a); settle(s, b);
}
static void deal(State *s) {
    for (int i = 0; i < NC; i++) s->c[i][s->len[i]++] = stock[s->sp * 10 + i];
    s->sp++;
    for (int i = 0; i < NC; i++) settle(s, i);
}
static int gen(const State *s, Move *m) {
    int cnt = 0, empty_done = 0;
    for (int a = 0; a < NC; a++) {
        int n = s->len[a]; if (!n) continue;
        int rs = n - 1;
        while (rs > s->hid[a] && SU(s->c[a][rs - 1]) == SU(s->c[a][rs]) && RK(s->c[a][rs - 1]) == RK(s->c[a][rs]) + 1) rs--;
        for (int b = 0; b < NC; b++) {
            if (b == a) continue;
            if (s->len[b] == 0) {
                if (empty_done) continue;
                if (rs == 0) { /* whole column into an empty one: pointless */ }
                else { m[cnt++] = (Move){a, rs, b, 5 + (rs == s->hid[a] ? 60 : 0)}; if (n - 1 > rs) m[cnt++] = (Move){a, n - 1, b, 2 + (n - 1 == s->hid[a] ? 60 : 0)}; }
                empty_done = 1;
                continue;
            }
            int t = s->c[b][s->len[b] - 1];
            int want = RK(t) - 1;
            int k = RK(s->c[a][rs]) - want;
            if (k < 0 || k > n - 1 - rs) continue;
            int idx = rs + k;
            int first = s->c[a][idx];
            int score = 0;
            if (SU(t) == SU(first)) {
                int r = 1, j = s->len[b] - 1;
                while (j > s->hid[b] && SU(s->c[b][j - 1]) == SU(s->c[b][j]) && RK(s->c[b][j - 1]) == RK(s->c[b][j]) + 1) { r++; j--; }
                score += 100 + r * 2 + (n - idx);
            } else score += 10;
            int reveal = 0;
            if (idx == s->hid[a] && idx > 0) { score += 60; reveal = 1; }
            else if (idx == 0) { score += 40; reveal = 1; }
            else {
                int below = s->c[a][idx - 1];
                if (SU(below) == SU(first) && RK(below) == RK(first) + 1) continue;      // it would break a run apart
            }
            if (SU(t) != SU(first) && !reveal) continue;                                 // onto another suit only to turn a card over or empty a column
            if (noise) score += rnd(noise);
            m[cnt++] = (Move){a, idx, b, score};
        }
    }
    for (int i = 1; i < cnt; i++) { Move x = m[i]; int j = i - 1; while (j >= 0 && m[j].score < x.score) { m[j + 1] = m[j]; j--; } m[j + 1] = x; }
    return cnt;
}
static int dfs(State *s) {
    if (s->done == 8) return 1;
    if (++nodes > limit) return -1;
    if (++attempt_nodes > attempt_limit) return -1;
    if (path_n > 4000) return 0;
    if (seen(hash_state(s))) return 0;
    Move ms[160];
    int cnt = gen(s, ms);
    for (int i = 0; i < cnt; i++) {
        State t = *s;
        apply(&t, ms[i].a, ms[i].idx, ms[i].b);
        path[path_n++] = ms[i];
        int r = dfs(&t);
        if (r != 0) return r == 1 ? 1 : (path_n--, -1);
        path_n--;
    }
    int can = s->sp < 5; for (int i = 0; i < NC && can; i++) if (!s->len[i]) can = 0;
    if (can) {
        State t = *s; deal(&t);
        path[path_n++] = (Move){-1, 0, 0, 0};
        int r = dfs(&t);
        if (r != 0) return r == 1 ? 1 : (path_n--, -1);
        path_n--;
    }
    return 0;
}
int main(void) {
    State s; memset(&s, 0, sizeof s);
    if (scanf("%lld", &limit) != 1) return 1;
    for (int i = 0; i < NC; i++) { int h, n; scanf("%d %d", &h, &n); s.hid[i] = h; s.len[i] = n; for (int j = 0; j < n; j++) { int x; scanf("%d", &x); s.c[i][j] = x; } }
    for (int i = 0; i < 50; i++) { int x; scanf("%d", &x); stock[i] = x; }
    int bits = 24; table = calloc((size_t)1 << bits, 8); tmask = ((uint64_t)1 << bits) - 1;
    attempt_limit = 150000;
    int r = -1, att = 0;
    State s0 = s;
    long long total = 0;
    while (total < limit) {
        s = s0; path_n = 0; attempt_nodes = 0; nodes = total;
        noise = att == 0 ? 0 : 5 + (att % 4) * 10;
        memset(table, 0, ((size_t)1 << bits) * 8);
        r = dfs(&s);
        total = nodes;
        if (r == 1) break;
        att++;
    }
    if (r == 1) { printf("W %lld\n", nodes); for (int i = 0; i < path_n; i++) { if (path[i].a < 0) printf("D\n"); else printf("M %d %d %d\n", path[i].a, path[i].idx, path[i].b); } }
    else printf("F %lld\n", nodes);
    return 0;
}
