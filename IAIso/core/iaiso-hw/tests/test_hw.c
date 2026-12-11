/* Layer 0 tests: design gates G2, G3, G4, attestation binding and the kill path.
 *   test_hw <fixtures_dir>
 * SPDX-License-Identifier: Apache-2.0 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "../src/core/internal.h"

static int fails;
#define CHECK(cond, ...) do { if (!(cond)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

typedef struct { double t; } tclock;
static double tick(void *c) { tclock *k = (tclock *)c; k->t += 0.1; return k->t; }
static double zero(void *c) { (void)c; return 0.0; }

typedef struct { int n; char kind[96][40]; char data[96][600]; } rec;
static void rec_fn(void *c, const iaiso_event *e) {
    rec *r = (rec *)c;
    if (r->n >= 96) return;
    snprintf(r->kind[r->n], 40, "%s", e->kind); snprintf(r->data[r->n], 600, "%s", e->data_json); r->n++;
}

/* G2: physical channel disabled -> the governor's event stream equals the bare engine's, byte for byte. */
static void test_g2_disabled_is_spec_engine(void) {
    iaiso_config c; iaiso_config_default(&c);
    rec a = {0}, b = {0}; tclock ka = {0}, kb = {0}; char err[IAISO_ERR_LEN];
    static iaiso_engine e; static iaiso_governor g;
    iaiso_engine_init(&e, &c, "x", tick, &ka, rec_fn, &a, err);
    iaiso_engine_set_timestamp_clock(&e, zero, NULL);
    iaiso_governor_init(&g, &c, NULL, "x", NULL, NULL, tick, &kb, rec_fn, &b, err);
    iaiso_engine_set_timestamp_clock(&g.logical, zero, NULL);
    for (int i = 0; i < 16; i++) {
        iaiso_step_input in = {(uint64_t)(i * 300), (uint64_t)(i % 3), (uint64_t)(i % 2), "s", NULL};
        iaiso_outcome o1 = iaiso_engine_step(&e, &in), o2 = iaiso_governor_step(&g, &in);
        CHECK(o1 == o2, "outcome differs at step %d", i);
    }
    CHECK(a.n == b.n, "event counts differ %d vs %d", a.n, b.n);
    for (int i = 0; i < a.n && i < b.n; i++)
        CHECK(!strcmp(a.kind[i], b.kind[i]) && !strcmp(a.data[i], b.data[i]), "event %d differs", i);
}

/* G3: every physical-channel event names its channel and provider kind; a simulated provider says so. */
static void test_g3_labelling(void) {
    iaiso_config c; iaiso_config_default(&c);
    iaiso_hw_provider p; iaiso_hw_sim_provider(&p, 7, 3.0);
    rec r = {0}; tclock k = {0}; char err[IAISO_ERR_LEN];
    static iaiso_governor g;
    CHECK(iaiso_governor_init(&g, &c, &c, "lab", &p, NULL, tick, &k, rec_fn, &r, err) == 0, "init: %s", err);
    iaiso_step_input in = {10, 0, 0, NULL, NULL};
    for (int i = 0; i < 4; i++) iaiso_governor_step(&g, &in);
    int phys = 0;
    for (int i = 0; i < r.n; i++)
        if (strstr(r.data[i], "\"channel\":\"physical\"")) {
            phys++;
            CHECK(strstr(r.data[i], "\"provider_kind\":\"simulated\"") != NULL, "physical event without simulated label: %s", r.data[i]);
        }
    CHECK(phys >= 3, "expected physical-channel step events, got %d", phys);
    CHECK(r.n > 0 && !strcmp(r.kind[1], "layer0.init"), "layer0.init not announced (got %s)", r.n > 1 ? r.kind[1] : "-");
    if (p.close) p.close(&p);
}

