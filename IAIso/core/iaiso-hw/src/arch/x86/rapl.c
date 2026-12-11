/* Intel and AMD package energy through Linux powercap RAPL zones (moved from hw_energy.c in 0.4.0, unchanged).
 * Original notes:
 *   rapl     Linux powercap "<vendor>-rapl:N" package domains, energy_uj with wraparound at max_energy_range_uj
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

#if defined(__linux__)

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

#if !defined(__linux__)  /* Windows package energy comes from the EMI provider (os/windows/emi.c) */
int iaiso_hw_rapl_provider(iaiso_hw_provider *p, const char *r, char *err) { (void)r; memset(p, 0, sizeof *p); set_err(err, "rapl: Linux only (on Windows use the emi provider)%s%s", NULL, NULL); return -1; }
#endif
