/* Small helpers shared by the Layer 0 providers (0.4.0: were file-static in hw_energy.c; bodies unchanged).
 * SPDX-License-Identifier: Apache-2.0 */
#ifndef IAISO_HW_UTIL_H
#define IAISO_HW_UTIL_H
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "internal.h"

static inline void set_err(char *err, const char *fmt, const char *a, const char *b) {
    if (err) snprintf(err, IAISO_ERR_LEN, fmt, a ? a : "", b ? b : "");
}

static inline uint64_t mono_ns(void) { return iaiso_mono_ns(); }

#if defined(__linux__)
/* Reads one unsigned decimal from a sysfs file. 0 ok; -1 with errno set. */
static inline int read_u64(const char *path, uint64_t *v) {
    FILE *f = fopen(path, "r");
    if (!f) return -1;
    unsigned long long x = 0;
    int ok = iaiso_read_u64_fp(f, &x) == 0;   /* HW-D04: "-1" and junk are read failures, not 2^64-1 */
    fclose(f);
    if (!ok) { errno = EIO; return -1; }
    *v = (uint64_t)x;
    return 0;
}

static inline int is_default_root(const char *root) { return root == NULL || root[0] == 0 || strcmp(root, "/sys") == 0; }
static inline const char *root_or_sys(const char *root) { return is_default_root(root) ? "/sys" : root; }
#endif
#endif
