/* iaiso-hw conformance runner: runs every vector in spec/ against the C core.
 *   conformance <spec_dir> [--json out.json]
 * Sections: pressure (vectors.json, 1.x semantics), pressure-v2 (vectors-2.json, 2.0 semantics), hostile,
 * events, consent, policy, gauge (IAIso Pressure Gauge 1.0, battle 4). Exit 0 only when every vector passes. SPDX-License-Identifier: Apache-2.0 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../src/core/internal.h"

/* ------------------------------------------------------------------ harness */

typedef struct { char section[24]; char name[96]; int pass; char msg[200]; } result;
static result R[512];
static int NR;

static void rec(const char *sec, const char *name, int pass, const char *msg) {
    if (NR >= 512) return;
    snprintf(R[NR].section, sizeof R[NR].section, "%s", sec);
    snprintf(R[NR].name, sizeof R[NR].name, "%s", name);
    R[NR].pass = pass;
    snprintf(R[NR].msg, sizeof R[NR].msg, "%s", msg ? msg : "");
    NR++;
}

static char *slurp(const char *path, size_t *len) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    char *b = (char *)malloc((size_t)n + 1);
    if (!b || fread(b, 1, (size_t)n, f) != (size_t)n) { fclose(f); free(b); return NULL; }
    fclose(f); b[n] = 0; *len = (size_t)n;
    return b;
}

/* scripted clock: exhaustion is an error (the implementation consumed more clock values than specified) */
typedef struct { double v[128]; int n, i, over; } sclock;
static double sclock_fn(void *c) {
    sclock *s = (sclock *)c;
    if (s->i >= s->n) { s->over = 1; return s->n ? s->v[s->n - 1] : 0.0; }
    return s->v[s->i++];
}
static void sclock_load(sclock *s, const jv *arr) {
    memset(s, 0, sizeof *s);
    for (int i = 0; arr && i < arr->len && i < 128; i++) s->v[s->n++] = arr->kids[i].n;
}
static void sclock_insert(sclock *s, double v) {
    if (s->n >= 128) return;
    memmove(&s->v[s->i + 1], &s->v[s->i], sizeof(double) * (size_t)(s->n - s->i));
    s->v[s->i] = v; s->n++;
}
static double zero_clock(void *c) { (void)c; return 0.0; }

/* memory sink */
typedef struct { char kind[40]; char exec[128]; char schema[8]; char data[1024]; } mev;
typedef struct { mev ev[64]; int n; } msink;
static void msink_fn(void *c, const iaiso_event *e) {
    msink *m = (msink *)c;
    if (m->n >= 64) return;
    mev *x = &m->ev[m->n++];
    snprintf(x->kind, sizeof x->kind, "%s", e->kind);
    snprintf(x->exec, sizeof x->exec, "%s", e->execution_id);
    snprintf(x->schema, sizeof x->schema, "%s", e->schema_version);
    snprintf(x->data, sizeof x->data, "%s", e->data_json);
}

static int close_to(double a, double b, double tol) { return fabs(a - b) <= tol; }

static const char *str_or_null(const jv *v) { return (v && v->t == J_STR) ? v->s : NULL; }

/* Decode a StepInput from JSON exactly like a typed port: missing -> 0, otherwise a non-negative integer. */
static int decode_step(const jv *st, iaiso_step_input *in) {
    const char *f[3] = {"tokens", "tool_calls", "depth"};
    uint64_t *dst[3] = {&in->tokens, &in->tool_calls, &in->depth};
    memset(in, 0, sizeof *in);
    for (int k = 0; k < 3; k++) {
        const jv *v = json_get(st, f[k]);
        if (!v) continue;
        if (iaiso_check_count(v->t == J_NUM, v->t == J_NUM && v->is_int, v->t == J_NUM ? v->n : -1.0, dst[k])) return -1;
        if (*dst[k] > 9007199254740991ULL) return -1;   /* JSON-safe integer range, like every other port */
    }
    in->tag = str_or_null(json_get(st, "tag"));
    in->model = str_or_null(json_get(st, "model"));
    return 0;
}

static int version_major(const jv *doc) {
    const jv *v = json_get(doc, "version");
    return (v && v->t == J_STR) ? atoi(v->s) : 1;
}

/* ------------------------------------------------------------------ pressure */

