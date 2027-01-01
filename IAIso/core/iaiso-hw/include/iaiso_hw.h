/*
 * iaiso-hw: IAIso Layer 0 hardware port (C99) for Arm, x86 (Intel, AMD), Windows, and NVIDIA and AMD GPUs.
 * Renamed from iaiso-arm in 0.4.0; include/iaiso_arm.h still works and includes this header.
 *
 * Two halves:
 *   1. a spec-conformant core (pressure engine, consent HS256, audit events, policy validation);
 *   2. a Layer 0: hardware signal providers (src/arch, src/os, src/gpu), a physical pressure channel (dual-channel governor),
 *      attestation binding and actuators.
 *
 * The core never allocates in iaiso_engine_step(). Engines are not thread-safe: one engine per execution
 * (spec/pressure/README.md section 9).
 *
 * SPDX-License-Identifier: Apache-2.0
 */
#ifndef IAISO_HW_H
#define IAISO_HW_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define IAISO_HW_VERSION "0.4.0"
#define IAISO_ARM_VERSION IAISO_HW_VERSION   /* 0.3.x name, kept for existing code */
#define IAISO_SPEC_EVENTS_SCHEMA_VERSION "1.0"
#define IAISO_MAX_MODELS 16
#define IAISO_MAX_NAME 64
#define IAISO_ERR_LEN 160
/* Event tags longer than this are truncated on a UTF-8 boundary and flagged "tag_truncated":true (ARM-D01). */
#define IAISO_MAX_TAG 200

/* ------------------------------------------------------------------ pressure (spec/pressure) */

typedef enum { IAISO_LC_INIT = 0, IAISO_LC_RUNNING, IAISO_LC_ESCALATED, IAISO_LC_RELEASED, IAISO_LC_LOCKED } iaiso_lifecycle;
typedef enum { IAISO_OK = 0, IAISO_ESCALATED, IAISO_RELEASED, IAISO_LOCKED } iaiso_outcome;

typedef struct {
    char name[IAISO_MAX_NAME];
    double usd_per_million;
} iaiso_model_cost;

typedef struct {
    double escalation_threshold;    /* [0,1], default 0.85 */
    double release_threshold;       /* [0,1], > escalation, default 0.95 */
    double dissipation_per_step;    /* >= 0, default 0.02 */
    double dissipation_per_second;  /* >= 0, default 0.0 */
    double token_coefficient;       /* >= 0, per 1000 tokens, default 0.015 */
    double tool_coefficient;        /* >= 0, default 0.08 */
    double depth_coefficient;       /* >= 0, default 0.05 */
    int post_release_lock;          /* default 1 */
    /* 2.0 semantics (spec/pressure/vectors-2.json) */
    int empty_step_dissipation;     /* 2.0 default 0; 1.x behaviour is 1 */
    uint64_t max_total_tokens;      /* 0 disables */
    uint64_t max_total_tool_calls;  /* 0 disables */
    uint64_t max_total_steps;       /* 0 disables */
    double budget_usd;              /* 0 disables */
    int n_models;
    iaiso_model_cost models[IAISO_MAX_MODELS];
    int unpriced_is_set;            /* 0 = fail closed (highest listed price) */
    double unpriced_usd_per_million;
} iaiso_config;

/* 2.0 defaults (the library default) and 1.x semantics (empty steps dissipate, unpriced models are free). */
void iaiso_config_default(iaiso_config *c);
void iaiso_config_default_v1(iaiso_config *c);
/* Defaults for the physical channel (ARM-D06): idle samples dissipate and pressure decays with wall time
 * (dissipation_per_second 0.05, i.e. full scale in 20 s). Coefficients are placeholders (ARM-R07). */
#define IAISO_HAVE_PHYSICAL_DEFAULTS 1
void iaiso_config_default_physical(iaiso_config *c);
/* 0 when valid; otherwise -1 and err holds a message naming the offending field. */
int iaiso_config_validate(const iaiso_config *c, char err[IAISO_ERR_LEN]);

typedef struct {
    uint64_t tokens, tool_calls, depth;
    const char *tag;   /* may be NULL */
    const char *model; /* may be NULL */
} iaiso_step_input;

/* Audit event: data_json is a complete JSON object rendered by the engine (spec/events/README.md). */
typedef struct {
    const char *schema_version;
    const char *execution_id;
    const char *kind;
    double timestamp;
    const char *data_json;
} iaiso_event;

