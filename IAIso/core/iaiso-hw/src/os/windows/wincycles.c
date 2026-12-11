/* wincycles: QueryProcessCycleTime, CPU cycles charged to this process (moved from hw_win.c in 0.4.0).
 * Original notes:
 *   wincycles  QueryProcessCycleTime: CPU clock cycles charged to every thread of this process (user + kernel).
 *              A work counter (IAISO_HW_CYCLES). It is not an instruction count and has no stall counter.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "internal.h"

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <initguid.h>
#include <setupapi.h>
#include <winioctl.h>
#include <emi.h>

/* ---------------------------------------------------------------- wincycles */

static int wincycles_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
    ULONG64 cyc = 0;
    if (!QueryProcessCycleTime(GetCurrentProcess(), &cyc)) return -1;
    s->ts_ns = iaiso_mono_ns();
    s->cycles = (uint64_t)cyc;
    s->valid_mask = IAISO_HW_CYCLES | IAISO_HW_TIMER;
    return 0;
}

int iaiso_hw_wincycles_provider(iaiso_hw_provider *p, char *err) {
    memset(p, 0, sizeof *p);
    ULONG64 cyc;
    if (!QueryProcessCycleTime(GetCurrentProcess(), &cyc)) {
        if (err) snprintf(err, IAISO_ERR_LEN, "wincycles: QueryProcessCycleTime failed (error %lu)", (unsigned long)GetLastError());
        return -1;
    }
    p->name = "wincycles";
    p->kind = IAISO_HW_MEASURED;
    p->work_mask = IAISO_HW_CYCLES;
    p->read = wincycles_read;
    return 0;
}

#else  /* not Windows */
int iaiso_hw_wincycles_provider(iaiso_hw_provider *p, char *err) {
    memset(p, 0, sizeof *p);
    if (err) snprintf(err, IAISO_ERR_LEN, "wincycles: Windows only");
    return -1;
}
#endif
