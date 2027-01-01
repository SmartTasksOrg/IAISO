/* Unit tests for defects found in the round 2 build review (each fails on 0.1.0 and passes after the fix).
 * SPDX-License-Identifier: Apache-2.0 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../src/core/internal.h"

static int fails;
#define CHECK(cond, ...) do { if (!(cond)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static double t0(void *c) { (void)c; return 0.0; }
typedef struct { char last_kind[40]; char last[2048]; int n; double last_ts; } cap;
static void cap_fn(void *c, const iaiso_event *e) {
    cap *k = (cap *)c;
    snprintf(k->last_kind, sizeof k->last_kind, "%s", e->kind);
    snprintf(k->last, sizeof k->last, "%s", e->data_json);
    k->last_ts = e->timestamp; k->n++;
}

/* ARM-D01: a long tag replaced the whole engine.step payload with {"error":...}: the audit event lost
 * step, pressure, delta and decay (CWE-778 insufficient logging). */
static void test_long_tag_keeps_step_fields(void) {
    iaiso_config c; iaiso_config_default(&c);
    static iaiso_engine e; cap k = {0}; char err[IAISO_ERR_LEN];
    iaiso_engine_init(&e, &c, "t", t0, NULL, cap_fn, &k, err);
    char tag[4000]; memset(tag, 'x', sizeof tag - 1); tag[sizeof tag - 1] = 0;
    iaiso_step_input in = {100, 0, 0, tag, NULL};
    iaiso_engine_step(&e, &in);
    jarena a = {0}; char pe[64];
    jv *d = json_parse(&a, k.last, strlen(k.last), pe, sizeof pe);
    CHECK(d && json_get(d, "step") && json_get(d, "pressure") && json_get(d, "delta") && json_get(d, "decay"),
          "engine.step with a 4000-char tag lost its fields: %.80s", k.last);
    const jv *tg = d ? json_get(d, "tag") : NULL;
    CHECK(tg && tg->t == J_STR && tg->slen < 4000, "tag should be kept but truncated, got %s", tg ? "untruncated" : "missing");
    json_free(&a);
}

/* ARM-D02: lifetime totals wrapped at 2^64, so a cap could be bypassed by many huge steps (CWE-190). */
static void test_totals_saturate(void) {
    iaiso_config c; iaiso_config_default(&c);
    c.token_coefficient = 0; c.tool_coefficient = 0; c.depth_coefficient = 0; c.dissipation_per_step = 0;
    c.max_total_tokens = UINT64_MAX;
    static iaiso_engine e; char err[IAISO_ERR_LEN];
    iaiso_engine_init(&e, &c, "t", t0, NULL, NULL, NULL, err);
    e.total_tokens = UINT64_MAX - 5;
    iaiso_step_input in = {10, 0, 0, NULL, NULL};
    iaiso_outcome o = iaiso_engine_step(&e, &in);
    CHECK(e.total_tokens == UINT64_MAX, "total_tokens wrapped to %llu", (unsigned long long)e.total_tokens);
    CHECK(o == IAISO_LOCKED, "cap at UINT64_MAX must lock once saturated, got %s", iaiso_outcome_name(o));
}

/* ARM-D03: with no timestamp clock every production event carried timestamp 0.0. */
static void test_default_timestamp_is_wall_clock(void) {
    iaiso_config c; iaiso_config_default(&c);
    static iaiso_engine e; cap k = {0}; char err[IAISO_ERR_LEN];
    iaiso_engine_init(&e, &c, "t", t0, NULL, cap_fn, &k, err);
    CHECK(k.last_ts > 1.6e9, "engine.init timestamp is %.3f, expected Unix wall time", k.last_ts);
}

/* ARM-D04: iaiso_consent_verify used static buffers, so two threads verifying at once could read each other's
 * payload (CWE-362). Checked here structurally: verifying token B while token A's result is in use must not
 * change A's claims; the fix moves the buffers to the stack. */
