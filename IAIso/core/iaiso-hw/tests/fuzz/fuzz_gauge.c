/* libFuzzer target for the IAIso Pressure Gauge (battle 4, verifier M5): arbitrary bytes as a reading and as an
 * aggregation input. Checks: no crash or sanitizer report, rc in {-1, 0, 1}, and on success the output is valid
 * JSON that the iaiso-hw reader parses back. SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "../../src/core/internal.h"

static char out[1 << 20];

static void check_json(void) {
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
