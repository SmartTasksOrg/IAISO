/* Consent tokens: spec/consent/README.md. HS256 only in this release (RS256 is a spec MUST that iaiso-arm 0.1.0
 * does not implement yet; see README "Conformance"). Order of checks: structure, header alg (only HS256, never
 * "none"), signature (constant-time), claims, issuer, expiry, iat, revocation, execution binding.
 * SPDX-License-Identifier: Apache-2.0 */
#define _DEFAULT_SOURCE 1
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "iaiso_arm.h"
#include "json.h"

#define MAX_TOKEN 8192
#define MIN_HS256_KEY 32                 /* spec/consent README: HS256 secrets MUST be >= 256 bits (verifier V1) */
#define MAX_LEEWAY (366LL * 86400LL)     /* bounded so now +/- leeway cannot overflow (verifier V3) */

static iaiso_consent_status inv(char err[IAISO_ERR_LEN], iaiso_consent_status st, const char *msg) {
    if (err) snprintf(err, IAISO_ERR_LEN, "%s", msg);
    return st;
}

int iaiso_scope_valid(const char *s) {
    if (!s || !*s) return 0;
    int seglen = 0;
    for (const char *p = s; ; p++) {
        if (*p == '.' || *p == 0) {
            if (seglen == 0) return 0;
            if (*p == 0) return 1;
            seglen = 0;
            continue;
        }
        char c = *p;
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-')) return 0;
        seglen++;
    }
}

int iaiso_scope_granted(const char *const *granted, int n, const char *req) {
    if (!req || !*req) return -1;
    size_t rl = strlen(req);
    for (int i = 0; i < n; i++) {
        const char *g = granted[i];
        size_t gl = strlen(g);
        if (gl == rl && memcmp(g, req, rl) == 0) return 1;
        if (rl > gl && memcmp(req, g, gl) == 0 && req[gl] == '.') return 1;
    }
    return 0;
}

static int copy_str(const jv *v, char *dst, size_t n) {
    if (!v || v->t != J_STR || v->slen >= n || memchr(v->s, 0, v->slen)) return -1;
    memcpy(dst, v->s, v->slen + 1);
    return 0;
}
static int get_int(const jv *v, int64_t *out) {
    if (!v || v->t != J_NUM || !isfinite(v->n) || v->n != floor(v->n) || fabs(v->n) > 9.007199254740991e15) return -1;
    *out = (int64_t)v->n;
    return 0;
}

