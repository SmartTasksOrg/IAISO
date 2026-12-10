/* Energy, GPU and thermal Layer 0 providers (battle 2, round 2; design design_notes/hw/R1_design.md):
 *   rapl     Linux powercap "<vendor>-rapl:N" package domains, energy_uj with wraparound at max_energy_range_uj
 *   nvml     NVIDIA Management Library loaded at run time (dlopen): nvmlDeviceGetTotalEnergyConsumption, mJ
 *   thermal  hottest hwmon temp*_input, metadata only (never work)
 *   combo    up to IAISO_HW_COMBO_MAX children merged into one snapshot (e.g. perf + rapl + nvml)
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

/* WIN-D03 (battle 3 round 2 review): the trust rule for vendor DLLs on Windows, portable so it is unit-tested on
 * every platform. Trusted: directly in the system directory, or anywhere under <system>\DriverStore\FileRepository\...
 * (where DCH display drivers keep nvml.dll). Both are writable only by administrators and TrustedInstaller.
 * Comparison is ASCII case-insensitive; '/' separators, '..' segments and UNC or device prefixes are refused. */
static int ieq_prefix(const char *s, const char *p) {
    for (; *p; s++, p++) {
        char a = *s, b = *p;
        if (a >= 'A' && a <= 'Z') a = (char)(a + 32);
        if (b >= 'A' && b <= 'Z') b = (char)(b + 32);
        if (a != b) return 0;
    }
    return 1;
}
int iaiso_win_path_trusted(const char *module_path, const char *system_dir) {
    if (!module_path || !system_dir || !system_dir[0] || strchr(module_path, '/') || strstr(module_path, "..")) return 0;
    if (!strncmp(module_path, "\\\\", 2)) return 0;   /* device (\\?\, \\.\) and UNC paths */
    size_t sl = strlen(system_dir);
    if (system_dir[sl - 1] == '\\') sl--;
    if (strlen(module_path) <= sl + 1 || !ieq_prefix(module_path, system_dir) || module_path[sl] != '\\') return 0;
    const char *rest = module_path + sl + 1;
    if (!strchr(rest, '\\')) return 1;                              /* directly in System32 */
    static const char store[] = "DriverStore\\FileRepository\\";
    return ieq_prefix(rest, store) && strlen(rest) > sizeof store - 1 && rest[sizeof store - 1] != '\\';
}

static void set_err(char *err, const char *fmt, const char *a, const char *b) {
    if (err) snprintf(err, IAISO_ERR_LEN, fmt, a ? a : "", b ? b : "");
}

static uint64_t mono_ns(void) { return iaiso_mono_ns(); }

#if defined(__linux__)

/* Reads one unsigned decimal from a sysfs file. 0 ok; -1 with errno set. */
static int read_u64(const char *path, uint64_t *v) {
    FILE *f = fopen(path, "r");
    if (!f) return -1;
    unsigned long long x = 0;
    int ok = iaiso_read_u64_fp(f, &x) == 0;   /* HW-D04: "-1" and junk are read failures, not 2^64-1 */
    fclose(f);
    if (!ok) { errno = EIO; return -1; }
    *v = (uint64_t)x;
    return 0;
}

static int is_default_root(const char *root) { return root == NULL || root[0] == 0 || strcmp(root, "/sys") == 0; }
static const char *root_or_sys(const char *root) { return is_default_root(root) ? "/sys" : root; }

/* ------------------------------------------------------------------ RAPL via powercap */

#define RAPL_MAX_DOMAINS 16
typedef struct {
    char path[RAPL_MAX_DOMAINS][1024];  /* .../energy_uj */
    uint64_t max_range[RAPL_MAX_DOMAINS], last[RAPL_MAX_DOMAINS];
    int n, primed;
    uint64_t total_uj;                  /* wrap-corrected sum since the provider opened */
} rapl_state;

/* Package-level zone names only: "<vendor>-rapl:<n>" with one colon. Sub-zones ("intel-rapl:0:0") are inside their
 * package; "intel-rapl-mmio:N" duplicates the package through MMIO; a "psys" zone covers the whole platform and
 * includes the packages. Counting any of them as well would double count. */
static int rapl_package_zone(const char *name) {
    const char *c = strchr(name, ':');
    if (!c || strchr(c + 1, ':') || c == name) return 0;
    size_t plen = (size_t)(c - name);
    if (plen < 5 || strncmp(c - 5, "-rapl", 5) != 0) return 0;
    for (const char *q = name; q < c - 5; q++) if (!((*q >= 'a' && *q <= 'z') || *q == '_')) return 0;
    if (!c[1]) return 0;
    for (const char *q = c + 1; *q; q++) if (*q < '0' || *q > '9') return 0;
    return 1;
}

