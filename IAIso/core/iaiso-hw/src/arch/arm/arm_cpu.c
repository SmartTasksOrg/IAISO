/* Arm registers read by the Layer 0 timer and the CPU identity (moved from hw.c and hw_amd.c in 0.4.0, bodies
 * unchanged): CNTVCT_EL0 / CNTFRQ_EL0 for the generic timer, MIDR_EL1 for the implementer (0x00 = emulator) and the
 * part number. Linux emulates MIDR_EL1 reads from EL0 (HWCAP_CPUID).
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <stdio.h>

#include "internal.h"

#if defined(__aarch64__)
uint64_t iaiso_arm_cntvct(void) { uint64_t v; __asm__ volatile("isb; mrs %0, cntvct_el0" : "=r"(v)); return v; }
uint64_t iaiso_arm_cntfrq(void) { uint64_t v; __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(v)); return v; }
/* Linux emulates MIDR_EL1 reads from EL0 (HWCAP_CPUID); implementer 0x00 is reserved for software (emulators). */
int iaiso_arm_midr_implementer(void) {
#if defined(__linux__)
    uint64_t v; __asm__ volatile("mrs %0, midr_el1" : "=r"(v)); return (int)((v >> 24) & 0xff);
#else
    return -1;
#endif
}
int iaiso_arm_cpu_info(char vendor[16], char brand[64]) {
#if defined(__linux__)
    uint64_t v;
    __asm__ volatile("mrs %0, midr_el1" : "=r"(v));
    snprintf(vendor, 16, "arm-impl-0x%02x", (unsigned)((v >> 24) & 0xff));
    snprintf(brand, 64, "part-0x%03x", (unsigned)((v >> 4) & 0xfff));
    return 0;
#else
    (void)vendor; (void)brand;
    return -1;
#endif
}
#else
typedef int iaiso_arm_cpu_not_aarch64;   /* ISO C forbids an empty translation unit */
#endif