typedef void (*iaiso_sink_fn)(void *ctx, const iaiso_event *ev);
typedef double (*iaiso_clock_fn)(void *ctx);

typedef struct {
    iaiso_config cfg;
    char execution_id[IAISO_MAX_NAME * 2];
    iaiso_sink_fn sink;
    void *sink_ctx;
    iaiso_clock_fn clock;
    void *clock_ctx;
    iaiso_clock_fn ts_clock;
    void *ts_ctx;
    /* event metadata merged into every engine.* payload, e.g. "channel":"physical" (JSON members, no braces) */
    char meta_json[256];
    /* state */
    double pressure;
    uint64_t step;
    iaiso_lifecycle lifecycle;
    double last_delta;
    double last_step_at;
    double spend_usd;
    uint64_t total_tokens, total_tool_calls, total_steps;
    char buf[2048]; /* event rendering buffer: no allocation on the hot path (tag capped, see IAISO_MAX_TAG) */
} iaiso_engine;

int iaiso_engine_init(iaiso_engine *e, const iaiso_config *cfg, const char *execution_id,
                      iaiso_clock_fn clock, void *clock_ctx, iaiso_sink_fn sink, void *sink_ctx,
                      char err[IAISO_ERR_LEN]);
/* Event timestamps default to Unix wall time (CLOCK_REALTIME) in hosted builds; freestanding builds must set one. */
void iaiso_engine_set_timestamp_clock(iaiso_engine *e, iaiso_clock_fn ts, void *ctx);
iaiso_outcome iaiso_engine_step(iaiso_engine *e, const iaiso_step_input *in);
void iaiso_engine_reset(iaiso_engine *e);
const char *iaiso_lifecycle_name(iaiso_lifecycle l);
const char *iaiso_outcome_name(iaiso_outcome o);
/* Hostile-input gate for decoded JSON values (spec/pressure/hostile.json): 0 if the value is a
 * non-negative integer representable as uint64, else -1. */
int iaiso_check_count(int is_number, int is_integer, double value, uint64_t *out);

/* ------------------------------------------------------------------ consent (spec/consent) */

typedef enum {
    IAISO_CONSENT_OK = 0, IAISO_CONSENT_INVALID = 1, IAISO_CONSENT_EXPIRED = 2, IAISO_CONSENT_REVOKED = 3
} iaiso_consent_status;

#define IAISO_MAX_SCOPES 32
typedef struct {
    char sub[128];
    char jti[128];
    char iss[128];
    char execution_id[128];
    int has_execution_id;
    int n_scopes;
    char scopes[IAISO_MAX_SCOPES][96];
    char metadata_json[512]; /* "{}" when absent */
    int64_t iat, exp;
} iaiso_consent_scope;

/* Returns 1 granted, 0 not granted, -1 when requested is empty (error "requested scope must be non-empty"). */
int iaiso_scope_granted(const char *const *granted, int n_granted, const char *requested);
int iaiso_scope_valid(const char *scope);

typedef int (*iaiso_revoked_fn)(void *ctx, const char *jti);

/* iaiso_consent_verify keeps all state on the caller's stack and may be called from several threads (ARM-D04). */
#define IAISO_CONSENT_VERIFY_REENTRANT 1
/* HS256 keys shorter than 32 bytes are refused by issue and verify; leeway must be in [0, 366 days]. */
#define IAISO_HAVE_SECRET_GENERATOR 1
/* generate_hs256_secret() equivalent: len (>= 32) CSPRNG bytes. 0 ok, -1 when no CSPRNG is available. */
int iaiso_consent_generate_secret(uint8_t *out, size_t len);

/* Verify an HS256 token. Rejects every other alg (including "none"). now = Unix seconds.
 * execution_id may be NULL. leeway in seconds. */
iaiso_consent_status iaiso_consent_verify(const char *token, const uint8_t *key, size_t key_len,
                                          const char *issuer, int64_t now, int64_t leeway,
                                          const char *execution_id, iaiso_revoked_fn revoked, void *rctx,
                                          iaiso_consent_scope *out, char err[IAISO_ERR_LEN]);
/* Issue an HS256 token into out (NUL-terminated). Returns length or -1. metadata_json may be NULL. */
int iaiso_consent_issue(const uint8_t *key, size_t key_len, const char *issuer, const char *subject,
                        const char *const *scopes, int n_scopes, const char *execution_id,
                        const char *metadata_json, int64_t now, int64_t ttl, const char *jti,
                        char *out, size_t out_len);

