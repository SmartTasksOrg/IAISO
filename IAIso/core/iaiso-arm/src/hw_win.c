/* Windows Layer 0 providers (battle 3, round 2; design design_notes/b3/R1_design.md, decision WIN-D01):
 *   wincycles  QueryProcessCycleTime: CPU clock cycles charged to every thread of this process (user + kernel).
 *              A work counter (IAISO_HW_CYCLES). It is not an instruction count and has no stall counter.
 *   emi        Energy Meter Interface (GUID_DEVICE_ENERGY_METER, IOCTL_EMI_*): cumulative picowatt-hours per
 *              channel, converted to microjoules. Version 1 and 2 devices. Channels are chosen by name
 *              (default: names containing "PKG", so package and core channels are never double counted).
 *   qpc timer  lives in hw.c (QueryPerformanceCounter).
 * The EMI documentation does not state which callers may open the device. The provider therefore tries, and on
 * failure reports the Windows error (for example access denied) instead of guessing; nothing is ever fabricated.
 * The EMI buffer parser below is portable C so the Linux test suite can exercise it with synthetic buffers.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stddef.h>   /* offsetof (MSVC does not get it from windows.h) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "internal.h"

/* ------------------------------------------------------------------ portable EMI buffer parsing */

/* Layout (emi.h): EMI_METADATA_V2 = OEM[16] WCHAR, Model[16] WCHAR, USHORT revision, USHORT channel count, then
 * channels; EMI_CHANNEL_V2 = 4-byte unit enum, USHORT name size in bytes (with NUL), name. Channels are packed back
 * to back (EMI_CHANNEL_V2_NEXT_CHANNEL), so fields may be unaligned: every read goes through memcpy. */
#define EMI_V2_CHANNELS_OFF 68u
#define EMI_V1_NAME_SIZE_OFF 70u   /* unit(4) OEM(32) Model(32) revision(2) */
#define EMI_CH_NAME_OFF 6u