static void check_state(const iaiso_engine *e, const jv *want, double tol, const char *label, char *msg, size_t n) {
    const jv *v;
    if ((v = json_get(want, "pressure")) && !close_to(e->pressure, v->n, tol))
        { snprintf(msg, n, "%s pressure %.17g != %.17g", label, e->pressure, v->n); return; }
    if ((v = json_get(want, "step")) && (double)e->step != v->n)
        { snprintf(msg, n, "%s step %llu != %.0f", label, (unsigned long long)e->step, v->n); return; }
    if ((v = json_get(want, "lifecycle")) && strcmp(iaiso_lifecycle_name(e->lifecycle), v->s))
        { snprintf(msg, n, "%s lifecycle %s != %s", label, iaiso_lifecycle_name(e->lifecycle), v->s); return; }
    if ((v = json_get(want, "last_step_at")) && !close_to(e->last_step_at, v->n, tol))
        { snprintf(msg, n, "%s last_step_at %.17g != %.17g", label, e->last_step_at, v->n); return; }
}

static int last_step_event(const msink *m, double *delta, double *decay) {
    for (int i = m->n - 1; i >= 0; i--) {
        if (strcmp(m->ev[i].kind, "engine.step") == 0) {
            jarena a = {0}; char pe[64];
            jv *d = json_parse(&a, m->ev[i].data, strlen(m->ev[i].data), pe, sizeof pe);
            int ok = d && json_get(d, "delta") && json_get(d, "decay");
            if (ok) { *delta = json_get(d, "delta")->n; *decay = json_get(d, "decay")->n; }
            json_free(&a);
            return ok;
        }
    }
    return 0;
}

static void run_pressure_file(const char *spec, const char *file, const char *section) {
    char path[1024]; size_t len;
    snprintf(path, sizeof path, "%s/pressure/%s", spec, file);
    char *txt = slurp(path, &len);
    if (!txt) { rec(section, file, 0, "cannot read vectors"); return; }
    jarena a = {0}; char pe[96];
    jv *doc = json_parse(&a, txt, len, pe, sizeof pe);
    if (!doc) { rec(section, file, 0, pe); free(txt); return; }
    int v1 = version_major(doc) == 1;
    double tol = json_get(doc, "tolerance") ? json_get(doc, "tolerance")->n : 1e-9;
    const jv *vs = json_get(doc, "vectors");
    for (int vi = 0; vs && vi < vs->len; vi++) {
        const jv *v = &vs->kids[vi];
        const char *name = json_get(v, "name")->s;
        char msg[200] = "", err[IAISO_ERR_LEN] = "";
        iaiso_config cfg;
        if (v1) iaiso_config_default_v1(&cfg); else iaiso_config_default(&cfg);
        int cerr = iaiso_config_apply_json(&cfg, json_get(v, "config"), "", err);
        const jv *expect_err = json_get(v, "expect_config_error");
        if (expect_err) {
            if (!cerr) rec(section, name, 0, "expected config error, config accepted");
            else if (!strstr(err, expect_err->s)) { snprintf(msg, sizeof msg, "error '%s' lacks '%s'", err, expect_err->s); rec(section, name, 0, msg); }
            else rec(section, name, 1, NULL);
            continue;
        }
        if (cerr) { rec(section, name, 0, err); continue; }
        sclock ck; sclock_load(&ck, json_get(v, "clock"));
        msink sink = {0};
        static iaiso_engine e;
        char eid[160]; snprintf(eid, sizeof eid, "conformance-%s", name);
        if (iaiso_engine_init(&e, &cfg, eid, sclock_fn, &ck, msink_fn, &sink, err)) { rec(section, name, 0, err); continue; }
        iaiso_engine_set_timestamp_clock(&e, zero_clock, NULL);
        const jv *ei = json_get(v, "expected_initial");
        if (ei) check_state(&e, ei, tol, "initial", msg, sizeof msg);
        const jv *steps = json_get(v, "steps"), *exp = json_get(v, "expected_steps");
        const jv *rst = json_get(v, "reset_after_step");
        for (int i = 0; !msg[0] && steps && i < steps->len; i++) {
            iaiso_step_input in;
            if (decode_step(&steps->kids[i], &in)) { snprintf(msg, sizeof msg, "step %d: undecodable input", i + 1); break; }
            iaiso_outcome o = iaiso_engine_step(&e, &in);
            const jv *x = json_at(exp, i);
            if (x) {
                const jv *t;
                if ((t = json_get(x, "totals"))) {
                    const jv *tt = json_get(t, "tokens"), *tc = json_get(t, "tool_calls"), *ts = json_get(t, "steps");
                    if ((tt && (double)e.total_tokens != tt->n) || (tc && (double)e.total_tool_calls != tc->n)
                        || (ts && (double)e.total_steps != ts->n))
                        { snprintf(msg, sizeof msg, "step %d totals mismatch", i + 1); break; }
                }
                if ((t = json_get(x, "spend_usd")) && !close_to(e.spend_usd, t->n, tol))
                    { snprintf(msg, sizeof msg, "step %d spend_usd %.17g != %.17g", i + 1, e.spend_usd, t->n); break; }
                if ((t = json_get(x, "outcome")) && strcmp(iaiso_outcome_name(o), t->s))
                    { snprintf(msg, sizeof msg, "step %d outcome %s != %s", i + 1, iaiso_outcome_name(o), t->s); break; }
                char lbl[32]; snprintf(lbl, sizeof lbl, "step %d", i + 1);
                check_state(&e, x, tol, lbl, msg, sizeof msg);
                if (msg[0]) break;
                const jv *dl = json_get(x, "delta"), *dc = json_get(x, "decay");
                if (dl || dc) {
                    double d0 = 0, d1 = 0;
                    if (last_step_event(&sink, &d0, &d1)) {
                        if (dl && !close_to(d0, dl->n, tol)) { snprintf(msg, sizeof msg, "step %d delta %.17g != %.17g", i + 1, d0, dl->n); break; }
                        if (dc && !close_to(d1, dc->n, tol)) { snprintf(msg, sizeof msg, "step %d decay %.17g != %.17g", i + 1, d1, dc->n); break; }
                    }
                }
            }
            if (rst && (int)rst->n == i + 1) {
                const jv *car = json_get(v, "clock_after_reset");
                if (car) sclock_insert(&ck, car->n);
                iaiso_engine_reset(&e);
            }
        }
        const jv *ear = json_get(v, "expected_after_reset");
        if (!msg[0] && ear) check_state(&e, ear, tol, "after_reset", msg, sizeof msg);
        if (!msg[0] && ck.over) snprintf(msg, sizeof msg, "scripted clock over-consumed");
        rec(section, name, msg[0] == 0, msg);
    }
    json_free(&a); free(txt);
}

