/* Trust rule for vendor DLLs on Windows (moved from hw_energy.c in 0.4.0, unchanged); portable, so every platform
 * runs its tests.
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

