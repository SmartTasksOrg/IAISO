/* probe: report which Layer 0 providers this machine offers and how each reading is labelled.
 * It never claims a measurement it did not make. Linux and Windows (0.3.0). SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <string.h>
#include "iaiso_arm.h"
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
static void nap_200ms(void) { Sleep(200); }
#define OS_NAME "windows"
#else
#include <time.h>
static void nap_200ms(void) { struct timespec t = {0, 200000000L}; nanosleep(&t, NULL); }
#define OS_NAME "linux-or-other"
#endif

static const char *kn(int k) { return k == 0 ? "measured" : k == 1 ? "simulated" : k == 2 ? "replayed" : "emulated"; }

static void json_str(const char *s) {
    putchar('"');
    for (const char *c = s; *c; c++) { if (*c == '"' || *c == '\\') putchar('\\'); putchar((unsigned char)*c < 32 ? ' ' : *c); }
    putchar('"');
}

#define NP 8
int main(int argc, char **argv) {
    const char *resctrl = argc > 1 ? argv[1] : "/sys/fs/resctrl";
    iaiso_hw_provider p;
    iaiso_hw_snapshot a, b;
    char vendor[16], brand[64];
    iaiso_hw_cpu_info(vendor, brand);
    printf("{\"version\":\"%s\",\"os\":\"%s\",\"cpu_vendor\":", IAISO_ARM_VERSION, OS_NAME);
    json_str(vendor);
    printf(",\"cpu_brand\":");
    json_str(brand);
    char hv[16];
    int virt = iaiso_hw_hypervisor(hv);
    printf(",\"hypervisor\":");
    if (virt == 1) json_str(hv); else printf(virt == 0 ? "null" : "\"unknown\"");
    printf(",\"hyperv_root\":%s", (virt == 0 && !strcmp(hv, "hyperv-root")) ? "true" : "false");
    printf(",\"arch\":\"%s\",\"providers\":[",
#if defined(__aarch64__) || defined(_M_ARM64)
           "aarch64"
#elif defined(__x86_64__) || defined(_M_X64)
           "x86_64"
#else
           "other"
#endif
    );
    int first = 1;
    struct { const char *name; int ok; char why[IAISO_ERR_LEN]; } r[NP];
    memset(r, 0, sizeof r);
    for (int i = 0; i < NP; i++) {
        static const char *names[NP] = {"timer", "perf", "resctrl", "rapl", "nvml", "wincycles", "emi", "amdsmi"};
        r[i].name = names[i];
        int rc;
        switch (i) {
        case 0: rc = iaiso_hw_timer_provider(&p); break;
        case 1: rc = iaiso_hw_perf_provider(&p); break;
        case 2: rc = iaiso_hw_resctrl_provider(&p, resctrl); break;
        case 3: rc = iaiso_hw_rapl_provider(&p, NULL, r[i].why); break;
        case 4: rc = iaiso_hw_nvml_provider(&p, NULL, -1, r[i].why); break;
        case 5: rc = iaiso_hw_wincycles_provider(&p, r[i].why); break;
        case 6: rc = iaiso_hw_emi_provider(&p, NULL, r[i].why); break;
        default: rc = iaiso_hw_amdsmi_provider(&p, NULL, -1, r[i].why); break;
        }
        r[i].ok = rc == 0;
        if (!r[i].ok) continue;
        int ra = p.read(&p, &a);
        if (i == 1 || i == 5) { for (volatile int k = 0; k < 2000000; k++) {} } else if (i != 0 && i != 2) nap_200ms();
        int rb = p.read(&p, &b);
        printf("%s{\"provider\":", first ? "" : ",");
        json_str(p.name);
        printf(",\"kind\":\"%s\",\"valid_mask\":%u", kn(p.kind), rb ? 0u : b.valid_mask);
        if (!ra && !rb && (b.valid_mask & IAISO_HW_CYCLES)) printf(",\"cycles_delta\":%llu", (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_CYCLES));
        if (!ra && !rb && (b.valid_mask & IAISO_HW_ENERGY)) printf(",\"energy_delta_uj\":%llu,\"window_ns\":%llu",
                                                                  (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY),
                                                                  (unsigned long long)(b.ts_ns - a.ts_ns));
        if (ra || rb) printf(",\"read_error\":true");
        printf("}");
        first = 0;
        if (p.close) p.close(&p);
    }
    printf("],\"unavailable\":[");
    first = 1;
    for (int i = 0; i < NP; i++) if (!r[i].ok) { printf("%s\"%s\"", first ? "" : ",", r[i].name); first = 0; }
    printf("],\"why\":{");
    first = 1;
    for (int i = 0; i < NP; i++) if (!r[i].ok && r[i].why[0]) { printf("%s\"%s\":", first ? "" : ",", r[i].name); json_str(r[i].why); first = 0; }
    int32_t t;
    if (iaiso_hw_thermal_max(NULL, &t) == 0) printf("},\"hottest_sensor_mc\":%d}\n", (int)t);
    else printf("},\"hottest_sensor_mc\":null}\n");
    return 0;
}
