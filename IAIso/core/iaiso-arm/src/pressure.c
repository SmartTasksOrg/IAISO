/* Pressure engine: spec/pressure/README.md (1.x) plus the 2.0 semantics pinned by spec/pressure/vectors-2.json
 * (no dissipation on empty steps, lifetime caps, model pricing and budget). Mirrors the Python reference's
 * evaluation order: locked check, exhausted-cap check, clock, delta/decay, state, price, totals, engine.step,
 * budget, caps, release, escalation. SPDX-License-Identifier: Apache-2.0 */
#include <math.h>
#include <stdio.h>
#include <string.h>
#ifndef IAISO_FREESTANDING
#include <time.h>
#endif
#if !defined(IAISO_FREESTANDING) && defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

#include "iaiso_arm.h"
#include "json.h"

void iaiso_config_default(iaiso_config *c) {
    memset(c, 0, sizeof *c);
    c->escalation_threshold = 0.85;
    c->release_threshold = 0.95;
    c->dissipation_per_step = 0.02;
    c->dissipation_per_second = 0.0;
    c->token_coefficient = 0.015;
    c->tool_coefficient = 0.08;
    c->depth_coefficient = 0.05;
    c->post_release_lock = 1;
    c->empty_step_dissipation = 0;
    c->unpriced_is_set = 0;
}

void iaiso_config_default_v1(iaiso_config *c) {
    iaiso_config_default(c);
    c->empty_step_dissipation = 1;
    c->unpriced_is_set = 1;
    c->unpriced_usd_per_million = 0.0;
}

static int bad(char err[IAISO_ERR_LEN], const char *msg) {
    if (err) snprintf(err, IAISO_ERR_LEN, "%s", msg);
    return -1;
}

void iaiso_config_default_physical(iaiso_config *c) {
    iaiso_config_default(c);
    c->empty_step_dissipation = 1;       /* an idle sample is evidence of no work: let it cool */
    c->dissipation_per_step = 0.005;
    c->dissipation_per_second = 0.05;
    c->token_coefficient = 0.01;         /* per 1000 work units (W) */
    c->tool_coefficient = 0.0;
    c->depth_coefficient = 0.0;
}

int iaiso_config_validate(const iaiso_config *c, char err[IAISO_ERR_LEN]) {
    const struct { const char *n; double v; } f[] = {
        {"escalation_threshold", c->escalation_threshold}, {"release_threshold", c->release_threshold},
        {"dissipation_per_step", c->dissipation_per_step}, {"dissipation_per_second", c->dissipation_per_second},
        {"token_coefficient", c->token_coefficient}, {"tool_coefficient", c->tool_coefficient},
        {"depth_coefficient", c->depth_coefficient}, {"budget_usd", c->budget_usd}};
    char m[IAISO_ERR_LEN];
    for (size_t i = 0; i < sizeof f / sizeof f[0]; i++)
        if (!isfinite(f[i].v)) { snprintf(m, sizeof m, "%s must be finite", f[i].n); return bad(err, m); }
    if (!(c->escalation_threshold >= 0.0 && c->escalation_threshold <= 1.0))
        return bad(err, "escalation_threshold must be in [0, 1]");
    if (!(c->release_threshold >= 0.0 && c->release_threshold <= 1.0))
        return bad(err, "release_threshold must be in [0, 1]");
    if (c->release_threshold <= c->escalation_threshold)
        return bad(err, "release_threshold must exceed escalation_threshold");
    for (size_t i = 2; i < 7; i++)
        if (f[i].v < 0) { snprintf(m, sizeof m, "%s must be non-negative", f[i].n); return bad(err, m); }
    if (c->budget_usd < 0) return bad(err, "budget_usd must be non-negative");
    if (c->n_models < 0 || c->n_models > IAISO_MAX_MODELS) return bad(err, "model_costs: too many models");
    for (int i = 0; i < c->n_models; i++)
        if (!isfinite(c->models[i].usd_per_million) || c->models[i].usd_per_million < 0) {
            snprintf(m, sizeof m, "model_costs[%.40s] must be finite and non-negative", c->models[i].name);
            return bad(err, m);
        }
    if (c->unpriced_is_set && !(isfinite(c->unpriced_usd_per_million) && c->unpriced_usd_per_million >= 0))
        return bad(err, "unpriced_model_usd_per_million must be finite and non-negative");
    return 0;
}