/* ------------------------------------------------------------------ policy (spec/policy) */

typedef struct {
    iaiso_config pressure;
    double coord_escalation, coord_release, coord_notify_cooldown;
    char aggregator[16];
    char consent_issuer[128];
    int has_consent_issuer;
    double consent_default_ttl;
    int n_required_scopes;
    char required_scopes[IAISO_MAX_SCOPES][96];
    int strict; /* enforcement_mode */
} iaiso_policy;

/* Validate and build a policy from JSON text. 0 ok; -1 with err naming the JSON path. */
int iaiso_policy_load(const char *json, size_t len, iaiso_policy *out, char err[IAISO_ERR_LEN]);

/* ------------------------------------------------------------------ crypto helpers */

void iaiso_sha256(const void *data, size_t len, uint8_t out[32]);
void iaiso_hmac_sha256(const uint8_t *key, size_t klen, const void *msg, size_t mlen, uint8_t out[32]);
int iaiso_ct_equal(const uint8_t *a, const uint8_t *b, size_t n); /* constant time, 1 when equal */
size_t iaiso_b64url_encode(const uint8_t *in, size_t n, char *out, size_t out_len);
long iaiso_b64url_decode(const char *in, size_t n, uint8_t *out, size_t out_len);

/* ------------------------------------------------------------------ Arm Layer 0 */

typedef enum { IAISO_HW_MEASURED = 0, IAISO_HW_SIMULATED = 1, IAISO_HW_REPLAYED = 2, IAISO_HW_EMULATED = 3 } iaiso_hw_kind;

enum {
    IAISO_HW_CYCLES = 1u << 0, IAISO_HW_INSTRUCTIONS = 1u << 1, IAISO_HW_STALL_BACKEND = 1u << 2,
    IAISO_HW_CONST_CYCLES = 1u << 3, IAISO_HW_MBM_BYTES = 1u << 4, IAISO_HW_TIMER = 1u << 5,
    IAISO_HW_ENERGY = 1u << 6,   /* cumulative energy in microjoules (RAPL, NVML); a work counter */
    IAISO_HW_TEMP = 1u << 7      /* temperature in millidegrees Celsius (hwmon); metadata, never work */
};

typedef struct {
    uint64_t ts_ns;
    uint64_t cycles, instructions, stall_backend, const_cycles, mbm_bytes;
    uint32_t valid_mask;
    uint8_t kind; /* iaiso_hw_kind */
    uint64_t energy_uj;   /* 0.2.0: cumulative microjoules, valid with IAISO_HW_ENERGY */
    int32_t temp_mc;      /* 0.2.0: hottest selected sensor, millidegrees C, valid with IAISO_HW_TEMP */
} iaiso_hw_snapshot;

typedef struct iaiso_hw_provider {
    const char *name;
    iaiso_hw_kind kind;
    uint32_t work_mask; /* counters that feed work units (cycles, stalls, MBM); 0 = cannot drive the physical channel */
    int (*read)(struct iaiso_hw_provider *p, iaiso_hw_snapshot *s); /* 0 ok */
    void (*close)(struct iaiso_hw_provider *p);
    void *state;
} iaiso_hw_provider;

/* Work-unit weights for the physical channel:
 *   W = cycles/1e6*c_cyc + stall/1e6*c_stall + mbm_bytes/1e6*c_bw + energy_uj/1e6*c_energy (joules, 0.2.0).
 * Defaults are placeholders (design ARM-R07: unmet evidence, calibrate on real traces). */
typedef struct { double c_cycles, c_stall, c_bw, c_energy; } iaiso_hw_weights;
void iaiso_hw_weights_default(iaiso_hw_weights *w);

/* Delta between two snapshots, modulo 2^64; a counter not valid in both contributes 0. */
uint64_t iaiso_hw_delta(const iaiso_hw_snapshot *a, const iaiso_hw_snapshot *b, uint32_t which);
uint64_t iaiso_hw_work_units(const iaiso_hw_snapshot *a, const iaiso_hw_snapshot *b, const iaiso_hw_weights *w);