/* G4: counter wrap, a counter missing from one snapshot, and zero elapsed time. */
static void test_g4_edges(void) {
    iaiso_hw_snapshot a = {0}, b = {0};
    a.valid_mask = b.valid_mask = IAISO_HW_CYCLES | IAISO_HW_MBM_BYTES;
    a.cycles = UINT64_MAX - 99; b.cycles = 900;                     /* wrapped: true delta 1000 */
    CHECK(iaiso_hw_delta(&a, &b, IAISO_HW_CYCLES) == 1000, "wrap delta %llu", (unsigned long long)iaiso_hw_delta(&a, &b, IAISO_HW_CYCLES));
    b.valid_mask = IAISO_HW_CYCLES;                                  /* MBM missing in b */
    a.mbm_bytes = 0; b.mbm_bytes = 123456789;
    CHECK(iaiso_hw_delta(&a, &b, IAISO_HW_MBM_BYTES) == 0, "missing counter must contribute 0");
    iaiso_hw_snapshot c = a;                                         /* zero elapsed: no work */
    iaiso_hw_weights w; iaiso_hw_weights_default(&w);
    CHECK(iaiso_hw_work_units(&a, &c, &w) == 0, "identical snapshots must give 0 work units");
}

/* Kill path: a physical release locks Layer 0, calls the actuator once, and refuses later steps. */
static int actuations; static char act_reason[64];
static void actuator(void *ctx, const char *reason) { (void)ctx; actuations++; snprintf(act_reason, sizeof act_reason, "%s", reason); }
static void test_kill_path(const char *fixtures) {
    char path[512]; snprintf(path, sizeof path, "%s/neoverse_like_trace.csv", fixtures);
    iaiso_hw_provider p;
    CHECK(iaiso_hw_replay_provider(&p, path) == 0, "cannot open %s", path);
    iaiso_config lc; iaiso_config_default(&lc);
    iaiso_config pc; iaiso_config_default(&pc);
    pc.token_coefficient = 5.0; pc.dissipation_per_step = 0.0;       /* ~37 units per light sample (+0.19), ~215 per heavy one (+1.07) */
    rec r = {0}; tclock k = {0}; char err[IAISO_ERR_LEN];
    static iaiso_governor g;
    actuations = 0;
    iaiso_governor_init(&g, &lc, &pc, "kill", &p, NULL, tick, &k, rec_fn, &r, err);
    iaiso_governor_set_actuator(&g, actuator, NULL);
    iaiso_step_input in = {0, 0, 0, NULL, NULL};
    iaiso_outcome last = IAISO_OK;
    for (int i = 0; i < 5; i++) last = iaiso_governor_step(&g, &in);
    CHECK(g.locked_by_physical, "heavy trace did not lock Layer 0");
    CHECK(actuations == 1 && !strcmp(act_reason, "physical_release"), "actuator calls %d reason %s", actuations, act_reason);
    CHECK(last == IAISO_LOCKED, "step after lock returned %s", iaiso_outcome_name(last));
    int saw = 0; for (int i = 0; i < r.n; i++) if (!strcmp(r.kind[i], "layer0.locked")) saw++;
    CHECK(saw == 1, "layer0.locked emitted %d times", saw);
    if (p.close) p.close(&p);
}

/* Fail closed: the provider disappears (end of trace) -> after 3 failed reads Layer 0 locks. */
static void test_provider_loss_fails_closed(const char *fixtures) {
    char path[512]; snprintf(path, sizeof path, "%s/neoverse_like_trace.csv", fixtures);
    iaiso_hw_provider p; iaiso_hw_replay_provider(&p, path);
    iaiso_config c; iaiso_config_default(&c);
    c.token_coefficient = 0.0;                                       /* the trace itself never releases */
    tclock k = {0}; char err[IAISO_ERR_LEN];
    static iaiso_governor g;
    actuations = 0;
    iaiso_governor_init(&g, &c, &c, "loss", &p, NULL, tick, &k, NULL, NULL, err);
    iaiso_governor_set_actuator(&g, actuator, NULL);
    iaiso_step_input in = {0, 0, 0, NULL, NULL};
    for (int i = 0; i < 5; i++) iaiso_governor_step(&g, &in);         /* consumes the 5 samples */
    CHECK(!g.locked_by_physical, "locked before the provider was lost");
    for (int i = 0; i < 3; i++) iaiso_governor_step(&g, &in);
    CHECK(g.locked_by_physical && !strcmp(act_reason, "provider_lost"), "provider loss did not fail closed");
    if (p.close) p.close(&p);
}

