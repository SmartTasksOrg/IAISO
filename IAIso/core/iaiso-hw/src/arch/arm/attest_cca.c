/* Attestation binding (design R1 section 5): the governor's configuration is bound into a CCA realm token's
 * challenge. iaiso-hw never fabricates a token: without a TSM provider the call fails.
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "iaiso_hw.h"

#if defined(__linux__)
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

void iaiso_attest_challenge(const char *canonical_config, size_t clen, const uint8_t *nonce, size_t nlen,
                            uint8_t challenge[64]) {
    iaiso_sha256(canonical_config, clen, challenge);
    iaiso_sha256(nonce, nlen, challenge + 32);
}

int iaiso_config_canonical(const iaiso_config *c, const char *profile_id, char *out, size_t out_len) {
    int n = snprintf(out, out_len,
        /* wire format: the "iaiso-arm/config/1" prefix is bound into realm-token challenges, so it keeps the 0.3.x name */
        "iaiso-arm/config/1;profile=%s;esc=%.17g;rel=%.17g;dstep=%.17g;dsec=%.17g;tok=%.17g;tool=%.17g;depth=%.17g;"
        "lock=%d;empty=%d;maxtok=%llu;maxtool=%llu;maxsteps=%llu;budget=%.17g;unpriced=%s%.17g;models=%d",
        profile_id ? profile_id : "", c->escalation_threshold, c->release_threshold, c->dissipation_per_step,
        c->dissipation_per_second, c->token_coefficient, c->tool_coefficient, c->depth_coefficient,
        c->post_release_lock, c->empty_step_dissipation, (unsigned long long)c->max_total_tokens,
        (unsigned long long)c->max_total_tool_calls, (unsigned long long)c->max_total_steps, c->budget_usd,
        c->unpriced_is_set ? "" : "max:", c->unpriced_is_set ? c->unpriced_usd_per_million : 0.0, c->n_models);
    if (n < 0 || (size_t)n >= out_len) return -1;
    for (int i = 0; i < c->n_models; i++) {
        int k = snprintf(out + n, out_len - (size_t)n, ";m:%s=%.17g", c->models[i].name, c->models[i].usd_per_million);
        if (k < 0 || (size_t)(n + k) >= out_len) return -1;
        n += k;
    }
    return n;
}

#if defined(__linux__)
static long read_generation(const char *dir) {
    char f[320], b[32];
    snprintf(f, sizeof f, "%s/generation", dir);
    int fd = open(f, O_RDONLY);
    if (fd < 0) return -1;
    ssize_t n = read(fd, b, sizeof b - 1);
    close(fd);
    if (n <= 0) return -1;
    b[n] = 0;
    return strtol(b, NULL, 10);
}
#endif

long iaiso_attest_tsm_report(const uint8_t challenge[64], uint8_t *token, size_t token_len, char err[IAISO_ERR_LEN]) {
#if defined(__linux__)
    static const char *base = "/sys/kernel/config/tsm/report";
    static unsigned long seq;
    char dir[256], f[320];
    struct stat sb;
    if (stat(base, &sb) != 0) {
        snprintf(err, IAISO_ERR_LEN, "no configfs-tsm report interface (%s): not a CCA realm guest or no TSM driver", base);
        return -1;
    }
    /* ARM-D08: one entry per request. 0.1.x reused "iaiso-<pid>" and accepted EEXIST, so two threads could
     * interleave inblob writes and return a token bound to the other thread's challenge. */
    snprintf(dir, sizeof dir, "%s/iaiso-%ld-%lu", base, (long)getpid(), __atomic_add_fetch(&seq, 1, __ATOMIC_SEQ_CST));
    if (mkdir(dir, 0700) != 0) { snprintf(err, IAISO_ERR_LEN, "cannot create report entry (errno %d)", errno); return -1; }
    long rc = -1, gen0 = -1;
    snprintf(f, sizeof f, "%s/inblob", dir);
    int fd = open(f, O_WRONLY);
    if (fd < 0 || write(fd, challenge, 64) != 64) { snprintf(err, IAISO_ERR_LEN, "cannot write inblob"); if (fd >= 0) close(fd); goto out; }
    close(fd);
    gen0 = read_generation(dir);
    snprintf(f, sizeof f, "%s/outblob", dir);
    fd = open(f, O_RDONLY);
    if (fd < 0) { snprintf(err, IAISO_ERR_LEN, "cannot read outblob"); goto out; }
    ssize_t n = read(fd, token, token_len);
    close(fd);
    if (n <= 0) { snprintf(err, IAISO_ERR_LEN, "empty attestation token"); goto out; }
    if (gen0 < 0 || read_generation(dir) != gen0) { snprintf(err, IAISO_ERR_LEN, "report entry changed while reading (generation)"); goto out; }
    rc = (long)n;
out:
    rmdir(dir);
    return rc;
#else
    (void)challenge; (void)token; (void)token_len;
    snprintf(err, IAISO_ERR_LEN, "attestation via configfs-tsm needs Linux");
    return -1;
#endif
}
