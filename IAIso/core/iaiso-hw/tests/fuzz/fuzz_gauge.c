/* libFuzzer target for the IAIso Pressure Gauge (battle 4, verifier M5): arbitrary bytes as a reading and as an
 * aggregation input. Checks: no crash or sanitizer report, rc in {-1, 0, 1}, and on success the output is valid
 * JSON that the iaiso-hw reader parses back. SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "../../src/core/internal.h"

static char out[1 << 20];

/* The output must be well-formed UTF-8 (battle 4 recheck F1: the iaiso-hw reader did not check it, so the first
 * fuzz_gauge could not see ids cut inside a multibyte sequence). */
static void check_utf8(const unsigned char *p) {
    while (*p) {
        unsigned c = *p;
        size_t n = c < 0x80 ? 1 : (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 : (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (!n) abort();
        for (size_t i = 1; i < n; i++) if ((p[i] & 0xC0u) != 0x80u) abort();
        if ((c == 0xE0 && p[1] < 0xA0) || (c == 0xED && p[1] > 0x9F) || (c == 0xF0 && p[1] < 0x90) || (c == 0xF4 && p[1] > 0x8F)) abort();
        p += n;
    }
}

static void check_json(void) {
    check_utf8((const unsigned char *)out);
    jarena a = {0};
    char pe[IAISO_ERR_LEN];
    if (!json_parse(&a, out, strlen(out), pe, sizeof pe)) abort();   /* output must be JSON we can read back */
    json_free(&a);
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    char err[IAISO_ERR_LEN];
    char *txt = (char *)malloc(size + 1);
    if (!txt) return 0;
    memcpy(txt, data, size);
    txt[size] = 0;
    int rc = iaiso_gauge_evaluate_json(txt, size, out, sizeof out, err);
    if (rc < -1 || rc > 1) abort();
    if (rc == 0) check_json();
    rc = iaiso_gauge_aggregate_json(txt, size, out, sizeof out, err);
    if (rc != 0 && rc != -1) abort();
    if (rc == 0) check_json();
    free(txt);
    return 0;
}