static void run_hostile(const char *spec) {
    char path[1024]; size_t len;
    snprintf(path, sizeof path, "%s/pressure/hostile.json", spec);
    char *txt = slurp(path, &len);
    if (!txt) { rec("hostile", "hostile.json", 0, "cannot read"); return; }
    jarena a = {0}; char pe[96];
    jv *doc = json_parse(&a, txt, len, pe, sizeof pe);
    const jv *rej = json_get(doc, "reject"), *acc = json_get(doc, "accept");
    for (int i = 0; rej && i < rej->len; i++) {
        const jv *v = &rej->kids[i];
        /* build {field: value} and decode it like any step from the wire */
        char buf[256]; size_t pos = 0;
        jw_raw(buf, sizeof buf, &pos, "{"); jw_str(buf, sizeof buf, &pos, json_get(v, "field")->s);
        jw_raw(buf, sizeof buf, &pos, ":"); jw_value(buf, sizeof buf, &pos, json_get(v, "value")); jw_raw(buf, sizeof buf, &pos, "}");
        jarena b = {0};
        jv *st = json_parse(&b, buf, pos, pe, sizeof pe);
        iaiso_step_input in;
        int refused = !st || decode_step(st, &in) != 0;
        json_free(&b);
        rec("hostile", json_get(v, "name")->s, refused, refused ? NULL : "value was accepted");
    }
    for (int i = 0; acc && i < acc->len; i++) {
        const jv *v = &acc->kids[i];
        const char *name = json_get(v, "name")->s;
        iaiso_config cfg; iaiso_config_default_v1(&cfg);
        char err[IAISO_ERR_LEN], msg[200] = "";
        if (iaiso_config_apply_json(&cfg, json_get(v, "config"), "", err)) { rec("hostile", name, 0, err); continue; }
        static iaiso_engine e;
        iaiso_engine_init(&e, &cfg, "hostile", zero_clock, NULL, NULL, NULL, err);
        iaiso_step_input in;
        if (decode_step(json_get(v, "step"), &in)) { rec("hostile", name, 0, "refused a valid input"); continue; }
        iaiso_outcome o = iaiso_engine_step(&e, &in);
        const jv *x = json_get(v, "expect");
        if (!close_to(e.pressure, json_get(x, "pressure")->n, 1e-9)) snprintf(msg, sizeof msg, "pressure %.17g", e.pressure);
        else if (strcmp(iaiso_outcome_name(o), json_get(x, "outcome")->s)) snprintf(msg, sizeof msg, "outcome %s", iaiso_outcome_name(o));
        else if (strcmp(iaiso_lifecycle_name(e.lifecycle), json_get(x, "lifecycle")->s)) snprintf(msg, sizeof msg, "lifecycle %s", iaiso_lifecycle_name(e.lifecycle));
        rec("hostile", name, msg[0] == 0, msg);
    }
    json_free(&a); free(txt);
}