/* Attestation binding: known-answer SHA-256, challenge layout, canonical config stability. */
static void test_attestation_binding(void) {
    uint8_t h[32];
    iaiso_sha256("abc", 3, h);
    static const uint8_t kat[4] = {0xba, 0x78, 0x16, 0xbf};
    CHECK(!memcmp(h, kat, 4) && h[31] == 0xad, "SHA-256(abc) known answer failed");
    iaiso_config c; iaiso_config_default(&c);
    char t1[1024], t2[1024];
    int n1 = iaiso_config_canonical(&c, "eu-ai-act", t1, sizeof t1), n2 = iaiso_config_canonical(&c, "eu-ai-act", t2, sizeof t2);
    CHECK(n1 > 0 && n1 == n2 && !strcmp(t1, t2), "canonical config not stable");
    uint8_t ch[64], nonce[32] = {1};
    iaiso_attest_challenge(t1, (size_t)n1, nonce, sizeof nonce, ch);
    iaiso_sha256(t1, (size_t)n1, h);
    CHECK(!memcmp(ch, h, 32), "challenge first half is not SHA-256(config)");
    c.release_threshold = 0.96;
    iaiso_config_canonical(&c, "eu-ai-act", t2, sizeof t2);
    CHECK(strcmp(t1, t2) != 0, "a threshold change must change the canonical text");
    uint8_t tok[64]; char err[IAISO_ERR_LEN];
    CHECK(iaiso_attest_tsm_report(ch, tok, sizeof tok, err) < 0, "a token was produced on a non-realm host");
}

/* Platform timer: on aarch64 the generic timer is EL0-readable; QEMU must be labelled emulated, not measured. */
static void test_timer_kind(void) {
    iaiso_hw_provider p;
    if (iaiso_hw_timer_provider(&p) != 0) { printf("skip: no timer provider\n"); return; }
    iaiso_hw_snapshot a, b;
    p.read(&p, &a); for (volatile int i = 0; i < 200000; i++) { } p.read(&p, &b);
    CHECK(iaiso_hw_delta(&a, &b, IAISO_HW_TIMER) > 0, "timer did not advance");
    printf("timer provider %s kind=%d (%s)\n", p.name, (int)p.kind, p.kind == IAISO_HW_MEASURED ? "measured" : p.kind == IAISO_HW_EMULATED ? "emulated" : "other");
#if defined(__aarch64__)
    if (getenv("IAISO_EXPECT_EMULATED")) CHECK(p.kind == IAISO_HW_EMULATED, "QEMU run not labelled emulated");
#endif
}

/* ARM-D06: with 2.0 defaults the physical channel never dissipated while idle (empty steps do not dissipate
 * and dissipation_per_second is 0), so one burst kept Layer 0 escalated forever. Heat leaves with time. */
static void test_physical_channel_cools_down(void) {
    iaiso_config pc;
#ifdef IAISO_HAVE_PHYSICAL_DEFAULTS
    iaiso_config_default_physical(&pc);
#else
    iaiso_config_default(&pc);
    CHECK(0, "iaiso_config_default_physical() missing: physical channel has no time-based dissipation");
#endif
    tclock k = {0}; char err[IAISO_ERR_LEN];
    static iaiso_engine e;
    iaiso_engine_init(&e, &pc, "cool", tick, &k, NULL, NULL, err);
    iaiso_step_input burst = {(uint64_t)(0.8 / pc.token_coefficient * 1000.0), 0, 0, NULL, NULL}, idle = {0, 0, 0, NULL, NULL};
    iaiso_engine_step(&e, &burst);
    double peak = e.pressure;
    for (int i = 0; i < 200; i++) iaiso_engine_step(&e, &idle);   /* 20 s of idle samples at 0.1 s */
    CHECK(peak > 0.5 && e.pressure < 0.1, "after 20 s idle pressure %.3f (peak %.3f): no cooling", e.pressure, peak);
}

