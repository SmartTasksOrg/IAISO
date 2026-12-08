/* probe: report which Layer 0 providers this machine offers and how each reading is labelled.
 * It never claims a measurement it did not make. SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include "iaiso_arm.h"

static const char *kn(int k) { return k == 0 ? "measured" : k == 1 ? "simulated" : k == 2 ? "replayed" : "emulated"; }

int main(int argc, char **argv) {
    const char *resctrl = argc > 1 ? argv[1] : "/sys/fs/resctrl";
    iaiso_hw_provider p;
    iaiso_hw_snapshot a, b;
    printf("{\"arch\":\"%s\",\"providers\":[",
#if defined(__aarch64__)
           "aarch64"
#else
           "x86_64-or-other"
#endif
    );
    int first = 1;
    struct { const char *name; int ok; } r[3];
    r[0].name = "timer"; r[0].ok = iaiso_hw_timer_provider(&p) == 0;
    if (r[0].ok) { p.read(&p, &a); p.read(&p, &b);
        printf("%s{\"provider\":\"%s\",\"kind\":\"%s\",\"valid_mask\":%u}", first ? "" : ",", p.name, kn(p.kind), b.valid_mask); first = 0; }
    r[1].name = "perf"; r[1].ok = iaiso_hw_perf_provider(&p) == 0;
    if (r[1].ok) { p.read(&p, &a); for (volatile int i = 0; i < 100000; i++) {} p.read(&p, &b);
        printf("%s{\"provider\":\"%s\",\"kind\":\"%s\",\"valid_mask\":%u,\"cycles_delta\":%llu}", first ? "" : ",", p.name, kn(p.kind),
               b.valid_mask, (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_CYCLES)); first = 0; if (p.close) p.close(&p); }
    r[2].name = "resctrl"; r[2].ok = iaiso_hw_resctrl_provider(&p, resctrl) == 0;
    if (r[2].ok) { p.read(&p, &b);
        printf("%s{\"provider\":\"%s\",\"kind\":\"%s\",\"valid_mask\":%u}", first ? "" : ",", p.name, kn(p.kind), b.valid_mask); first = 0; }
    printf("],\"unavailable\":[");
    first = 1;
    for (int i = 0; i < 3; i++) if (!r[i].ok) { printf("%s\"%s\"", first ? "" : ",", r[i].name); first = 0; }
    printf("]}\n");
    return 0;
}
