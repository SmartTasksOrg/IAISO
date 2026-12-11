/* IAIso Pressure Gauge (IPG) 1.0: C99 reference implementation of spec/gauge/README.md (battle 4, B4-IPG-D01..D12).
 *
 * JSON in, JSON out: a reading {"config": {...}, "signals": [...]} gives a GaugeResult; {"readings": [...],
 * "threshold": t} gives an aggregation summary. Same wire format as the spec, so adapters, the Python binding and the
 * conformance runner all go through one path. Read-only: never touches the pressure engine.
 * SPDX-License-Identifier: Apache-2.0 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "internal.h"

#define G_EPS 1e-9                 /* §4/§5 threshold tolerance (B4-IPG-D12) */
#define G_MAX_SIGNALS 4096
#define G_MAX_INT 9007199254740991.0   /* 2^53 - 1: largest JSON integer a double holds exactly (verifier M2) */
#define G_FLAG 600                      /* 128 code points x 4 bytes + suffix (verifier M3) */

static const char *const PROV[4] = {"measured", "simulated", "replayed", "emulated"};   /* iaiso_hw_kind order */

typedef struct { const char *id; double v; } g_contrib;
typedef struct { const char *id; const char *reason; } g_invalid;

typedef struct {
    g_contrib *contrib; int nc;
    g_invalid *inval; int ni;
    const char **stale; int ns;
    const char **resets; int nr;
    const char **observed; int no;
    char (*flags)[G_FLAG]; int nf;
    const char **missing; int nm;
    char (*idx_names)[16];
    int worst_kind;
} g_out;

static int is_num(const jv *v) { return v && v->t == J_NUM && isfinite(v->n); }

static int prov_index(const jv *v) {
    if (!v || v->t != J_STR) return -1;
    for (int i = 0; i < 4; i++) if (v->slen == strlen(PROV[i]) && strcmp(v->s, PROV[i]) == 0) return i;
    return -1;
}

static int str_is(const jv *v, const char *s) { return v && v->t == J_STR && v->slen == strlen(s) && strcmp(v->s, s) == 0; }

/* §1.2: non-empty, at most 128 code points, no U+0000, not starting with '#' */
static int good_id(const jv *v) {
    if (!v || v->t != J_STR || v->slen == 0 || memchr(v->s, 0, v->slen) || v->s[0] == '#') return 0;
    size_t cps = 0;
    for (size_t i = 0; i < v->slen; i++) if (((unsigned char)v->s[i] & 0xC0u) != 0x80u) cps++;
    return cps <= 128;
}

static void set_max(g_out *o, const char *id, double v) {
    for (int i = 0; i < o->nc; i++)
        if (strcmp(o->contrib[i].id, id) == 0) { if (v > o->contrib[i].v) o->contrib[i].v = v; return; }
    o->contrib[o->nc].id = id; o->contrib[o->nc].v = v; o->nc++;
}

static void fail(g_out *o, const char *name, const char *reason, const jv *weight, int fail_closed) {
    o->inval[o->ni].id = name; o->inval[o->ni].reason = reason; o->ni++;
    if (fail_closed) {
        double w = (is_num(weight) && weight->n >= 0 && weight->n <= 1) ? weight->n : 1.0;
        set_max(o, name, w);
    }
}

/* §2.2 counter: a JSON integer in [0, 2^53], or a string of 1..20 decimal digits below 2^64. 0 ok, -1 bad. */
static int counter(const jv *v, uint64_t *out) {
    if (!v) return -1;
    if (v->t == J_NUM) {
        if (!isfinite(v->n) || v->n < 0 || v->n > G_MAX_INT || v->n != floor(v->n)) return -1;
        *out = (uint64_t)v->n; return 0;
    }
    if (v->t == J_STR) {
        if (v->slen == 0 || v->slen > 20 || memchr(v->s, 0, v->slen)) return -1;
        for (size_t i = 0; i < v->slen; i++) if (v->s[i] < '0' || v->s[i] > '9') return -1;
        unsigned long long u;
        if (iaiso_parse_u64(v->s, &u) != (int)v->slen) return -1;     /* also rejects >= 2^64 (overflow) */
        *out = (uint64_t)u; return 0;
    }
    return -1;
}