/* Providers. Each returns 0 and fills p, or -1 when the source is unavailable on this system. */
int iaiso_hw_timer_provider(iaiso_hw_provider *p);              /* CNTVCT_EL0 + CNTFRQ_EL0 (EL0-readable) */
int iaiso_hw_perf_provider(iaiso_hw_provider *p);               /* Linux perf_event_open: cycles, instr, stalls */
int iaiso_hw_resctrl_provider(iaiso_hw_provider *p, const char *mon_dir); /* MPAM via resctrl mbm_total_bytes */
int iaiso_hw_sim_provider(iaiso_hw_provider *p, uint64_t seed, double cycles_per_ns); /* simulated, labelled */
int iaiso_hw_replay_provider(iaiso_hw_provider *p, const char *trace_path);           /* replayed CSV trace */

/* 0.2.0 energy and GPU providers (battle 2, round 2). err (IAISO_ERR_LEN, may be NULL) names the reason on failure.
 * A non-default sysfs root, or an NVML library exporting iaiso_fake_nvml, labels the provider SIMULATED. */
int iaiso_hw_rapl_provider(iaiso_hw_provider *p, const char *sysfs_root, char *err);   /* powercap *-rapl:N energy_uj */
int iaiso_hw_nvml_provider(iaiso_hw_provider *p, const char *lib_path, int device_index, char *err); /* -1 = all GPUs */
/* Hottest temp*_input under <sysfs_root>/class/hwmon (millidegrees C); 0 ok, -1 none readable. Metadata only. */
int iaiso_hw_thermal_max(const char *sysfs_root, int32_t *temp_mc);
/* Up to 4 children, owned by the combo: cycles/instructions/stalls from the first child that has them, energy and
 * MBM summed, kind = the least trustworthy child's kind, any child failure fails the read (fail closed).
 * thermal_root (may be NULL) attaches IAISO_HW_TEMP metadata to every snapshot. */
#define IAISO_HW_COMBO_MAX 4
int iaiso_hw_combo_provider(iaiso_hw_provider *p, iaiso_hw_provider *children, int n, const char *thermal_root, char *err);

/* 0.3.0 Windows providers (battle 3, WIN-D01). Both return -1 with err "... Windows only" on other systems.
 * wincycles: QueryProcessCycleTime, CPU cycles charged to this process (user + kernel), IAISO_HW_CYCLES, MEASURED.
 * emi: Windows Energy Meter Interface (v1/v2), cumulative energy in microjoules, MEASURED. channels selects EMI
 *      channels by case-insensitive substring, comma-separated; NULL or "" = channels whose name contains "PKG"
 *      (package energy, so core and package channels are not double counted); "*" = every channel.
 * On Windows the timer provider uses QueryPerformanceCounter and NVML is loaded as nvml.dll from System32 only. */
int iaiso_hw_wincycles_provider(iaiso_hw_provider *p, char *err);
int iaiso_hw_emi_provider(iaiso_hw_provider *p, const char *channels, char *err);

/* 0.3.0 AMD (battle 3 round 4, GPU-D02). amdsmi: AMD GPUs through libamd_smi.so (dlopen, Linux bare metal),
 * cumulative energy in microjoules; device_index -1 = all AMD GPUs. MEASURED only from a root-owned library, else
 * SIMULATED. Not validated on Radeon hardware. Returns -1 with err "... Linux only" elsewhere. */
int iaiso_hw_amdsmi_provider(iaiso_hw_provider *p, const char *lib_path, int device_index, char *err);
/* CPU vendor ("GenuineIntel", "AuthenticAMD", "arm-impl-0x41") and brand string for fleet records; 0 ok, -1 unknown. */
int iaiso_hw_cpu_info(char vendor[16], char brand[64]);
/* Hypervisor check (round 6, K8S-D02): 1 virtualised (signature in name), 0 bare metal, -1 unknown (not x86). */
int iaiso_hw_hypervisor(char name[16]);
/* The same decision from raw CPUID values (leaf 1 ECX, leaf 0x40000000 EAX..EDX, leaf 0x40000003 EBX). A Hyper-V
 * root partition (CreatePartitions privilege) is the physical host: 0, name "hyperv-root". For tests and replay. */
int iaiso_hw_hypervisor_from_cpuid(unsigned ecx1, const unsigned l0[4], unsigned l3_ebx, char name[16]);

