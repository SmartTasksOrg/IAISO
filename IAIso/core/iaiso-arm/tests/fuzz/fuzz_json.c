/* libFuzzer target: JSON parser, policy loader and consent verifier must never crash or read out of bounds.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "../../src/internal.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    jarena a = {0}; char pe[96];
    jv *v = json_parse(&a, (const char *)data, size, pe, sizeof pe);
    if (v) { char out[8192]; size_t p = 0; jw_value(out, sizeof out, &p, v); }
    json_free(&a);
    iaiso_policy pol; char err[IAISO_ERR_LEN];
    iaiso_policy_load((const char *)data, size, &pol, err);
    char *tok = (char *)malloc(size + 1);
    if (tok) {
        memcpy(tok, data, size); tok[size] = 0;
        iaiso_consent_scope sc;
        iaiso_consent_verify(tok, (const uint8_t *)"k", 1, "iaiso", 1700000000, 0, NULL, NULL, NULL, &sc, err);
        free(tok);
    }
    return 0;
}
