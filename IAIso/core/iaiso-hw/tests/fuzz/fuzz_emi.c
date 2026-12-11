/* libFuzzer target for the EMI buffer parser and the Windows DLL trust rule (battle 3 round 2, WIN-D06).
 * Byte 0 picks the interface version and byte 1 the channel filter; the rest is metadata, then measurement data and
 * a path. Invariants on every accepted layout: 1..IAISO_EMI_MAX_CHANNELS channels, n_selected equals the count of
 * selected flags and is not zero, names are NUL-terminated. Any crash, ASan or UBSan report is a failure.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "../../src/core/internal.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    if (size < 3) return 0;
    static const char *filters[] = {NULL, "", "*", "pkg", "dram,pp0", "core", ",,", "x,"};
    int version = data[0] % 4;
    const char *filter = filters[data[1] % 8];
    size_t split = size > 4 ? 2 + (size_t)data[2] * (size - 3) / 255 : size;
    iaiso_emi_layout l;
    char err[IAISO_ERR_LEN];
    if (iaiso_emi_parse_metadata(data + 3, split > 3 ? split - 3 : 0, version, filter, &l, err) == 0) {
        int sel = 0;
        if (l.channel_count < 1 || l.channel_count > IAISO_EMI_MAX_CHANNELS) abort();
        for (int i = 0; i < l.channel_count; i++) {
            sel += l.selected[i];
            if (!memchr(l.name[i], 0, sizeof l.name[i])) abort();
        }
        if (sel != l.n_selected || sel == 0) abort();
        uint64_t pwh, t;
        if (split < size) (void)iaiso_emi_sum_measurement(&l, data + split, size - split, &pwh, &t);
        (void)iaiso_emi_pwh_to_uj(pwh = (uint64_t)size * 0x9E3779B97F4A7C15ULL);
    }
    char path[512];
    size_t n = size - 3 < sizeof path - 1 ? size - 3 : sizeof path - 1;
    memcpy(path, data + 3, n);
    path[n] = 0;
    (void)iaiso_win_path_trusted(path, "C:\\Windows\\System32");
    return 0;
}
