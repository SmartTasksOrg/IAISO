/* Test stub for iaiso_integrations.gpu.nvml (battle 3 round 3). NOT a driver: it exports iaiso_fake_nvml, so every
 * reading through it is labelled "simulated". Two GPUs: 0 has an energy counter (Volta-class), 1 does not
 * (Pascal-class, like a GTX 1080 Ti). Env: IAISO_FAKE_NVML_BACKWARDS=1 makes energy go backwards,
 * IAISO_FAKE_NVML_STUCK_LIMIT=1 makes set-power-limit succeed without changing the limit. SPDX-License-Identifier: Apache-2.0 */
#include <stdlib.h>
#include <string.h>

typedef struct { unsigned long long total, free, used; } mem_t;
typedef struct { unsigned int gpu, memory; } util_t;
typedef struct { unsigned int pid; unsigned long long used; unsigned int gi, ci; } proc_t;
typedef struct { unsigned int pid; unsigned long long ts; unsigned int sm, mem, enc, dec; } psample_t;

int iaiso_fake_nvml = 1;
static unsigned long long energy0 = 1000000;
static unsigned int limit[2] = {260000, 250000};

static int dev(void *h) { return (int)(size_t)h - 1; }
int nvmlInit_v2(void) { return 0; }
int nvmlShutdown(void) { return 0; }
const char *nvmlErrorString(int c) { return c == 3 ? "Not Supported" : "Fake Error"; }
int nvmlSystemGetDriverVersion(char *v, unsigned int n) { strncpy(v, "999.99-fake", n); return 0; }
int nvmlDeviceGetCount_v2(unsigned int *n) { *n = 2; return 0; }
int nvmlDeviceGetHandleByIndex_v2(unsigned int i, void **h) { if (i > 1) return 2; *h = (void *)(size_t)(i + 1); return 0; }
int nvmlDeviceGetName(void *h, char *s, unsigned int n) { strncpy(s, dev(h) ? "Fake GTX 1080 Ti" : "Fake RTX 8000", n); return 0; }
int nvmlDeviceGetUUID(void *h, char *s, unsigned int n) { strncpy(s, dev(h) ? "GPU-fake-1" : "GPU-fake-0", n); return 0; }
int nvmlDeviceGetTotalEnergyConsumption(void *h, unsigned long long *e) {
    if (dev(h)) return 3;
    energy0 = getenv("IAISO_FAKE_NVML_BACKWARDS") ? energy0 - 5000 : energy0 + 25000;
    *e = energy0; return 0;
}
int nvmlDeviceGetPowerUsage(void *h, unsigned int *p) { *p = dev(h) ? 180000 : 200000; return 0; }
int nvmlDeviceGetTemperature(void *h, int s, unsigned int *t) { (void)s; *t = dev(h) ? 71 : 64; return 0; }
int nvmlDeviceGetUtilizationRates(void *h, util_t *u) { u->gpu = dev(h) ? 50 : 90; u->memory = 30; return 0; }
int nvmlDeviceGetMemoryInfo(void *h, mem_t *m) { (void)h; m->total = 48ULL << 30; m->used = 8ULL << 30; m->free = 40ULL << 30; return 0; }
int nvmlDeviceGetPowerManagementLimit(void *h, unsigned int *l) { *l = limit[dev(h)]; return 0; }
int nvmlDeviceGetPowerManagementLimitConstraints(void *h, unsigned int *lo, unsigned int *hi) { *lo = 125000; *hi = dev(h) ? 300000 : 280000; return 0; }
int nvmlDeviceGetPowerManagementDefaultLimit(void *h, unsigned int *l) { *l = dev(h) ? 250000 : 260000; return 0; }
int nvmlDeviceSetPowerManagementLimit(void *h, unsigned int l) {
    if (l < 125000 || l > (dev(h) ? 300000u : 280000u)) return 2;
    if (!getenv("IAISO_FAKE_NVML_STUCK_LIMIT")) limit[dev(h)] = l;
    return 0;
}
int nvmlDeviceGetMigMode(void *h, unsigned int *c, unsigned int *p) { (void)h; (void)c; (void)p; return 3; }
int nvmlDeviceGetComputeRunningProcesses_v3(void *h, unsigned int *n, proc_t *out) {
    if (dev(h)) { *n = 0; return 0; }
    if (!out || *n < 2) { *n = 2; return 7; }
    out[0].pid = 101; out[0].used = 4ULL << 30; out[0].gi = out[0].ci = 0xFFFFFFFFu;
    out[1].pid = 202; out[1].used = 0xFFFFFFFFFFFFFFFFULL; out[1].gi = 1; out[1].ci = 0;   /* WDDM-style unknown memory */
    *n = 2; return 0;
}
int nvmlDeviceGetProcessUtilization(void *h, psample_t *s, unsigned int *n, unsigned long long since) {
    if (dev(h)) return 6;   /* NOT_FOUND: no samples */
    if (!s || *n < 2) { *n = 2; return 7; }
    s[0].pid = 101; s[0].ts = since + 10; s[0].sm = 60;
    s[1].pid = 202; s[1].ts = since + 20; s[1].sm = 20;
    *n = 2; return 0;
}
