/* Energy Meter Interface buffer parsing, portable so Linux tests run it on synthetic buffers (moved from hw_win.c in
 * 0.4.0, unchanged).
 * Original notes:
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
/* EMI_V2_CHANNELS_OFF, EMI_V1_NAME_SIZE_OFF, EMI_CH_NAME_OFF: internal.h (shared with the asserts in emi.c) */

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