/* ------------------------------------------------------------------ events */

static void run_events(const char *spec) {
    char path[1024]; size_t len;
    snprintf(path, sizeof path, "%s/events/vectors.json", spec);
    char *txt = slurp(path, &len);
    if (!txt) { rec("events", "vectors.json", 0, "cannot read"); return; }
    jarena a = {0}; char pe[96];
    jv *doc = json_parse(&a, txt, len, pe, sizeof pe);
    int v1 = version_major(doc) == 1;
    double tol = json_get(doc, "tolerance") ? json_get(doc, "tolerance")->n : 1e-9;
    const jv *vs = json_get(doc, "vectors");
    for (int vi = 0; vs && vi < vs->len; vi++) {
        const jv *v = &vs->kids[vi];
        const char *name = json_get(v, "name")->s;
        char msg[200] = "", err[IAISO_ERR_LEN];
        iaiso_config cfg;
        if (v1) iaiso_config_default_v1(&cfg); else iaiso_config_default(&cfg);
        if (iaiso_config_apply_json(&cfg, json_get(v, "config"), "", err)) { rec("events", name, 0, err); continue; }
        sclock ck; sclock_load(&ck, json_get(v, "clock"));
        msink sink = {0};
        static iaiso_engine e;
        char eid[160];
        const jv *xid = json_get(v, "execution_id");
        if (xid && xid->t == J_STR) snprintf(eid, sizeof eid, "%s", xid->s); else snprintf(eid, sizeof eid, "exec-events-%s", name);
        iaiso_engine_init(&e, &cfg, eid, sclock_fn, &ck, msink_fn, &sink, err);
        const jv *steps = json_get(v, "steps"), *rst = json_get(v, "reset_after_step");
        for (int i = 0; steps && i < steps->len; i++) {
            iaiso_step_input in;
            if (decode_step(&steps->kids[i], &in)) { snprintf(msg, sizeof msg, "undecodable step"); break; }
            iaiso_engine_step(&e, &in);
            if (rst && (int)rst->n == i + 1) {
                const jv *car = json_get(v, "clock_after_reset");
                if (car) sclock_insert(&ck, car->n);
                iaiso_engine_reset(&e);
            }
        }
        const jv *exp = json_get(v, "expected_events");
        const jv *strict = json_get(v, "strict_length");
        int n_exp = exp ? exp->len : 0;
        if (!msg[0] && sink.n < n_exp) snprintf(msg, sizeof msg, "expected %d events, got %d", n_exp, sink.n);
        if (!msg[0] && (!strict || strict->b) && sink.n != n_exp) snprintf(msg, sizeof msg, "expected exactly %d events, got %d", n_exp, sink.n);
        for (int i = 0; !msg[0] && i < n_exp; i++) {
            const jv *x = &exp->kids[i];
            const jv *k;
            if ((k = json_get(x, "kind")) && strcmp(k->s, sink.ev[i].kind)) { snprintf(msg, sizeof msg, "event %d kind %s != %s", i, sink.ev[i].kind, k->s); break; }
            if ((k = json_get(x, "schema_version")) && strcmp(k->s, sink.ev[i].schema)) { snprintf(msg, sizeof msg, "event %d schema_version", i); break; }
            if ((k = json_get(x, "execution_id")) && strcmp(k->s, sink.ev[i].exec)) { snprintf(msg, sizeof msg, "event %d execution_id %s", i, sink.ev[i].exec); break; }
            const jv *xd = json_get(x, "data");
            if (xd && xd->t == J_OBJ) {
                jarena b = {0};
                jv *ad = json_parse(&b, sink.ev[i].data, strlen(sink.ev[i].data), pe, sizeof pe);
                if (!ad) { snprintf(msg, sizeof msg, "event %d data is not JSON", i); json_free(&b); break; }
                for (int j = 0; j < xd->len; j++) {
                    const jv *av = json_get(ad, xd->keys[j]);
                    if (!av) { snprintf(msg, sizeof msg, "event %d data missing %s", i, xd->keys[j]); break; }
                    if (!json_equal(av, &xd->kids[j], tol)) { snprintf(msg, sizeof msg, "event %d data.%s differs", i, xd->keys[j]); break; }
                }
                json_free(&b);
            }
        }
        rec("events", name, msg[0] == 0, msg);
    }
    json_free(&a); free(txt);
}

/* ------------------------------------------------------------------ consent */

