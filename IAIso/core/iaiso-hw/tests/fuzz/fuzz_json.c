/* libFuzzer target: JSON parser, policy loader and consent verifier must never crash or read out of bounds.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../src/core/internal.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    jarena a = {0}; char pe[96];
    jv *v = json_parse(&a, (const char *)data, size, pe, sizeof pe);
    if (v) { char out[8192]; size_t p = 0; jw_value(out, sizeof out, &p, v); }
    json_free(&a);
    iaiso_policy pol; char err[IAISO_ERR_LEN];
    iaiso_policy_load((const char *)data, size, &pol, err);
    {   /* sign the input as a JWT payload with a valid key, so the claims path behind the MAC is fuzzed too */
        static const uint8_t key[] = "fuzz-key-0123456789abcdef0123456789";
        static const char hdr[] = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9";
        size_t cap = 40 + size * 2 + 64;
        char *t = (char *)malloc(cap);
        if (t && size < 6000) {
            size_t k = (size_t)snprintf(t, cap, "%s.", hdr);
            k += iaiso_b64url_encode(data, size, t + k, cap - k);
            uint8_t mac[32]; iaiso_hmac_sha256(key, 32, t, k, mac);
            t[k++] = '.'; iaiso_b64url_encode(mac, 32, t + k, cap - k);
            iaiso_consent_scope sc2;
            iaiso_consent_verify(t, key, 32, "iaiso", 1700000000, 0, "exec", NULL, NULL, &sc2, err);
        }
        free(t);
    }
    char *tok = (char *)malloc(size + 1);
    if (tok) {
        memcpy(tok, data, size); tok[size] = 0;
        iaiso_consent_scope sc;
        iaiso_consent_verify(tok, (const uint8_t *)"k", 1, "iaiso", 1700000000, 0, NULL, NULL, NULL, &sc, err);
        free(tok);
    }
    return 0;
}
