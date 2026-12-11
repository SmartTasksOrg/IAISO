/* Simulated and replayed providers, and the strict decimal readers they share (moved from hw.c in 0.4.0,
 * unchanged).
 * SPDX-License-Identifier: Apache-2.0 */
#define _DEFAULT_SOURCE 1   /* syscall(), struct dirent on glibc */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <limits.h>

#include "internal.h"

#if defined(__linux__)
#include <dirent.h>
#include <linux/perf_event.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#elif defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

/* ------------------------------------------------------------------ simulated */

typedef struct { uint64_t x, t, cyc, ins, stall, cc, mbm; double cpn; } sim_state;

static uint64_t lcg(uint64_t *x) { *x = *x * 6364136223846793005ULL + 1442695040888963407ULL; return *x >> 33; }

static int sim_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    sim_state *st = (sim_state *)p->state;
    uint64_t dt = 1000000 + lcg(&st->x) % 1000000;            /* 1-2 ms between samples */
    uint64_t dc = (uint64_t)((double)dt * st->cpn);
    st->t += dt; st->cyc += dc; st->ins += dc / 2 + lcg(&st->x) % (dc / 2 + 1);
    st->stall += dc / 4; st->cc += dt / 40; st->mbm += 4096 * (lcg(&st->x) % 64);
    memset(s, 0, sizeof *s);
    s->ts_ns = st->t; s->cycles = st->cyc; s->instructions = st->ins; s->stall_backend = st->stall;
    s->const_cycles = st->cc; s->mbm_bytes = st->mbm;
    s->valid_mask = IAISO_HW_TIMER | IAISO_HW_CYCLES | IAISO_HW_INSTRUCTIONS | IAISO_HW_STALL_BACKEND
                  | IAISO_HW_CONST_CYCLES | IAISO_HW_MBM_BYTES;
    s->kind = IAISO_HW_SIMULATED;
    return 0;
}
static void free_state(iaiso_hw_provider *p) { free(p->state); p->state = NULL; }

int iaiso_hw_sim_provider(iaiso_hw_provider *p, uint64_t seed, double cycles_per_ns) {
    memset(p, 0, sizeof *p);
    sim_state *st = (sim_state *)calloc(1, sizeof *st);
    if (!st || !(cycles_per_ns > 0)) { free(st); return -1; }
    st->x = seed ? seed : 1; st->cpn = cycles_per_ns;
    p->name = "simulated"; p->kind = IAISO_HW_SIMULATED;
    p->work_mask = IAISO_HW_CYCLES | IAISO_HW_STALL_BACKEND | IAISO_HW_MBM_BYTES; p->read = sim_read; p->close = free_state; p->state = st;
    return 0;
}

/* ------------------------------------------------------------------ replayed trace (CSV) */
/* Each line: ts_ns,cycles,instructions,stall_backend,const_cycles,mbm_bytes,valid_mask[,energy_uj] (decimal).
 * '#' comments. The optional 8th column (0.2.0) carries cumulative microjoules for IAISO_HW_ENERGY. */

typedef struct { FILE *f; } replay_state;

int iaiso_parse_u64(const char *s, unsigned long long *v) {
    unsigned long long x = 0;
    int i = 0;
    for (; s[i] >= '0' && s[i] <= '9'; i++) {
        unsigned d = (unsigned)(s[i] - '0');
        if (x > (ULLONG_MAX - d) / 10ULL) return -1;
        x = x * 10ULL + d;
    }
    if (i == 0) return -1;
    *v = x;
    return i;
}

int iaiso_read_u64_fp(FILE *f, unsigned long long *v) {
    char b[64];
    size_t n = fread(b, 1, sizeof b - 1, f);
    b[n] = 0;
    if (n == sizeof b - 1) return -1;             /* longer than any counter */
    if (memchr(b, 0, n)) return -1;               /* HW-D06: "123\0junk" was read as 123 */
    int k = iaiso_parse_u64(b, v);
    if (k < 0) return -1;
    const char *q = b + k;                        /* HW-D06: one trailing newline at most (what sysfs writes) */
    if (*q == '\n') q++;
    return *q == 0 ? 0 : -1;
}

