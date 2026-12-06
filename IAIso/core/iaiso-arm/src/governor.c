/* Dual-channel governor (design R1 section 3). The logical engine is the spec engine, untouched. The physical
 * engine is a second spec engine whose only input is hardware work units. The governor returns the more severe
 * outcome; a physical release, or the loss of the hardware provider, locks the governor and calls the actuator.
 * Layer 0 events use the "layer0.*" kind namespace (spec/events: consumers MUST tolerate unknown kinds).
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <string.h>

#include "iaiso_arm.h"

#define PROVIDER_LOSS_LIMIT 3   /* consecutive failed reads before Layer 0 fails closed */

static const char *kind_name(int k) {
    switch (k) {
    case IAISO_HW_MEASURED: return "measured"; case IAISO_HW_SIMULATED: return "simulated";
    case IAISO_HW_REPLAYED: return "replayed"; case IAISO_HW_EMULATED: return "emulated";
    }
    return "unknown";
}

static int severity(iaiso_outcome o) {
    switch (o) { case IAISO_OK: return 0; case IAISO_ESCALATED: return 1; case IAISO_RELEASED: return 2; case IAISO_LOCKED: return 3; }
    return 3;
}

int iaiso_governor_init(iaiso_governor *g, const iaiso_config *lcfg, const iaiso_config *pcfg, const char *execution_id,
                        iaiso_hw_provider *provider, const iaiso_hw_weights *w, iaiso_clock_fn clock, void *clock_ctx,
                        iaiso_sink_fn sink, void *sink_ctx, char err[IAISO_ERR_LEN]) {
    memset(g, 0, sizeof *g);
    if (iaiso_engine_init(&g->logical, lcfg, execution_id, clock, clock_ctx, sink, sink_ctx, err)) return -1;
    if (!pcfg) return 0;   /* physical channel off: exactly the spec engine */
    if (!provider || !provider->read) { snprintf(err, IAISO_ERR_LEN, "physical channel needs a hardware provider"); return -1; }
    if (!provider->work_mask) {
        snprintf(err, IAISO_ERR_LEN, "provider '%.40s' has no work counter (cycles, stalls or MBM): it cannot drive the physical channel", provider->name);
        return -1;
    }
    g->provider = provider;
    if (w) g->weights = *w; else iaiso_hw_weights_default(&g->weights);
    char pid[IAISO_MAX_NAME * 2 + 16];
    snprintf(pid, sizeof pid, "%.100s#physical", execution_id ? execution_id : "");
    if (iaiso_engine_init(&g->physical, pcfg, pid, clock, clock_ctx, NULL, NULL, err)) return -1;
    /* metadata on every physical-channel event: which channel, which provider, and what kind of reading */
    snprintf(g->physical.meta_json, sizeof g->physical.meta_json,
             "\"channel\":\"physical\",\"provider\":\"%.40s\",\"provider_kind\":\"%s\"", provider->name,
             kind_name(provider->kind));
    g->physical.sink = sink; g->physical.sink_ctx = sink_ctx;
    g->physical_enabled = 1;
    /* the physical engine's own engine.init went to a NULL sink (its metadata was not set yet): announce the
     * channel explicitly so the audit stream shows when Layer 0 started and with which provider */
    char d[256];
    snprintf(d, sizeof d, "{\"physical_execution_id\":\"%.100s\",\"provider\":\"%.40s\",\"provider_kind\":\"%s\"}", pid,
             provider->name, kind_name(provider->kind));
    if (sink) {
        iaiso_event ev = {IAISO_SPEC_EVENTS_SCHEMA_VERSION, g->logical.execution_id, "layer0.init",
                          g->logical.ts_clock ? g->logical.ts_clock(g->logical.ts_ctx) : 0.0, d};
        sink(sink_ctx, &ev);
    }
    return 0;
}

void iaiso_governor_set_actuator(iaiso_governor *g, iaiso_actuator_fn fn, void *ctx) { g->actuator = fn; g->actuator_ctx = ctx; }

static void emit(iaiso_governor *g, const char *kind, const char *data) {
    iaiso_engine *e = &g->logical;
    if (!e->sink) return;
    iaiso_event ev = {IAISO_SPEC_EVENTS_SCHEMA_VERSION, e->execution_id, kind, e->ts_clock ? e->ts_clock(e->ts_ctx) : 0.0, data};
    e->sink(e->sink_ctx, &ev);
}

static void lock_layer0(iaiso_governor *g, const char *reason) {
    if (g->locked_by_physical) return;
    g->locked_by_physical = 1;
    char d[256];
    snprintf(d, sizeof d, "{\"reason\":\"%s\",\"provider\":\"%.40s\",\"provider_kind\":\"%s\"}", reason,
             g->provider ? g->provider->name : "", g->provider ? kind_name(g->provider->kind) : "none");
    emit(g, "layer0.locked", d);
    if (g->actuator) g->actuator(g->actuator_ctx, reason);
}

iaiso_outcome iaiso_governor_step(iaiso_governor *g, const iaiso_step_input *in) {
    if (g->locked_by_physical) {
        char d[160];
        snprintf(d, sizeof d, "{\"reason\":\"layer0_locked\",\"requested_tokens\":%llu,\"requested_tools\":%llu}",
                 (unsigned long long)in->tokens, (unsigned long long)in->tool_calls);
        emit(g, "layer0.step.rejected", d);
        return IAISO_LOCKED;
    }
    iaiso_outcome lo = iaiso_engine_step(&g->logical, in);
    if (!g->physical_enabled) return lo;

    iaiso_hw_snapshot s;
    if (g->provider->read(g->provider, &s) != 0) {
        g->provider_failures++;
        if (g->provider_failures >= PROVIDER_LOSS_LIMIT) lock_layer0(g, "provider_lost");
        return g->locked_by_physical ? IAISO_LOCKED : lo;
    }
    g->provider_failures = 0;
    if (!g->have_last) { g->last = s; g->have_last = 1; return lo; }   /* first sample is the baseline */

    uint64_t wu = iaiso_hw_work_units(&g->last, &s, &g->weights);
    iaiso_hw_signature_of(&g->last, &s, &g->last_signature);
    g->last = s;
    iaiso_step_input pin = {wu, 0, 0, "layer0", NULL};
    iaiso_outcome po = iaiso_engine_step(&g->physical, &pin);
    if (po == IAISO_RELEASED || po == IAISO_LOCKED) lock_layer0(g, "physical_release");
    return severity(po) > severity(lo) ? po : lo;
}

void iaiso_governor_reset(iaiso_governor *g) {
    iaiso_engine_reset(&g->logical);
    if (g->physical_enabled) iaiso_engine_reset(&g->physical);
    g->locked_by_physical = 0; g->have_last = 0; g->provider_failures = 0;
}