/* ARM-D13 (found through the round 5 councils): a provider without work counters (the timer) was accepted for
 * the physical channel, and the README's own example fell back to it. Such a channel can never add pressure. */
static void test_governor_rejects_provider_without_work_counters(void) {
    iaiso_hw_provider p;
    if (iaiso_hw_timer_provider(&p) != 0) return;
    iaiso_config c; iaiso_config_default(&c);
    tclock k = {0}; char err[IAISO_ERR_LEN] = "";
    static iaiso_governor g;
    int rc = iaiso_governor_init(&g, &c, &c, "nowork", &p, NULL, tick, &k, NULL, NULL, err);
    CHECK(rc != 0 && strstr(err, "work counter"), "timer-only provider accepted for the physical channel (rc %d, %s)", rc, err);
}

/* HW-D04 (battle 2 round 6): the replay reader and sysfs counter reads accept only strict decimals. */
static void test_strict_numbers(const char *fx) {
    static const char *bad[] = {"replay_bad_negative.csv", "replay_bad_junk.csv", "replay_bad_nine_columns.csv",
                                "replay_bad_overflow.csv", "replay_bad_space.csv"};
    char path[1024];
    iaiso_hw_provider p; iaiso_hw_snapshot s;
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        snprintf(path, sizeof path, "%s/%s", fx, bad[i]);
        CHECK(iaiso_hw_replay_provider(&p, path) == 0, "cannot open %s", path);
        CHECK(p.read(&p, &s) != 0, "malformed trace %s accepted (cycles %llu)", bad[i], (unsigned long long)s.cycles);
        p.close(&p);
    }
    snprintf(path, sizeof path, "%s/replay_ok_long_comment_crlf.csv", fx);
    CHECK(iaiso_hw_replay_provider(&p, path) == 0, "cannot open %s", path);
    CHECK(p.read(&p, &s) == 0 && s.cycles == 2 && !(s.valid_mask & IAISO_HW_ENERGY), "a long comment broke the trace");
    CHECK(p.read(&p, &s) == 0 && s.cycles == 4 && s.energy_uj == 500 && (s.valid_mask & IAISO_HW_ENERGY), "8-column line misread");
    p.close(&p);
    {   /* HW-D07: a 2 MiB comment is skipped without being buffered */
        char big[] = "/tmp/iaiso_test_big_XXXXXX";
        int gfd = mkstemp(big);
        FILE *gf = gfd >= 0 ? fdopen(gfd, "wb") : NULL;
        CHECK(gf != NULL, "cannot create a temporary trace");
        if (gf) {
            fputc('#', gf);
            for (long i = 0; i < 2L * 1024 * 1024; i++) fputc('x', gf);
            fputs("\n9,8,7,0,0,0,3\n", gf);
            fclose(gf);
            CHECK(iaiso_hw_replay_provider(&p, big) == 0, "cannot open %s", big);
            CHECK(p.read(&p, &s) == 0 && s.cycles == 8, "a 2 MiB comment broke the trace");
            p.close(&p);
            remove(big);
        }
    }
    /* HW-D05: CRLF written here, because the repository's .gitattributes (text=auto) normalises fixtures to LF */
    char crlf[] = "/tmp/iaiso_test_crlf_XXXXXX";
    int fd = mkstemp(crlf);
    FILE *cf = fd >= 0 ? fdopen(fd, "wb") : NULL;
    CHECK(cf != NULL, "cannot create a temporary CRLF trace");
    if (cf) {
        fputs("# windows line endings\r\n1,2,3,0,0,0,3\r\n2,4,6,0,0,0,67,500\r\n", cf);
        fclose(cf);
        CHECK(iaiso_hw_replay_provider(&p, crlf) == 0, "cannot open %s", crlf);
        CHECK(p.read(&p, &s) == 0 && s.cycles == 2, "CRLF line misread");
        CHECK(p.read(&p, &s) == 0 && s.energy_uj == 500, "CRLF 8-column line misread");
        p.close(&p);
        remove(crlf);
    }
    /* HW-D06 (round 7 verifier): out-of-range valid_mask and NUL bytes; written here because a NUL cannot live in a
     * text fixture */
    static const struct { const char *data; size_t len; const char *what; } bad_written[] = {
        {"1,2,3,0,0,0,255\n", 16, "valid_mask 255"},
        {"1,2,3,0,0,0,4294967296\n", 23, "valid_mask 2^32"},
        {"1,2,3,4,5,6,7\0junk,-1", 22, "NUL then junk at end of file"},
        {"1,2,3,0,0,0,64\n", 15, "energy bit with no energy column"},
    };
    for (size_t i = 0; i < sizeof bad_written / sizeof bad_written[0]; i++) {
        char tmp[] = "/tmp/iaiso_test_bad_XXXXXX";
        int bfd = mkstemp(tmp);
        FILE *bf = bfd >= 0 ? fdopen(bfd, "wb") : NULL;
        CHECK(bf != NULL, "cannot create a temporary trace");
        if (!bf) continue;
        fwrite(bad_written[i].data, 1, bad_written[i].len, bf);
        fclose(bf);
        CHECK(iaiso_hw_replay_provider(&p, tmp) == 0, "cannot open %s", tmp);
        CHECK(p.read(&p, &s) != 0, "malformed trace accepted: %s", bad_written[i].what);
        p.close(&p);
        remove(tmp);
    }
