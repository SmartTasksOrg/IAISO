/* x86 identity (moved from hw_amd.c in 0.4.0): CPUID vendor and brand string (Intel, AMD), and the hypervisor check
 * with the Hyper-V root-partition rule. iaiso_hw_cpu_info in core/hw_core.c dispatches here on x86.
 * SPDX-License-Identifier: Apache-2.0 */
#define _GNU_SOURCE 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "internal.h"

#if defined(__x86_64__) || defined(__i386__) || defined(_M_X64) || defined(_M_IX86)
#if defined(_MSC_VER)
#include <intrin.h>
static void cpuid(unsigned leaf, unsigned r[4]) { int x[4]; __cpuid(x, (int)leaf); for (int i = 0; i < 4; i++) r[i] = (unsigned)x[i]; }
#else
#include <cpuid.h>
static void cpuid(unsigned leaf, unsigned r[4]) { __cpuid(leaf, r[0], r[1], r[2], r[3]); }
#endif
#define HAVE_CPUID 1
#endif

int iaiso_x86_cpu_info(char vendor[16], char brand[64]) {
#if defined(HAVE_CPUID)
    unsigned r[4];
    cpuid(0, r);
    memcpy(vendor, &r[1], 4); memcpy(vendor + 4, &r[3], 4); memcpy(vendor + 8, &r[2], 4); vendor[12] = 0;
    cpuid(0x80000000u, r);
    if (r[0] >= 0x80000004u) {
        unsigned b[12];
        for (unsigned i = 0; i < 3; i++) cpuid(0x80000002u + i, &b[i * 4]);
        memcpy(brand, b, 48);
        brand[48] = 0;
        size_t s = 0, n = strlen(brand);           /* the brand string is padded with spaces */
        while (s < n && brand[s] == ' ') s++;
        memmove(brand, brand + s, n - s + 1);
        n = strlen(brand);
        while (n && brand[n - 1] == ' ') brand[--n] = 0;
    }
    return 0;
#else
    (void)vendor; (void)brand;
    return -1;
#endif
}

/* K8S-D02 (battle 3 round 6): is this a virtual machine? CPUID leaf 1 ECX bit 31 is the hypervisor-present bit and
 * leaf 0x40000000 carries the hypervisor's signature ("KVMKVMKVM", "Microsoft Hv", "VMwareVMware", "TCGTCGTCGTCG",
 * "XenVMMXenVMM"). A "measured" reading in a VM is the hypervisor's virtualised counter, so fleet records say so.
 *
 * Hyper-V root partition (PR #65 follow-up, first Threadripper 3970X run): a Windows host with Hyper-V, WSL2 or
 * VBS/Memory Integrity enabled runs *on* the hypervisor as the root partition, so it also sets the bit and reports
 * "Microsoft Hv". Only the root partition holds the CreatePartitions privilege (leaf 0x40000003 EBX bit 0, Hyper-V
 * TLFS "Partition Privilege Flags"); there the machine is the physical host, so it is bare metal, named "hyperv-root".
 *
 * Pure decision from CPUID values (testable anywhere): ecx1 = leaf 1 ECX, l0 = leaf 0x40000000 EAX..EDX,
 * l3_ebx = leaf 0x40000003 EBX (ignored unless l0[0] >= 0x40000003). Returns 1 virtualised, 0 bare metal. */
int iaiso_hw_hypervisor_from_cpuid(unsigned ecx1, const unsigned l0[4], unsigned l3_ebx, char name[16]) {
    snprintf(name, 16, "none");
    if (!(ecx1 & (1u << 31))) return 0;
    char sig[13];
    memcpy(sig, &l0[1], 4); memcpy(sig + 4, &l0[2], 4); memcpy(sig + 8, &l0[3], 4); sig[12] = 0;
    for (int i = 0; i < 12; i++) if ((unsigned char)sig[i] < 32 || (unsigned char)sig[i] > 126) sig[i] = 0;
    if (!strcmp(sig, "Microsoft Hv") && l0[0] >= 0x40000003u && (l3_ebx & 1u)) {
        snprintf(name, 16, "hyperv-root");
        return 0;
    }
    snprintf(name, 16, "%s", sig[0] ? sig : "unknown");
    return 1;
}

/* Returns 1 virtualised (name filled), 0 bare metal ("none", or "hyperv-root" on a Hyper-V host), -1 unknown. */
int iaiso_hw_hypervisor(char name[16]) {
    snprintf(name, 16, "none");
#if defined(HAVE_CPUID)
    unsigned r1[4], l0[4] = {0, 0, 0, 0}, l3[4] = {0, 0, 0, 0};
    cpuid(1, r1);
    if (r1[2] & (1u << 31)) {
        cpuid(0x40000000u, l0);
        if (l0[0] >= 0x40000003u && l0[0] < 0x40010000u) cpuid(0x40000003u, l3);
    }
    return iaiso_hw_hypervisor_from_cpuid(r1[2], l0, l3[1], name);
#else
    return -1;
#endif
}

