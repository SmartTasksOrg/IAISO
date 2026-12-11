/* Battle 3 round 2 (WIN-D01): Windows Layer 0.
 * Everywhere: the EMI buffer parser against synthetic v1/v2 buffers (layout pinned to emi.h by asserts in src/os/windows/emi.c),
 * unit conversion, channel selection and malformed input; non-Windows builds refuse the Windows providers.
 * On Windows: QPC timer, QueryProcessCycleTime work counter, BCryptGenRandom secrets, 'auto' choosing wincycles,
 * and EMI / NVML either working or naming why not. Prints one "fleet:" JSON line for the hardware matrix.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../src/core/internal.h"
#include "iaiso_capi.h"

static int failures;
#define CHECK(c, ...) do { if (!(c)) { failures++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static size_t put16(uint8_t *b, size_t o, uint16_t v) { memcpy(b + o, &v, 2); return o + 2; }
static size_t put32(uint8_t *b, size_t o, uint32_t v) { memcpy(b + o, &v, 4); return o + 4; }
static size_t put64(uint8_t *b, size_t o, uint64_t v) { memcpy(b + o, &v, 8); return o + 8; }
static size_t put_wstr(uint8_t *b, size_t o, const char *s, size_t chars) {   /* UTF-16LE, NUL padded to chars */
    for (size_t i = 0; i < chars; i++) o = put16(b, o, (uint16_t)(i < strlen(s) ? (unsigned char)s[i] : 0));
    return o;
}

/* EMI_METADATA_V2 with the given channel names */
static size_t meta_v2(uint8_t *b, const char *const *names, int n) {
    memset(b, 0, 4096);
    size_t o = put_wstr(b, 0, "Intel", 16);
    o = put_wstr(b, o, "RAPL", 16);
    o = put16(b, o, 1);
    o = put16(b, o, (uint16_t)n);
    for (int i = 0; i < n; i++) {
        size_t chars = strlen(names[i]) + 1;
        o = put32(b, o, 0);                       /* EmiMeasurementUnitPicowattHours */
        o = put16(b, o, (uint16_t)(chars * 2));   /* bytes, including the NUL */
        o = put_wstr(b, o, names[i], chars);
    }
    return o;
}

