/* AMD Radeon/Instinct energy through AMD SMI, and CPU identification (battle 3 round 4, decision GPU-D02).
 *   amdsmi   libamd_smi.so loaded at run time (dlopen): amdsmi_get_energy_count() per AMD GPU, accumulator times
 *            counter_resolution (microjoules). AMD documents it for bare-metal Linux only (not VM guests).
 *            Labelled MEASURED only when the library is root-owned and not writable by others, and not the test stub
 *            (marker symbol iaiso_fake_amdsmi); otherwise SIMULATED. Not validated on Radeon hardware yet.
 *   cpu info CPUID vendor and brand string on x86 (Intel, AMD), MIDR implementer on aarch64 Linux, for fleet records.
 * Windows Radeon (ADLX) is not built: see docs/WINDOWS.md. SPDX-License-Identifier: Apache-2.0 */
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

int iaiso_hw_cpu_info(char vendor[16], char brand[64]) {
    snprintf(vendor, 16, "unknown");
    snprintf(brand, 64, "unknown");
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
#elif defined(__aarch64__) && defined(__linux__)
    uint64_t v;
    __asm__ volatile("mrs %0, midr_el1" : "=r"(v));
    snprintf(vendor, 16, "arm-impl-0x%02x", (unsigned)((v >> 24) & 0xff));
    snprintf(brand, 64, "part-0x%03x", (unsigned)((v >> 4) & 0xfff));
    return 0;
#else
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

/* ------------------------------------------------------------------ AMD SMI (Linux) */

#if defined(__linux__)
#include <dlfcn.h>
#include <sys/stat.h>

#define AMDSMI_INIT_AMD_GPUS (1ULL << 1)
#define AMDSMI_PROCESSOR_TYPE_AMD_GPU 1
#define AMD_MAX_DEV 16

typedef int (*amd_init_fn)(uint64_t);
typedef int (*amd_shut_fn)(void);
typedef int (*amd_sockets_fn)(uint32_t *, void **);
typedef int (*amd_procs_fn)(void *, uint32_t *, void **);
typedef int (*amd_type_fn)(void *, int *);
typedef int (*amd_energy_fn)(void *, uint64_t *, float *, uint64_t *);

typedef struct {
    void *lib;
    amd_shut_fn shut;
    amd_energy_fn energy;
    void *dev[AMD_MAX_DEV];
    uint64_t last[AMD_MAX_DEV];
    double res_uj[AMD_MAX_DEV];
    double carry_uj;            /* fractional microjoules kept between reads */
    int ndev, primed;
    uint64_t total_uj;
} amd_state;

static void set_err(char *err, const char *msg, const char *arg) {
    if (err) snprintf(err, IAISO_ERR_LEN, msg, arg ? arg : "");
}

static int amd_trusted(void *fn_addr) {
    Dl_info info;
    struct stat st;
    if (!dladdr(fn_addr, &info) || !info.dli_fname || stat(info.dli_fname, &st) != 0) return 0;
    return st.st_uid == 0 && !(st.st_mode & (S_IWGRP | S_IWOTH));
}

static int amd_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    amd_state *st = (amd_state *)p->state;
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
    s->ts_ns = iaiso_mono_ns();
    double add = 0.0;
    uint64_t now[AMD_MAX_DEV];
    float rnow[AMD_MAX_DEV];
    /* read every GPU first and commit only when all succeeded, so a failed read loses no energy (verifier F07) */
    for (int i = 0; i < st->ndev; i++) {
        uint64_t ts = 0;
        rnow[i] = 0.0f;
        if (st->energy(st->dev[i], &now[i], &rnow[i], &ts) != 0) return -1;
        if (!(rnow[i] > 0.0f) || rnow[i] > 1e6f) return -1;  /* a resolution AMD SMI would not report */
        if (st->primed && now[i] < st->last[i]) return -1;  /* counter went backwards: fail, do not guess */
    }
    for (int i = 0; i < st->ndev; i++) {
        if (st->primed) add += (double)(now[i] - st->last[i]) * (double)rnow[i];
        st->last[i] = now[i];
        st->res_uj[i] = (double)rnow[i];
    }
    st->primed = 1;
    add += st->carry_uj;
    uint64_t whole = (uint64_t)add;
    st->carry_uj = add - (double)whole;
    st->total_uj += whole;
    s->energy_uj = st->total_uj;
    s->valid_mask = IAISO_HW_ENERGY | IAISO_HW_TIMER;
    return 0;
}

