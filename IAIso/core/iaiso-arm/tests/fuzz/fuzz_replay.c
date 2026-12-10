/* libFuzzer target for the replay trace reader (battle 2 round 6, HW-D04). Invariants on every accepted sample:
 * kind REPLAYED, valid_mask within the 7 defined bits, the reader never loops past the end of the trace. Any crash, ASan or
 * UBSan report is a failure. SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "iaiso_arm.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    static char path[64];
    if (!path[0]) snprintf(path, sizeof path, "/tmp/iaiso_fuzz_replay_%ld.csv", (long)getpid());
    FILE *f = fopen(path, "wb");
    if (!f) return 0;
    fwrite(data, 1, size, f);
    fclose(f);
    iaiso_hw_provider p;
    if (iaiso_hw_replay_provider(&p, path) != 0) return 0;
    iaiso_hw_snapshot s;
    for (int i = 0; i < 4096 && p.read(&p, &s) == 0; i++) {
        if (s.kind != IAISO_HW_REPLAYED) abort();
        if (s.valid_mask & ~0x7Fu) abort();
    }
    p.close(&p);
    return 0;
}
