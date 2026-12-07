/* Organisation and jurisdiction profiles (design R1 section 2, rows A6/A7): composition only tightens.
 * min thresholds, max coefficients, min dissipation, min non-zero caps and budget, post_release_lock OR,
 * empty_step_dissipation AND, max retention. Because each input has release > escalation, the result does too
 * (min r = r_k > e_k >= min e). SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <string.h>

#include "iaiso_arm.h"

static double dmin(double a, double b) { return a < b ? a : b; }
static double dmax(double a, double b) { return a > b ? a : b; }
static uint64_t cap_min(uint64_t a, uint64_t b) { if (!a) return b; if (!b) return a; return a < b ? a : b; }
static double budget_min(double a, double b) { if (a <= 0) return b; if (b <= 0) return a; return a < b ? a : b; }
static size_t id_len(const char *s) { const char *z = memchr(s, 0, IAISO_MAX_NAME); return z ? (size_t)(z - s) : IAISO_MAX_NAME; }

/* ARM-D14: the composed id names every profile whole ("a+b"), or the composition is refused. It used to be cut at
 * 30 bytes per side, so names were silently dropped from the record of which profiles applied. */
static int compose_id(char out[IAISO_MAX_NAME], const char *a, const char *b, char err[IAISO_ERR_LEN]) {
    size_t la = id_len(a), lb = id_len(b), sep = (la && lb) ? 1 : 0;
    if (la == IAISO_MAX_NAME || lb == IAISO_MAX_NAME || la + sep + lb >= IAISO_MAX_NAME) {
        snprintf(err, IAISO_ERR_LEN, "composed profile id would exceed %d bytes; refusing to truncate it", IAISO_MAX_NAME - 1);
        return -1;
    }
    char t[IAISO_MAX_NAME];
    memcpy(t, a, la); if (sep) t[la] = '+'; memcpy(t + la + sep, b, lb); t[la + sep + lb] = 0;
    memcpy(out, t, la + sep + lb + 1);
    return 0;
}

int iaiso_profile_tighten(const iaiso_profile *base, const iaiso_profile *ov, iaiso_profile *out, char err[IAISO_ERR_LEN]) {
    iaiso_profile r = *base;
    const iaiso_config *a = &base->cfg, *b = &ov->cfg;
    iaiso_config *c = &r.cfg;
    c->escalation_threshold = dmin(a->escalation_threshold, b->escalation_threshold);
    c->release_threshold = dmin(a->release_threshold, b->release_threshold);
    c->token_coefficient = dmax(a->token_coefficient, b->token_coefficient);
    c->tool_coefficient = dmax(a->tool_coefficient, b->tool_coefficient);
    c->depth_coefficient = dmax(a->depth_coefficient, b->depth_coefficient);
    c->dissipation_per_step = dmin(a->dissipation_per_step, b->dissipation_per_step);
    c->dissipation_per_second = dmin(a->dissipation_per_second, b->dissipation_per_second);
    c->post_release_lock = a->post_release_lock || b->post_release_lock;
    c->empty_step_dissipation = a->empty_step_dissipation && b->empty_step_dissipation;
    c->max_total_tokens = cap_min(a->max_total_tokens, b->max_total_tokens);
    c->max_total_tool_calls = cap_min(a->max_total_tool_calls, b->max_total_tool_calls);
    c->max_total_steps = cap_min(a->max_total_steps, b->max_total_steps);
    c->budget_usd = budget_min(a->budget_usd, b->budget_usd);
    /* pricing: keep the base's table; an overlay may only raise a listed price or add a model */
    for (int i = 0; i < b->n_models; i++) {
        int found = 0;
        for (int j = 0; j < c->n_models; j++)
            if (!strcmp(c->models[j].name, b->models[i].name)) {
                c->models[j].usd_per_million = dmax(c->models[j].usd_per_million, b->models[i].usd_per_million);
                found = 1;
            }
        if (!found && c->n_models < IAISO_MAX_MODELS) c->models[c->n_models++] = b->models[i];
    }
    if (!a->unpriced_is_set || !b->unpriced_is_set) c->unpriced_is_set = 0;        /* fail-closed pricing wins */
    else c->unpriced_usd_per_million = dmax(a->unpriced_usd_per_million, b->unpriced_usd_per_million);
    r.retention_days = dmax(base->retention_days, ov->retention_days);
    if (compose_id(r.id, base->id, ov->id, err)) return -1;
    if (iaiso_config_validate(c, err)) return -1;
    *out = r;
    return 0;
}