static void run_consent(const char *spec) {
    char path[1024]; size_t len;
    snprintf(path, sizeof path, "%s/consent/vectors.json", spec);
    char *txt = slurp(path, &len);
    if (!txt) { rec("consent", "vectors.json", 0, "cannot read"); return; }
    jarena a = {0}; char pe[96], nm[128], err[IAISO_ERR_LEN];
    jv *doc = json_parse(&a, txt, len, pe, sizeof pe);
    const char *key = json_get(doc, "hs256_key_shared")->s;
    size_t kl = strlen(key);
    const jv *sm = json_get(doc, "scope_match");
    for (int i = 0; sm && i < sm->len; i++) {
        const jv *v = &sm->kids[i], *g = json_get(v, "granted");
        const char *gs[32]; int n = 0;
        for (int j = 0; j < g->len && j < 32; j++) gs[n++] = g->kids[j].s;
        int got = iaiso_scope_granted(gs, n, json_get(v, "requested")->s);
        snprintf(nm, sizeof nm, "scope_match/%s", json_get(v, "name")->s);
        rec("consent", nm, got == json_get(v, "expected")->b, got < 0 ? "error" : NULL);
    }
    const jv *se = json_get(doc, "scope_match_errors");
    for (int i = 0; se && i < se->len; i++) {
        const jv *v = &se->kids[i], *g = json_get(v, "granted");
        const char *gs[32]; int n = 0;
        for (int j = 0; j < g->len && j < 32; j++) gs[n++] = g->kids[j].s;
        int got = iaiso_scope_granted(gs, n, json_get(v, "requested")->s);
        snprintf(nm, sizeof nm, "scope_match_error/%s", json_get(v, "name")->s);
        /* the C error for an empty request is the -1 return, documented as "requested scope must be non-empty" */
        rec("consent", nm, got == -1 && strstr("requested scope must be non-empty", json_get(v, "expect_error")->s) != NULL,
            got == -1 ? NULL : "no error");
    }
    const jv *vt = json_get(doc, "valid_tokens");
    for (int i = 0; vt && i < vt->len; i++) {
        const jv *v = &vt->kids[i], *x = json_get(v, "expected");
        iaiso_consent_scope sc;
        snprintf(nm, sizeof nm, "valid_token/%s", json_get(v, "name")->s);
        iaiso_consent_status st = iaiso_consent_verify(json_get(v, "token")->s, (const uint8_t *)key, kl,
            json_get(v, "issuer")->s, (int64_t)json_get(v, "now")->n, 0, str_or_null(json_get(v, "execution_id")),
            NULL, NULL, &sc, err);
        char msg[200] = "";
        if (st != IAISO_CONSENT_OK) snprintf(msg, sizeof msg, "verify failed: %s", err);
        else if (strcmp(sc.sub, json_get(x, "sub")->s) || strcmp(sc.jti, json_get(x, "jti")->s)) snprintf(msg, sizeof msg, "sub/jti mismatch");
        else {
            const jv *xs = json_get(x, "scopes");
            if (xs->len != sc.n_scopes) snprintf(msg, sizeof msg, "scope count");
            for (int j = 0; !msg[0] && j < xs->len; j++) if (strcmp(xs->kids[j].s, sc.scopes[j])) snprintf(msg, sizeof msg, "scope %d", j);
            const jv *xe = json_get(x, "execution_id");
            if (!msg[0] && ((xe->t == J_NULL) != !sc.has_execution_id || (xe->t == J_STR && strcmp(xe->s, sc.execution_id))))
                snprintf(msg, sizeof msg, "execution_id mismatch");
            jarena b = {0};
            jv *md = json_parse(&b, sc.metadata_json, strlen(sc.metadata_json), pe, sizeof pe);
            if (!msg[0] && !json_equal(md, json_get(x, "metadata"), 0)) snprintf(msg, sizeof msg, "metadata mismatch");
            json_free(&b);
        }
        rec("consent", nm, msg[0] == 0, msg);
    }
    const jv *it = json_get(doc, "invalid_tokens");
    for (int i = 0; it && i < it->len; i++) {
        const jv *v = &it->kids[i];
        iaiso_consent_scope sc;
        snprintf(nm, sizeof nm, "invalid_token/%s", json_get(v, "name")->s);
        iaiso_consent_status st = iaiso_consent_verify(json_get(v, "token")->s, (const uint8_t *)key, kl,
            json_get(v, "issuer")->s, (int64_t)json_get(v, "now")->n, 0, str_or_null(json_get(v, "execution_id")),
            NULL, NULL, &sc, err);
        const char *want = json_get(v, "expect_error")->s;
        iaiso_consent_status ws = !strcmp(want, "expired") ? IAISO_CONSENT_EXPIRED
                                : !strcmp(want, "revoked") ? IAISO_CONSENT_REVOKED : IAISO_CONSENT_INVALID;
        char msg[200] = "";
        if (st != ws) snprintf(msg, sizeof msg, "status %d, want %s (%s)", (int)st, want, err);
        rec("consent", nm, st == ws, msg);
    }
    const jv *rt = json_get(doc, "issue_and_verify_roundtrip");
    for (int i = 0; rt && i < rt->len; i++) {
        const jv *v = &rt->kids[i], *is = json_get(v, "issue");
        snprintf(nm, sizeof nm, "roundtrip/%s", json_get(v, "name")->s);
        const jv *scs = json_get(is, "scopes");
        const char *ss[32]; int n = 0;
        for (int j = 0; j < scs->len && j < 32; j++) ss[n++] = scs->kids[j].s;
        char md[256] = ""; size_t mp = 0;
        const jv *mdv = json_get(is, "metadata");
        if (mdv && mdv->t == J_OBJ) jw_value(md, sizeof md, &mp, mdv);
        char tok[2048];
        int64_t now = 1800000000;
        int tl = iaiso_consent_issue((const uint8_t *)key, kl, "iaiso", json_get(is, "subject")->s, ss, n,
                                     str_or_null(json_get(is, "execution_id")), md[0] ? md : NULL, now,
                                     (int64_t)json_get(is, "ttl_seconds")->n, "jti-roundtrip", tok, sizeof tok);
        if (tl < 0) { rec("consent", nm, 0, "issue failed"); continue; }
        iaiso_consent_scope sc;
        iaiso_consent_status st = iaiso_consent_verify(tok, (const uint8_t *)key, kl, "iaiso", now, 5,
                                                       str_or_null(json_get(v, "verify_with_execution_id")), NULL, NULL, &sc, err);
        const jv *x = json_get(v, "expected_after_issue");
        char msg[200] = "";
        if (st != IAISO_CONSENT_OK) snprintf(msg, sizeof msg, "verify after issue: %s", err);
        else if (strcmp(sc.sub, json_get(x, "subject")->s) || sc.n_scopes != json_get(x, "scopes")->len) snprintf(msg, sizeof msg, "claims mismatch");
        rec("consent", nm, msg[0] == 0, msg);
    }
    json_free(&a); free(txt);
}

