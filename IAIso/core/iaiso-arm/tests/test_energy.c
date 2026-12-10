/* Energy, GPU, thermal and combo providers (battle 2 round 2, gate HW1). Usage: test_energy <fake_nvml.so> <fake_nvml_old.so>
 * Builds sysfs fixture trees under a temp dir, so nothing here reads real hardware: every provider must label
 * itself SIMULATED (or REPLAYED). SPDX-License-Identifier: Apache-2.0 */
#define _DEFAULT_SOURCE 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "iaiso_arm.h"

static int fails;
#define CHECK(cond, ...) do { if (!(cond)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static char root[256];
static double tick(void *c) { double *t = (double *)c; *t += 0.1; return *t; }
static void put(const char *rel, const char *val) {
    char p[512], d[512];
    snprintf(p, sizeof p, "%s/%s", root, rel);
    snprintf(d, sizeof d, "%s", p);
    for (char *s = d + strlen(root) + 1; *s; s++) if (*s == '/') { *s = 0; mkdir(d, 0755); *s = '/'; }
    FILE *f = fopen(p, "w");
    if (!f) { printf("cannot write %s\n", p); exit(2); }
    fputs(val, f); fclose(f);
}
static void zone(const char *z, const char *name, const char *uj, const char *max) {
    char r[256];
    snprintf(r, sizeof r, "class/powercap/%s/name", z); put(r, name);
    snprintf(r, sizeof r, "class/powercap/%s/energy_uj", z); put(r, uj);
    if (max) { snprintf(r, sizeof r, "class/powercap/%s/max_energy_range_uj", z); put(r, max); }
}

static void test_rapl(void) {
    zone("intel-rapl:0", "package-0\n", "1000000\n", "262143328850\n");
    zone("intel-rapl:1", "package-1\n", "2000000\n", "262143328850\n");
    zone("intel-rapl:0:0", "core\n", "900000000\n", NULL);          /* sub-zone: inside package-0 */
    zone("intel-rapl-mmio:0", "package-0\n", "900000000\n", NULL);  /* MMIO duplicate of package-0 */
    zone("intel-rapl:2", "psys\n", "900000000\n", NULL);            /* platform zone: includes the packages */
    iaiso_hw_provider p; char err[IAISO_ERR_LEN] = "";
    CHECK(iaiso_hw_rapl_provider(&p, root, err) == 0, "rapl provider: %s", err);
    CHECK(p.kind == IAISO_HW_SIMULATED, "a fixture root must be labelled simulated, got %d", (int)p.kind);
    CHECK(p.work_mask == IAISO_HW_ENERGY, "rapl work mask");
    iaiso_hw_snapshot a, b, c;
    CHECK(p.read(&p, &a) == 0 && a.energy_uj == 0, "first read is the baseline (0), got %llu", (unsigned long long)a.energy_uj);
    zone("intel-rapl:0", "package-0\n", "1500000\n", "262143328850\n");
    zone("intel-rapl:1", "package-1\n", "2250000\n", "262143328850\n");
    zone("intel-rapl:0:0", "core\n", "999999999\n", NULL);
    CHECK(p.read(&p, &b) == 0, "second read");
    CHECK(b.energy_uj == 750000, "two packages summed, sub-zone/mmio/psys ignored: got %llu", (unsigned long long)b.energy_uj);
    /* package-0 wraps: last 1500000, range 262143328850, now 100 -> delta = range - last + 100 */
    zone("intel-rapl:0", "package-0\n", "100\n", "262143328850\n");
    CHECK(p.read(&p, &c) == 0, "wrap read");
    unsigned long long want = 750000ULL + (262143328850ULL - 1500000ULL) + 100ULL;
    CHECK(c.energy_uj == want, "wraparound: got %llu want %llu", (unsigned long long)c.energy_uj, want);
    iaiso_hw_weights w; iaiso_hw_weights_default(&w);
    CHECK(iaiso_hw_work_units(&a, &b, &w) == 0, "0.75 J at 1 unit/J rounds down to 0 units");
    CHECK(iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY) == 750000, "energy delta");
    if (p.close) p.close(&p);
    /* a counter going backwards on a zone with no max_energy_range_uj fails the read (fail closed, no guess) */
    char mx[600]; snprintf(mx, sizeof mx, "%s/class/powercap/intel-rapl:1/max_energy_range_uj", root);
    unlink(mx);
    CHECK(iaiso_hw_rapl_provider(&p, root, err) == 0, "reopen: %s", err);
    iaiso_hw_snapshot d;
    CHECK(p.read(&p, &d) == 0, "prime");
    zone("intel-rapl:1", "package-1\n", "10\n", NULL);
    CHECK(p.read(&p, &d) != 0, "backwards without a range must fail");
    if (p.close) p.close(&p);
    /* no zones at all */
    char empty[300]; snprintf(empty, sizeof empty, "%s/none", root); mkdir(empty, 0755);
    CHECK(iaiso_hw_rapl_provider(&p, empty, err) != 0 && strstr(err, "not present"), "missing powercap: %s", err);
    /* permission denied (only testable as non-root: root bypasses file modes) */
    if (geteuid() != 0) {
        char r2[600]; snprintf(r2, sizeof r2, "%s/class/powercap/intel-rapl:0/energy_uj", root);
        char r3[600]; snprintf(r3, sizeof r3, "%s/class/powercap/intel-rapl:1/energy_uj", root);
        chmod(r2, 0); chmod(r3, 0);
        CHECK(iaiso_hw_rapl_provider(&p, root, err) != 0 && strstr(err, "not readable"), "EACCES reason: %s", err);
        chmod(r2, 0644); chmod(r3, 0644);
    } else printf("note: running as root, EACCES path not exercised\n");
}

