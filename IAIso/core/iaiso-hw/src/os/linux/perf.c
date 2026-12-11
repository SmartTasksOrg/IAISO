/* Linux perf events (PMU): cycles, instructions and backend stalls; event choice per architecture (moved from
 * hw.c in 0.4.0, unchanged).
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

/* ------------------------------------------------------------------ Linux perf (PMU) */

#if defined(__linux__)
typedef struct { int fd[3]; uint32_t bit[3]; int n; } perf_state;

static int perf_open(struct perf_event_attr *a) {
    return (int)syscall(SYS_perf_event_open, a, 0 /* this thread */, -1, -1, 0);
}

static int perf_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    perf_state *st = (perf_state *)p->state;
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    s->ts_ns = (uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec;
    s->valid_mask = IAISO_HW_TIMER;
    for (int i = 0; i < st->n; i++) {
        uint64_t v;
        if (read(st->fd[i], &v, sizeof v) != (ssize_t)sizeof v) continue;   /* invalid counter: contributes 0 */
        if (st->bit[i] == IAISO_HW_CYCLES) s->cycles = v;
        else if (st->bit[i] == IAISO_HW_INSTRUCTIONS) s->instructions = v;
        else if (st->bit[i] == IAISO_HW_STALL_BACKEND) s->stall_backend = v;
        s->valid_mask |= st->bit[i];
    }
    return 0;
}
static void perf_close(iaiso_hw_provider *p) {
    perf_state *st = (perf_state *)p->state;
    for (int i = 0; st && i < st->n; i++) close(st->fd[i]);
    free(st); p->state = NULL;
}
#endif

int iaiso_hw_perf_provider(iaiso_hw_provider *p) {
    memset(p, 0, sizeof *p);
#if defined(__linux__)
    perf_state *st = (perf_state *)calloc(1, sizeof *st);
    if (!st) return -1;
    struct { uint32_t type; uint64_t config; uint32_t bit; } ev[3] = {
        {PERF_TYPE_HARDWARE, PERF_COUNT_HW_CPU_CYCLES, IAISO_HW_CYCLES},
        {PERF_TYPE_HARDWARE, PERF_COUNT_HW_INSTRUCTIONS, IAISO_HW_INSTRUCTIONS},
#if defined(__aarch64__)
        {PERF_TYPE_RAW, 0x24 /* ARMv8 common event STALL_BACKEND */, IAISO_HW_STALL_BACKEND},
#else
        {PERF_TYPE_HARDWARE, PERF_COUNT_HW_STALLED_CYCLES_BACKEND, IAISO_HW_STALL_BACKEND},
#endif
    };
    for (int i = 0; i < 3; i++) {
        struct perf_event_attr a;
        memset(&a, 0, sizeof a);
        a.size = sizeof a; a.type = ev[i].type; a.config = ev[i].config;
        a.exclude_kernel = 1; a.exclude_hv = 1;
        a.inherit = 1;   /* ARM-D07: count threads the agent starts after this point, not only the caller */
        int fd = perf_open(&a);
        if (fd >= 0) { st->fd[st->n] = fd; st->bit[st->n] = ev[i].bit; st->n++; }
    }
    if (st->n == 0) { free(st); errno = EACCES; return -1; }   /* perf denied (perf_event_paranoid, VM, seccomp) */
    p->name = "linux-perf";
    p->kind = iaiso_hw_platform_kind();
    for (int i = 0; i < st->n; i++) if (st->bit[i] != IAISO_HW_INSTRUCTIONS) p->work_mask |= st->bit[i];
    p->read = perf_read; p->close = perf_close; p->state = st;
    return 0;
#else
    return -1;
#endif
}