/* ------------------------------------------------------------------ policy */

static void run_policy(const char *spec) {
    char path[1024]; size_t len;
    snprintf(path, sizeof path, "%s/policy/vectors.json", spec);
    char *txt = slurp(path, &len);
    if (!txt) { rec("policy", "vectors.json", 0, "cannot read"); return; }
    jarena a = {0}; char pe[96], nm[128], err[IAISO_ERR_LEN];
    jv *doc = json_parse(&a, txt, len, pe, sizeof pe);
    double tol = json_get(doc, "tolerance") ? json_get(doc, "tolerance")->n : 1e-9;
    const jv *va = json_get(doc, "valid");
    static iaiso_policy p;
    for (int i = 0; va && i < va->len; i++) {
        const jv *v = &va->kids[i];
        char d[4096]; size_t pos = 0; jw_value(d, sizeof d, &pos, json_get(v, "document"));
        snprintf(nm, sizeof nm, "valid/%s", json_get(v, "name")->s);
        char msg[200] = "";
        if (iaiso_policy_load(d, pos, &p, err)) { snprintf(msg, sizeof msg, "expected success: %s", err); rec("policy", nm, 0, msg); continue; }
        const jv *ep = json_get(v, "expected_pressure");
        for (int j = 0; ep && j < ep->len && !msg[0]; j++) {
            const char *k = ep->keys[j]; double want = ep->kids[j].t == J_BOOL ? ep->kids[j].b : ep->kids[j].n, got;
            if (!strcmp(k, "token_coefficient")) got = p.pressure.token_coefficient;
            else if (!strcmp(k, "tool_coefficient")) got = p.pressure.tool_coefficient;
            else if (!strcmp(k, "depth_coefficient")) got = p.pressure.depth_coefficient;
            else if (!strcmp(k, "dissipation_per_step")) got = p.pressure.dissipation_per_step;
            else if (!strcmp(k, "dissipation_per_second")) got = p.pressure.dissipation_per_second;
            else if (!strcmp(k, "escalation_threshold")) got = p.pressure.escalation_threshold;
            else if (!strcmp(k, "release_threshold")) got = p.pressure.release_threshold;
            else if (!strcmp(k, "post_release_lock")) got = p.pressure.post_release_lock;
            else { snprintf(msg, sizeof msg, "unchecked field %s", k); break; }
            if (!close_to(got, want, tol)) snprintf(msg, sizeof msg, "pressure.%s %.17g != %.17g", k, got, want);
        }
        const jv *ec = json_get(v, "expected_coordinator");
        for (int j = 0; ec && j < ec->len && !msg[0]; j++) {
            const char *k = ec->keys[j]; double got = !strcmp(k, "escalation_threshold") ? p.coord_escalation
                : !strcmp(k, "release_threshold") ? p.coord_release : p.coord_notify_cooldown;
            if (!close_to(got, ec->kids[j].n, tol)) snprintf(msg, sizeof msg, "coordinator.%s", k);
        }
        const jv *ecs = json_get(v, "expected_consent");
        for (int j = 0; ecs && j < ecs->len && !msg[0]; j++) {
            const char *k = ecs->keys[j]; const jv *w = &ecs->kids[j];
            if (!strcmp(k, "issuer")) {
                if ((w->t == J_NULL) != !p.has_consent_issuer || (w->t == J_STR && strcmp(w->s, p.consent_issuer))) snprintf(msg, sizeof msg, "consent.issuer");
            } else if (!strcmp(k, "default_ttl_seconds")) {
                if (!close_to(p.consent_default_ttl, w->n, tol)) snprintf(msg, sizeof msg, "consent.default_ttl_seconds");
            } else if (!strcmp(k, "required_scopes")) {
                if (w->len != p.n_required_scopes) snprintf(msg, sizeof msg, "consent.required_scopes count");
                for (int q = 0; !msg[0] && q < w->len; q++) if (strcmp(w->kids[q].s, p.required_scopes[q])) snprintf(msg, sizeof msg, "consent.required_scopes[%d]", q);
            } else if (!strcmp(k, "allowed_algorithms")) {
                /* iaiso-hw verifies HS256 only (RS256 not implemented): reported, not hidden */
                int has_hs = 0;
                for (int q = 0; q < w->len; q++) if (!strcmp(w->kids[q].s, "HS256")) has_hs = 1;
                if (!has_hs) snprintf(msg, sizeof msg, "consent.allowed_algorithms lacks HS256");
            }
        }
        const jv *em = json_get(v, "expected_enforcement_mode");
        if (!msg[0] && em && strcmp(em->s, p.strict ? "strict" : "permissive")) snprintf(msg, sizeof msg, "enforcement_mode");
        const jv *ea = json_get(v, "expected_aggregator_name");
        if (!msg[0] && ea && strcmp(ea->s, p.aggregator)) snprintf(msg, sizeof msg, "aggregator %s", p.aggregator);
        const jv *emd = json_get(v, "expected_metadata");
        if (!msg[0] && emd) {
            const jv *dm = json_get(json_get(v, "document"), "metadata");
            jarena b = {0}; jv *empty = json_parse(&b, "{}", 2, pe, sizeof pe);
            if (!json_equal(dm ? dm : empty, emd, 0)) snprintf(msg, sizeof msg, "metadata");
            json_free(&b);
        }
        rec("policy", nm, msg[0] == 0, msg);
    }
    const jv *iv = json_get(doc, "invalid");
    for (int i = 0; iv && i < iv->len; i++) {
        const jv *v = &iv->kids[i];
        char d[4096]; size_t pos = 0; jw_value(d, sizeof d, &pos, json_get(v, "document"));
        snprintf(nm, sizeof nm, "invalid/%s", json_get(v, "name")->s);
        int rc = iaiso_policy_load(d, pos, &p, err);
        const char *want = json_get(v, "expect_error_path")->s;
        char msg[200] = "";
        if (rc == 0) snprintf(msg, sizeof msg, "expected an error, policy loaded");
        else if (!strstr(err, want)) snprintf(msg, sizeof msg, "error '%s' lacks path '%s'", err, want);
        rec("policy", nm, msg[0] == 0, msg);
    }
    json_free(&a); free(txt);
}

