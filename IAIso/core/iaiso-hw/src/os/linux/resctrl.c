/* Memory-bandwidth monitoring through Linux resctrl: Arm MPAM and Intel/AMD RDT share this interface (moved from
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

/* ------------------------------------------------------------------ MPAM via resctrl */

typedef struct { char dir[512]; } resctrl_state;

static int resctrl_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
#if defined(__linux__)
    resctrl_state *st = (resctrl_state *)p->state;
    char path[1024];
    snprintf(path, sizeof path, "%s/mon_data", st->dir);
    DIR *d = opendir(path);
    if (!d) return -1;
    struct dirent *de;
    uint64_t total = 0; int any = 0;
    while ((de = readdir(d))) {
        if (strncmp(de->d_name, "mon_L3_", 7) != 0) continue;
        char f[1400];
        snprintf(f, sizeof f, "%s/%s/mbm_total_bytes", path, de->d_name);
        FILE *fp = fopen(f, "r");
        if (!fp) continue;
        unsigned long long v;
        if (iaiso_read_u64_fp(fp, &v) == 0) { total += v; any = 1; }   /* "Unavailable" reads as invalid */
        fclose(fp);
    }
    closedir(d);
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    s->ts_ns = (uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec;
    s->valid_mask = IAISO_HW_TIMER | (any ? IAISO_HW_MBM_BYTES : 0u);
    s->mbm_bytes = total;
    return 0;
#else
    (void)p;
    return -1;
#endif
}

int iaiso_hw_resctrl_provider(iaiso_hw_provider *p, const char *mon_dir) {
    memset(p, 0, sizeof *p);
#if defined(__linux__)
    resctrl_state *st = (resctrl_state *)calloc(1, sizeof *st);
    if (!st || !mon_dir || strlen(mon_dir) >= sizeof st->dir) { free(st); return -1; }
    snprintf(st->dir, sizeof st->dir, "%s", mon_dir);
    char path[1024];
    snprintf(path, sizeof path, "%s/mon_data", st->dir);
    DIR *d = opendir(path);
    if (!d) { free(st); return -1; }   /* resctrl not mounted or no monitoring: MPAM read-only rule */
    closedir(d);
    p->name = "resctrl-mbm";
    p->kind = iaiso_hw_platform_kind();
    p->work_mask = IAISO_HW_MBM_BYTES;
    p->read = resctrl_read;
    p->close = NULL;
    p->state = st;
    return 0;
#else
    (void)mon_dir;
    (void)resctrl_read;   /* resctrl is Linux only; keeps -Werror builds for Windows clean */
    return -1;
#endif
}

