/* Policy documents: spec/policy/README.md and policy.schema.json, plus iaiso_config_to_json (config back to JSON
 * for bindings and profile composition). Unknown keys are ignored at every level;
 * errors name the JSON path. SPDX-License-Identifier: Apache-2.0 */
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "internal.h"

static int perr(char err[IAISO_ERR_LEN], const char *path, const char *field, const char *msg) {
    snprintf(err, IAISO_ERR_LEN, "%s%s: %s", path, field, msg);
    return -1;
}

static int num_field(const jv *o, const char *k, double *dst, const char *path, char err[IAISO_ERR_LEN]) {
    const jv *v = json_get(o, k);
    if (!v) return 0;
    if (v->t != J_NUM) return perr(err, path, k, "must be a number");
    *dst = v->n;
    return 0;
}
static int count_field(const jv *o, const char *k, uint64_t *dst, const char *path, char err[IAISO_ERR_LEN]) {
    const jv *v = json_get(o, k);
    if (!v) return 0;
    if (iaiso_check_count(v->t == J_NUM, v->t == J_NUM && v->is_int, v->t == J_NUM ? v->n : -1.0, dst))
        return perr(err, path, k, "must be a non-negative int");
    return 0;
}
static int bool_field(const jv *o, const char *k, int *dst, const char *path, char err[IAISO_ERR_LEN]) {
    const jv *v = json_get(o, k);
    if (!v) return 0;
    if (v->t != J_BOOL) return perr(err, path, k, "must be a boolean");
    *dst = v->b;
    return 0;
}

int iaiso_config_apply_json(iaiso_config *c, const jv *o, const char *path, char err[IAISO_ERR_LEN]) {
    if (!o) return 0;
    if (o->t != J_OBJ) return perr(err, path, "", "must be an object");
    if (num_field(o, "escalation_threshold", &c->escalation_threshold, path, err)
        || num_field(o, "release_threshold", &c->release_threshold, path, err)
        || num_field(o, "dissipation_per_step", &c->dissipation_per_step, path, err)
        || num_field(o, "dissipation_per_second", &c->dissipation_per_second, path, err)
        || num_field(o, "token_coefficient", &c->token_coefficient, path, err)
        || num_field(o, "tool_coefficient", &c->tool_coefficient, path, err)
        || num_field(o, "depth_coefficient", &c->depth_coefficient, path, err)
        || num_field(o, "budget_usd", &c->budget_usd, path, err)
        || bool_field(o, "post_release_lock", &c->post_release_lock, path, err)
        || bool_field(o, "empty_step_dissipation", &c->empty_step_dissipation, path, err)
        || count_field(o, "max_total_tokens", &c->max_total_tokens, path, err)
        || count_field(o, "max_total_tool_calls", &c->max_total_tool_calls, path, err)
        || count_field(o, "max_total_steps", &c->max_total_steps, path, err))
        return -1;
    const jv *u = json_get(o, "unpriced_model_usd_per_million");
    if (u) {
        if (u->t == J_NULL) c->unpriced_is_set = 0;
        else if (u->t == J_NUM) { c->unpriced_is_set = 1; c->unpriced_usd_per_million = u->n; }
        else return perr(err, path, "unpriced_model_usd_per_million", "must be a number or null");
    }
    const jv *m = json_get(o, "model_costs");
    if (m) {
        if (m->t != J_OBJ) return perr(err, path, "model_costs", "must be an object");
        if (m->len > IAISO_MAX_MODELS) return perr(err, path, "model_costs", "too many models");
        c->n_models = 0;
        for (int i = 0; i < m->len; i++) {
            if (m->kids[i].t != J_NUM) return perr(err, path, "model_costs", "prices must be numbers");
            if (strlen(m->keys[i]) >= IAISO_MAX_NAME) return perr(err, path, "model_costs", "model name too long");
            snprintf(c->models[i].name, IAISO_MAX_NAME, "%s", m->keys[i]);
            c->models[i].usd_per_million = m->kids[i].n;
            c->n_models++;
        }
    }
    char verr[IAISO_ERR_LEN];
    if (iaiso_config_validate(c, verr)) { snprintf(err, IAISO_ERR_LEN, "%s%s", path, verr); return -1; }
    return 0;
}