const char *iaiso_lifecycle_name(iaiso_lifecycle l) {
    switch (l) {
    case IAISO_LC_INIT: return "init"; case IAISO_LC_RUNNING: return "running";
    case IAISO_LC_ESCALATED: return "escalated"; case IAISO_LC_RELEASED: return "released";
    case IAISO_LC_LOCKED: return "locked";
    }
    return "?";
}
const char *iaiso_outcome_name(iaiso_outcome o) {
    switch (o) {
    case IAISO_OK: return "ok"; case IAISO_ESCALATED: return "escalated";
    case IAISO_RELEASED: return "released"; case IAISO_LOCKED: return "locked";
    }
    return "?";
}

int iaiso_check_count(int is_number, int is_integer, double value, uint64_t *out) {
    if (!is_number || !is_integer || !isfinite(value) || value < 0 || value > 18446744073709549568.0) return -1;
    if (value != floor(value)) return -1;
    *out = (uint64_t)value;
    return 0;
}

/* ------------------------------------------------------------------ event rendering (no allocation) */

typedef struct { iaiso_engine *e; size_t pos; int first; int ok; } ew;

static void ew_begin(ew *w, iaiso_engine *e) { w->e = e; w->pos = 0; w->first = 1; w->ok = jw_raw(e->buf, sizeof e->buf, &w->pos, "{") == 0; }
static void ew_key(ew *w, const char *k) {
    if (!w->ok) return;
    if (!w->first) w->ok &= jw_raw(w->e->buf, sizeof w->e->buf, &w->pos, ",") == 0;
    w->first = 0;
    w->ok &= jw_str(w->e->buf, sizeof w->e->buf, &w->pos, k) == 0;
    w->ok &= jw_raw(w->e->buf, sizeof w->e->buf, &w->pos, ":") == 0;
}
static void ew_num(ew *w, const char *k, double v) { ew_key(w, k); if (w->ok) w->ok &= jw_num(w->e->buf, sizeof w->e->buf, &w->pos, v) == 0; }
static void ew_u64(ew *w, const char *k, uint64_t v) { ew_key(w, k); if (w->ok) w->ok &= jw_u64(w->e->buf, sizeof w->e->buf, &w->pos, v) == 0; }
static void ew_str(ew *w, const char *k, const char *v) { ew_key(w, k); if (w->ok) w->ok &= jw_str(w->e->buf, sizeof w->e->buf, &w->pos, v) == 0; }
static void ew_raw(ew *w, const char *k, const char *raw) { ew_key(w, k); if (w->ok) w->ok &= jw_raw(w->e->buf, sizeof w->e->buf, &w->pos, raw) == 0; }

static void ew_emit(ew *w, const char *kind) {
    iaiso_engine *e = w->e;
    if (e->meta_json[0] && w->ok) {
        if (!w->first) w->ok &= jw_raw(e->buf, sizeof e->buf, &w->pos, ",") == 0;
        w->ok &= jw_raw(e->buf, sizeof e->buf, &w->pos, e->meta_json) == 0;
    }
    if (w->ok) w->ok &= jw_raw(e->buf, sizeof e->buf, &w->pos, "}") == 0;
    if (!w->ok) { /* never emit truncated JSON: fall back to a minimal well-formed payload */
        snprintf(e->buf, sizeof e->buf, "{\"error\":\"event_payload_truncated\"}");
    }
    if (!e->sink) return;
    iaiso_event ev = {IAISO_SPEC_EVENTS_SCHEMA_VERSION, e->execution_id, kind,
                      e->ts_clock ? e->ts_clock(e->ts_ctx) : 0.0, e->buf};
    e->sink(e->sink_ctx, &ev);
}

static void totals_json(const iaiso_engine *e, char *t, size_t n) {
    snprintf(t, n, "{\"tokens\":%llu,\"tool_calls\":%llu,\"steps\":%llu}", (unsigned long long)e->total_tokens,
             (unsigned long long)e->total_tool_calls, (unsigned long long)e->total_steps);
}

/* ------------------------------------------------------------------ engine */

static double wall_clock(void *ctx) {
    (void)ctx;
#if !defined(IAISO_FREESTANDING) && defined(_WIN32)
    /* WIN-D01: FILETIME counts 100 ns since 1601-01-01; 11644473600 s separate it from the Unix epoch */
    FILETIME ft;
    GetSystemTimePreciseAsFileTime(&ft);
    unsigned long long t = ((unsigned long long)ft.dwHighDateTime << 32) | ft.dwLowDateTime;
    return (double)(t / 10000000ULL) - 11644473600.0 + (double)(t % 10000000ULL) / 1e7;
#elif !defined(IAISO_FREESTANDING)
    struct timespec ts;
    if (clock_gettime(CLOCK_REALTIME, &ts) == 0) return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
#endif
    return 0.0;
}