static int rapl_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    rapl_state *st = (rapl_state *)p->state;
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
    s->ts_ns = mono_ns();
    for (int i = 0; i < st->n; i++) {
        uint64_t raw;
        if (read_u64(st->path[i], &raw)) return -1;
        if (st->primed) {
            uint64_t d;
            if (raw >= st->last[i]) d = raw - st->last[i];
            else if (st->max_range[i] && st->last[i] <= st->max_range[i]) d = (st->max_range[i] - st->last[i]) + raw;
            else return -1;   /* went backwards with no known range: refuse rather than guess */
            st->total_uj += d;
        }
        st->last[i] = raw;
    }
    st->primed = 1;
    s->energy_uj = st->total_uj;
    s->valid_mask = IAISO_HW_ENERGY | IAISO_HW_TIMER;
    return 0;
}

static void rapl_close(iaiso_hw_provider *p) { free(p->state); p->state = NULL; }

int iaiso_hw_rapl_provider(iaiso_hw_provider *p, const char *sysfs_root, char *err) {
    memset(p, 0, sizeof *p);
    char dir[512];
    snprintf(dir, sizeof dir, "%s/class/powercap", root_or_sys(sysfs_root));
    DIR *d = opendir(dir);
    if (!d) { set_err(err, "rapl: %.100s not present (no powercap driver)%s", dir, NULL); return -1; }
    rapl_state *st = (rapl_state *)calloc(1, sizeof *st);
    if (!st) { closedir(d); set_err(err, "rapl: out of memory%s%s", NULL, NULL); return -1; }
    struct dirent *e;
    int denied = 0;
    while ((e = readdir(d)) != NULL && st->n < RAPL_MAX_DOMAINS) {
        if (!rapl_package_zone(e->d_name)) continue;
        char zone[800], namef[1024];
        snprintf(zone, sizeof zone, "%s/%s", dir, e->d_name);
        snprintf(namef, sizeof namef, "%s/name", zone);
        FILE *nf = fopen(namef, "r");
        char zname[64] = "";
        if (nf) { if (!fgets(zname, sizeof zname, nf)) zname[0] = 0; fclose(nf); }
        if (!strncmp(zname, "psys", 4)) continue;
        char ep[1024], mp[1024];
        snprintf(ep, sizeof ep, "%s/energy_uj", zone);
        snprintf(mp, sizeof mp, "%s/max_energy_range_uj", zone);
        uint64_t v;
        if (read_u64(ep, &v)) { if (errno == EACCES || errno == EPERM) denied = 1; continue; }
        snprintf(st->path[st->n], sizeof st->path[0], "%s", ep);
        if (read_u64(mp, &st->max_range[st->n])) st->max_range[st->n] = 0;
        st->n++;
    }
    closedir(d);
    if (st->n == 0) {
        free(st);
        if (denied) set_err(err, "rapl: energy_uj is not readable by this user (root-only since the RAPL side-channel fixes); "
                                 "grant read access to a dedicated group, see docs/HARDWARE_KITS.md%s%s", NULL, NULL);
        else set_err(err, "rapl: no package-level RAPL zone under %.100s%s", dir, NULL);
        return -1;
    }
    p->name = "rapl";
    p->kind = is_default_root(sysfs_root) ? IAISO_HW_MEASURED : IAISO_HW_SIMULATED;
    p->work_mask = IAISO_HW_ENERGY;
    p->read = rapl_read;
    p->state = st;
    p->close = rapl_close;
    return 0;
}

#endif  /* Linux: RAPL */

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

/* ------------------------------------------------------------------ hwmon thermal (metadata) */

#if defined(__linux__)

int iaiso_hw_thermal_max(const char *sysfs_root, int32_t *temp_mc) {
    char dir[512];
    snprintf(dir, sizeof dir, "%s/class/hwmon", root_or_sys(sysfs_root));
    DIR *d = opendir(dir);
    if (!d) return -1;
    struct dirent *e;
    int found = 0;
    long best = 0;
    while ((e = readdir(d)) != NULL) {
        if (strncmp(e->d_name, "hwmon", 5) != 0) continue;
        char hd[800];
        snprintf(hd, sizeof hd, "%s/%s", dir, e->d_name);
        DIR *h = opendir(hd);
        if (!h) continue;
        struct dirent *f;
        while ((f = readdir(h)) != NULL) {
            size_t L = strlen(f->d_name);
            if (strncmp(f->d_name, "temp", 4) != 0 || L < 7 || strcmp(f->d_name + L - 6, "_input") != 0) continue;
            char fp[1100];
            snprintf(fp, sizeof fp, "%s/%s", hd, f->d_name);
            FILE *t = fopen(fp, "r");
            long v;
            if (!t) continue;
            /* HW-D06: strict like the counters (optional '-', digits, one newline); metadata only, never work */
            int neg = 0, ch = fgetc(t);
            if (ch == '-') neg = 1; else if (ch != EOF) ungetc(ch, t);
            unsigned long long u;
            int ok = iaiso_read_u64_fp(t, &u) == 0 && u < 1000000ULL;
            fclose(t);
            if (!ok) continue;
            v = neg ? -(long)u : (long)u;
            if (v > -273000 && v < 1000000 && (!found || v > best)) { best = v; found = 1; }
        }
        closedir(h);
    }
    closedir(d);
    if (!found) return -1;
    *temp_mc = (int32_t)best;
    return 0;
}

