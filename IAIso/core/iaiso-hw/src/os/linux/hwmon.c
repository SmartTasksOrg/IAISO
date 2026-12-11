/* Hottest hwmon temperature, metadata only (moved from hw_energy.c in 0.4.0, unchanged).
 * Original notes:
 *   thermal  hottest hwmon temp*_input, metadata only (never work)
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

/* ------------------------------------------------------------------ hwmon thermal (metadata) */

#if defined(__linux__)

int iaiso_hw_thermal_max(const char *sysfs_root, int32_t *temp_mc) {
    char dir[512];
    snprintf(dir, sizeof dir, "%s/class/hwmon", root_or_sys(sysfs_root));
    DIR *d = opendir(dir);
    if (!d) return -1;
    struct dirent *e;
    int found = 0;
    long best = 0;
    while ((e = readdir(d)) != NULL) {
        if (strncmp(e->d_name, "hwmon", 5) != 0) continue;
        char hd[800];
        snprintf(hd, sizeof hd, "%s/%s", dir, e->d_name);
        DIR *h = opendir(hd);
        if (!h) continue;
        struct dirent *f;
        while ((f = readdir(h)) != NULL) {
            size_t L = strlen(f->d_name);
            if (strncmp(f->d_name, "temp", 4) != 0 || L < 7 || strcmp(f->d_name + L - 6, "_input") != 0) continue;
            char fp[1100];
            snprintf(fp, sizeof fp, "%s/%s", hd, f->d_name);
            FILE *t = fopen(fp, "r");
            long v;
            if (!t) continue;
            /* HW-D06: strict like the counters (optional '-', digits, one newline); metadata only, never work */
            int neg = 0, ch = fgetc(t);
            if (ch == '-') neg = 1; else if (ch != EOF) ungetc(ch, t);
            unsigned long long u;
            int ok = iaiso_read_u64_fp(t, &u) == 0 && u < 1000000ULL;
            fclose(t);
            if (!ok) continue;
            v = neg ? -(long)u : (long)u;
            if (v > -273000 && v < 1000000 && (!found || v > best)) { best = v; found = 1; }
        }
        closedir(h);
    }
    closedir(d);
    if (!found) return -1;
    *temp_mc = (int32_t)best;
    return 0;
}

#else
int iaiso_hw_thermal_max(const char *r, int32_t *t) { (void)r; (void)t; return -1; }
#endif