static void test_verify_reentrant(void) {
    const uint8_t key[] = "k-0123456789abcdef0123456789abcdef"; const char *sc[] = {"tools"};
    char a[1024], b[1024]; char err[IAISO_ERR_LEN];
    iaiso_consent_issue(key, 32, "iaiso", "alice", sc, 1, NULL, NULL, 1000, 60, "j-a", a, sizeof a);
    iaiso_consent_issue(key, 32, "iaiso", "bob", sc, 1, NULL, NULL, 1000, 60, "j-b", b, sizeof b);
    iaiso_consent_scope sa, sb;
    CHECK(iaiso_consent_verify(a, key, 32, "iaiso", 1010, 0, NULL, NULL, NULL, &sa, err) == IAISO_CONSENT_OK, "verify a: %s", err);
    CHECK(iaiso_consent_verify(b, key, 32, "iaiso", 1010, 0, NULL, NULL, NULL, &sb, err) == IAISO_CONSENT_OK, "verify b: %s", err);
    CHECK(!strcmp(sa.sub, "alice") && !strcmp(sb.sub, "bob"), "claims crossed: %s %s", sa.sub, sb.sub);
#ifdef IAISO_CONSENT_VERIFY_REENTRANT
    CHECK(IAISO_CONSENT_VERIFY_REENTRANT == 1, "verify not marked reentrant");
#else
    CHECK(0, "iaiso_consent_verify is not declared reentrant (IAISO_CONSENT_VERIFY_REENTRANT missing)");
#endif
}

/* JWT hardening: alg none, alg confusion and a trailing-bits signature are rejected. */
static void test_jwt_rejections(void) {
    const uint8_t key[] = "secret-0123456789abcdef0123456789"; const char *sc[] = {"tools"};
    char tok[1024]; char err[IAISO_ERR_LEN]; iaiso_consent_scope s;
    iaiso_consent_issue(key, 32, "iaiso", "u", sc, 1, NULL, NULL, 1000, 60, "j", tok, sizeof tok);
    char *dot = strchr(tok, '.');
    char none[1024];
    snprintf(none, sizeof none, "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0%.*s.", (int)(strrchr(tok, '.') - dot), dot);
    CHECK(iaiso_consent_verify(none, key, 32, "iaiso", 1010, 0, NULL, NULL, NULL, &s, err) == IAISO_CONSENT_INVALID, "alg none accepted");
    char bad[1024]; snprintf(bad, sizeof bad, "%s", tok); bad[strlen(bad) - 1] ^= 1;
    CHECK(iaiso_consent_verify(bad, key, 32, "iaiso", 1010, 0, NULL, NULL, NULL, &s, err) != IAISO_CONSENT_OK, "tampered signature accepted");
    CHECK(iaiso_consent_verify(tok, key, 32, "iaiso", 1010, 0, NULL, NULL, NULL, &s, err) == IAISO_CONSENT_OK, "fresh token rejected: %s", err);
}

/* JSON parser hardening (round 5 fuzzes this further). */
static void test_json_rejections(void) {
    const char *bad[] = {"{\"a\":}", "[1,]", "\"\\ud800\"", "{\"a\":1}x", "01", "[", "\"\x01\"", "1e999"};
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        jarena a = {0}; char pe[64];
        CHECK(json_parse(&a, bad[i], strlen(bad[i]), pe, sizeof pe) == NULL, "accepted bad JSON #%zu", i);
        json_free(&a);
    }
    char deep[300]; memset(deep, '[', 200); deep[200] = 0;
    jarena a = {0}; char pe[64];
    CHECK(json_parse(&a, deep, 200, pe, sizeof pe) == NULL, "accepted 200-deep nesting");
    json_free(&a);
}

/* Battle 4 (B4-SEC-D01): re-serialising a parsed string stopped at an embedded U+0000, so consent metadata came back
 * (and was signed) shorter than given, and the gauge conformance runner fed "a" instead of "a\u0000b". */
static void test_json_nul_round_trip(void) {
    const char *in = "{\"k\":\"a\\u0000b\",\"n\":[\"x\\u0000\"]}";
    jarena a = {0}; char pe[64], out[128]; size_t pos = 0;
    jv *v = json_parse(&a, in, strlen(in), pe, sizeof pe);
    CHECK(v && jw_value(out, sizeof out, &pos, v) == 0, "jw_value failed");
    CHECK(v && !strcmp(out, in), "round trip lost data: %s", out);
    json_free(&a);
    uint8_t key[32]; memset(key, 7, sizeof key);
    const char *sc[] = {"tools.read"};
    char tok[2048]; iaiso_consent_scope s; char err[IAISO_ERR_LEN];
    CHECK(iaiso_consent_issue(key, 32, "iaiso", "alice", sc, 1, NULL, "{\"note\":\"ok\\u0000tail\"}", 1000, 60, "j-n", tok, sizeof tok) > 0,
          "issue with NUL in metadata failed");
    CHECK(iaiso_consent_verify(tok, key, 32, "iaiso", 1010, 0, NULL, NULL, NULL, &s, err) == IAISO_CONSENT_OK, "verify: %s", err);
    CHECK(strstr(s.metadata_json, "ok\\u0000tail") != NULL, "metadata truncated: %s", s.metadata_json);
}