#else  /* not Linux: no powercap and no hwmon (Windows package energy comes from the EMI provider in hw_win.c) */
int iaiso_hw_rapl_provider(iaiso_hw_provider *p, const char *r, char *err) { (void)r; memset(p, 0, sizeof *p); set_err(err, "rapl: Linux only (on Windows use the emi provider)%s%s", NULL, NULL); return -1; }
int iaiso_hw_thermal_max(const char *r, int32_t *t) { (void)r; (void)t; return -1; }
#endif
#if !defined(__linux__) && !defined(_WIN32)
int iaiso_hw_nvml_provider(iaiso_hw_provider *p, const char *l, int i, char *err) { (void)l; (void)i; memset(p, 0, sizeof *p); set_err(err, "nvml: Linux and Windows only%s%s", NULL, NULL); return -1; }
#endif

/* ------------------------------------------------------------------ combo */

typedef struct {
    iaiso_hw_provider child[IAISO_HW_COMBO_MAX];
    int n;
    char name[160];
    char thermal_root[256];
    int thermal;
} combo_state;

static int combo_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    combo_state *st = (combo_state *)p->state;
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
    for (int i = 0; i < st->n; i++) {
        iaiso_hw_snapshot c;
        if (st->child[i].read(&st->child[i], &c) != 0) return -1;
        if (c.ts_ns > s->ts_ns) s->ts_ns = c.ts_ns;
        if ((c.valid_mask & IAISO_HW_CYCLES) && !(s->valid_mask & IAISO_HW_CYCLES)) { s->cycles = c.cycles; s->valid_mask |= IAISO_HW_CYCLES; }
        if ((c.valid_mask & IAISO_HW_INSTRUCTIONS) && !(s->valid_mask & IAISO_HW_INSTRUCTIONS)) { s->instructions = c.instructions; s->valid_mask |= IAISO_HW_INSTRUCTIONS; }
        if ((c.valid_mask & IAISO_HW_STALL_BACKEND) && !(s->valid_mask & IAISO_HW_STALL_BACKEND)) { s->stall_backend = c.stall_backend; s->valid_mask |= IAISO_HW_STALL_BACKEND; }
        if ((c.valid_mask & IAISO_HW_CONST_CYCLES) && !(s->valid_mask & IAISO_HW_CONST_CYCLES)) { s->const_cycles = c.const_cycles; s->valid_mask |= IAISO_HW_CONST_CYCLES; }
        if (c.valid_mask & IAISO_HW_MBM_BYTES) { s->mbm_bytes += c.mbm_bytes; s->valid_mask |= IAISO_HW_MBM_BYTES; }
        if (c.valid_mask & IAISO_HW_ENERGY) { s->energy_uj += c.energy_uj; s->valid_mask |= IAISO_HW_ENERGY; }
        if (c.valid_mask & IAISO_HW_TIMER) s->valid_mask |= IAISO_HW_TIMER;
    }
    if (st->thermal) {
        int32_t t;
        if (iaiso_hw_thermal_max(st->thermal_root[0] ? st->thermal_root : NULL, &t) == 0) { s->temp_mc = t; s->valid_mask |= IAISO_HW_TEMP; }
    }
    if (!s->ts_ns) s->ts_ns = mono_ns();
    return 0;
}

static void combo_close(iaiso_hw_provider *p) {
    combo_state *st = (combo_state *)p->state;
    if (st) {
        for (int i = 0; i < st->n; i++) if (st->child[i].close) st->child[i].close(&st->child[i]);
        free(st);
    }
    p->state = NULL;
}

int iaiso_hw_combo_provider(iaiso_hw_provider *p, iaiso_hw_provider *children, int n, const char *thermal_root, char *err) {
    memset(p, 0, sizeof *p);
    if (!children || n < 1 || n > IAISO_HW_COMBO_MAX) { set_err(err, "combo: needs 1 to 4 providers%s%s", NULL, NULL); return -1; }
    combo_state *st = (combo_state *)calloc(1, sizeof *st);
    if (!st) { set_err(err, "combo: out of memory%s%s", NULL, NULL); return -1; }
    st->n = n;
    size_t used = (size_t)snprintf(st->name, sizeof st->name, "combo(");
    uint8_t worst = IAISO_HW_MEASURED;
    for (int i = 0; i < n; i++) {
        st->child[i] = children[i];
        p->work_mask |= children[i].work_mask;
        if ((uint8_t)children[i].kind > worst) worst = (uint8_t)children[i].kind;   /* MEASURED=0 is the most trusted */
        if (used < sizeof st->name)
            used += (size_t)snprintf(st->name + used, sizeof st->name - used, "%s%s", i ? "+" : "", children[i].name ? children[i].name : "?");
    }
    if (used < sizeof st->name) snprintf(st->name + used, sizeof st->name - used, ")");
    if (thermal_root) { st->thermal = 1; snprintf(st->thermal_root, sizeof st->thermal_root, "%s", thermal_root); }
    p->name = st->name;
    p->kind = (iaiso_hw_kind)worst;
    p->read = combo_read;
    p->close = combo_close;
    p->state = st;
    return 0;
}
