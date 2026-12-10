/* Battle 3 round 4 (GPU-D02): amdsmi provider against a stub library, CPU identification, capi wiring.
 *   test_amd <fake_amdsmi.so>      SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../src/internal.h"
#include "iaiso_capi.h"

static int failures;
#define CHECK(c, ...) do { if (!(c)) { failures++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

int main(int argc, char **argv) {
    char vendor[16], brand[64], err[IAISO_ERR_LEN] = "";
    int rc = iaiso_hw_cpu_info(vendor, brand);
#if defined(__x86_64__) || defined(__i386__)
    CHECK(rc == 0 && (!strcmp(vendor, "GenuineIntel") || !strcmp(vendor, "AuthenticAMD") || vendor[0]), "cpu vendor: %s", vendor);
    CHECK(brand[0] != ' ' && (!brand[0] || brand[strlen(brand) - 1] != ' '), "brand trimmed: '%s'", brand);
#endif
    printf("cpu: %s / %s\n", vendor, brand);
    char hv[16];
    int virt = iaiso_hw_hypervisor(hv);
#if defined(__x86_64__) || defined(__i386__)
    CHECK(virt == 0 || virt == 1, "hypervisor check answers on x86: %d", virt);
    CHECK(virt == 0 ? !strcmp(hv, "none") : hv[0] != 0, "hypervisor name: %s", hv);
#endif
    printf("hypervisor: %d %s\n", virt, hv);
    iaiso_hw_provider p;
    iaiso_hw_snapshot a, b;
#if defined(__linux__)
    if (argc < 2) { printf("usage: test_amd <fake_amdsmi.so>\n"); return 2; }
    const char *lib = argv[1];
    CHECK(iaiso_hw_amdsmi_provider(&p, lib, -1, err) == 0, "amdsmi: %s", err);
    CHECK(p.kind == IAISO_HW_SIMULATED && p.work_mask == IAISO_HW_ENERGY && !strcmp(p.name, "amdsmi"), "stub is simulated");
    CHECK(p.read(&p, &a) == 0 && p.read(&p, &b) == 0, "reads");
    /* GPU 0: 1000 counts x 15.3 uJ = 15300 uJ; GPU 1: 250 x 1.0 = 250 uJ; the CPU handle is skipped */
    CHECK(iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY) == 15550, "energy delta %llu", (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY));
    setenv("IAISO_FAKE_AMDSMI_BACKWARDS", "1", 1);
    CHECK(p.read(&p, &b) != 0, "a counter going backwards fails the read");
    unsetenv("IAISO_FAKE_AMDSMI_BACKWARDS");
    p.close(&p);
    CHECK(iaiso_hw_amdsmi_provider(&p, lib, 1, err) == 0 && p.read(&p, &a) == 0 && p.read(&p, &b) == 0 &&
          iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY) == 250, "single GPU index 1: %s", err);
    if (p.close) p.close(&p);
    CHECK(iaiso_hw_amdsmi_provider(&p, lib, 5, err) != 0 && strstr(err, "out of range"), "bad index: %s", err);
    setenv("IAISO_FAKE_AMDSMI_NOENERGY", "1", 1);
    CHECK(iaiso_hw_amdsmi_provider(&p, lib, -1, err) != 0 && strstr(err, "energy counter"), "no counter: %s", err);
    unsetenv("IAISO_FAKE_AMDSMI_NOENERGY");
    CHECK(iaiso_hw_amdsmi_provider(&p, "/nonexistent/libamd_smi.so", -1, err) != 0 && strstr(err, "cannot load"), "missing: %s", err);
    /* F07 (verifier): a read that fails part-way (GPU 1 unsupported once) must not lose GPU 0's energy */
    CHECK(iaiso_hw_amdsmi_provider(&p, lib, -1, err) == 0 && p.read(&p, &a) == 0, "partial: %s", err);
    setenv("IAISO_FAKE_AMDSMI_NOENERGY", "1", 1);
    CHECK(p.read(&p, &b) != 0, "GPU 1 failing fails the read");
    unsetenv("IAISO_FAKE_AMDSMI_NOENERGY");
    CHECK(p.read(&p, &b) == 0 && iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY) == 30850,
          "no energy lost across a failed read: %llu (want 30850)", (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY));
    p.close(&p);
    /* fractional microjoules are carried, not dropped: 3 reads of 1000 x 15.3 */
    CHECK(iaiso_hw_amdsmi_provider(&p, lib, 0, err) == 0, "gpu0: %s", err);
    p.read(&p, &a); p.read(&p, &b); p.read(&p, &b); p.read(&p, &b);
    CHECK(iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY) == 45900, "carry: %llu", (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY));
    p.close(&p);
    char e2[256] = "";
    setenv("IAISO_AMDSMI_LIB", lib, 1);
    iaiso_handle *h = iaiso_capi_new("", "", "amdsmi:0", "x", 1, NULL, NULL, e2, sizeof e2);
    CHECK(h && !strcmp(iaiso_capi_provider_kind(h), "simulated"), "capi amdsmi:0: %s", e2);
    iaiso_capi_free(h);
    h = iaiso_capi_new("", "", "amdsmi:x", "x", 1, NULL, NULL, e2, sizeof e2);
    CHECK(!h && strstr(e2, "0..64"), "capi bad index: %s", e2);
    unsetenv("IAISO_AMDSMI_LIB");
#else
    (void)argc; (void)argv; (void)a; (void)b;
    CHECK(iaiso_hw_amdsmi_provider(&p, NULL, -1, err) != 0 && strstr(err, "Linux only"), "amdsmi refused: %s", err);
#endif
    printf("test_amd: %s (%d failure(s))\n", failures ? "FAILED" : "ok", failures);
    return failures ? 1 : 0;
}
