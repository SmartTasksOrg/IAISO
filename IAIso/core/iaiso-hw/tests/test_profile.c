/* Profiles: every shipped profile loads, and composition only tightens (property test, 2000 random pairs).
 *   test_profile <profiles_dir>      SPDX-License-Identifier: Apache-2.0 */
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../src/core/internal.h"

static int fails;
#define CHECK(cond, ...) do { if (!(cond)) { fails++; printf("FAIL %s:%d: ", __FILE__, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static int load_profile(const char *path, iaiso_profile *p) {
    FILE *f = fopen(path, "rb"); if (!f) return -1;
    static char buf[16384]; size_t n = fread(buf, 1, sizeof buf - 1, f); fclose(f); buf[n] = 0;
    jarena a = {0}; char pe[96], err[IAISO_ERR_LEN];
    jv *d = json_parse(&a, buf, n, pe, sizeof pe);
    int rc = -1;
    memset(p, 0, sizeof *p);
    iaiso_config_default(&p->cfg);
    if (d && json_get(d, "id") && json_get(d, "retention_days") && json_get(d, "disclaimer")
        && iaiso_config_apply_json(&p->cfg, json_get(d, "tighten"), "$.tighten.", err) == 0) {
        snprintf(p->id, sizeof p->id, "%s", json_get(d, "id")->s);
        p->retention_days = json_get(d, "retention_days")->n;
        rc = 0;
    }
    json_free(&a);
    return rc;
}

static int no_looser(const iaiso_config *r, const iaiso_config *x) {
    return r->escalation_threshold <= x->escalation_threshold && r->release_threshold <= x->release_threshold
        && r->token_coefficient >= x->token_coefficient && r->tool_coefficient >= x->tool_coefficient
        && r->depth_coefficient >= x->depth_coefficient && r->dissipation_per_step <= x->dissipation_per_step
        && r->dissipation_per_second <= x->dissipation_per_second && (r->post_release_lock || !x->post_release_lock)
        && (!x->max_total_steps || (r->max_total_steps && r->max_total_steps <= x->max_total_steps))
        && (!x->max_total_tokens || (r->max_total_tokens && r->max_total_tokens <= x->max_total_tokens));
}

static double U(void) { return (double)rand() / RAND_MAX; }
static int cmp_name(const void *x, const void *y) { return strcmp((const char *)x, (const char *)y); }
/* seg is one whole '+'-separated part of id */
static int has_segment(const char *id, const char *seg) {
    size_t n = strlen(seg);
    for (const char *p = id; (p = strstr(p, seg)) != NULL; p++)
        if ((p == id || p[-1] == '+') && (p[n] == '+' || p[n] == 0)) return 1;
    return 0;
}

int main(int argc, char **argv) {
    const char *dir = argc > 1 ? argv[1] : "profiles";
    DIR *d = opendir(dir);
    CHECK(d != NULL, "no profiles dir %s", dir);
    int n = 0;
    iaiso_profile acc; memset(&acc, 0, sizeof acc); iaiso_config_default(&acc.cfg); snprintf(acc.id, sizeof acc.id, "base");
    /* ARM-D14: readdir order differs between filesystems (the three Pis composed in three orders); sort the names */
    char names[32][256]; int nn = 0;
    struct dirent *e;
    while (d && (e = readdir(d)) && nn < 32)
        if (strstr(e->d_name, ".json")) snprintf(names[nn++], sizeof names[0], "%s", e->d_name);
    if (d) closedir(d);
    qsort(names, (size_t)nn, sizeof names[0], cmp_name);
    char ids[32][IAISO_MAX_NAME];
    for (int k = 0; k < nn; k++) {
        char p[8704]; snprintf(p, sizeof p, "%s/%s", dir, names[k]);
        iaiso_profile pr;
        CHECK(load_profile(p, &pr) == 0, "profile %s does not load", names[k]);
        iaiso_profile out; char err[IAISO_ERR_LEN];
        CHECK(iaiso_profile_tighten(&acc, &pr, &out, err) == 0, "tighten with %s: %s", names[k], err);
        CHECK(no_looser(&out.cfg, &acc.cfg) && no_looser(&out.cfg, &pr.cfg), "%s loosened something", names[k]);
        snprintf(ids[n], sizeof ids[0], "%s", pr.id);
        acc = out; n++;
    }
    CHECK(n >= 4, "expected at least 4 profiles, found %d", n);
    printf("all profiles composed: id=%s escalation=%.2f retention_days=%.0f\n", acc.id, acc.cfg.escalation_threshold, acc.retention_days);
    /* ARM-D14: the composed id names every profile whole; it was cut at 30 bytes and dropped names */
    for (int k = 0; k < n; k++)
        CHECK(has_segment(acc.id, ids[k]), "composed id '%s' lost profile '%s'", acc.id, ids[k]);
    {
        iaiso_profile a, b, r; char err[IAISO_ERR_LEN] = "";
        memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
        iaiso_config_default(&a.cfg); iaiso_config_default(&b.cfg);
        memset(a.id, 'a', 40); memset(b.id, 'b', 40);
        CHECK(iaiso_profile_tighten(&a, &b, &r, err) != 0, "a composed id longer than the buffer was truncated, not refused");
        CHECK(strstr(err, "profile id") != NULL, "refusal does not say why: '%s'", err);
    }
    srand(42);
    for (int i = 0; i < 2000; i++) {
        iaiso_profile a, b, r; char err[IAISO_ERR_LEN];
        memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
        iaiso_config_default(&a.cfg); iaiso_config_default(&b.cfg);
        a.cfg.escalation_threshold = U() * 0.9; a.cfg.release_threshold = a.cfg.escalation_threshold + 0.01 + U() * (0.99 - a.cfg.escalation_threshold);
        b.cfg.escalation_threshold = U() * 0.9; b.cfg.release_threshold = b.cfg.escalation_threshold + 0.01 + U() * (0.99 - b.cfg.escalation_threshold);
        a.cfg.token_coefficient = U(); b.cfg.token_coefficient = U();
        a.cfg.dissipation_per_step = U() * 0.1; b.cfg.dissipation_per_step = U() * 0.1;
        a.cfg.max_total_steps = rand() % 3 ? (uint64_t)(rand() % 1000) : 0; b.cfg.max_total_steps = rand() % 3 ? (uint64_t)(rand() % 1000) : 0;
        a.cfg.post_release_lock = rand() % 2; b.cfg.post_release_lock = rand() % 2;
        a.retention_days = rand() % 400; b.retention_days = rand() % 400;
        int rc = iaiso_profile_tighten(&a, &b, &r, err);
        CHECK(rc == 0, "pair %d invalid after tightening: %s", i, err);
        if (rc == 0) {
            CHECK(no_looser(&r.cfg, &a.cfg) && no_looser(&r.cfg, &b.cfg), "pair %d loosened", i);
            CHECK(r.retention_days >= a.retention_days && r.retention_days >= b.retention_days, "pair %d shortened retention", i);
        }
        if (fails > 5) break;
    }
    printf("test_profile: %s (%d failure(s))\n", fails ? "FAILED" : "ok", fails);
    return fails ? 1 : 0;
}