iaiso_consent_status iaiso_consent_verify(const char *token, const uint8_t *key, size_t key_len, const char *issuer,
                                          int64_t now, int64_t leeway, const char *execution_id,
                                          iaiso_revoked_fn revoked, void *rctx, iaiso_consent_scope *out,
                                          char err[IAISO_ERR_LEN]) {
    if (!token) return inv(err, IAISO_CONSENT_INVALID, "no token");
    if (!key || key_len < MIN_HS256_KEY) return inv(err, IAISO_CONSENT_INVALID, "HS256 key shorter than 256 bits");
    if (leeway < 0 || leeway > MAX_LEEWAY) return inv(err, IAISO_CONSENT_INVALID, "leeway out of range [0, 366 days]");
    if (now < -9000000000000000000LL || now > 9000000000000000000LL) return inv(err, IAISO_CONSENT_INVALID, "now out of range");
    size_t tl = strlen(token);
    if (tl == 0 || tl > MAX_TOKEN) return inv(err, IAISO_CONSENT_INVALID, "token length out of range");
    const char *d1 = memchr(token, '.', tl);
    const char *d2 = d1 ? memchr(d1 + 1, '.', tl - (size_t)(d1 + 1 - token)) : NULL;
    if (!d1 || !d2 || memchr(d2 + 1, '.', tl - (size_t)(d2 + 1 - token)))
        return inv(err, IAISO_CONSENT_INVALID, "token must have three segments");
    uint8_t hdr[MAX_TOKEN], pay[MAX_TOKEN];   /* on the stack: reentrant (ARM-D04; 0.1.0 used static) */
    uint8_t sig[64];
    long hl = iaiso_b64url_decode(token, (size_t)(d1 - token), hdr, sizeof hdr - 1);
    long pl = iaiso_b64url_decode(d1 + 1, (size_t)(d2 - d1 - 1), pay, sizeof pay - 1);
    long sl = iaiso_b64url_decode(d2 + 1, tl - (size_t)(d2 + 1 - token), sig, sizeof sig);
    if (hl <= 0 || pl <= 0 || sl < 0) return inv(err, IAISO_CONSENT_INVALID, "bad base64url segment");

    jarena a = {0};
    char perr[96];
    iaiso_consent_status st = IAISO_CONSENT_OK;
    jv *h = json_parse(&a, (const char *)hdr, (size_t)hl, perr, sizeof perr);
    const jv *alg = h ? json_get(h, "alg") : NULL;
    if (!h || h->t != J_OBJ || !alg || alg->t != J_STR) { st = inv(err, IAISO_CONSENT_INVALID, "bad header"); goto done; }
    /* compare length too: an embedded \u0000 ("HS256\u0000x") must not read as HS256 (verifier V2) */
    if (alg->slen != 5 || memcmp(alg->s, "HS256", 5) != 0) { st = inv(err, IAISO_CONSENT_INVALID, "algorithm not allowed (only HS256)"); goto done; }
    if (sl != 32) { st = inv(err, IAISO_CONSENT_INVALID, "signature verification failed"); goto done; }
    uint8_t mac[32];
    iaiso_hmac_sha256(key, key_len, token, (size_t)(d2 - token), mac);
    if (!iaiso_ct_equal(mac, sig, 32)) { st = inv(err, IAISO_CONSENT_INVALID, "signature verification failed"); goto done; }

    jv *p = json_parse(&a, (const char *)pay, (size_t)pl, perr, sizeof perr);
    if (!p || p->t != J_OBJ) { st = inv(err, IAISO_CONSENT_INVALID, "payload is not a JSON object"); goto done; }
    memset(out, 0, sizeof *out);
    if (copy_str(json_get(p, "iss"), out->iss, sizeof out->iss) || copy_str(json_get(p, "sub"), out->sub, sizeof out->sub)
        || copy_str(json_get(p, "jti"), out->jti, sizeof out->jti) || get_int(json_get(p, "iat"), &out->iat)
        || get_int(json_get(p, "exp"), &out->exp)) {
        st = inv(err, IAISO_CONSENT_INVALID, "missing or malformed required claim (iss, sub, iat, exp, jti)"); goto done;
    }
    const jv *sc = json_get(p, "scopes");
    if (!sc || sc->t != J_ARR) { st = inv(err, IAISO_CONSENT_INVALID, "missing required claim scopes"); goto done; }
    if (sc->len > IAISO_MAX_SCOPES) { st = inv(err, IAISO_CONSENT_INVALID, "too many scopes"); goto done; }
    for (int i = 0; i < sc->len; i++)
        if (copy_str(&sc->kids[i], out->scopes[i], sizeof out->scopes[i])) { st = inv(err, IAISO_CONSENT_INVALID, "scope is not a string"); goto done; }
    out->n_scopes = sc->len;
    if (out->exp <= out->iat) { st = inv(err, IAISO_CONSENT_INVALID, "exp must be greater than iat"); goto done; }
    if (!issuer || strcmp(out->iss, issuer) != 0) { st = inv(err, IAISO_CONSENT_INVALID, "invalid issuer"); goto done; }
    if (out->exp <= now - leeway) { st = inv(err, IAISO_CONSENT_EXPIRED, "token has expired"); goto done; }
    if (out->iat > now + leeway) { st = inv(err, IAISO_CONSENT_INVALID, "token is not yet valid (iat)"); goto done; }
    if (revoked && revoked(rctx, out->jti)) { st = inv(err, IAISO_CONSENT_REVOKED, "token has been revoked"); goto done; }
    const jv *ex = json_get(p, "execution_id");
    if (ex && ex->t != J_NULL) {
        if (copy_str(ex, out->execution_id, sizeof out->execution_id)) { st = inv(err, IAISO_CONSENT_INVALID, "bad execution_id"); goto done; }
        out->has_execution_id = 1;
        if (execution_id && strcmp(execution_id, out->execution_id) != 0) {
            st = inv(err, IAISO_CONSENT_INVALID, "token bound to a different execution"); goto done;
        }
    }
    const jv *md = json_get(p, "metadata");
    size_t pos = 0;
    if (md && md->t == J_OBJ) {
        if (jw_value(out->metadata_json, sizeof out->metadata_json, &pos, md)) { st = inv(err, IAISO_CONSENT_INVALID, "metadata too large"); goto done; }
    } else {
        snprintf(out->metadata_json, sizeof out->metadata_json, "{}");
    }
done:
    json_free(&a);
    return st;
}