static void test_parser(void) {
    uint8_t m[4096], d[512];
    char err[IAISO_ERR_LEN];
    iaiso_emi_layout l;
    const char *intel[] = {"RAPL_Package0_PKG", "RAPL_Package0_PP0", "RAPL_Package0_DRAM"};
    size_t ml = meta_v2(m, intel, 3);
    CHECK(iaiso_emi_parse_metadata(m, ml, 2, NULL, &l, err) == 0, "v2 parse: %s", err);
    CHECK(l.channel_count == 3 && l.n_selected == 1 && l.selected[0] && !strcmp(l.name[2], "RAPL_Package0_DRAM"),
          "default selects only the package channel (count %d, selected %d)", l.channel_count, l.n_selected);
    CHECK(iaiso_emi_parse_metadata(m, ml, 2, "*", &l, err) == 0 && l.n_selected == 3, "'*' selects all");
    CHECK(iaiso_emi_parse_metadata(m, ml, 2, "dram,pp0", &l, err) == 0 && l.n_selected == 2 && !l.selected[0], "substring list");
    CHECK(iaiso_emi_parse_metadata(m, ml, 2, "gpu", &l, err) != 0 && strstr(err, "no channel matches"), "no match: %s", err);
    CHECK(iaiso_emi_parse_metadata(m, ml, 2, "dram+pp0", &l, err) == 0 && l.n_selected == 2, "'+' separates channels too");
    {   /* F06 (verifier): the parser must not disturb a caller's strtok() walk (capi's combo list uses one) */
        char list[] = "wincycles,emi:pkg,nvml,amdsmi";
        int n = 0;
        for (char *t = strtok(list, ","); t; t = strtok(NULL, ",")) {
            n++;
            if (!strncmp(t, "emi:", 4)) iaiso_emi_parse_metadata(m, ml, 2, t + 4, &l, err);
        }
        CHECK(n == 4, "caller's tokenizer kept its place across the EMI parser: %d of 4 tokens", n);
    }

    /* measurement: PKG 7,500,000 pWh, PP0 5,000,000, DRAM 2,500,000 */
    iaiso_emi_parse_metadata(m, ml, 2, NULL, &l, err);
    size_t o = 0;
    o = put64(d, o, 7500000); o = put64(d, o, 1000);
    o = put64(d, o, 5000000); o = put64(d, o, 1001);
    o = put64(d, o, 2500000); o = put64(d, o, 1002);
    uint64_t pwh = 0, t = 0;
    CHECK(iaiso_emi_sum_measurement(&l, d, o, &pwh, &t) == 0 && pwh == 7500000 && t == 1000, "PKG only: %llu", (unsigned long long)pwh);
    iaiso_emi_parse_metadata(m, ml, 2, "*", &l, err);
    CHECK(iaiso_emi_sum_measurement(&l, d, o, &pwh, &t) == 0 && pwh == 15000000 && t == 1002, "all channels: %llu", (unsigned long long)pwh);
    CHECK(iaiso_emi_sum_measurement(&l, d, o - 1, &pwh, NULL) != 0, "short measurement buffer refused");

    /* malformed metadata */
    CHECK(iaiso_emi_parse_metadata(m, 60, 2, NULL, &l, err) != 0 && strstr(err, "too short"), "truncated header: %s", err);
    CHECK(iaiso_emi_parse_metadata(m, ml - 3, 2, NULL, &l, err) != 0 && strstr(err, "past the buffer"), "truncated name: %s", err);
    uint8_t z[4096];
    memcpy(z, m, sizeof z); put16(z, 66, 0);
    CHECK(iaiso_emi_parse_metadata(z, ml, 2, NULL, &l, err) != 0 && strstr(err, "out of range"), "zero channels: %s", err);
    memcpy(z, m, sizeof z); put16(z, 66, 1000);
    CHECK(iaiso_emi_parse_metadata(z, ml, 2, NULL, &l, err) != 0, "too many channels refused");
    memcpy(z, m, sizeof z); put32(z, 68, 7);
    CHECK(iaiso_emi_parse_metadata(z, ml, 2, NULL, &l, err) != 0 && strstr(err, "unknown unit"), "unknown unit: %s", err);
    memcpy(z, m, sizeof z); put16(z, 72, 0xFFFF);
    CHECK(iaiso_emi_parse_metadata(z, ml, 2, NULL, &l, err) != 0, "huge name size refused");
    CHECK(iaiso_emi_parse_metadata(m, ml, 3, NULL, &l, err) != 0 && strstr(err, "unsupported"), "version 3: %s", err);

    /* AMD-style names with no PKG channel: default refuses rather than summing overlapping channels */
    const char *amd[] = {"CORE0_ENERGY", "CORE1_ENERGY"};
    ml = meta_v2(m, amd, 2);
    CHECK(iaiso_emi_parse_metadata(m, ml, 2, NULL, &l, err) != 0 && strstr(err, "PKG"), "no package channel: %s", err);
    CHECK(iaiso_emi_parse_metadata(m, ml, 2, "core", &l, err) == 0 && l.n_selected == 2, "explicit core channels");

    /* v1: unit, OEM[16], Model[16], revision, name size, name */
    memset(m, 0, sizeof m);
    o = put32(m, 0, 0); o = put_wstr(m, o, "OEM", 16); o = put_wstr(m, o, "Model", 16); o = put16(m, o, 1);
    o = put16(m, o, 12); o = put_wstr(m, o, "Board", 6);
    CHECK(iaiso_emi_parse_metadata(m, o, 1, "*", &l, err) == 0 && l.channel_count == 1 && l.n_selected == 1 &&
          !strcmp(l.name[0], "Board"), "v1 parse: %s", err);
    /* F08 (verifier): a v1 meter is held to the same default as v2 channels: no PKG/Package name, not used */
    CHECK(iaiso_emi_parse_metadata(m, o, 1, NULL, &l, err) != 0 && strstr(err, "no channel matches"), "v1 Board refused by default: %s", err);
    memset(m, 0, sizeof m);
    o = put32(m, 0, 0); o = put_wstr(m, o, "OEM", 16); o = put_wstr(m, o, "Model", 16); o = put16(m, o, 1);
    o = put16(m, o, 16); o = put_wstr(m, o, "CPU_PKG", 8);
    CHECK(iaiso_emi_parse_metadata(m, o, 1, NULL, &l, err) == 0 && l.n_selected == 1, "v1 package meter accepted: %s", err);
    CHECK(iaiso_emi_parse_metadata(m, o, 1, "gpu", &l, err) != 0, "v1 filter that does not match is refused");
    CHECK(iaiso_emi_parse_metadata(m, 50, 1, NULL, &l, err) != 0, "v1 truncated");

    /* units: 1 pWh = 0.0036 uJ; 1 Wh = 3600 J */
    CHECK(iaiso_emi_pwh_to_uj(0) == 0 && iaiso_emi_pwh_to_uj(2500) == 9 && iaiso_emi_pwh_to_uj(277) == 0, "small conversions");
    CHECK(iaiso_emi_pwh_to_uj(1000000000000ULL) == 3600000000ULL, "1 Wh = 3.6e9 uJ: %llu", (unsigned long long)iaiso_emi_pwh_to_uj(1000000000000ULL));
    uint64_t big = iaiso_emi_pwh_to_uj(UINT64_MAX);
    CHECK(big > 66000000000000000ULL && big < 66500000000000000ULL, "no overflow at 2^64 pWh: %llu", (unsigned long long)big);
}

