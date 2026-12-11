/* A FAKE libnvidia-ml for tests (battle 2, round 2). It exports iaiso_fake_nvml, so the NVML provider labels every
 * reading SIMULATED. Two GPUs; each energy read advances the device's counter by (index+1) * 1000 mJ.
 * IAISO_FAKE_NVML_BACKWARDS=1 makes the next reads go backwards (driver-reload case). -DNO_ENERGY builds a library
 * without nvmlDeviceGetTotalEnergyConsumption (old driver case). SPDX-License-Identifier: Apache-2.0 */
#include <stdlib.h>
#ifndef IMPOSTOR
int iaiso_fake_nvml = 1;   /* the marker: an honest stub says so */
#endif
static unsigned long long e[2] = {5000, 7000};
static int devs[2] = {0, 1};
int nvmlInit_v2(void) { return 0; }
int nvmlShutdown(void) { return 0; }
int nvmlDeviceGetCount_v2(unsigned int *n) { *n = 2; return 0; }
int nvmlDeviceGetHandleByIndex_v2(unsigned int i, void **h) { if (i > 1) return 2; *h = &devs[i]; return 0; }
#ifndef NO_ENERGY
int nvmlDeviceGetTotalEnergyConsumption(void *h, unsigned long long *mj) {
    int i = *(int *)h;
    const char *b = getenv("IAISO_FAKE_NVML_BACKWARDS");
    if (b && b[0] == '1') e[i] = e[i] > 100 ? e[i] - 100 : 0;
    else e[i] += (unsigned long long)(i + 1) * 1000ULL;
    *mj = e[i];
    return 0;
}
#endif