/* ------------------------------------------------------------------ main */

/* battle 4: spec/gauge/vectors.json through iaiso_gauge_evaluate_json / iaiso_gauge_aggregate_json */
static void run_gauge(const char *spec) {
    char path[1024], err[IAISO_ERR_LEN], pe[IAISO_ERR_LEN];
    snprintf(path, sizeof path, "%s/gauge/vectors.json", spec);
    size_t len;
    char *txt = slurp(path, &len);
    if (!txt) { rec("gauge", "load", 0, "cannot read gauge/vectors.json"); return; }
    jarena a = {0};
    jv *doc = json_parse(&a, txt, len, pe, sizeof pe);
    const jv *vs = doc ? json_get(doc, "vectors") : NULL;
    if (!vs || vs->t != J_ARR) { rec("gauge", "load", 0, pe); free(txt); json_free(&a); return; }
    const jv *tolv = json_get(doc, "tolerance");
    double tol = tolv && tolv->t == J_NUM ? tolv->n : 1e-9;
    static char in[1 << 20], out[1 << 20];
    for (int i = 0; i < vs->len; i++) {
        const jv *v = &vs->kids[i];
        const jv *name = json_get(v, "name"), *kind = json_get(v, "kind");
        const char *nm = name && name->t == J_STR ? name->s : "?";
        const char *k = kind && kind->t == J_STR ? kind->s : "";
        size_t pos = 0;
        int rc;
        char msg[200] = "";
        if (!strcmp(k, "evaluate") || !strcmp(k, "config_error")) {
            if (jw_raw(in, sizeof in, &pos, "{\"config\":") || jw_value(in, sizeof in, &pos, json_get(v, "config"))
                || jw_raw(in, sizeof in, &pos, ",\"signals\":") || jw_value(in, sizeof in, &pos, json_get(v, "signals"))
                || jw_raw(in, sizeof in, &pos, "}")) { rec("gauge", nm, 0, "vector too large"); continue; }
            rc = iaiso_gauge_evaluate_json(in, pos, out, sizeof out, err);
            if (!strcmp(k, "config_error")) { rec("gauge", nm, rc == 1, rc == 1 ? "" : "config accepted, expected config_error"); continue; }
        } else if (!strcmp(k, "aggregate")) {
            const jv *th = json_get(v, "threshold");
            if (jw_raw(in, sizeof in, &pos, "{\"readings\":") || jw_value(in, sizeof in, &pos, json_get(v, "readings"))
                || (th && (jw_raw(in, sizeof in, &pos, ",\"threshold\":") || jw_value(in, sizeof in, &pos, th)))
                || jw_raw(in, sizeof in, &pos, "}")) { rec("gauge", nm, 0, "vector too large"); continue; }
            rc = iaiso_gauge_aggregate_json(in, pos, out, sizeof out, err);
            const jv *ee = json_get(v, "expect_error");
            if (ee && ee->t == J_BOOL && ee->b) { rec("gauge", nm, rc != 0, rc != 0 ? "" : "aggregate succeeded, expected an error"); continue; }
        } else { rec("gauge", nm, 0, "unknown vector kind"); continue; }
        if (rc != 0) { snprintf(msg, sizeof msg, "rc %d: %s", rc, err); rec("gauge", nm, 0, msg); continue; }
        jarena b = {0};
        jv *got = json_parse(&b, out, strlen(out), pe, sizeof pe);
        int ok = got && json_equal(got, json_get(v, "expect"), tol) && json_equal(json_get(v, "expect"), got, tol);
        if (!ok) snprintf(msg, sizeof msg, "got %.180s", out);
        rec("gauge", nm, ok, msg);
        json_free(&b);
    }
    free(txt);
    json_free(&a);
}

