/* Combined provider: up to IAISO_HW_COMBO_MAX children merged into one snapshot (moved from hw_energy.c in 0.4.0,
 * unchanged).
 * Original notes:
 *   combo    up to IAISO_HW_COMBO_MAX children merged into one snapshot (e.g. perf + rapl + nvml)
 * SPDX-License-Identifier: Apache-2.0 */
#define _GNU_SOURCE 1   /* dladdr() and Dl_info on glibc */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "internal.h"

#if defined(__linux__)
#include <dirent.h>
#include <dlfcn.h>
#include <sys/stat.h>
#include <time.h>
#elif defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

#include "hw_util.h"

/* ------------------------------------------------------------------ combo */

typedef struct {
    iaiso_hw_provider child[IAISO_HW_COMBO_MAX];
    int n;
    char name[160];
    char thermal_root[256];
    int thermal;
} combo_state;

static int combo_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    combo_state *st = (combo_state *)p->state;
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
    for (int i = 0; i < st->n; i++) {
        iaiso_hw_snapshot c;
        if (st->child[i].read(&st->child[i], &c) != 0) return -1;
        if (c.ts_ns > s->ts_ns) s->ts_ns = c.ts_ns;
        if ((c.valid_mask & IAISO_HW_CYCLES) && !(s->valid_mask & IAISO_HW_CYCLES)) { s->cycles = c.cycles; s->valid_mask |= IAISO_HW_CYCLES; }
        if ((c.valid_mask & IAISO_HW_INSTRUCTIONS) && !(s->valid_mask & IAISO_HW_INSTRUCTIONS)) { s->instructions = c.instructions; s->valid_mask |= IAISO_HW_INSTRUCTIONS; }
        if ((c.valid_mask & IAISO_HW_STALL_BACKEND) && !(s->valid_mask & IAISO_HW_STALL_BACKEND)) { s->stall_backend = c.stall_backend; s->valid_mask |= IAISO_HW_STALL_BACKEND; }
        if ((c.valid_mask & IAISO_HW_CONST_CYCLES) && !(s->valid_mask & IAISO_HW_CONST_CYCLES)) { s->const_cycles = c.const_cycles; s->valid_mask |= IAISO_HW_CONST_CYCLES; }
        if (c.valid_mask & IAISO_HW_MBM_BYTES) { s->mbm_bytes += c.mbm_bytes; s->valid_mask |= IAISO_HW_MBM_BYTES; }
        if (c.valid_mask & IAISO_HW_ENERGY) { s->energy_uj += c.energy_uj; s->valid_mask |= IAISO_HW_ENERGY; }
        if (c.valid_mask & IAISO_HW_TIMER) s->valid_mask |= IAISO_HW_TIMER;
    }
    if (st->thermal) {
        int32_t t;
        if (iaiso_hw_thermal_max(st->thermal_root[0] ? st->thermal_root : NULL, &t) == 0) { s->temp_mc = t; s->valid_mask |= IAISO_HW_TEMP; }
    }
    if (!s->ts_ns) s->ts_ns = mono_ns();
    return 0;
}

static void combo_close(iaiso_hw_provider *p) {
    combo_state *st = (combo_state *)p->state;
    if (st) {
        for (int i = 0; i < st->n; i++) if (st->child[i].close) st->child[i].close(&st->child[i]);
        free(st);
    }
    p->state = NULL;
}

int iaiso_hw_combo_provider(iaiso_hw_provider *p, iaiso_hw_provider *children, int n, const char *thermal_root, char *err) {
    memset(p, 0, sizeof *p);
    if (!children || n < 1 || n > IAISO_HW_COMBO_MAX) { set_err(err, "combo: needs 1 to 4 providers%s%s", NULL, NULL); return -1; }
    combo_state *st = (combo_state *)calloc(1, sizeof *st);
    if (!st) { set_err(err, "combo: out of memory%s%s", NULL, NULL); return -1; }
    st->n = n;
    size_t used = (size_t)snprintf(st->name, sizeof st->name, "combo(");
    uint8_t worst = IAISO_HW_MEASURED;
    for (int i = 0; i < n; i++) {
        st->child[i] = children[i];
        p->work_mask |= children[i].work_mask;
        if ((uint8_t)children[i].kind > worst) worst = (uint8_t)children[i].kind;   /* MEASURED=0 is the most trusted */
        if (used < sizeof st->name)
            used += (size_t)snprintf(st->name + used, sizeof st->name - used, "%s%s", i ? "+" : "", children[i].name ? children[i].name : "?");
    }
    if (used < sizeof st->name) snprintf(st->name + used, sizeof st->name - used, ")");
    if (thermal_root) { st->thermal = 1; snprintf(st->thermal_root, sizeof st->thermal_root, "%s", thermal_root); }
    p->name = st->name;
    p->kind = (iaiso_hw_kind)worst;
    p->read = combo_read;
    p->close = combo_close;
    p->state = st;
    return 0;
}