static uint64_t sat_add(uint64_t a, uint64_t b) { return a > UINT64_MAX - b ? UINT64_MAX : a + b; }

/* Copy at most IAISO_MAX_TAG bytes, cutting on a UTF-8 boundary. Returns 1 when truncated. */
static int cap_tag(const char *tag, char out[IAISO_MAX_TAG + 1]) {
    size_t n = strlen(tag);
    if (n <= IAISO_MAX_TAG) { memcpy(out, tag, n + 1); return 0; }
    n = IAISO_MAX_TAG;
    while (n > 0 && ((unsigned char)tag[n] & 0xC0u) == 0x80u) n--;
    memcpy(out, tag, n); out[n] = 0;
    return 1;
}

int iaiso_engine_init(iaiso_engine *e, const iaiso_config *cfg, const char *execution_id, iaiso_clock_fn clock,
                      void *clock_ctx, iaiso_sink_fn sink, void *sink_ctx, char err[IAISO_ERR_LEN]) {
    if (!e || !cfg || !clock) return bad(err, "engine, config and clock are required");
    if (iaiso_config_validate(cfg, err)) return -1;
    memset(e, 0, sizeof *e);
    e->cfg = *cfg;
    snprintf(e->execution_id, sizeof e->execution_id, "%s", execution_id ? execution_id : "");
    e->clock = clock; e->clock_ctx = clock_ctx; e->sink = sink; e->sink_ctx = sink_ctx;
    e->ts_clock = wall_clock; e->ts_ctx = NULL;
    e->lifecycle = IAISO_LC_INIT;
    e->last_step_at = clock(clock_ctx);
    ew w; ew_begin(&w, e); ew_num(&w, "pressure", 0.0); ew_emit(&w, "engine.init");
    return 0;
}

void iaiso_engine_set_timestamp_clock(iaiso_engine *e, iaiso_clock_fn ts, void *ctx) { e->ts_clock = ts ? ts : wall_clock; e->ts_ctx = ctx; }

static const char *exhausted_cap(const iaiso_engine *e) {
    if (e->cfg.max_total_tokens && e->total_tokens >= e->cfg.max_total_tokens) return "tokens";
    if (e->cfg.max_total_tool_calls && e->total_tool_calls >= e->cfg.max_total_tool_calls) return "tool_calls";
    if (e->cfg.max_total_steps && e->total_steps >= e->cfg.max_total_steps) return "steps";
    return NULL;
}

static iaiso_outcome lock_for_cap(iaiso_engine *e, const char *which) {
    char t[160];
    e->pressure = 0.0; e->lifecycle = IAISO_LC_LOCKED;
    totals_json(e, t, sizeof t);
    ew w; ew_begin(&w, e); ew_str(&w, "reason", "cap_exceeded"); ew_str(&w, "cap", which); ew_raw(&w, "totals", t);
    ew_emit(&w, "engine.locked");
    return IAISO_LOCKED;
}

static double price(iaiso_engine *e, const iaiso_step_input *in) {
    if (e->cfg.n_models == 0 || in->tokens == 0) return 0.0;
    double per = -1.0;
    if (in->model)
        for (int i = 0; i < e->cfg.n_models; i++)
            if (strcmp(e->cfg.models[i].name, in->model) == 0) { per = e->cfg.models[i].usd_per_million; break; }
    if (per < 0) {
        double fb;
        if (e->cfg.unpriced_is_set) fb = e->cfg.unpriced_usd_per_million;
        else { fb = 0.0; for (int i = 0; i < e->cfg.n_models; i++) if (e->cfg.models[i].usd_per_million > fb) fb = e->cfg.models[i].usd_per_million; }
        per = fb;
        ew w; ew_begin(&w, e); ew_key(&w, "model");
        if (w.ok) w.ok &= jw_str(e->buf, sizeof e->buf, &w.pos, in->model) == 0;
        ew_num(&w, "usd_per_million", fb); ew_emit(&w, "engine.unpriced_model");
    }
    return ((double)in->tokens / 1000000.0) * per;
}

