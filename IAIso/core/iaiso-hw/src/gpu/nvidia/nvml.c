/* NVIDIA GPU energy through NVML, loaded at run time (moved from hw_energy.c in 0.4.0, unchanged).
 * Original notes:
 *   nvml     NVIDIA Management Library loaded at run time (dlopen): nvmlDeviceGetTotalEnergyConsumption, mJ
 * Honesty rules (R1 honest-labels-fixtures): a non-default sysfs root, or an NVML library that exports the marker
 * symbol iaiso_fake_nvml, labels the provider SIMULATED. Any read failure is returned, never papered over: the
 * governor counts it and locks Layer 0 after PROVIDER_LOSS_LIMIT consecutive failures.
 * SPDX-License-Identifier: Apache-2.0 */
#define _GNU_SOURCE 1   /* dladdr() and Dl_info on glibc */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "internal.h"

#if defined(__linux__)
#include <dirent.h>
#include <dlfcn.h>
#include <sys/stat.h>
#include <time.h>
#elif defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

#include "hw_util.h"

/* ------------------------------------------------------------------ NVML (dlopen on Linux, LoadLibraryEx on Windows) */

#if defined(__linux__) || defined(_WIN32)

typedef int (*nvml_init_fn)(void);
typedef int (*nvml_count_fn)(unsigned int *);
typedef int (*nvml_handle_fn)(unsigned int, void **);
typedef int (*nvml_energy_fn)(void *, unsigned long long *);

#define NVML_MAX_DEV 16
typedef struct {
    void *lib;
    nvml_init_fn shutdown;
    nvml_energy_fn energy;
    void *dev[NVML_MAX_DEV];
    unsigned long long last[NVML_MAX_DEV];
    int ndev, primed;
    uint64_t total_uj;
} nvml_state;

#if defined(_WIN32)
/* WIN-D01: nvml.dll is loaded from System32 only (LOAD_LIBRARY_SEARCH_SYSTEM32), so the DLL search order cannot be
 * hijacked from the current or application directory. An explicit path (IAISO_NVML_LIB) must be absolute. */
#define NVML_DEFAULT_LIB "nvml.dll (System32)"
static void *lib_open(const char *path) {
    if (!path) return (void *)LoadLibraryExW(L"nvml.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    return (void *)LoadLibraryExA(path, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
}
static void lib_close(void *lib) { FreeLibrary((HMODULE)lib); }
static void *sym(void *lib, const char *name) {
    FARPROC f = GetProcAddress((HMODULE)lib, name);
    void *v;
    memcpy(&v, &f, sizeof v);
    return v;
}
/* HW-D01 on Windows: MEASURED only when the module that exports the energy symbol lives in a directory that only
 * administrators and TrustedInstaller can write (iaiso_win_path_trusted). Anywhere else the readings are SIMULATED. */
static int library_trusted(void *fn_addr) {
    HMODULE m = NULL;
    WCHAR mod[MAX_PATH], sys[MAX_PATH];
    char m8[3 * MAX_PATH], s8[3 * MAX_PATH];
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            (LPCWSTR)fn_addr, &m)) return 0;
    DWORD ml = GetModuleFileNameW(m, mod, MAX_PATH), sl = GetSystemDirectoryW(sys, MAX_PATH);
    if (!ml || ml >= MAX_PATH || !sl || sl >= MAX_PATH) return 0;
    if (!WideCharToMultiByte(CP_UTF8, 0, mod, -1, m8, (int)sizeof m8, NULL, NULL) ||
        !WideCharToMultiByte(CP_UTF8, 0, sys, -1, s8, (int)sizeof s8, NULL, NULL)) return 0;
    return iaiso_win_path_trusted(m8, s8);
}
#else
#define NVML_DEFAULT_LIB "libnvidia-ml.so.1"
static void *lib_open(const char *path) { return dlopen(path ? path : NVML_DEFAULT_LIB, RTLD_NOW | RTLD_LOCAL); }
static void lib_close(void *lib) { dlclose(lib); }
static void *sym(void *lib, const char *name) { return dlsym(lib, name); }

/* HW-D01: a library that a non-root user could have written is not evidence of a measurement. The NVML provider is
 * labelled MEASURED only when the file the energy symbol came from is root-owned and not group- or world-writable. */
static int library_trusted(void *fn_addr) {
    Dl_info info;
    struct stat st;
    if (!dladdr(fn_addr, &info) || !info.dli_fname || stat(info.dli_fname, &st) != 0) return 0;
    return st.st_uid == 0 && !(st.st_mode & (S_IWGRP | S_IWOTH));
}
#endif