typedef struct { double now, max_age, skew, elevated, escalation; int fail_closed; const jv *required; } g_cfg;

static int config(const jv *c, g_cfg *g, char err[IAISO_ERR_LEN]) {
    const jv *x;
    g->max_age = 10.0; g->skew = 1.0; g->elevated = 0.5; g->escalation = 0.85; g->fail_closed = 1; g->required = NULL;
    if (!c || c->t != J_OBJ) { snprintf(err, IAISO_ERR_LEN, "config must be an object"); return -1; }
    x = json_get(c, "now");
    if (!is_num(x)) { snprintf(err, IAISO_ERR_LEN, "now must be a finite number"); return -1; }
    g->now = x->n;
    if ((x = json_get(c, "max_age"))) { if (!is_num(x) || x->n <= 0) { snprintf(err, IAISO_ERR_LEN, "max_age must be > 0"); return -1; } g->max_age = x->n; }
    if ((x = json_get(c, "future_skew"))) { if (!is_num(x) || x->n < 0) { snprintf(err, IAISO_ERR_LEN, "future_skew must be >= 0"); return -1; } g->skew = x->n; }
    if ((x = json_get(c, "fail_policy"))) {
        if (str_is(x, "exclude")) g->fail_closed = 0;
        else if (!str_is(x, "fail_closed")) { snprintf(err, IAISO_ERR_LEN, "fail_policy must be 'fail_closed' or 'exclude'"); return -1; }
    }
    if ((x = json_get(c, "required"))) {
        if (x->t != J_ARR) { snprintf(err, IAISO_ERR_LEN, "required must be a list of ids"); return -1; }
        for (int i = 0; i < x->len; i++)   /* verifier M1: every required id obeys the id rules (no U+0000, no '#') */
            if (!good_id(&x->kids[i])) { snprintf(err, IAISO_ERR_LEN, "required must be a list of valid ids"); return -1; }
        g->required = x;
    }
    const jv *e = json_get(c, "elevated_threshold"), *s = json_get(c, "escalation_threshold");
    if (e) { if (!is_num(e)) goto bad_thr; g->elevated = e->n; }
    if (s) { if (!is_num(s)) goto bad_thr; g->escalation = s->n; }
    if (!(0 <= g->elevated && g->elevated < g->escalation && g->escalation <= 1)) goto bad_thr;
    return 0;
bad_thr:
    snprintf(err, IAISO_ERR_LEN, "need 0 <= elevated_threshold < escalation_threshold <= 1");
    return -1;
}

