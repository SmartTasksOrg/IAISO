/* Internal helpers shared by the policy loader and the conformance runner. SPDX-License-Identifier: Apache-2.0 */
#ifndef IAISO_INTERNAL_H
#define IAISO_INTERNAL_H
#include "iaiso_hw.h"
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
/* Battle 3 (WIN-D01): portable EMI buffer parsing, unit-tested on Linux with synthetic buffers and checked against
 * the Windows SDK layout (emi.h) by compile-time asserts in os/windows/emi.c. */
#include <stdint.h>
#define IAISO_EMI_MAX_CHANNELS 32
#define EMI_V2_CHANNELS_OFF 68u
#define EMI_V1_NAME_SIZE_OFF 70u   /* unit(4) OEM(32) Model(32) revision(2) */
#define EMI_CH_NAME_OFF 6u
typedef struct {
    int version, channel_count, n_selected;
    unsigned char selected[IAISO_EMI_MAX_CHANNELS];
    char name[IAISO_EMI_MAX_CHANNELS][48];
} iaiso_emi_layout;
int iaiso_emi_parse_metadata(const uint8_t *meta, size_t len, int version, const char *filter, iaiso_emi_layout *out,
                             char err[IAISO_ERR_LEN]);
int iaiso_emi_sum_measurement(const iaiso_emi_layout *l, const uint8_t *data, size_t len, uint64_t *pwh, uint64_t *time_100ns);
uint64_t iaiso_emi_pwh_to_uj(uint64_t pwh);
/* Monotonic nanoseconds on every hosted platform (CLOCK_MONOTONIC, or QueryPerformanceCounter on Windows). */
uint64_t iaiso_mono_ns(void);
/* 0.4.0 architecture split: CPU identity per architecture (core/hw_core.c dispatches), Arm registers for the timer. */
int iaiso_x86_cpu_info(char vendor[16], char brand[64]);
/* MEASURED on silicon, EMULATED under an emulator (Arm MIDR implementer 0x00); shared by timer, perf and resctrl. */
iaiso_hw_kind iaiso_hw_platform_kind(void);
#if defined(__aarch64__)
uint64_t iaiso_arm_cntvct(void);
uint64_t iaiso_arm_cntfrq(void);
int iaiso_arm_midr_implementer(void);
int iaiso_arm_cpu_info(char vendor[16], char brand[64]);
#endif
/* WIN-D03: 1 when a vendor DLL path is in an administrator-only system location (see os/windows/win_trust.c). */
int iaiso_win_path_trusted(const char *module_path, const char *system_dir);
#endif