/* HW-D04/HW-D06/HW-D07: a line is 7 or 8 strict decimals separated by single commas, optional CR LF. Signs, spaces,
 * junk, NUL bytes, extra columns, a valid_mask outside the 7 defined bits, and the energy bit on a 7-column line make
 * the trace malformed (the provider fails, the governor counts it). Comment lines of any length are skipped without
 * being buffered; a data line over 511 characters is malformed. */
#define REPLAY_LINE_MAX 511
static int replay_line(const char *line, iaiso_hw_snapshot *s) {
    unsigned long long v[8] = {0};
    int n = 0;
    const char *q = line;
    for (;;) {
        if (n == 8) return -1;
        int k = iaiso_parse_u64(q, &v[n]);
        if (k < 0) return -1;
        n++; q += k;
        if (*q == ',') { q++; continue; }
        if (*q == 0) break;
        return -1;
    }
    if (n != 7 && n != 8) return -1;
    if (v[6] & ~0x7FULL) return -1;               /* HW-D06: out-of-range bits were silently masked */
    if (n == 7 && (v[6] & IAISO_HW_ENERGY)) return -1;   /* HW-D07: energy claimed with no energy column */
    memset(s, 0, sizeof *s);
    s->ts_ns = v[0]; s->cycles = v[1]; s->instructions = v[2]; s->stall_backend = v[3];
    s->const_cycles = v[4]; s->mbm_bytes = v[5]; s->valid_mask = (uint32_t)v[6];
    s->energy_uj = v[7];
    s->kind = IAISO_HW_REPLAYED;
    return 0;
}

/* Reads one line into buf (at most cap-1 bytes kept). Returns 1 with *len, *more (bytes beyond buf) and *nul set,
 * or 0 at end of file with nothing read. Memory use is bounded whatever the line length (HW-D07). */
static int replay_getline(FILE *f, char *buf, size_t cap, size_t *len, int *more, int *nul) {
    int ch, any = 0;
    *len = 0; *more = 0; *nul = 0;
    while ((ch = fgetc(f)) != EOF) {
        any = 1;
        if (ch == '\n') break;
        if (ch == 0) *nul = 1;
        if (*len < cap - 1) buf[(*len)++] = (char)ch; else *more = 1;
    }
    buf[*len] = 0;
    return any;
}

static int replay_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    replay_state *st = (replay_state *)p->state;
    char line[REPLAY_LINE_MAX + 2];
    size_t len;
    int more, nul;
    while (replay_getline(st->f, line, sizeof line, &len, &more, &nul)) {
        if (nul) return -1;
        if (line[0] == '#') continue;              /* comment, any length */
        if (more) return -1;                       /* over-long data line */
        if (len && line[len - 1] == '\r') line[--len] = 0;
        if (len == 0) continue;
        if (len > REPLAY_LINE_MAX) return -1;
        return replay_line(line, s);
    }
    return -1;   /* end of trace: the caller sees a provider failure */
}
static void replay_close(iaiso_hw_provider *p) {
    replay_state *st = (replay_state *)p->state;
    if (st && st->f) fclose(st->f);
    free(st); p->state = NULL;
}

int iaiso_hw_replay_provider(iaiso_hw_provider *p, const char *path) {
    memset(p, 0, sizeof *p);
    FILE *f = path ? fopen(path, "r") : NULL;
    if (!f) return -1;
    replay_state *st = (replay_state *)calloc(1, sizeof *st);
    if (!st) { fclose(f); return -1; }
    st->f = f;
    p->name = "replay"; p->kind = IAISO_HW_REPLAYED;
    p->work_mask = IAISO_HW_CYCLES | IAISO_HW_STALL_BACKEND | IAISO_HW_MBM_BYTES | IAISO_HW_ENERGY;   /* per-sample valid_mask still applies */ p->read = replay_read; p->close = replay_close; p->state = st;
    return 0;
}