static void amd_close(iaiso_hw_provider *p) {
    amd_state *st = (amd_state *)p->state;
    if (st) {
        if (st->shut) st->shut();
        if (st->lib) dlclose(st->lib);
        free(st);
    }
    p->state = NULL;
}

int iaiso_hw_amdsmi_provider(iaiso_hw_provider *p, const char *lib_path, int device_index, char *err) {
    memset(p, 0, sizeof *p);
    const char *path = lib_path && lib_path[0] ? lib_path : getenv("IAISO_AMDSMI_LIB");
    if (!path || !path[0]) path = "libamd_smi.so";
    void *lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!lib) { set_err(err, "amdsmi: cannot load %.100s (no ROCm / AMD SMI installed?)", path); return -1; }
    amd_init_fn init; amd_shut_fn shut; amd_sockets_fn sockets; amd_procs_fn procs; amd_type_fn type; amd_energy_fn energy;
    *(void **)(&init) = dlsym(lib, "amdsmi_init");
    *(void **)(&shut) = dlsym(lib, "amdsmi_shut_down");
    *(void **)(&sockets) = dlsym(lib, "amdsmi_get_socket_handles");
    *(void **)(&procs) = dlsym(lib, "amdsmi_get_processor_handles");
    *(void **)(&type) = dlsym(lib, "amdsmi_get_processor_type");
    *(void **)(&energy) = dlsym(lib, "amdsmi_get_energy_count");
    if (!init || !shut || !sockets || !procs || !type || !energy) {
        dlclose(lib); set_err(err, "amdsmi: %.80s lacks a required symbol (old AMD SMI?)", path); return -1;
    }
    int fake = dlsym(lib, "iaiso_fake_amdsmi") != NULL || !amd_trusted(*(void **)(&energy));
    if (init(AMDSMI_INIT_AMD_GPUS) != 0) { dlclose(lib); set_err(err, "amdsmi: amdsmi_init failed%s", NULL); return -1; }
    amd_state *st = (amd_state *)calloc(1, sizeof *st);
    if (!st) { shut(); dlclose(lib); set_err(err, "amdsmi: out of memory%s", NULL); return -1; }
    st->lib = lib; st->shut = shut; st->energy = energy;
    p->state = st;
    p->close = amd_close;
    void *sock[16];
    uint32_t ns = 16;
    if (sockets(&ns, sock) != 0) { amd_close(p); set_err(err, "amdsmi: cannot list sockets%s", NULL); return -1; }
    if (ns > 16) ns = 16;
    int seen = 0;
    for (uint32_t s = 0; s < ns; s++) {
        void *h[AMD_MAX_DEV];
        uint32_t np = AMD_MAX_DEV;
        if (procs(sock[s], &np, h) != 0) continue;
        if (np > AMD_MAX_DEV) np = AMD_MAX_DEV;
        for (uint32_t k = 0; k < np && st->ndev < AMD_MAX_DEV; k++) {
            int t = -1;
            if (type(h[k], &t) != 0 || t != AMDSMI_PROCESSOR_TYPE_AMD_GPU) continue;
            if (device_index >= 0 && seen++ != device_index) continue;
            uint64_t acc; float res; uint64_t ts;
            if (energy(h[k], &acc, &res, &ts) != 0) {
                amd_close(p); memset(p, 0, sizeof *p);
                set_err(err, "amdsmi: a GPU does not report an energy counter (VM guest or unsupported board)%s", NULL);
                return -1;
            }
            st->dev[st->ndev++] = h[k];
        }
    }
    if (!st->ndev) {
        amd_close(p); memset(p, 0, sizeof *p);
        set_err(err, device_index >= 0 ? "amdsmi: GPU index out of range%s" : "amdsmi: no AMD GPU visible%s", NULL);
        return -1;
    }
    p->name = "amdsmi";
    p->kind = fake ? IAISO_HW_SIMULATED : IAISO_HW_MEASURED;
    p->work_mask = IAISO_HW_ENERGY;
    p->read = amd_read;
    return 0;
}

#else  /* not Linux */
int iaiso_hw_amdsmi_provider(iaiso_hw_provider *p, const char *lib_path, int device_index, char *err) {
    (void)lib_path; (void)device_index;
    memset(p, 0, sizeof *p);
    if (err) snprintf(err, IAISO_ERR_LEN, "amdsmi: Linux only (Windows Radeon through ADLX is not built yet)");
    return -1;
}
#endif