int iaiso_consent_issue(const uint8_t *key, size_t key_len, const char *issuer, const char *subject,
                        const char *const *scopes, int n_scopes, const char *execution_id, const char *metadata_json,
                        int64_t now, int64_t ttl, const char *jti, char *out, size_t out_len) {
    if (!issuer || !subject || !jti || ttl <= 0 || n_scopes < 0 || n_scopes > IAISO_MAX_SCOPES) return -1;
    if (!key || key_len < MIN_HS256_KEY) return -1;          /* never sign with a short secret */
    for (int i = 0; i < n_scopes; i++) if (!iaiso_scope_valid(scopes[i])) return -1;
    char payload[4096]; size_t pos = 0;
    char num[32];
    /* Every writer below advances `pos`, so the calls MUST run in order. Chain them with `||` (sequenced,
     * left to right) and never with `|`: the order of `|` operands is unspecified, and MSVC /O2 evaluated them
     * out of order, writing scrambled JSON that then failed "payload is not a JSON object" (PR #65 CI). */
    int r = jw_raw(payload, sizeof payload, &pos, "{\"iss\":") || jw_str(payload, sizeof payload, &pos, issuer)
          || jw_raw(payload, sizeof payload, &pos, ",\"sub\":") || jw_str(payload, sizeof payload, &pos, subject);
    snprintf(num, sizeof num, ",\"iat\":%lld", (long long)now); r |= jw_raw(payload, sizeof payload, &pos, num);
    snprintf(num, sizeof num, ",\"exp\":%lld", (long long)(now + ttl)); r |= jw_raw(payload, sizeof payload, &pos, num);
    r |= jw_raw(payload, sizeof payload, &pos, ",\"jti\":") || jw_str(payload, sizeof payload, &pos, jti);
    r |= jw_raw(payload, sizeof payload, &pos, ",\"scopes\":[");
    for (int i = 0; i < n_scopes; i++) {
        if (i) r |= jw_raw(payload, sizeof payload, &pos, ",");
        r |= jw_str(payload, sizeof payload, &pos, scopes[i]);
    }
    r |= jw_raw(payload, sizeof payload, &pos, "]");
    if (execution_id) r |= jw_raw(payload, sizeof payload, &pos, ",\"execution_id\":") || jw_str(payload, sizeof payload, &pos, execution_id);
    if (metadata_json) {
        jarena a = {0}; char perr[64];
        jv *m = json_parse(&a, metadata_json, strlen(metadata_json), perr, sizeof perr);
        int okm = m && m->t == J_OBJ;
        if (okm) r |= jw_raw(payload, sizeof payload, &pos, ",\"metadata\":") || jw_value(payload, sizeof payload, &pos, m);
        json_free(&a);
        if (!okm) return -1;
    }
    r |= jw_raw(payload, sizeof payload, &pos, "}");
    if (r) return -1;
    static const char HDR[] = "{\"alg\":\"HS256\",\"typ\":\"JWT\"}";
    size_t k = iaiso_b64url_encode((const uint8_t *)HDR, sizeof HDR - 1, out, out_len);
    if (!k || k + 2 > out_len) return -1;
    out[k++] = '.';
    size_t k2 = iaiso_b64url_encode((const uint8_t *)payload, pos, out + k, out_len - k);
    if (!k2) return -1;
    k += k2;
    uint8_t mac[32];
    iaiso_hmac_sha256(key, key_len, out, k, mac);
    if (k + 2 > out_len) return -1;
    out[k++] = '.';
    size_t k3 = iaiso_b64url_encode(mac, 32, out + k, out_len - k);
    if (!k3) return -1;
    return (int)(k + k3);
}

#if !defined(IAISO_FREESTANDING) && defined(__linux__)
#include <sys/random.h>
#elif !defined(IAISO_FREESTANDING) && defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <bcrypt.h>   /* WIN-D01: BCryptGenRandom, link bcrypt */
#endif
#include <stdio.h>

/* generate_hs256_secret() equivalent (spec MUST): CSPRNG bytes. Returns 0, or -1 when no CSPRNG is available. */
int iaiso_consent_generate_secret(uint8_t *out, size_t len) {
    if (!out || len < MIN_HS256_KEY) return -1;
#if !defined(IAISO_FREESTANDING) && defined(__linux__)
    size_t got = 0;
    while (got < len) {
        ssize_t n = getrandom(out + got, len - got, 0);
        if (n <= 0) return -1;
        got += (size_t)n;
    }
    return 0;
#elif !defined(IAISO_FREESTANDING) && defined(_WIN32)
    if (len > 0xFFFFFFFFu) return -1;
    return BCryptGenRandom(NULL, out, (ULONG)len, BCRYPT_USE_SYSTEM_PREFERRED_RNG) == 0 ? 0 : -1;
#elif !defined(IAISO_FREESTANDING)
    FILE *f = fopen("/dev/urandom", "rb");
    if (!f) return -1;
    size_t n = fread(out, 1, len, f);
    fclose(f);
    return n == len ? 0 : -1;
#else
    (void)out; (void)len;
    return -1;
#endif
}
