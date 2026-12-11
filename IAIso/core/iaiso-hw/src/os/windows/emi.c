/* Windows package energy through the Energy Meter Interface (moved from hw_win.c in 0.4.0).
 * Original notes:
 *   emi        Energy Meter Interface (GUID_DEVICE_ENERGY_METER, IOCTL_EMI_*): cumulative picowatt-hours per
 *              channel, converted to microjoules. Version 1 and 2 devices. Channels are chosen by name
 *              (default: names containing "PKG", so package and core channels are never double counted).
 * The EMI documentation does not state which callers may open the device. The provider therefore tries, and on
 * failure reports the Windows error (for example access denied) instead of guessing; nothing is ever fabricated.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stddef.h>   /* offsetof (MSVC does not get it from windows.h) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "internal.h"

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
    s->ts_ns = iaiso_mono_ns();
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
int iaiso_hw_emi_provider(iaiso_hw_provider *p, const char *channels, char *err) {
    (void)channels;
    memset(p, 0, sizeof *p);
    if (err) snprintf(err, IAISO_ERR_LEN, "emi: Windows only");
    return -1;
}

#endif