static void test_trust_rule(void) {
    const char *sys = "C:\\Windows\\system32";
    CHECK(iaiso_win_path_trusted("C:\\WINDOWS\\SYSTEM32\\nvml.dll", sys), "directly in System32, any case");
    CHECK(iaiso_win_path_trusted("C:\\Windows\\System32\\DriverStore\\FileRepository\\nv_dispi.inf_amd64_1\\nvml.dll", sys),
          "DCH DriverStore copy");
    CHECK(iaiso_win_path_trusted("C:\\Windows\\system32\\nvml.dll", "C:\\Windows\\system32\\"), "trailing separator in system dir");
    CHECK(!iaiso_win_path_trusted("C:\\Windows\\System32\\spool\\drivers\\color\\nvml.dll", sys), "writable System32 subfolder refused");
    CHECK(!iaiso_win_path_trusted("C:\\Windows\\System32\\DriverStore\\nvml.dll", sys), "DriverStore root is not FileRepository");
    CHECK(!iaiso_win_path_trusted("C:\\Windows\\System32\\DriverStore\\FileRepository\\..\\..\\Temp\\nvml.dll", sys), "dot-dot refused");
    CHECK(!iaiso_win_path_trusted("C:\\Windows\\System32Evil\\nvml.dll", sys), "prefix lookalike refused");
    CHECK(!iaiso_win_path_trusted("C:\\Users\\me\\nvml.dll", sys), "user folder refused");
    CHECK(!iaiso_win_path_trusted("\\\\?\\C:\\Windows\\System32\\nvml.dll", sys), "device path refused");
    CHECK(!iaiso_win_path_trusted("C:/Windows/System32/nvml.dll", sys), "forward slashes refused");
    CHECK(!iaiso_win_path_trusted("C:\\Windows\\System32", sys) && !iaiso_win_path_trusted("C:\\Windows\\System32\\", sys), "the directory itself");
    CHECK(!iaiso_win_path_trusted(NULL, sys) && !iaiso_win_path_trusted("x", "") && !iaiso_win_path_trusted("x", NULL), "null and empty");
}

/* JSON string body: quotes, backslashes and control characters escaped (WIN-D05) */
static void json_body(const char *s) {
    for (; *s; s++) {
        if (*s == '"' || *s == '\\') printf("\\%c", *s);
        else if ((unsigned char)*s < 32) printf("\\u%04x", (unsigned)(unsigned char)*s);
        else putchar(*s);
    }
}

static const char *kind(int k) { return k == 0 ? "measured" : k == 1 ? "simulated" : k == 2 ? "replayed" : "emulated"; }

