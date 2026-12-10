/* Internal helpers shared by the policy loader and the conformance runner. SPDX-License-Identifier: Apache-2.0 */
#ifndef IAISO_INTERNAL_H
#define IAISO_INTERNAL_H
#include "iaiso_arm.h"
#include "json.h"

/* Overlay the known fields of a JSON object onto cfg (unknown keys ignored). Type errors name the field,
 * prefixed with path (e.g. "$.pressure."). Validates the result. 0 ok, -1 error. */
int iaiso_config_apply_json(iaiso_config *cfg, const jv *obj, const char *path, char err[IAISO_ERR_LEN]);
/* Render a config as a JSON object (all fields). Returns length or -1. */
int iaiso_config_to_json(const iaiso_config *c, char *out, size_t out_len);
#include <stdio.h>
/* HW-D04 (battle 2 round 6): strict unsigned decimal for traces and sysfs counters. Digits only (no sign, no space),
 * no overflow. Returns the number of characters consumed, or -1. */
int iaiso_parse_u64(const char *s, unsigned long long *v);
/* A small counter file (sysfs, resctrl): the whole content must be one strict decimal plus optional trailing
 * whitespace. 0 ok, -1 otherwise ("Unavailable", "-1", junk). */
int iaiso_read_u64_fp(FILE *f, unsigned long long *v);
#endif