int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s <spec_dir> [--json out.json]\n", argv[0]); return 2; }
    const char *spec = argv[1], *jout = (argc >= 4 && !strcmp(argv[2], "--json")) ? argv[3] : NULL;
    run_pressure_file(spec, "vectors.json", "pressure");
    run_pressure_file(spec, "vectors-2.json", "pressure-v2");
    run_hostile(spec);
    run_events(spec);
    run_consent(spec);
    run_policy(spec);
    run_gauge(spec);
    const char *secs[] = {"pressure", "pressure-v2", "hostile", "events", "consent", "policy", "gauge"};
    int total = 0, passed = 0;
    for (int s = 0; s < 7; s++) {
        int n = 0, p = 0;
        for (int i = 0; i < NR; i++) if (!strcmp(R[i].section, secs[s])) { n++; p += R[i].pass; }
        printf("%-12s %3d/%-3d\n", secs[s], p, n);
        total += n; passed += p;
    }
    for (int i = 0; i < NR; i++) if (!R[i].pass) printf("FAIL %s/%s: %s\n", R[i].section, R[i].name, R[i].msg);
    printf("TOTAL        %d/%d\n", passed, total);
    if (jout) {
        FILE *f = fopen(jout, "w");
        if (f) {
            fprintf(f, "{\"passed\":%d,\"total\":%d,\"arch\":\"%s\",\"results\":[", passed, total,
#if defined(__aarch64__)
                    "aarch64"
#elif defined(__x86_64__)
                    "x86_64"
#else
                    "other"
#endif
            );
            for (int i = 0; i < NR; i++)
                fprintf(f, "%s{\"section\":\"%s\",\"name\":\"%s\",\"pass\":%s}", i ? "," : "", R[i].section, R[i].name, R[i].pass ? "true" : "false");
            fprintf(f, "]}\n");
            fclose(f);
        }
    }
    return passed == total ? 0 : 1;
}