static int nvml_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    nvml_state *st = (nvml_state *)p->state;
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
    s->ts_ns = mono_ns();
    for (int i = 0; i < st->ndev; i++) {
        unsigned long long mj = 0;
        if (st->energy(st->dev[i], &mj) != 0) return -1;
        if (st->primed) {
            if (mj < st->last[i]) return -1;   /* counter went backwards (driver reload): fail, do not guess */
            st->total_uj += (uint64_t)(mj - st->last[i]) * 1000ULL;
        }
        st->last[i] = mj;
    }
    st->primed = 1;
    s->energy_uj = st->total_uj;
    s->valid_mask = IAISO_HW_ENERGY | IAISO_HW_TIMER;
    return 0;
}

static void nvml_close(iaiso_hw_provider *p) {
    nvml_state *st = (nvml_state *)p->state;
    if (st) {
        if (st->shutdown) st->shutdown();
        if (st->lib) lib_close(st->lib);
        free(st);
    }
    p->state = NULL;
}

int iaiso_hw_nvml_provider(iaiso_hw_provider *p, const char *lib_path, int device_index, char *err) {
    memset(p, 0, sizeof *p);
    const char *path = lib_path && lib_path[0] ? lib_path : getenv("IAISO_NVML_LIB");
    if (path && !path[0]) path = NULL;
    void *lib = lib_open(path);
    if (!lib) { set_err(err, "nvml: cannot load %.100s (no NVIDIA driver?)%s", path ? path : NVML_DEFAULT_LIB, NULL); return -1; }
    if (!path) path = NVML_DEFAULT_LIB;
    nvml_init_fn init, shutdown;
    nvml_count_fn count;
    nvml_handle_fn handle;
    nvml_energy_fn energy;
    /* POSIX: function pointers from dlsym are obtained through a void* object pointer */
    *(void **)(&init) = sym(lib, "nvmlInit_v2");
    *(void **)(&shutdown) = sym(lib, "nvmlShutdown");
    *(void **)(&count) = sym(lib, "nvmlDeviceGetCount_v2");
    *(void **)(&handle) = sym(lib, "nvmlDeviceGetHandleByIndex_v2");
    *(void **)(&energy) = sym(lib, "nvmlDeviceGetTotalEnergyConsumption");
    if (!init || !shutdown || !count || !handle || !energy) {
        lib_close(lib); set_err(err, "nvml: %.80s lacks a required symbol (old driver?)%s", path, NULL); return -1;
    }
    int fake = sym(lib, "iaiso_fake_nvml") != NULL || !library_trusted(*(void **)(&energy));
    if (init() != 0) { lib_close(lib); set_err(err, "nvml: nvmlInit_v2 failed%s%s", NULL, NULL); return -1; }
    nvml_state *st = (nvml_state *)calloc(1, sizeof *st);
    if (!st) { shutdown(); lib_close(lib); set_err(err, "nvml: out of memory%s%s", NULL, NULL); return -1; }
    st->lib = lib; st->shutdown = shutdown; st->energy = energy;
    unsigned int n = 0;
    if (count(&n) != 0 || n == 0) { shutdown(); lib_close(lib); free(st); set_err(err, "nvml: no GPU visible%s%s", NULL, NULL); return -1; }
    unsigned int first = 0, last = n;
    if (device_index >= 0) {
        if ((unsigned int)device_index >= n) { shutdown(); lib_close(lib); free(st); set_err(err, "nvml: device index out of range%s%s", NULL, NULL); return -1; }
        first = (unsigned int)device_index; last = first + 1;
    }
    for (unsigned int i = first; i < last && st->ndev < NVML_MAX_DEV; i++) {
        unsigned long long probe;
        if (handle(i, &st->dev[st->ndev]) != 0 || energy(st->dev[st->ndev], &probe) != 0) {
            shutdown(); lib_close(lib); free(st);
            set_err(err, "nvml: a GPU does not report total energy (needs Volta or later)%s%s", NULL, NULL);
            return -1;
        }
        st->ndev++;
    }
    p->name = "nvml";
    p->kind = fake ? IAISO_HW_SIMULATED : IAISO_HW_MEASURED;
    p->work_mask = IAISO_HW_ENERGY;
    p->read = nvml_read;
    p->close = nvml_close;
    p->state = st;
    return 0;
}

#endif  /* Linux or Windows: NVML */

#if !defined(__linux__) && !defined(_WIN32)
int iaiso_hw_nvml_provider(iaiso_hw_provider *p, const char *l, int i, char *err) { (void)l; (void)i; memset(p, 0, sizeof *p); set_err(err, "nvml: Linux and Windows only%s%s", NULL, NULL); return -1; }
#endif
