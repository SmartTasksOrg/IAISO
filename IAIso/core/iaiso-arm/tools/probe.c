/* probe: report which Layer 0 providers this machine offers and how each reading is labelled.
 * It never claims a measurement it did not make. SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <string.h>
#include <time.h>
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
    struct { const char *name; int ok; char why[IAISO_ERR_LEN]; } r[5];
    memset(r, 0, sizeof r);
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
    /* 0.2.0: energy (RAPL, NVML) over a ~200 ms window, and the hottest hwmon sensor (metadata) */
    struct timespec nap = {0, 200000000L};
    r[3].name = "rapl"; r[3].ok = iaiso_hw_rapl_provider(&p, NULL, r[3].why) == 0;
    if (r[3].ok) { p.read(&p, &a); nanosleep(&nap, NULL); int rd = p.read(&p, &b);
        printf("%s{\"provider\":\"%s\",\"kind\":\"%s\",\"valid_mask\":%u,\"energy_delta_uj\":%llu%s}", first ? "" : ",", p.name, kn(p.kind),
               b.valid_mask, rd ? 0ULL : (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY), rd ? ",\"read_error\":true" : ""); first = 0; if (p.close) p.close(&p); }
    r[4].name = "nvml"; r[4].ok = iaiso_hw_nvml_provider(&p, NULL, -1, r[4].why) == 0;
    if (r[4].ok) { p.read(&p, &a); nanosleep(&nap, NULL); int rd = p.read(&p, &b);
        printf("%s{\"provider\":\"%s\",\"kind\":\"%s\",\"valid_mask\":%u,\"energy_delta_uj\":%llu%s}", first ? "" : ",", p.name, kn(p.kind),
               b.valid_mask, rd ? 0ULL : (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY), rd ? ",\"read_error\":true" : ""); first = 0; if (p.close) p.close(&p); }
    printf("],\"unavailable\":[");
    first = 1;
    for (int i = 0; i < 5; i++) if (!r[i].ok) {
        printf("%s\"%s\"", first ? "" : ",", r[i].name); first = 0;
    }
    printf("],\"why\":{");
    first = 1;
    for (int i = 3; i < 5; i++) if (!r[i].ok && r[i].why[0]) {
        printf("%s\"%s\":\"", first ? "" : ",", r[i].name); first = 0;
        for (const char *c = r[i].why; *c; c++) { if (*c == '"' || *c == '\\') putchar('\\'); putchar(*c); }
        putchar('"');
    }
    int32_t t;
    if (iaiso_hw_thermal_max(NULL, &t) == 0) printf("},\"hottest_sensor_mc\":%d}\n", (int)t);
    else printf("},\"hottest_sensor_mc\":null}\n");
    return 0;
}