static uint16_t rd16(const uint8_t *p) { uint16_t v; memcpy(&v, p, 2); return v; }
static uint32_t rd32(const uint8_t *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static uint64_t rd64(const uint8_t *p) { uint64_t v; memcpy(&v, p, 8); return v; }

/* UTF-16LE name to ASCII ('?' for anything else), always NUL-terminated. */
static void name_ascii(const uint8_t *w, size_t bytes, char *out, size_t out_len) {
    size_t n = 0;
    for (size_t i = 0; i + 1 < bytes && n + 1 < out_len; i += 2) {
        uint16_t c = (uint16_t)(w[i] | (w[i + 1] << 8));
        if (!c) break;
        out[n++] = (c >= 32 && c < 127) ? (char)c : '?';
    }
    out[n] = 0;
}

static int ci_contains(const char *hay, const char *needle) {
    size_t hn = strlen(hay), nn = strlen(needle);
    if (!nn) return 1;
    for (size_t i = 0; i + nn <= hn; i++) {
        size_t j = 0;
        while (j < nn) {
            char a = hay[i + j], b = needle[j];
            if (a >= 'a' && a <= 'z') a = (char)(a - 32);
            if (b >= 'a' && b <= 'z') b = (char)(b - 32);
            if (a != b) break;
            j++;
        }
        if (j == nn) return 1;
    }
    return 0;
}

/* filter: NULL or "" = names containing "PKG" (not "Package": Intel names every channel RAPL_Package0_*); "*" = every channel; otherwise substrings
 * (case-insensitive) separated by ',' or '+' ('+' inside a combo list, whose own separator is ','), and a channel
 * is selected when it contains any of them. No strtok: callers (capi's combo list) may be in their own strtok
 * walk (verifier F06). */
static int channel_selected(const char *name, const char *filter) {
    if (!filter || !filter[0]) return ci_contains(name, "PKG");
    if (!strcmp(filter, "*")) return 1;
    const char *p = filter;
    while (*p) {
        size_t n = strcspn(p, ",+");
        if (n > 0 && n < 64) {
            char tok[64];
            memcpy(tok, p, n);
            tok[n] = 0;
            if (ci_contains(name, tok)) return 1;
        }
        p += n;
        if (*p) p++;
    }
    return 0;
}

int iaiso_emi_parse_metadata(const uint8_t *meta, size_t len, int version, const char *filter, iaiso_emi_layout *out,
                             char err[IAISO_ERR_LEN]) {
    memset(out, 0, sizeof *out);
    out->version = version;
    if (version == 1) {
        if (len < EMI_V1_NAME_SIZE_OFF + 2) { snprintf(err, IAISO_ERR_LEN, "emi: v1 metadata too short (%zu bytes)", len); return -1; }
        if (rd32(meta) != 0) { snprintf(err, IAISO_ERR_LEN, "emi: unknown measurement unit %u", rd32(meta)); return -1; }
        uint16_t ns = rd16(meta + EMI_V1_NAME_SIZE_OFF);
        if ((size_t)EMI_V1_NAME_SIZE_OFF + 2 + ns > len) { snprintf(err, IAISO_ERR_LEN, "emi: v1 name runs past the buffer"); return -1; }
        out->channel_count = 1;
        name_ascii(meta + EMI_V1_NAME_SIZE_OFF + 2, ns, out->name[0], sizeof out->name[0]);
        /* a v1 device is one meter, held to the same rule as v2 channels (verifier F08): by default only a package
         * meter is used, so a DRAM or board meter is never added to package energy */
        out->selected[0] = (unsigned char)channel_selected(out->name[0], filter);
        out->n_selected = out->selected[0];
    } else if (version == 2) {
        if (len < EMI_V2_CHANNELS_OFF) { snprintf(err, IAISO_ERR_LEN, "emi: v2 metadata too short (%zu bytes)", len); return -1; }
        uint16_t cc = rd16(meta + 66);
        if (cc == 0 || cc > IAISO_EMI_MAX_CHANNELS) { snprintf(err, IAISO_ERR_LEN, "emi: channel count %u out of range", cc); return -1; }
        size_t off = EMI_V2_CHANNELS_OFF;
        for (uint16_t i = 0; i < cc; i++) {
            if (off + EMI_CH_NAME_OFF > len) { snprintf(err, IAISO_ERR_LEN, "emi: channel %u header runs past the buffer", i); return -1; }
            if (rd32(meta + off) != 0) { snprintf(err, IAISO_ERR_LEN, "emi: channel %u has an unknown unit", i); return -1; }
            uint16_t ns = rd16(meta + off + 4);
            if (off + EMI_CH_NAME_OFF + ns > len) { snprintf(err, IAISO_ERR_LEN, "emi: channel %u name runs past the buffer", i); return -1; }
            name_ascii(meta + off + EMI_CH_NAME_OFF, ns, out->name[i], sizeof out->name[i]);
            out->selected[i] = (unsigned char)channel_selected(out->name[i], filter);
            out->n_selected += out->selected[i];
            off += EMI_CH_NAME_OFF + ns;
        }
        out->channel_count = cc;
    } else {
        snprintf(err, IAISO_ERR_LEN, "emi: unsupported interface version %d", version);
        return -1;
    }
    if (!out->n_selected) { snprintf(err, IAISO_ERR_LEN, "emi: no channel matches '%.60s'", filter && filter[0] ? filter : "PKG"); return -1; }
    return 0;
}

int iaiso_emi_sum_measurement(const iaiso_emi_layout *l, const uint8_t *data, size_t len, uint64_t *pwh, uint64_t *time_100ns) {
    size_t need = (size_t)l->channel_count * 16u;
    if (len < need) return -1;
    uint64_t sum = 0, t = 0;
    for (int i = 0; i < l->channel_count; i++) {
        if (!l->selected[i]) continue;
        uint64_t e = rd64(data + (size_t)i * 16u), ts = rd64(data + (size_t)i * 16u + 8u);
        if (sum + e < sum) return -1;   /* cannot happen for real meters (2^64 pWh); refuse rather than wrap */
        sum += e;
        if (ts > t) t = ts;
    }
    *pwh = sum;
    if (time_100ns) *time_100ns = t;
    return 0;
}

/* 1 pWh = 3.6e-9 J = 0.0036 uJ = 9/2500 uJ. Split to stay exact and overflow-free; remainders are carried by the caller. */
uint64_t iaiso_emi_pwh_to_uj(uint64_t pwh) { return (pwh / 2500u) * 9u + ((pwh % 2500u) * 9u) / 2500u; }

/* ------------------------------------------------------------------ Windows implementation */

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <initguid.h>
#include <setupapi.h>
#include <winioctl.h>
#include <emi.h>

/* the portable parser above must agree with the SDK header */
typedef char emi_v2_channels_off_check[(offsetof(EMI_METADATA_V2, Channels) == EMI_V2_CHANNELS_OFF) ? 1 : -1];
typedef char emi_ch_name_off_check[(offsetof(EMI_CHANNEL_V2, ChannelName) == EMI_CH_NAME_OFF) ? 1 : -1];
typedef char emi_v1_name_off_check[(offsetof(EMI_METADATA_V1, MeteredHardwareNameSize) == EMI_V1_NAME_SIZE_OFF) ? 1 : -1];
typedef char emi_data_size_check[(sizeof(EMI_CHANNEL_MEASUREMENT_DATA) == 16) ? 1 : -1];

static uint64_t qpc_ns(void) {
    static LARGE_INTEGER f;
    LARGE_INTEGER c;
    if (!f.QuadPart) QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&c);
    return (uint64_t)(c.QuadPart / f.QuadPart) * 1000000000ULL + (uint64_t)(c.QuadPart % f.QuadPart) * 1000000000ULL / (uint64_t)f.QuadPart;
}