static void test_nvml(const char *lib, const char *old) {
    iaiso_hw_provider p; char err[IAISO_ERR_LEN] = "";
    CHECK(iaiso_hw_nvml_provider(&p, lib, -1, err) == 0, "nvml: %s", err);
    CHECK(p.kind == IAISO_HW_SIMULATED, "the fake NVML exports iaiso_fake_nvml: must be simulated");
    iaiso_hw_snapshot a, b;
    CHECK(p.read(&p, &a) == 0 && a.energy_uj == 0, "baseline");
    CHECK(p.read(&p, &b) == 0, "read");
    CHECK(b.energy_uj == 3000000, "two GPUs: (1+2) J = 3,000,000 uJ, got %llu", (unsigned long long)b.energy_uj);
    setenv("IAISO_FAKE_NVML_BACKWARDS", "1", 1);
    CHECK(p.read(&p, &b) != 0, "a counter going backwards must fail the read");
    unsetenv("IAISO_FAKE_NVML_BACKWARDS");
    p.close(&p);
    CHECK(iaiso_hw_nvml_provider(&p, lib, 1, err) == 0, "single device: %s", err);
    CHECK(p.read(&p, &a) == 0 && p.read(&p, &b) == 0 && b.energy_uj == 2000000, "device 1 only: 2 J, got %llu", (unsigned long long)b.energy_uj);
    p.close(&p);
    CHECK(iaiso_hw_nvml_provider(&p, lib, 7, err) != 0 && strstr(err, "out of range"), "bad index: %s", err);
    CHECK(iaiso_hw_nvml_provider(&p, old, -1, err) != 0 && strstr(err, "lacks"), "old driver: %s", err);
    CHECK(iaiso_hw_nvml_provider(&p, "/nonexistent/libnvidia-ml.so.1", -1, err) != 0 && strstr(err, "cannot load"), "no driver: %s", err);
}

/* HW-D01: an impersonating library (no marker) is labelled measured only if root-owned and not writable by others */
static void test_untrusted_library(const char *imp) {
    iaiso_hw_provider p; char err[IAISO_ERR_LEN] = "";
    char cp[600]; snprintf(cp, sizeof cp, "%s/libnvidia-ml-impostor.so", root);
    char cmd[1400]; snprintf(cmd, sizeof cmd, "cp %s %s && chmod 0777 %s", imp, cp, cp);
    CHECK(system(cmd) == 0, "copy impostor");
    CHECK(iaiso_hw_nvml_provider(&p, cp, -1, err) == 0, "impostor loads: %s", err);
    CHECK(p.kind == IAISO_HW_SIMULATED, "a world-writable library must never be labelled measured (got %d)", (int)p.kind);
    p.close(&p);
    if (geteuid() == 0) {
        snprintf(cmd, sizeof cmd, "chmod 0755 %s", cp);
        CHECK(system(cmd) == 0, "chmod");
        CHECK(iaiso_hw_nvml_provider(&p, cp, -1, err) == 0, "root-owned impostor loads: %s", err);
        CHECK(p.kind == IAISO_HW_MEASURED, "root-owned, not writable by others: labelled measured (root is trusted by definition)");
        p.close(&p);
    }
}