/* Physical-channel metadata (IPC, backend-stall share) for the "complexity signature" (ARM-R08: metadata only). */
typedef struct {
    double ipc, stall_share, freq_ratio; int have_ipc, have_stall, have_freq;
    double power_w, instructions_per_joule, temp_c; int have_power, have_ipj, have_temp;   /* 0.2.0 */
} iaiso_hw_signature;
void iaiso_hw_signature_of(const iaiso_hw_snapshot *a, const iaiso_hw_snapshot *b, iaiso_hw_signature *s);

/* ------------------------------------------------------------------ dual-channel governor */

typedef void (*iaiso_actuator_fn)(void *ctx, const char *reason);

typedef struct {
    iaiso_engine logical;
    iaiso_engine physical;
    int physical_enabled;
    iaiso_hw_provider *provider;
    iaiso_hw_weights weights;
    iaiso_hw_snapshot last;
    int have_last;
    iaiso_actuator_fn actuator;
    void *actuator_ctx;
    int locked_by_physical;
    int provider_failures;      /* consecutive failed reads; 3 locks Layer 0 (fail closed) */
    iaiso_hw_signature last_signature;
} iaiso_governor;

/* physical_cfg may be NULL to disable the physical channel (then the governor is exactly the spec engine). */
int iaiso_governor_init(iaiso_governor *g, const iaiso_config *logical_cfg, const iaiso_config *physical_cfg,
                        const char *execution_id, iaiso_hw_provider *provider, const iaiso_hw_weights *w,
                        iaiso_clock_fn clock, void *clock_ctx, iaiso_sink_fn sink, void *sink_ctx,
                        char err[IAISO_ERR_LEN]);
void iaiso_governor_set_actuator(iaiso_governor *g, iaiso_actuator_fn fn, void *ctx);
/* One step: the logical input plus a fresh hardware sample. Returns the more severe outcome. */
iaiso_outcome iaiso_governor_step(iaiso_governor *g, const iaiso_step_input *in);
void iaiso_governor_reset(iaiso_governor *g);

/* ------------------------------------------------------------------ attestation binding (CCA) */

/* challenge = SHA-256(canonical config text) || SHA-256(nonce): 64 bytes, the Linux CCA guest maximum. */
void iaiso_attest_challenge(const char *canonical_config, size_t clen, const uint8_t *nonce, size_t nlen,
                            uint8_t challenge[64]);
/* Canonical text of a config + profile id (stable field order, %.17g numbers). Returns length or -1. */
int iaiso_config_canonical(const iaiso_config *c, const char *profile_id, char *out, size_t out_len);
/* Fetch a CCA realm token through configfs-tsm (Linux realm guests). Returns token length, or -1 when
 * no TSM provider exists (not a realm, or not Linux). Never fabricates a token. */
long iaiso_attest_tsm_report(const uint8_t challenge[64], uint8_t *token, size_t token_len, char err[IAISO_ERR_LEN]);

/* ------------------------------------------------------------------ IAIso Pressure Gauge 1.0 (battle 4) */

/* spec/gauge/README.md, JSON in and out (the spec's wire format). Read-only: never changes the pressure engine.
 * evaluate: reading = {"config": {...}, "signals": [...]} -> GaugeResult JSON in out.
 *   Returns 0 ok, 1 config error (the config breaks spec §1.1; nothing evaluated; err says why), -1 other error
 *   (not JSON, more than 4096 signals, out of memory, out too small).
 * aggregate: {"readings": [{"gauge": g, "provenance": p|null}, ...], "threshold": t (optional)} -> summary JSON
 *   {n, max, mean, p95, count_at_or_above, provenance} (spec §5). Returns 0 ok, -1 error (err says why). */
int iaiso_gauge_evaluate_json(const char *reading, size_t len, char *out, size_t out_len, char err[IAISO_ERR_LEN]);
int iaiso_gauge_aggregate_json(const char *in, size_t len, char *out, size_t out_len, char err[IAISO_ERR_LEN]);

/* ------------------------------------------------------------------ profiles (organisation / jurisdiction) */

/* Tighten-only composition: out = base tightened by each overlay (min thresholds, max coefficients,
 * min non-zero caps, min non-zero budget, max retention). Returns 0, or -1 if the result is invalid. */
typedef struct { iaiso_config cfg; double retention_days; char id[IAISO_MAX_NAME]; } iaiso_profile;
int iaiso_profile_tighten(const iaiso_profile *base, const iaiso_profile *overlay, iaiso_profile *out,
                          char err[IAISO_ERR_LEN]);

#ifdef __cplusplus
}
#endif
#endif /* IAISO_HW_H */