iaiso_outcome iaiso_engine_step(iaiso_engine *e, const iaiso_step_input *in) {
    if (e->lifecycle == IAISO_LC_LOCKED) {
        ew w; ew_begin(&w, e); ew_str(&w, "reason", "locked"); ew_u64(&w, "requested_tokens", in->tokens);
        ew_u64(&w, "requested_tools", in->tool_calls); ew_emit(&w, "engine.step.rejected");
        return IAISO_LOCKED;
    }
    const char *already = exhausted_cap(e);
    if (already) return lock_for_cap(e, already);

    double now = e->clock(e->clock_ctx);
    double elapsed = now - e->last_step_at;
    if (!(elapsed > 0.0)) elapsed = 0.0;
    double delta = ((double)in->tokens / 1000.0) * e->cfg.token_coefficient
                 + (double)in->tool_calls * e->cfg.tool_coefficient
                 + (double)in->depth * e->cfg.depth_coefficient;
    int carries_work = in->tokens > 0 || in->tool_calls > 0 || in->depth > 0;
    double per_step = (carries_work || e->cfg.empty_step_dissipation) ? e->cfg.dissipation_per_step : 0.0;
    double decay = per_step + elapsed * e->cfg.dissipation_per_second;
    double p = e->pressure + delta - decay;
    e->pressure = p < 0.0 ? 0.0 : (p > 1.0 ? 1.0 : p);
    e->step++;
    e->last_delta = delta - decay;
    e->last_step_at = now;
    e->lifecycle = IAISO_LC_RUNNING;
    e->spend_usd += price(e, in);
    e->total_tokens = sat_add(e->total_tokens, in->tokens);     /* saturating: a cap cannot be wrapped (ARM-D02) */
    e->total_tool_calls = sat_add(e->total_tool_calls, in->tool_calls);
    e->total_steps = sat_add(e->total_steps, 1);

    ew w; ew_begin(&w, e);
    ew_u64(&w, "step", e->step); ew_num(&w, "pressure", e->pressure); ew_num(&w, "delta", delta);
    ew_num(&w, "decay", decay); ew_u64(&w, "tokens", in->tokens); ew_u64(&w, "tool_calls", in->tool_calls);
    ew_u64(&w, "depth", in->depth); ew_key(&w, "tag");
    int tag_cut = 0;
    if (w.ok) {
        if (in->tag) { char tg[IAISO_MAX_TAG + 1]; tag_cut = cap_tag(in->tag, tg); w.ok &= jw_str(e->buf, sizeof e->buf, &w.pos, tg) == 0; }
        else w.ok &= jw_raw(e->buf, sizeof e->buf, &w.pos, "null") == 0;
    }
    if (tag_cut) ew_raw(&w, "tag_truncated", "true");
    if (e->cfg.n_models > 0) ew_num(&w, "spend_usd", e->spend_usd);
    ew_emit(&w, "engine.step");

    if (e->cfg.budget_usd > 0 && e->spend_usd >= e->cfg.budget_usd) {
        e->pressure = 0.0; e->lifecycle = IAISO_LC_LOCKED;
        ew b; ew_begin(&b, e); ew_str(&b, "reason", "budget_exceeded"); ew_num(&b, "spend_usd", e->spend_usd);
        ew_num(&b, "budget_usd", e->cfg.budget_usd); ew_emit(&b, "engine.locked");
        return IAISO_LOCKED;
    }
    const char *ex = exhausted_cap(e);
    if (ex) return lock_for_cap(e, ex);
    if (e->pressure >= e->cfg.release_threshold) {
        double prior = e->pressure;
        e->lifecycle = IAISO_LC_RELEASED;
        ew r; ew_begin(&r, e); ew_num(&r, "pressure", prior); ew_num(&r, "threshold", e->cfg.release_threshold);
        ew_emit(&r, "engine.release");
        e->pressure = 0.0;
        if (e->cfg.post_release_lock) {
            e->lifecycle = IAISO_LC_LOCKED;
            ew l; ew_begin(&l, e); ew_str(&l, "reason", "post_release_lock"); ew_emit(&l, "engine.locked");
        } else {
            e->lifecycle = IAISO_LC_RUNNING;
        }
        return IAISO_RELEASED;
    }
    if (e->pressure >= e->cfg.escalation_threshold) {
        e->lifecycle = IAISO_LC_ESCALATED;
        ew s; ew_begin(&s, e); ew_num(&s, "pressure", e->pressure); ew_num(&s, "threshold", e->cfg.escalation_threshold);
        ew_emit(&s, "engine.escalation");
        return IAISO_ESCALATED;
    }
    return IAISO_OK;
}

void iaiso_engine_reset(iaiso_engine *e) {
    e->pressure = 0.0; e->step = 0; e->last_delta = 0.0;
    e->last_step_at = e->clock(e->clock_ctx);
    e->lifecycle = IAISO_LC_INIT;
    e->spend_usd = 0.0; e->total_tokens = 0; e->total_tool_calls = 0; e->total_steps = 0;
    ew w; ew_begin(&w, e); ew_num(&w, "pressure", 0.0); ew_emit(&w, "engine.reset");
}