static void test_thermal_combo(const char *lib) {
    put("class/hwmon/hwmon0/temp1_input", "45000\n");
    put("class/hwmon/hwmon1/temp2_input", "71500\n");
    put("class/hwmon/hwmon1/temp2_label", "Package id 0\n");
    int32_t t = 0;
    CHECK(iaiso_hw_thermal_max(root, &t) == 0 && t == 71500, "hottest sensor: %d", (int)t);
    zone("intel-rapl:1", "package-1\n", "2250000\n", "262143328850\n");
    iaiso_hw_provider kids[2], p; char err[IAISO_ERR_LEN] = "";
    char trace[300]; snprintf(trace, sizeof trace, "%s/trace.csv", root);
    put("trace.csv", "0,0,0,0,0,0,7\n10000000,30000000,60000000,3000000,0,0,7\n20000000,60000000,120000000,6000000,0,0,7\n");
    CHECK(iaiso_hw_replay_provider(&kids[0], trace) == 0, "replay child");
    CHECK(iaiso_hw_nvml_provider(&kids[1], lib, -1, err) == 0, "nvml child: %s", err);
    CHECK(iaiso_hw_combo_provider(&p, kids, 2, root, err) == 0, "combo: %s", err);
    CHECK(!strcmp(p.name, "combo(replay+nvml)"), "combo name %s", p.name);
    CHECK(p.kind == IAISO_HW_REPLAYED, "combo kind is the least trusted child (replayed=2 > simulated=1), got %d", (int)p.kind);
    CHECK((p.work_mask & (IAISO_HW_CYCLES | IAISO_HW_ENERGY)) == (IAISO_HW_CYCLES | IAISO_HW_ENERGY), "work mask union");
    iaiso_hw_snapshot a, b;
    CHECK(p.read(&p, &a) == 0 && p.read(&p, &b) == 0, "combo reads");
    CHECK(b.cycles == 30000000 && (b.valid_mask & IAISO_HW_CYCLES), "cycles from the replay child");
    CHECK(b.energy_uj == 3000000 && (b.valid_mask & IAISO_HW_ENERGY), "energy from nvml: %llu", (unsigned long long)b.energy_uj);
    CHECK((b.valid_mask & IAISO_HW_TEMP) && b.temp_mc == 71500, "thermal metadata attached");
    iaiso_hw_signature s; iaiso_hw_signature_of(&a, &b, &s);
    CHECK(s.have_temp && s.temp_c > 71.4 && s.temp_c < 71.6, "signature temperature %f", s.temp_c);
    CHECK(s.have_ipj && s.instructions_per_joule > 19.9e6 && s.instructions_per_joule < 20.1e6, "60M instructions / 3 J = 20M per joule, got %f", s.instructions_per_joule);
    iaiso_hw_weights w; iaiso_hw_weights_default(&w);
    uint64_t wu = iaiso_hw_work_units(&a, &b, &w);
    CHECK(wu == 30 + 6 + 3, "units = 30 (Mcycles) + 2*3 (Mstalls) + 3 (J): got %llu", (unsigned long long)wu);
    p.close(&p);
    /* fail closed: a child that runs dry fails the combo read, and the governor locks Layer 0 after 3 failures */
    put("short.csv", "0,0,0,0,0,0,7\n");
    snprintf(trace, sizeof trace, "%s/short.csv", root);
    CHECK(iaiso_hw_replay_provider(&kids[0], trace) == 0, "short replay");
    CHECK(iaiso_hw_rapl_provider(&kids[1], root, err) == 0, "rapl child: %s", err);
    CHECK(iaiso_hw_combo_provider(&p, kids, 2, NULL, err) == 0, "combo 2: %s", err);
    iaiso_config c; iaiso_config_default(&c);
    iaiso_governor g;
    double clk = 0;
    CHECK(iaiso_governor_init(&g, &c, &c, "energy", &p, NULL, tick, &clk, NULL, NULL, err) == 0, "governor: %s", err);
    iaiso_step_input in = {10, 0, 0, NULL, NULL};
    iaiso_outcome o = IAISO_OK;
    for (int i = 0; i < 5; i++) o = iaiso_governor_step(&g, &in);
    CHECK(o == IAISO_LOCKED, "provider loss must lock (got %d)", (int)o);
    p.close(&p);
    CHECK(iaiso_hw_combo_provider(&p, kids, 0, NULL, err) != 0, "empty combo refused");
}

int main(int argc, char **argv) {
    if (argc < 3) { printf("usage: test_energy <fake_nvml.so> <fake_nvml_old.so> [<impostor.so>]\n"); return 2; }
    snprintf(root, sizeof root, "/tmp/iaiso_energy_%d", (int)getpid());
    mkdir(root, 0755);
    test_rapl();
    test_nvml(argv[1], argv[2]);
    if (argc > 3) test_untrusted_library(argv[3]);
    test_thermal_combo(argv[1]);
    char cmd[300]; snprintf(cmd, sizeof cmd, "rm -rf %s", root);
    if (system(cmd) != 0) printf("note: could not remove %s\n", root);
    printf("test_energy: %s (%d failure%s)\n", fails ? "FAIL" : "ok", fails, fails == 1 ? "" : "s");
    return fails ? 1 : 0;
}
