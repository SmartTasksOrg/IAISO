/* Micro-benchmark: ns per engine step, per governor step (simulated provider) and per HS256 verify.
 * Numbers are machine-specific; QEMU numbers measure the emulator, not an Arm core. SPDX-License-Identifier: Apache-2.0 */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <time.h>
#include "iaiso_arm.h"

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1e9 + (double)t.tv_nsec; }
static double clk(void *c) { (void)c; return 0.0; }

int main(void) {
    iaiso_config c; iaiso_config_default(&c); c.post_release_lock = 0;
    static iaiso_engine e; char err[IAISO_ERR_LEN];
    iaiso_engine_init(&e, &c, "bench", clk, NULL, NULL, NULL, err);
    iaiso_step_input in = {200, 0, 0, NULL, NULL};
    int N = 200000;
    double t0 = now();
    for (int i = 0; i < N; i++) iaiso_engine_step(&e, &in);
    double es = (now() - t0) / N;
    iaiso_hw_provider p; iaiso_hw_sim_provider(&p, 3, 3.0);
    iaiso_config pc; iaiso_config_default_physical(&pc);
    static iaiso_governor g;
    iaiso_governor_init(&g, &c, &pc, "bench", &p, NULL, clk, NULL, NULL, NULL, err);
    t0 = now();
    for (int i = 0; i < N; i++) iaiso_governor_step(&g, &in);
    double gs = (now() - t0) / N;
    const char *sc[] = {"tools"}; char tok[1024];
    iaiso_consent_issue((const uint8_t *)"k-0123456789abcdef0123456789abcdef", 32, "iaiso", "u", sc, 1, NULL, NULL, 1000, 60, "j", tok, sizeof tok);
    iaiso_consent_scope s;
    int M = 20000;
    t0 = now();
    for (int i = 0; i < M; i++) iaiso_consent_verify(tok, (const uint8_t *)"k-0123456789abcdef0123456789abcdef", 32, "iaiso", 1010, 0, NULL, NULL, NULL, &s, err);
    double vs = (now() - t0) / M;
    printf("{\"engine_step_ns\":%.1f,\"governor_step_ns\":%.1f,\"hs256_verify_ns\":%.1f,\"arch\":\"%s\"}\n", es, gs, vs,
#if defined(__aarch64__)
           "aarch64"
#else
           "x86_64"
#endif
    );
    return 0;
}