/* ---------------------------------------------------------------- wincycles */

static int wincycles_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
    ULONG64 cyc = 0;
    if (!QueryProcessCycleTime(GetCurrentProcess(), &cyc)) return -1;
    s->ts_ns = qpc_ns();
    s->cycles = (uint64_t)cyc;
    s->valid_mask = IAISO_HW_CYCLES | IAISO_HW_TIMER;
    return 0;
}

int iaiso_hw_wincycles_provider(iaiso_hw_provider *p, char *err) {
    memset(p, 0, sizeof *p);
    ULONG64 cyc;
    if (!QueryProcessCycleTime(GetCurrentProcess(), &cyc)) {
        if (err) snprintf(err, IAISO_ERR_LEN, "wincycles: QueryProcessCycleTime failed (error %lu)", (unsigned long)GetLastError());
        return -1;
    }
    p->name = "wincycles";
    p->kind = IAISO_HW_MEASURED;
    p->work_mask = IAISO_HW_CYCLES;
    p->read = wincycles_read;
    return 0;
}

/* ---------------------------------------------------------------- EMI */

#define EMI_MAX_DEV 8
typedef struct {
    HANDLE dev[EMI_MAX_DEV];
    iaiso_emi_layout layout[EMI_MAX_DEV];
    uint64_t last_pwh[EMI_MAX_DEV];
    int n, primed;
    uint64_t total_pwh;    /* exact accumulation in the device unit; converted once per read */
    char name[96];
} emi_state;

static int ioctl_buf(HANDLE h, DWORD code, void *out, DWORD out_len, DWORD *got) {
    *got = 0;
    return DeviceIoControl(h, code, NULL, 0, out, out_len, got, NULL) ? 0 : -1;
}

static int emi_read(iaiso_hw_provider *p, iaiso_hw_snapshot *s) {
    emi_state *st = (emi_state *)p->state;
    memset(s, 0, sizeof *s);
    s->kind = (uint8_t)p->kind;
    for (int i = 0; i < st->n; i++) {
        uint8_t buf[IAISO_EMI_MAX_CHANNELS * 16];
        DWORD got;
        DWORD want = (DWORD)st->layout[i].channel_count * 16u;
        uint64_t pwh;
        if (ioctl_buf(st->dev[i], IOCTL_EMI_GET_MEASUREMENT, buf, want, &got) || got < want) return -1;
        if (iaiso_emi_sum_measurement(&st->layout[i], buf, got, &pwh, NULL)) return -1;
        if (st->primed) {
            if (pwh < st->last_pwh[i]) return -1;   /* counter went backwards: fail closed, never guess */
            st->total_pwh += pwh - st->last_pwh[i];
        }
        st->last_pwh[i] = pwh;
    }
    st->primed = 1;
    s->ts_ns = qpc_ns();
    s->energy_uj = iaiso_emi_pwh_to_uj(st->total_pwh);
    s->valid_mask = IAISO_HW_ENERGY | IAISO_HW_TIMER;
    return 0;
}

static void emi_close(iaiso_hw_provider *p) {
    emi_state *st = (emi_state *)p->state;
    if (st) {
        for (int i = 0; i < st->n; i++) CloseHandle(st->dev[i]);
        free(st);
    }
    p->state = NULL;
}