/* Found by the independent release verifier (round 5). */
static void test_verifier_findings(void) {
    const char *sc[] = {"tools"}; char tok[1024], err[IAISO_ERR_LEN]; iaiso_consent_scope s;
    /* V1: an empty or short HS256 key must be refused on issue and verify (spec: >= 256 bits) */
    int n = iaiso_consent_issue((const uint8_t *)"", 0, "iaiso", "u", sc, 1, NULL, NULL, 1000, 60, "j", tok, sizeof tok);
    CHECK(n < 0, "issue accepted an empty key");
    uint8_t key[32]; memset(key, 7, sizeof key);
    iaiso_consent_issue(key, 32, "iaiso", "u", sc, 1, NULL, NULL, 1000, 60, "j", tok, sizeof tok);
    {   /* re-sign the same header.payload with a 16-byte key: verify must refuse the key itself */
        char t16[1024]; const char *d2 = strrchr(tok, '.'); size_t bl = (size_t)(d2 - tok);
        uint8_t mac[32]; iaiso_hmac_sha256(key, 16, tok, bl, mac);
        char m64[64]; iaiso_b64url_encode(mac, 32, m64, sizeof m64);
        snprintf(t16, sizeof t16, "%.*s.%s", (int)bl, tok, m64);
        CHECK(iaiso_consent_verify(t16, key, 16, "iaiso", 1010, 0, NULL, NULL, NULL, &s, err) == IAISO_CONSENT_INVALID,
              "verify accepted a token under a 128-bit key");
    }
#ifdef IAISO_HAVE_SECRET_GENERATOR
    uint8_t a[32], b[32];
    CHECK(iaiso_consent_generate_secret(a, sizeof a) == 0 && iaiso_consent_generate_secret(b, sizeof b) == 0 && memcmp(a, b, 32),
          "secret generator missing or not random");
#else
    CHECK(0, "no generate_hs256_secret equivalent (spec MUST)");
#endif
    /* V2: alg with an embedded NUL, or a duplicate 'alg\u0000' key, must not read as HS256 */
    const char *hdrs[] = {"{\"alg\":\"none\",\"alg\\u0000\":\"HS256\"}", "{\"alg\":\"HS256\\u0000x\"}"};
    for (int i = 0; i < 2; i++) {
        char h64[256], body[512], t2[1024]; size_t pl = 0;
        iaiso_b64url_encode((const uint8_t *)hdrs[i], strlen(hdrs[i]), h64, sizeof h64);
        const char *dot = strchr(tok, '.'), *dot2 = strrchr(tok, '.');
        snprintf(body, sizeof body, "%s%.*s", h64, (int)(dot2 - dot), dot); pl = strlen(body);
        uint8_t mac[32]; iaiso_hmac_sha256(key, 32, body, pl, mac);
        char m64[64]; iaiso_b64url_encode(mac, 32, m64, sizeof m64);
        snprintf(t2, sizeof t2, "%s.%s", body, m64);
        CHECK(iaiso_consent_verify(t2, key, 32, "iaiso", 1010, 0, NULL, NULL, NULL, &s, err) == IAISO_CONSENT_INVALID,
              "header %d with an embedded NUL read as HS256", i);
    }
    /* V3: an extreme leeway must not overflow (rejected as invalid) */
    CHECK(iaiso_consent_verify(tok, key, 32, "iaiso", 1010, INT64_MIN, NULL, NULL, NULL, &s, err) == IAISO_CONSENT_INVALID,
          "negative leeway accepted");
    CHECK(iaiso_consent_verify(tok, key, 32, "iaiso", 1010, INT64_MAX, NULL, NULL, NULL, &s, err) == IAISO_CONSENT_INVALID,
          "unbounded leeway accepted");
}

int main(void) {
    test_verifier_findings();
    test_long_tag_keeps_step_fields();
    test_totals_saturate();
    test_default_timestamp_is_wall_clock();
    test_verify_reentrant();
    test_jwt_rejections();
    test_json_rejections();
    test_json_nul_round_trip();
    printf("test_core: %s (%d failure(s))\n", fails ? "FAILED" : "ok", fails);
    return fails ? 1 : 0;
}