static void test_platform(void) {
    iaiso_hw_provider p;
    iaiso_hw_snapshot a, b;
    char err[IAISO_ERR_LEN] = "", emi_why[IAISO_ERR_LEN] = "", nvml_why[IAISO_ERR_LEN] = "";
    CHECK(iaiso_mono_ns() > 0, "monotonic clock");
    CHECK(iaiso_hw_timer_provider(&p) == 0 && p.read(&p, &a) == 0 && p.read(&p, &b) == 0 && b.ts_ns >= a.ts_ns && a.ts_ns > 0,
          "timer provider");
    uint8_t s1[32], s2[32];
    CHECK(iaiso_consent_generate_secret(s1, 32) == 0 && iaiso_consent_generate_secret(s2, 32) == 0 && memcmp(s1, s2, 32) != 0,
          "CSPRNG secrets");
#if defined(_WIN32)
    CHECK(!strcmp(p.name, "qpc-timer") && p.kind == IAISO_HW_MEASURED && p.work_mask == 0, "timer is QPC, measured, not work");
    CHECK(iaiso_hw_wincycles_provider(&p, err) == 0, "wincycles: %s", err);
    unsigned long long cyc = 0;
    if (p.read) {
        CHECK(p.read(&p, &a) == 0, "wincycles read");
        for (volatile unsigned long k = 0; k < 20000000UL; k++) {}
        CHECK(p.read(&p, &b) == 0 && (b.valid_mask & IAISO_HW_CYCLES) && p.work_mask == IAISO_HW_CYCLES, "wincycles mask");
        cyc = (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_CYCLES);
        CHECK(cyc > 1000000ULL, "spinning charges cycles: %llu", cyc);
    }
    char e2[256] = "";
    iaiso_handle *h = iaiso_capi_new("", "", "auto", "win-test", 1, NULL, NULL, e2, sizeof e2);
    CHECK(h && !strcmp(iaiso_capi_provider_name(h), "wincycles") && !strcmp(iaiso_capi_provider_kind(h), "measured"),
          "auto picks wincycles on Windows: %s", h ? iaiso_capi_provider_name(h) : e2);
    if (h) { iaiso_capi_set_time(h, 1.0); iaiso_capi_step(h, 10, 0, 0, NULL, NULL); iaiso_capi_free(h); }
    int emi_ok = iaiso_hw_emi_provider(&p, NULL, emi_why) == 0;
    unsigned long long emi_uj = 0;
    char emi_name[64] = "none";   /* a copy: p.name belongs to the provider and is gone after p.close (Threadripper run) */
    if (emi_ok) {
        snprintf(emi_name, sizeof emi_name, "%s", p.name ? p.name : "");
        CHECK(p.read(&p, &a) == 0, "emi read");
        for (volatile unsigned long k = 0; k < 50000000UL; k++) {}
        CHECK(p.read(&p, &b) == 0 && b.energy_uj >= a.energy_uj, "emi energy does not go backwards");
        emi_uj = (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_ENERGY);
        if (p.close) p.close(&p);
    } else CHECK(!strncmp(emi_why, "emi:", 4), "emi failure names a reason: %s", emi_why);
    int nvml_ok = iaiso_hw_nvml_provider(&p, NULL, -1, nvml_why) == 0;
    const char *nvml_kind = "none";
    if (nvml_ok) { nvml_kind = kind(p.kind); if (p.close) p.close(&p); }
    else CHECK(!strncmp(nvml_why, "nvml:", 5), "nvml failure names a reason: %s", nvml_why);
    printf("fleet: {\"os\":\"windows\",\"wincycles_delta\":%llu,\"emi\":%s,\"emi_name\":\"", cyc, emi_ok ? "true" : "false");
    json_body(emi_name);
    printf("\",\"emi_delta_uj\":%llu,\"emi_why\":\"", emi_uj);
    json_body(emi_why);
    printf("\",\"nvml\":%s,\"nvml_kind\":\"%s\",\"nvml_why\":\"", nvml_ok ? "true" : "false", nvml_kind);
    json_body(nvml_why);
    printf("\"}\n");
#else
    CHECK(iaiso_hw_wincycles_provider(&p, err) != 0 && strstr(err, "Windows only"), "wincycles refused off Windows: %s", err);
    CHECK(iaiso_hw_emi_provider(&p, "*", err) != 0 && strstr(err, "Windows only"), "emi refused off Windows: %s", err);
    char e2[256] = "";
    iaiso_handle *h = iaiso_capi_new("", "", "wincycles", "x", 1, NULL, NULL, e2, sizeof e2);
    CHECK(!h && strstr(e2, "Windows only"), "capi names the reason: %s", e2);
    iaiso_capi_free(h);
    (void)emi_why; (void)nvml_why; (void)kind; (void)json_body;
#endif
}

int main(void) {
    test_parser();
    test_trust_rule();
    test_platform();
    printf("test_win: %s (%d failure(s))\n", failures ? "FAILED" : "ok", failures);
    return failures ? 1 : 0;
}