static int cmp_str(const void *a, const void *b) { return strcmp(*(const char *const *)a, *(const char *const *)b); }
static int cmp_contrib(const void *a, const void *b) { return strcmp(((const g_contrib *)a)->id, ((const g_contrib *)b)->id); }
static int cmp_inval(const void *a, const void *b) {
    const g_invalid *x = (const g_invalid *)a, *y = (const g_invalid *)b;
    int c = strcmp(x->id, y->id);
    return c ? c : strcmp(x->reason, y->reason);
}
static int cmp_flag(const void *a, const void *b) { return strcmp((const char *)a, (const char *)b); }
static int cmp_dbl(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

/* One contributing signal: 0 valid (g set), else the reason code (§3 order). */
static const char *eval_signal(const jv *s, const char *cls, const g_cfg *c, double *g, double *weight, double *max_age,
                               int *kind, g_out *o, const char *sid, int *is_reset) {
    const jv *x = json_get(s, "provenance");
    *kind = prov_index(x);
    if (*kind < 0) return "bad_provenance";
    const jv *ts = json_get(s, "ts");
    if (!is_num(ts)) return "bad_ts";
    x = json_get(s, "weight");
    if (x) { if (!is_num(x) || x->n < 0 || x->n > 1) return "bad_weight"; *weight = x->n; } else *weight = 1.0;
    x = json_get(s, "max_age");
    if (x) { if (!is_num(x) || x->n <= 0) return "bad_max_age"; *max_age = x->n; } else *max_age = c->max_age;
    *is_reset = 0;
    if (strcmp(cls, "occupancy") == 0) {
        const jv *v = json_get(s, "value"), *cap = json_get(s, "capacity"), *lo = json_get(s, "low"), *hi = json_get(s, "high");
        if (!is_num(v) || v->n < 0) return "bad_value";
        if (!is_num(cap) || cap->n <= 0) return "bad_capacity";
        double low = 0.5, high = 0.9;
        if (lo) { if (!is_num(lo)) return "bad_thresholds"; low = lo->n; }
        if (hi) { if (!is_num(hi)) return "bad_thresholds"; high = hi->n; }
        if (!(0 <= low && low < high && high <= 1)) return "bad_thresholds";
        const jv *rs = json_get(s, "read_semantics");
        int persistent = 0;
        if (rs) {
            if (str_is(rs, "persistent_watermark")) persistent = 1;
            else if (!str_is(rs, "instantaneous") && !str_is(rs, "periodic_watermark")) return "bad_read_semantics";
        }
        if (ts->n > c->now + c->skew) return "future_timestamp";
        if (v->n > cap->n) snprintf(o->flags[o->nf++], G_FLAG, "%s:over_capacity", sid);
        if (persistent) snprintf(o->flags[o->nf++], G_FLAG, "%s:persistent_watermark", sid);
        double u = v->n / cap->n;
        if (u > 1.0) u = 1.0;
        double r = (u - low) / (high - low);
        *g = r < 0 ? 0.0 : r > 1 ? 1.0 : r;
        return NULL;
    }
    if (strcmp(cls, "rate") == 0) {
        uint64_t count, prev;
        if (counter(json_get(s, "count"), &count) || counter(json_get(s, "prev_count"), &prev)) return "bad_count";
        int width = 64;
        x = json_get(s, "width");
        if (x) {
            if (!is_num(x) || x->n != floor(x->n) || x->n < 1 || x->n > 64) return "bad_width";
            width = (int)x->n;
        }
        if (width < 64) {
            uint64_t lim = (uint64_t)1 << width;
            if (count >= lim || prev >= lim) return "bad_count";
        }
        x = json_get(s, "scale");
        if (!is_num(x) || x->n <= 0) return "bad_scale";
        double scale = x->n;
        const jv *pts = json_get(s, "prev_ts");
        if (!is_num(pts) || ts->n - pts->n <= 0) return "bad_interval";
        double dt = ts->n - pts->n;
        if (ts->n > c->now + c->skew) return "future_timestamp";
        uint64_t d;
        if (count >= prev) d = count - prev;
        else if (width < 64) d = (((uint64_t)1 << width) - prev) + count;
        else { *is_reset = 1; *g = 0.0; return NULL; }
        *g = 1.0 - exp(-((double)d / dt) / scale);
        return NULL;
    }
    /* state */
    const jv *states = json_get(s, "states"), *v = json_get(s, "value");
    if (states) {
        if (states->t != J_OBJ || states->len == 0) return "bad_states";
        for (int i = 0; i < states->len; i++)
            if (!is_num(&states->kids[i]) || states->kids[i].n < 0 || states->kids[i].n > 1) return "bad_states";
        if (!v || v->t != J_STR) return "unknown_state";
        const jv *hit = NULL;
        for (int i = 0; i < states->len; i++)
            if (strlen(states->keys[i]) == v->slen && memcmp(states->keys[i], v->s, v->slen) == 0) hit = &states->kids[i];
        if (!hit) return "unknown_state";
        if (ts->n > c->now + c->skew) return "future_timestamp";
        *g = hit->n;
        return NULL;
    }
    if (str_is(v, "ok")) *g = 0.0;
    else if (str_is(v, "degraded")) *g = 0.5;
    else if (str_is(v, "failed")) *g = 1.0;
    else return "unknown_state";
    if (ts->n > c->now + c->skew) return "future_timestamp";
    return NULL;
}

static int w_list(char *out, size_t cap, size_t *pos, const char *key, const char **v, int n, int first) {
    if (jw_raw(out, cap, pos, first ? "\"" : ",\"") || jw_raw(out, cap, pos, key) || jw_raw(out, cap, pos, "\":[")) return -1;
    for (int i = 0; i < n; i++) if ((i && jw_raw(out, cap, pos, ",")) || jw_str(out, cap, pos, v[i])) return -1;
    return jw_raw(out, cap, pos, "]");
}

int iaiso_gauge_evaluate_json(const char *reading, size_t len, char *out, size_t out_len, char err[IAISO_ERR_LEN]) {
    char pe[IAISO_ERR_LEN] = {0};
    jarena a = {0};
    int rc = -1;
    g_out o = {0};
    err[0] = 0;
    jv *doc = json_parse(&a, reading, len, pe, sizeof pe);
    if (!doc || doc->t != J_OBJ) { snprintf(err, IAISO_ERR_LEN, "reading is not a JSON object: %s", pe); goto done; }
    g_cfg c;
    if (config(json_get(doc, "config"), &c, err)) { rc = 1; goto done; }
    const jv *sig = json_get(doc, "signals");
    if (!sig || sig->t != J_ARR) { snprintf(err, IAISO_ERR_LEN, "signals must be a list"); goto done; }
    int n = sig->len, nreq = c.required ? c.required->len : 0;
    if (n > G_MAX_SIGNALS || nreq > G_MAX_SIGNALS) { snprintf(err, IAISO_ERR_LEN, "more than %d signals or required ids", G_MAX_SIGNALS); goto done; }
    o.contrib = calloc((size_t)(n + nreq + 1), sizeof *o.contrib);
    o.inval = calloc((size_t)(n + 1), sizeof *o.inval);
    o.stale = calloc((size_t)(n + 1), sizeof *o.stale);
    o.resets = calloc((size_t)(n + 1), sizeof *o.resets);
    o.observed = calloc((size_t)(n + 1), sizeof *o.observed);
    o.flags = calloc((size_t)(2 * n + 1), sizeof *o.flags);
    o.missing = calloc((size_t)(nreq + 1), sizeof *o.missing);
    o.idx_names = calloc((size_t)(n + 1), sizeof *o.idx_names);
    const char **dup_listed = calloc((size_t)(n + 1), sizeof *dup_listed);
    int ndup = 0;
    if (!o.contrib || !o.inval || !o.stale || !o.resets || !o.observed || !o.flags || !o.missing || !o.idx_names || !dup_listed) {
        snprintf(err, IAISO_ERR_LEN, "out of memory"); free(dup_listed); goto done;
    }
    o.worst_kind = -1;
    for (int i = 0; i < n; i++) {
        const jv *s = &sig->kids[i];
        const jv *idv = s->t == J_OBJ ? json_get(s, "id") : NULL;
        if (s->t != J_OBJ || !good_id(idv)) {
            snprintf(o.idx_names[i], sizeof o.idx_names[i], "#%d", i);
            fail(&o, o.idx_names[i], "missing_id", s->t == J_OBJ ? json_get(s, "weight") : NULL, c.fail_closed);
            continue;
        }
        const char *sid = idv->s;
        int dups = 0;
        for (int j = 0; j < n; j++) {
            const jv *t = &sig->kids[j];
            const jv *tid = t->t == J_OBJ ? json_get(t, "id") : NULL;
            if (good_id(tid) && strcmp(tid->s, sid) == 0) dups++;
        }
        if (dups > 1) {
            int listed = 0;
            for (int k = 0; k < ndup; k++) if (strcmp(dup_listed[k], sid) == 0) listed = 1;
            if (!listed) { dup_listed[ndup++] = sid; fail(&o, sid, "duplicate_id", NULL, c.fail_closed); }
            continue;
        }
        const jv *cl = json_get(s, "class");
        const char *cls = str_is(cl, "occupancy") ? "occupancy" : str_is(cl, "rate") ? "rate" : str_is(cl, "state") ? "state"
                        : (str_is(cl, "work") || str_is(cl, "metadata")) ? "observed" : NULL;
        if (!cls) { fail(&o, sid, "bad_class", json_get(s, "weight"), c.fail_closed); continue; }
        if (strcmp(cls, "observed") == 0) { o.observed[o.no++] = sid; continue; }
        double g = 0, w = 1, max_age = c.max_age;
        int kind = -1, is_reset = 0, nf0 = o.nf;
        const char *why = eval_signal(s, cls, &c, &g, &w, &max_age, &kind, &o, sid, &is_reset);
        if (why) { o.nf = nf0; fail(&o, sid, why, json_get(s, "weight"), c.fail_closed); continue; }
        if (is_reset) o.resets[o.nr++] = sid;
        if (kind > o.worst_kind) o.worst_kind = kind;
        if (c.now - json_get(s, "ts")->n > max_age) {
            o.stale[o.ns++] = sid;
            if (c.fail_closed) set_max(&o, sid, w * 1.0);
            continue;
        }
        set_max(&o, sid, w * g);
    }
    free(dup_listed);
    /* §3 missing: required ids that no good-id signal carries (any class), each once */
    for (int r = 0; r < nreq; r++) {
        const char *rid = c.required->kids[r].s;
        int seen = 0;
        for (int j = 0; j < n && !seen; j++) {
            const jv *t = &sig->kids[j];
            const jv *tid = t->t == J_OBJ ? json_get(t, "id") : NULL;
            if (good_id(tid) && strcmp(tid->s, rid) == 0) seen = 1;
        }
        for (int k = 0; k < o.nm && !seen; k++) if (strcmp(o.missing[k], rid) == 0) seen = 1;
        if (!seen) { o.missing[o.nm++] = rid; if (c.fail_closed) set_max(&o, rid, 1.0); }
    }
    double G = 0.0;
    for (int i = 0; i < o.nc; i++) if (o.contrib[i].v > G) G = o.contrib[i].v;
    const char *dominant = NULL;
    if (G > 0) for (int i = 0; i < o.nc; i++)
        if (o.contrib[i].v == G && (!dominant || strcmp(o.contrib[i].id, dominant) < 0)) dominant = o.contrib[i].id;
    const char *band = G >= c.escalation - G_EPS ? "high" : G >= c.elevated - G_EPS ? "elevated" : "nominal";
    qsort(o.contrib, (size_t)o.nc, sizeof *o.contrib, cmp_contrib);
    qsort(o.inval, (size_t)o.ni, sizeof *o.inval, cmp_inval);
    qsort(o.stale, (size_t)o.ns, sizeof *o.stale, cmp_str);
    qsort(o.resets, (size_t)o.nr, sizeof *o.resets, cmp_str);
    qsort(o.observed, (size_t)o.no, sizeof *o.observed, cmp_str);
    qsort(o.missing, (size_t)o.nm, sizeof *o.missing, cmp_str);
    qsort(o.flags, (size_t)o.nf, sizeof *o.flags, cmp_flag);
    size_t pos = 0;
    out[0] = 0;
    if (jw_raw(out, out_len, &pos, "{\"gauge\":") || jw_num(out, out_len, &pos, G)
        || jw_raw(out, out_len, &pos, ",\"band\":") || jw_str(out, out_len, &pos, band)
        || jw_raw(out, out_len, &pos, ",\"dominant\":") || jw_str(out, out_len, &pos, dominant)
        || jw_raw(out, out_len, &pos, ",\"provenance\":") || jw_str(out, out_len, &pos, o.worst_kind < 0 ? NULL : PROV[o.worst_kind])
        || jw_raw(out, out_len, &pos, ",\"contributions\":{")) goto space;
    for (int i = 0; i < o.nc; i++)
        if ((i && jw_raw(out, out_len, &pos, ",")) || jw_str(out, out_len, &pos, o.contrib[i].id)
            || jw_raw(out, out_len, &pos, ":") || jw_num(out, out_len, &pos, o.contrib[i].v)) goto space;
    if (jw_raw(out, out_len, &pos, "},")) goto space;
    if (w_list(out, out_len, &pos, "stale", o.stale, o.ns, 1) || jw_raw(out, out_len, &pos, ",\"invalid\":[")) goto space;
    for (int i = 0; i < o.ni; i++)
        if ((i && jw_raw(out, out_len, &pos, ",")) || jw_raw(out, out_len, &pos, "{\"id\":") || jw_str(out, out_len, &pos, o.inval[i].id)
            || jw_raw(out, out_len, &pos, ",\"reason\":") || jw_str(out, out_len, &pos, o.inval[i].reason) || jw_raw(out, out_len, &pos, "}")) goto space;
    if (jw_raw(out, out_len, &pos, "]")) goto space;
    const char **fl = calloc((size_t)(o.nf + 1), sizeof *fl);
    if (!fl) { snprintf(err, IAISO_ERR_LEN, "out of memory"); goto done; }
    for (int i = 0; i < o.nf; i++) fl[i] = o.flags[i];
    int wrc = w_list(out, out_len, &pos, "missing", o.missing, o.nm, 0) || w_list(out, out_len, &pos, "resets", o.resets, o.nr, 0)
              || w_list(out, out_len, &pos, "flags", fl, o.nf, 0) || w_list(out, out_len, &pos, "observed", o.observed, o.no, 0)
              || jw_raw(out, out_len, &pos, "}");
    free(fl);
    if (wrc) goto space;
    rc = 0;
    goto done;
space:
    snprintf(err, IAISO_ERR_LEN, "output buffer too small");
    rc = -1;
done:
    free(o.contrib); free(o.inval); free(o.stale); free(o.resets); free(o.observed); free(o.flags); free(o.missing); free(o.idx_names);
    json_free(&a);
    return rc;
}

int iaiso_gauge_aggregate_json(const char *in, size_t len, char *out, size_t out_len, char err[IAISO_ERR_LEN]) {
    char pe[IAISO_ERR_LEN] = {0};
    jarena a = {0};
    int rc = -1;
    double *gs = NULL;
    err[0] = 0;
    jv *doc = json_parse(&a, in, len, pe, sizeof pe);
    if (!doc || doc->t != J_OBJ) { snprintf(err, IAISO_ERR_LEN, "input is not a JSON object: %s", pe); goto done; }
    const jv *rd = json_get(doc, "readings"), *th = json_get(doc, "threshold");
    double threshold = 0.85;
    if (th) { if (!is_num(th) || th->n < 0 || th->n > 1) { snprintf(err, IAISO_ERR_LEN, "threshold must be a number in [0, 1]"); goto done; } threshold = th->n; }
    if (!rd || rd->t != J_ARR || rd->len == 0) { snprintf(err, IAISO_ERR_LEN, "aggregate needs at least one reading"); goto done; }
    int n = rd->len, worst = -1, count = 0;
    gs = malloc((size_t)n * sizeof *gs);
    if (!gs) { snprintf(err, IAISO_ERR_LEN, "out of memory"); goto done; }
    double sum = 0;
    for (int i = 0; i < n; i++) {
        const jv *r = &rd->kids[i];
        const jv *g = r->t == J_OBJ ? json_get(r, "gauge") : NULL;
        if (!is_num(g) || g->n < 0 || g->n > 1) { snprintf(err, IAISO_ERR_LEN, "every gauge must be a number in [0, 1]"); goto done; }
        gs[i] = g->n; sum += g->n;
        if (g->n >= threshold - G_EPS) count++;
        const jv *p = json_get(r, "provenance");
        if (p && p->t != J_NULL) {
            int k = prov_index(p);
            if (k < 0) { snprintf(err, IAISO_ERR_LEN, "unknown provenance"); goto done; }
            if (k > worst) worst = k;
        }
    }
    double mean = sum / n;
    qsort(gs, (size_t)n, sizeof *gs, cmp_dbl);
    int k = (int)ceil(0.95 * n);
    size_t pos = 0;
    if (jw_raw(out, out_len, &pos, "{\"n\":") || jw_u64(out, out_len, &pos, (unsigned long long)n)
        || jw_raw(out, out_len, &pos, ",\"max\":") || jw_num(out, out_len, &pos, gs[n - 1])
        || jw_raw(out, out_len, &pos, ",\"mean\":") || jw_num(out, out_len, &pos, mean)
        || jw_raw(out, out_len, &pos, ",\"p95\":") || jw_num(out, out_len, &pos, gs[k - 1])
        || jw_raw(out, out_len, &pos, ",\"count_at_or_above\":") || jw_u64(out, out_len, &pos, (unsigned long long)count)
        || jw_raw(out, out_len, &pos, ",\"provenance\":") || jw_str(out, out_len, &pos, worst < 0 ? NULL : PROV[worst])
        || jw_raw(out, out_len, &pos, "}")) { snprintf(err, IAISO_ERR_LEN, "output buffer too small"); goto done; }
    rc = 0;
done:
    free(gs);
    json_free(&a);
    return rc;
}
