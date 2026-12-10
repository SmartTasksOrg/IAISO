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
    return (double)iaiso_mono_ns() / 1e9;   /* WIN-D01: QueryPerformanceCounter on Windows */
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

/* One provider from a spec: perf | timer | simulated | replay:<csv> | resctrl:<dir> | rapl | rapl:<sysfs-root> |
 * nvml | nvml:<gpu-index> | wincycles | emi | emi:<channel-substrings> (0.3.0, Windows) | amdsmi | amdsmi:<gpu-index>. Returns 0 or -1 with e filled. */
static int open_one(const char *p, iaiso_hw_provider *hw, char *e) {
    int rc = -1;
    if (!strncmp(p, "replay:", 7)) rc = iaiso_hw_replay_provider(hw, p + 7);
    else if (!strncmp(p, "simulated", 9)) rc = iaiso_hw_sim_provider(hw, 1, 3.0);
    else if (!strcmp(p, "perf")) rc = iaiso_hw_perf_provider(hw);
    else if (!strcmp(p, "timer")) rc = iaiso_hw_timer_provider(hw);
    else if (!strncmp(p, "resctrl:", 8)) rc = iaiso_hw_resctrl_provider(hw, p + 8);
    else if (!strcmp(p, "rapl")) return iaiso_hw_rapl_provider(hw, NULL, e);
    else if (!strncmp(p, "rapl:", 5)) return iaiso_hw_rapl_provider(hw, p + 5, e);
    else if (!strcmp(p, "nvml")) return iaiso_hw_nvml_provider(hw, NULL, -1, e);
    else if (!strcmp(p, "wincycles")) return iaiso_hw_wincycles_provider(hw, e);
    else if (!strcmp(p, "amdsmi")) return iaiso_hw_amdsmi_provider(hw, NULL, -1, e);
    else if (!strncmp(p, "amdsmi:", 7)) {
        char *end = NULL;
        long i = strtol(p + 7, &end, 10);
        if (!end || *end || i < 0 || i > 64) { snprintf(e, IAISO_ERR_LEN, "amdsmi:<gpu-index> expects 0..64"); return -1; }
        return iaiso_hw_amdsmi_provider(hw, NULL, (int)i, e);
    }
    else if (!strcmp(p, "emi")) return iaiso_hw_emi_provider(hw, NULL, e);
    else if (!strncmp(p, "emi:", 4)) return iaiso_hw_emi_provider(hw, p + 4, e);
    else if (!strncmp(p, "nvml:", 5)) {
        char *end = NULL;
        long i = strtol(p + 5, &end, 10);
        if (!end || *end || i < 0 || i > 64) { snprintf(e, IAISO_ERR_LEN, "nvml:<gpu-index> expects 0..64"); return -1; }
        return iaiso_hw_nvml_provider(hw, NULL, (int)i, e);
    }
    if (rc) snprintf(e, IAISO_ERR_LEN, "hardware provider '%.60s' unavailable", p);
    return rc;
}

/* Reentrant split on ',' (empty items skipped); *save advances through the caller's buffer. */
static char *next_tok(char **save) {
    char *p = *save;
    while (p && *p == ',') p++;
    if (!p || !*p) { *save = p; return NULL; }
    char *e = strchr(p, ',');
    if (e) { *e = 0; *save = e + 1; } else *save = p + strlen(p);
    return p;
}

/* The hardware work counter 'auto' requires: perf_event on Linux, QueryProcessCycleTime on Windows (WIN-D01). */
#if defined(_WIN32)
#define WORK_COUNTER_NAME "wincycles"
static int work_counter(iaiso_hw_provider *p) { return iaiso_hw_wincycles_provider(p, NULL); }
#else
#define WORK_COUNTER_NAME "perf"
static int work_counter(iaiso_hw_provider *p) { return iaiso_hw_perf_provider(p); }
#endif

/* combo:<spec>,<spec>[,thermal|thermal:<sysfs-root>] and auto+energy (perf required; rapl, nvml and thermal metadata
 * added when present). Children are owned by the combo. */
static int open_combo(const char *list, int auto_energy, iaiso_hw_provider *hw, char *e) {
    iaiso_hw_provider kids[IAISO_HW_COMBO_MAX];
    int n = 0, rc = 0;
    const char *thermal = NULL;
    char therm_buf[256] = "";
    if (auto_energy) {
        if (work_counter(&kids[n]) != 0) {
            snprintf(e, IAISO_ERR_LEN, "provider 'auto+energy': %s unavailable (no hardware work counter)", WORK_COUNTER_NAME); return -1;
        }
        n++;
        if (iaiso_hw_rapl_provider(&kids[n], NULL, NULL) == 0) n++;
        else if (iaiso_hw_emi_provider(&kids[n], NULL, NULL) == 0) n++;   /* Windows package energy (WIN-D01) */
        if (iaiso_hw_nvml_provider(&kids[n], NULL, -1, NULL) == 0) n++;
        if (n < IAISO_HW_COMBO_MAX && iaiso_hw_amdsmi_provider(&kids[n], NULL, -1, NULL) == 0) n++;   /* GPU-D02 */
        int32_t t;
        if (iaiso_hw_thermal_max(NULL, &t) == 0) thermal = "";
    } else {
        char buf[1024];
        snprintf(buf, sizeof buf, "%s", list);
        /* F06 (verifier): no strtok here either; providers' own parsers must not be able to disturb the walk */
        char *save = buf;
        for (char *tok = next_tok(&save); tok; tok = next_tok(&save)) {
            if (!strcmp(tok, "thermal")) { thermal = ""; continue; }
            if (!strncmp(tok, "thermal:", 8)) { snprintf(therm_buf, sizeof therm_buf, "%s", tok + 8); thermal = therm_buf; continue; }
            if (n == IAISO_HW_COMBO_MAX) { snprintf(e, IAISO_ERR_LEN, "combo: at most %d providers", IAISO_HW_COMBO_MAX); rc = -1; break; }
            if (open_one(tok, &kids[n], e) != 0) { rc = -1; break; }
            n++;
        }
        if (!rc && n == 0) { snprintf(e, IAISO_ERR_LEN, "combo: no provider listed"); rc = -1; }
    }
    if (!rc) rc = iaiso_hw_combo_provider(hw, kids, n, thermal, e);
    if (rc) for (int i = 0; i < n; i++) if (kids[i].close) kids[i].close(&kids[i]);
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
        if (!strcmp(p, "auto+energy")) { if (open_combo(NULL, 1, &h->hw, e)) goto fail; rc = 0; }
        else if (!strncmp(p, "combo:", 6)) { if (open_combo(p + 6, 0, &h->hw, e)) goto fail; rc = 0; }
        else if (strcmp(p, "auto") != 0) { if (open_one(p, &h->hw, e)) goto fail; rc = 0; }
        else {
            /* ARM-D09: auto must yield a provider with work counters. The timer alone adds no pressure, so a
             * silent fallback to it made Layer 0 look active while it could never act. */
            rc = work_counter(&h->hw);
            if (rc) { snprintf(e, sizeof e, "provider 'auto': no hardware work counter available (" WORK_COUNTER_NAME " denied or absent); "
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