int iaiso_hw_emi_provider(iaiso_hw_provider *p, const char *channels, char *err) {
    char e[IAISO_ERR_LEN] = "emi: no energy meter device present";
    memset(p, 0, sizeof *p);
    emi_state *st = (emi_state *)calloc(1, sizeof *st);
    if (!st) { if (err) snprintf(err, IAISO_ERR_LEN, "emi: out of memory"); return -1; }
    HDEVINFO set = SetupDiGetClassDevsW(&GUID_DEVICE_ENERGY_METER, NULL, NULL, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    if (set == INVALID_HANDLE_VALUE) { free(st); if (err) snprintf(err, IAISO_ERR_LEN, "emi: SetupDiGetClassDevs failed (error %lu)", (unsigned long)GetLastError()); return -1; }
    SP_DEVICE_INTERFACE_DATA ifd;
    ifd.cbSize = sizeof ifd;
    int denied = 0;
    for (DWORD idx = 0; st->n < EMI_MAX_DEV && SetupDiEnumDeviceInterfaces(set, NULL, &GUID_DEVICE_ENERGY_METER, idx, &ifd); idx++) {
        DWORD need = 0;
        SetupDiGetDeviceInterfaceDetailW(set, &ifd, NULL, 0, &need, NULL);
        if (!need) continue;
        SP_DEVICE_INTERFACE_DETAIL_DATA_W *d = (SP_DEVICE_INTERFACE_DETAIL_DATA_W *)calloc(1, need);
        if (!d) continue;
        d->cbSize = sizeof(SP_DEVICE_INTERFACE_DETAIL_DATA_W);
        if (!SetupDiGetDeviceInterfaceDetailW(set, &ifd, d, need, NULL, NULL)) { free(d); continue; }
        HANDLE h = CreateFileW(d->DevicePath, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
        free(d);
        if (h == INVALID_HANDLE_VALUE) {
            DWORD ge = GetLastError();
            if (ge == ERROR_ACCESS_DENIED) denied = 1;
            snprintf(e, sizeof e, "emi: cannot open the energy meter (error %lu%s)", (unsigned long)ge,
                     ge == ERROR_ACCESS_DENIED ? ", access denied: try an elevated prompt and record the result" : "");
            continue;
        }
        EMI_VERSION ver = {0};
        EMI_METADATA_SIZE msz = {0};
        DWORD got;
        if (ioctl_buf(h, IOCTL_EMI_GET_VERSION, &ver, sizeof ver, &got) ||
            ioctl_buf(h, IOCTL_EMI_GET_METADATA_SIZE, &msz, sizeof msz, &got) || msz.MetadataSize == 0 || msz.MetadataSize > 65536) {
            snprintf(e, sizeof e, "emi: version or metadata size query failed (error %lu)", (unsigned long)GetLastError());
            CloseHandle(h);
            continue;
        }
        uint8_t *meta = (uint8_t *)malloc(msz.MetadataSize);
        if (!meta) { CloseHandle(h); continue; }
        if (ioctl_buf(h, IOCTL_EMI_GET_METADATA, meta, msz.MetadataSize, &got) ||
            iaiso_emi_parse_metadata(meta, got, ver.EmiVersion, channels, &st->layout[st->n], e)) {
            free(meta);
            CloseHandle(h);
            continue;
        }
        free(meta);
        st->dev[st->n++] = h;
    }
    SetupDiDestroyDeviceInfoList(set);
    if (!st->n) {
        free(st);
        if (err) snprintf(err, IAISO_ERR_LEN, "%s", e);
        (void)denied;
        return -1;
    }
    snprintf(st->name, sizeof st->name, "emi(v%d,%d channel%s)", st->layout[0].version, st->layout[0].n_selected,
             st->layout[0].n_selected == 1 ? "" : "s");
    p->name = st->name;
    p->kind = IAISO_HW_MEASURED;
    p->work_mask = IAISO_HW_ENERGY;
    p->read = emi_read;
    p->close = emi_close;
    p->state = st;
    iaiso_hw_snapshot prime;
    if (emi_read(p, &prime) != 0) {   /* prime and prove one measurement works before claiming the provider */
        emi_close(p);
        memset(p, 0, sizeof *p);
        if (err) snprintf(err, IAISO_ERR_LEN, "emi: measurement IOCTL failed (error %lu)", (unsigned long)GetLastError());
        return -1;
    }
    return 0;
}

#else  /* not Windows */

int iaiso_hw_wincycles_provider(iaiso_hw_provider *p, char *err) {
    memset(p, 0, sizeof *p);
    if (err) snprintf(err, IAISO_ERR_LEN, "wincycles: Windows only");
    return -1;
}
int iaiso_hw_emi_provider(iaiso_hw_provider *p, const char *channels, char *err) {
    (void)channels;
    memset(p, 0, sizeof *p);
    if (err) snprintf(err, IAISO_ERR_LEN, "emi: Windows only");
    return -1;
}

#endif
