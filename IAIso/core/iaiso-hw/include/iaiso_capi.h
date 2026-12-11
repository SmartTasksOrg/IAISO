/* Flat C API for FFI bindings. Outcomes: 0 ok, 1 escalated, 2 released, 3 locked.
 * Lifecycles: 0 init, 1 running, 2 escalated, 3 released, 4 locked.
 * provider "auto" means perf; it fails (never falls back to the timer) when no work counter is available. The timer
 * is refused for the physical channel because it has no work counters. SPDX-License-Identifier: Apache-2.0 */
#ifndef IAISO_CAPI_H
#define IAISO_CAPI_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct iaiso_handle iaiso_handle;
typedef void (*iaiso_capi_event_fn)(void *ctx, const char *kind, const char *execution_id, double timestamp,
                                    const char *data_json);

/* logical_json / physical_json: PressureConfig JSON objects (unknown keys ignored); physical_json NULL disables
 * Layer 0. provider: "auto" (perf, else timer), "perf", "timer", "simulated", "replay:<csv>", "resctrl:<dir>".
 * manual_clock: 1 = time only moves through iaiso_capi_set_time (tests), 0 = CLOCK_MONOTONIC. */
iaiso_handle *iaiso_capi_new(const char *logical_json, const char *physical_json, const char *provider,
                             const char *execution_id, int manual_clock, iaiso_capi_event_fn cb, void *cb_ctx,
                             char *err, size_t err_len);
void iaiso_capi_set_time(iaiso_handle *h, double t);
void iaiso_capi_set_timestamp_zero(iaiso_handle *h);
int iaiso_capi_step(iaiso_handle *h, uint64_t tokens, uint64_t tool_calls, uint64_t depth, const char *tag,
                    const char *model);
void iaiso_capi_reset(iaiso_handle *h);
double iaiso_capi_pressure(iaiso_handle *h, int physical);
int iaiso_capi_lifecycle(iaiso_handle *h, int physical);
int iaiso_capi_layer0_locked(iaiso_handle *h);
const char *iaiso_capi_provider_kind(iaiso_handle *h);
int iaiso_capi_canonical(iaiso_handle *h, const char *profile_id, char *out, size_t out_len);
void iaiso_capi_free(iaiso_handle *h);
const char *iaiso_capi_version(void);
const char *iaiso_capi_provider_name(iaiso_handle *h);
/* The logical config actually in force, as JSON. */
int iaiso_capi_config_json(iaiso_handle *h, char *out, size_t out_len);
/* Tighten-only composition of two PressureConfig JSON objects (each over the library defaults): result as JSON. */
int iaiso_capi_tighten(const char *base_json, const char *overlay_json, char *out, size_t out_len, char *err, size_t err_len);

#ifdef __cplusplus
}
#endif
#endif