#ifndef HW_D04_REPLAY_ONLY   /* defined only for the fail-before run on 0.2.0, which has no iaiso_read_u64_fp */
    static const char *bad_counters[] = {"-1\n", "12abc\n", "Unavailable\n", "", " 5\n", "184467440737095516160\n"};
    for (size_t i = 0; i < sizeof bad_counters / sizeof bad_counters[0]; i++) {
        unsigned long long v = 0;
        FILE *f = fmemopen((void *)bad_counters[i], strlen(bad_counters[i]) ? strlen(bad_counters[i]) : 1, "r");
        CHECK(f && iaiso_read_u64_fp(f, &v) != 0, "counter text '%s' accepted as %llu", bad_counters[i], v);
        if (f) fclose(f);
    }
    static const struct { const char *data; size_t len; } bad_bytes[] = {{"123\0-1 junk\n", 12}, {"5 \n", 3}, {"5\n\n", 3}, {"5\t", 2}};
    for (size_t i = 0; i < sizeof bad_bytes / sizeof bad_bytes[0]; i++) {     /* HW-D06 */
        unsigned long long w = 0;
        FILE *bf = fmemopen((void *)bad_bytes[i].data, bad_bytes[i].len, "r");
        CHECK(bf && iaiso_read_u64_fp(bf, &w) != 0, "counter bytes #%zu accepted as %llu", i, w);
        if (bf) fclose(bf);
    }
    unsigned long long v = 0;
    FILE *f = fmemopen((void *)"123456789\n", 10, "r");
    CHECK(f && iaiso_read_u64_fp(f, &v) == 0 && v == 123456789ULL, "valid counter rejected");
    if (f) fclose(f);
#endif
}

int main(int argc, char **argv) {
    const char *fx = argc > 1 ? argv[1] : "tests/fixtures";
    test_g2_disabled_is_spec_engine();
    test_g3_labelling();
    test_g4_edges();
    test_kill_path(fx);
    test_provider_loss_fails_closed(fx);
    test_attestation_binding();
    test_timer_kind();
    test_physical_channel_cools_down();
    test_governor_rejects_provider_without_work_counters();
    test_strict_numbers(fx);
    printf("test_hw: %s (%d failure(s))\n", fails ? "FAILED" : "ok", fails);
    return fails ? 1 : 0;
}