int iaiso_policy_load(const char *text, size_t len, iaiso_policy *out, char err[IAISO_ERR_LEN]) {
    jarena a = {0};
    char pe[96];
    int rc = -1;
    memset(out, 0, sizeof *out);
    jv *doc = json_parse(&a, text, len, pe, sizeof pe);
    if (!doc) { snprintf(err, IAISO_ERR_LEN, "$: %s", pe); goto done; }
    if (doc->t != J_OBJ) { snprintf(err, IAISO_ERR_LEN, "$: policy document must be a mapping"); goto done; }
    const jv *ver = json_get(doc, "version");
    if (!ver) { snprintf(err, IAISO_ERR_LEN, "$.version: required"); goto done; }
    if (ver->t != J_STR || strcmp(ver->s, "1") != 0) { snprintf(err, IAISO_ERR_LEN, "$.version: must be \"1\""); goto done; }
    const jv *em = json_get(doc, "enforcement_mode");
    if (em) {
        if (em->t != J_STR) { snprintf(err, IAISO_ERR_LEN, "$.enforcement_mode: must be a string"); goto done; }
        if (strcmp(em->s, "strict") == 0) out->strict = 1;
        else if (strcmp(em->s, "permissive") != 0) { snprintf(err, IAISO_ERR_LEN, "$.enforcement_mode: must be permissive or strict"); goto done; }
    }
    /* Policy files use the library defaults (2.0); unknown nested keys are ignored. */
    iaiso_config_default(&out->pressure);
    if (iaiso_config_apply_json(&out->pressure, json_get(doc, "pressure"), "$.pressure.", err)) goto done;

    out->coord_escalation = 5.0; out->coord_release = 8.0; out->coord_notify_cooldown = 1.0;
    snprintf(out->aggregator, sizeof out->aggregator, "sum");
    const jv *co = json_get(doc, "coordinator");
    if (co) {
        if (co->t != J_OBJ) { snprintf(err, IAISO_ERR_LEN, "$.coordinator: must be a mapping"); goto done; }
        const char *P = "$.coordinator.";
        if (num_field(co, "escalation_threshold", &out->coord_escalation, P, err)
            || num_field(co, "release_threshold", &out->coord_release, P, err)
            || num_field(co, "notify_cooldown_seconds", &out->coord_notify_cooldown, P, err)) goto done;
        if (out->coord_escalation < 0 || out->coord_release < 0 || out->coord_notify_cooldown < 0) {
            snprintf(err, IAISO_ERR_LEN, "$.coordinator: thresholds and cooldown must be >= 0"); goto done;
        }
        if (out->coord_release <= out->coord_escalation) {
            snprintf(err, IAISO_ERR_LEN, "$.coordinator.release_threshold: must exceed escalation_threshold"); goto done;
        }
        const jv *ag = json_get(co, "aggregator");
        if (ag) {
            if (ag->t != J_STR || (strcmp(ag->s, "sum") && strcmp(ag->s, "mean") && strcmp(ag->s, "max")
                                   && strcmp(ag->s, "weighted_sum"))) {
                snprintf(err, IAISO_ERR_LEN, "$.coordinator.aggregator: unknown aggregator"); goto done;
            }
            snprintf(out->aggregator, sizeof out->aggregator, "%s", ag->s);
        }
        const jv *w = json_get(co, "weights");
        if (w) {
            if (w->t != J_OBJ) { snprintf(err, IAISO_ERR_LEN, "$.coordinator.weights: must be a mapping"); goto done; }
            for (int i = 0; i < w->len; i++)
                if (w->kids[i].t != J_NUM) { snprintf(err, IAISO_ERR_LEN, "$.coordinator.weights.%.60s: must be a number", w->keys[i]); goto done; }
        }
        double dw = 1.0;
        if (num_field(co, "default_weight", &dw, P, err)) goto done;
    }
    out->consent_default_ttl = 3600.0;
    const jv *cs = json_get(doc, "consent");
    if (cs) {
        if (cs->t != J_OBJ) { snprintf(err, IAISO_ERR_LEN, "$.consent: must be a mapping"); goto done; }
        const jv *is = json_get(cs, "issuer");
        if (is && is->t != J_NULL) {
            if (is->t != J_STR || is->slen >= sizeof out->consent_issuer) { snprintf(err, IAISO_ERR_LEN, "$.consent.issuer: must be a string"); goto done; }
            snprintf(out->consent_issuer, sizeof out->consent_issuer, "%s", is->s);
            out->has_consent_issuer = 1;
        }
        if (num_field(cs, "default_ttl_seconds", &out->consent_default_ttl, "$.consent.", err)) goto done;
        if (out->consent_default_ttl <= 0) { snprintf(err, IAISO_ERR_LEN, "$.consent.default_ttl_seconds: must be > 0"); goto done; }
        const jv *rs = json_get(cs, "required_scopes");
        if (rs) {
            if (rs->t != J_ARR || rs->len > IAISO_MAX_SCOPES) { snprintf(err, IAISO_ERR_LEN, "$.consent.required_scopes: must be an array"); goto done; }
            for (int i = 0; i < rs->len; i++) {
                const jv *s = &rs->kids[i];
                if (s->t != J_STR || !iaiso_scope_valid(s->s) || s->slen >= 96) {
                    snprintf(err, IAISO_ERR_LEN, "$.consent.required_scopes[%d]: not a valid scope", i); goto done;
                }
                snprintf(out->required_scopes[i], 96, "%s", s->s);
            }
            out->n_required_scopes = rs->len;
        }
    }
    const jv *md = json_get(doc, "metadata");
    if (md && md->t != J_OBJ) { snprintf(err, IAISO_ERR_LEN, "$.metadata: must be a mapping"); goto done; }
    rc = 0;
done:
    json_free(&a);
    return rc;
}

