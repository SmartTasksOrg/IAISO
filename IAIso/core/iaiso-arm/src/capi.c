/* Flat C API for FFI bindings (Python ctypes, Rust, Go cgo): opaque handles, JSON configs, string events.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "internal.h"
#include "iaiso_capi.h"

struct iaiso_handle {
    iaiso_governor g;
    iaiso_hw_provider hw;
    int have_hw;
    int manual_clock;
    double now;
    iaiso_capi_event_fn cb;
    void *cb_ctx;
};

static double h_clock(void *ctx) {
    struct iaiso_handle *h = (struct iaiso_handle *)ctx;
    if (h->manual_clock) return h->now;
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}
static void h_sink(void *ctx, const iaiso_event *e) {
    struct iaiso_handle *h = (struct iaiso_handle *)ctx;
    if (h->cb) h->cb(h->cb_ctx, e->kind, e->execution_id, e->timestamp, e->data_json);
}

static int cfg_from(const char *json, int physical, iaiso_config *c, char *err) {
    if (physical) iaiso_config_default_physical(c); else iaiso_config_default(c);
    if (!json || !*json) return 0;
    jarena a = {0}; char pe[96];
    jv *v = json_parse(&a, json, strlen(json), pe, sizeof pe);
    int rc = v ? iaiso_config_apply_json(c, v, "", err) : -1;
    if (!v) snprintf(err, IAISO_ERR_LEN, "%s", pe);
    json_free(&a);
    return rc;
}

iaiso_handle *iaiso_capi_new(const char *logical_json, const char *physical_json, const char *provider,
                             const char *execution_id, int manual_clock, iaiso_capi_event_fn cb, void *cb_ctx,
                             char *err, size_t err_len) {
    char e[IAISO_ERR_LEN] = "";
    struct iaiso_handle *h = (struct iaiso_handle *)calloc(1, sizeof *h);
    if (!h) { snprintf(err, err_len, "out of memory"); return NULL; }
    h->manual_clock = manual_clock; h->cb = cb; h->cb_ctx = cb_ctx;
    iaiso_config lc, pc;
    if (cfg_from(logical_json, 0, &lc, e)) goto fail;
    int phys = physical_json != NULL;
    if (phys) {
        if (cfg_from(physical_json, 1, &pc, e)) goto fail;
        const char *p = provider ? provider : "auto";
        int rc = -1;
        if (!strncmp(p, "replay:", 7)) rc = iaiso_hw_replay_provider(&h->hw, p + 7);
        else if (!strncmp(p, "simulated", 9)) rc = iaiso_hw_sim_provider(&h->hw, 1, 3.0);
        else if (!strcmp(p, "perf")) rc = iaiso_hw_perf_provider(&h->hw);
        else if (!strcmp(p, "timer")) rc = iaiso_hw_timer_provider(&h->hw);
        else if (!strncmp(p, "resctrl:", 8)) rc = iaiso_hw_resctrl_provider(&h->hw, p + 8);
        else if (!strcmp(p, "auto")) {
            /* ARM-D09: auto must yield a provider with work counters. The timer alone adds no pressure, so a
             * silent fallback to it made Layer 0 look active while it could never act. */
            rc = iaiso_hw_perf_provider(&h->hw);
            if (rc) { snprintf(e, sizeof e, "provider 'auto': no hardware work counter available (perf denied or absent); "
                                            "choose 'timer', 'simulated', 'replay:<csv>' or 'resctrl:<dir>' explicitly"); goto fail; }
        }
        if (rc) { snprintf(e, sizeof e, "hardware provider '%s' unavailable", p); goto fail; }
        h->have_hw = 1;
    }
    if (iaiso_governor_init(&h->g, &lc, phys ? &pc : NULL, execution_id, h->have_hw ? &h->hw : NULL, NULL,
                            h_clock, h, h_sink, h, e)) goto fail;
    return h;
fail:
    snprintf(err, err_len, "%s", e);
    if (h->have_hw && h->hw.close) h->hw.close(&h->hw);
    free(h);
    return NULL;
}

void iaiso_capi_set_time(iaiso_handle *h, double t) { h->now = t; }
void iaiso_capi_set_timestamp_zero(iaiso_handle *h) {
    iaiso_engine_set_timestamp_clock(&h->g.logical, NULL, NULL);
    h->g.logical.ts_clock = NULL;
    if (h->g.physical_enabled) h->g.physical.ts_clock = NULL;
}

int iaiso_capi_step(iaiso_handle *h, uint64_t tokens, uint64_t tool_calls, uint64_t depth, const char *tag,
                    const char *model) {
    iaiso_step_input in = {tokens, tool_calls, depth, tag, model};
    return (int)iaiso_governor_step(&h->g, &in);
}
void iaiso_capi_reset(iaiso_handle *h) { iaiso_governor_reset(&h->g); }
double iaiso_capi_pressure(iaiso_handle *h, int physical) {
    return physical ? (h->g.physical_enabled ? h->g.physical.pressure : -1.0) : h->g.logical.pressure;
}
int iaiso_capi_lifecycle(iaiso_handle *h, int physical) {
    return (int)(physical ? h->g.physical.lifecycle : h->g.logical.lifecycle);
}
int iaiso_capi_layer0_locked(iaiso_handle *h) { return h->g.locked_by_physical; }
const char *iaiso_capi_provider_kind(iaiso_handle *h) {
    if (!h->have_hw) return "none";
    switch (h->hw.kind) { case IAISO_HW_MEASURED: return "measured"; case IAISO_HW_SIMULATED: return "simulated";
                          case IAISO_HW_REPLAYED: return "replayed"; case IAISO_HW_EMULATED: return "emulated"; }
    return "unknown";
}
int iaiso_capi_canonical(iaiso_handle *h, const char *profile_id, char *out, size_t out_len) {
    return iaiso_config_canonical(&h->g.logical.cfg, profile_id, out, out_len);
}
void iaiso_capi_free(iaiso_handle *h) {
    if (!h) return;
    if (h->have_hw && h->hw.close) h->hw.close(&h->hw);
    free(h);
}
const char *iaiso_capi_version(void) { return IAISO_ARM_VERSION; }
const char *iaiso_capi_provider_name(iaiso_handle *h) { return h->have_hw ? h->hw.name : "none"; }
int iaiso_capi_config_json(iaiso_handle *h, char *out, size_t out_len) { return iaiso_config_to_json(&h->g.logical.cfg, out, out_len); }

int iaiso_capi_tighten(const char *base_json, const char *overlay_json, char *out, size_t out_len, char *err, size_t err_len) {
    char e[IAISO_ERR_LEN] = "";
    iaiso_profile a, b, r;
    memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
    if (cfg_from(base_json, 0, &a.cfg, e) || cfg_from(overlay_json, 0, &b.cfg, e) || iaiso_profile_tighten(&a, &b, &r, e)) {
        snprintf(err, err_len, "%s", e);
        return -1;
    }
    return iaiso_config_to_json(&r.cfg, out, out_len);
}
