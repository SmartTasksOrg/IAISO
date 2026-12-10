/* calibrate: measure what a cycle costs in joules on this machine (battle 3 round 5, fleet job
 * iaiso-energy-calibration). Evidence for the physical-channel weights, whose defaults are placeholders (ARM-R07).
 *   calibrate [seconds]        default 10; idle phase first (same length, capped at 5 s), then a fixed integer load
 * For each energy source (rapl, emi, nvml, amdsmi) that opens, it reports idle watts, load watts and dynamic joules
 * per gigacycle, using the work counter (perf on Linux, wincycles on Windows) for cycles. Every number carries its
 * provider's label. A machine without a work counter or without energy sources says so; nothing is estimated.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "iaiso_arm.h"
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
static void nap_ms(unsigned ms) { Sleep(ms); }
#else
#include <time.h>
static void nap_ms(unsigned ms) { struct timespec t = {(time_t)(ms / 1000), (long)(ms % 1000) * 1000000L}; nanosleep(&t, NULL); }
#endif

static const char *kn(int k) { return k == 0 ? "measured" : k == 1 ? "simulated" : k == 2 ? "replayed" : "emulated"; }

static void js(const char *s) {
    putchar('"');
    for (; *s; s++) { if (*s == '"' || *s == '\\') putchar('\\'); putchar((unsigned char)*s < 32 ? ' ' : *s); }
    putchar('"');
}

static volatile uint64_t sink;
static void load_for(iaiso_hw_provider *clock, double seconds) {
    iaiso_hw_snapshot t0, t;
    clock->read(clock, &t0);
    uint64_t x = 0x9E3779B97F4A7C15ULL;
    do {
        for (int i = 0; i < 2000000; i++) { x ^= x << 13; x ^= x >> 7; x ^= x << 17; }   /* xorshift: ALU bound */
        sink = x;
        clock->read(clock, &t);
    } while ((double)(t.ts_ns - t0.ts_ns) < seconds * 1e9);
}

#define NE 4
int main(int argc, char **argv) {
    double secs = argc > 1 ? atof(argv[1]) : 10.0;
    if (!(secs >= 1.0 && secs <= 600.0)) { fprintf(stderr, "calibrate [seconds 1..600]\n"); return 2; }
    double idle_s = secs < 5.0 ? secs : 5.0;
    char vendor[16], brand[64], err[IAISO_ERR_LEN];
    iaiso_hw_cpu_info(vendor, brand);
    iaiso_hw_provider clk, work, e[NE];
    const char *ename[NE] = {"rapl", "emi", "nvml", "amdsmi"};
    char why[NE][IAISO_ERR_LEN];
    int eok[NE];
    memset(why, 0, sizeof why);
    if (iaiso_hw_timer_provider(&clk) != 0) { printf("{\"ok\":false,\"why\":\"no clock\"}\n"); return 1; }
#if defined(_WIN32)
    int wok = iaiso_hw_wincycles_provider(&work, err) == 0;
#else
    int wok = iaiso_hw_perf_provider(&work) == 0;
    if (!wok) snprintf(err, sizeof err, "perf unavailable (perf_event_paranoid, VM or container)");
#endif
    eok[0] = iaiso_hw_rapl_provider(&e[0], NULL, why[0]) == 0;
    eok[1] = iaiso_hw_emi_provider(&e[1], NULL, why[1]) == 0;
    eok[2] = iaiso_hw_nvml_provider(&e[2], NULL, -1, why[2]) == 0;
    eok[3] = iaiso_hw_amdsmi_provider(&e[3], NULL, -1, why[3]) == 0;
    iaiso_hw_snapshot ei0[NE], ei1[NE], el0[NE], el1[NE], w0, w1, c0, c1, c2;
    /* idle phase */
    clk.read(&clk, &c0);
    for (int i = 0; i < NE; i++) if (eok[i] && e[i].read(&e[i], &ei0[i])) eok[i] = 0;
    nap_ms((unsigned)(idle_s * 1000));
    clk.read(&clk, &c1);
    for (int i = 0; i < NE; i++) if (eok[i] && e[i].read(&e[i], &ei1[i])) eok[i] = 0;
    /* load phase */
    if (wok && work.read(&work, &w0)) wok = 0;
    for (int i = 0; i < NE; i++) if (eok[i] && e[i].read(&e[i], &el0[i])) eok[i] = 0;
    load_for(&clk, secs);
    clk.read(&clk, &c2);
    if (wok && work.read(&work, &w1)) wok = 0;
    for (int i = 0; i < NE; i++) if (eok[i] && e[i].read(&e[i], &el1[i])) eok[i] = 0;
    double ti = (double)(c1.ts_ns - c0.ts_ns) / 1e9, tl = (double)(c2.ts_ns - c1.ts_ns) / 1e9;
    unsigned long long cyc = wok ? (unsigned long long)iaiso_hw_delta(&w0, &w1, IAISO_HW_CYCLES) : 0ULL;
    printf("{\"schema\":\"iaiso-fleet-result/1\",\"suite\":\"iaiso-energy-calibration\",\"version\":\"%s\",\"cpu_vendor\":",
           IAISO_ARM_VERSION);
    js(vendor);
    printf(",\"cpu_brand\":");
    js(brand);
    char hv[16];
    int virt = iaiso_hw_hypervisor(hv);
    printf(",\"hypervisor\":");
    if (virt == 1) js(hv); else printf("null");
    printf(",\"idle_s\":%.3f,\"load_s\":%.3f,\"work_counter\":", ti, tl);
    if (wok) { js(work.name); printf(",\"work_kind\":\"%s\",\"cycles\":%llu", kn(work.kind), cyc); }
    else { printf("null,\"work_why\":"); js(err); }
    printf(",\"energy\":[");
    int first = 1;
    for (int i = 0; i < NE; i++) {
        printf("%s{\"source\":\"%s\"", first ? "" : ",", ename[i]);
        first = 0;
        if (!eok[i]) { printf(",\"available\":false,\"why\":"); js(why[i][0] ? why[i] : "read failed"); printf("}"); continue; }
        double ji = (double)iaiso_hw_delta(&ei0[i], &ei1[i], IAISO_HW_ENERGY) / 1e6;
        double jl = (double)iaiso_hw_delta(&el0[i], &el1[i], IAISO_HW_ENERGY) / 1e6;
        double idle_w = ti > 0 ? ji / ti : 0, load_w = tl > 0 ? jl / tl : 0;
        printf(",\"available\":true,\"provider\":");
        js(e[i].name);
        printf(",\"kind\":\"%s\",\"idle_w\":%.3f,\"load_w\":%.3f", kn(e[i].kind), idle_w, load_w);
        if (wok && cyc > 0) printf(",\"dynamic_j_per_gcycle\":%.6f", (jl - idle_w * tl) / ((double)cyc / 1e9));
        printf("}");
        if (e[i].close) e[i].close(&e[i]);
    }
    printf("],\"note\":\"energy is host-wide: other load on this machine is included; run on an idle machine\"}\n");
    if (wok && work.close) work.close(&work);
    return 0;
}