int iaiso_config_to_json(const iaiso_config *c, char *out, size_t n) {
    size_t p = 0;
    int r = 0;
    const struct { const char *k; double v; } d[] = {
        {"escalation_threshold", c->escalation_threshold}, {"release_threshold", c->release_threshold},
        {"dissipation_per_step", c->dissipation_per_step}, {"dissipation_per_second", c->dissipation_per_second},
        {"token_coefficient", c->token_coefficient}, {"tool_coefficient", c->tool_coefficient},
        {"depth_coefficient", c->depth_coefficient}, {"budget_usd", c->budget_usd}};
    r |= jw_raw(out, n, &p, "{");
    for (size_t i = 0; i < sizeof d / sizeof d[0]; i++) {
        if (i) r |= jw_raw(out, n, &p, ",");
        r |= jw_str(out, n, &p, d[i].k) || jw_raw(out, n, &p, ":") || jw_num(out, n, &p, d[i].v);
    }
    r |= jw_raw(out, n, &p, c->post_release_lock ? ",\"post_release_lock\":true" : ",\"post_release_lock\":false");
    r |= jw_raw(out, n, &p, c->empty_step_dissipation ? ",\"empty_step_dissipation\":true" : ",\"empty_step_dissipation\":false");
    r |= jw_raw(out, n, &p, ",\"max_total_tokens\":") || jw_u64(out, n, &p, c->max_total_tokens);
    r |= jw_raw(out, n, &p, ",\"max_total_tool_calls\":") || jw_u64(out, n, &p, c->max_total_tool_calls);
    r |= jw_raw(out, n, &p, ",\"max_total_steps\":") || jw_u64(out, n, &p, c->max_total_steps);
    r |= jw_raw(out, n, &p, ",\"unpriced_model_usd_per_million\":");
    r |= c->unpriced_is_set ? jw_num(out, n, &p, c->unpriced_usd_per_million) : jw_raw(out, n, &p, "null");
    if (c->n_models) {
        r |= jw_raw(out, n, &p, ",\"model_costs\":{");
        for (int i = 0; i < c->n_models; i++) {
            if (i) r |= jw_raw(out, n, &p, ",");
            r |= jw_str(out, n, &p, c->models[i].name) || jw_raw(out, n, &p, ":") || jw_num(out, n, &p, c->models[i].usd_per_million);
        }
        r |= jw_raw(out, n, &p, "}");
    }
    r |= jw_raw(out, n, &p, "}");
    return r ? -1 : (int)p;
}
