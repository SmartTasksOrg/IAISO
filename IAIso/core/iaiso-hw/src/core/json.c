/* Minimal bounds-checked JSON reader/writer for iaiso-hw (internal). SPDX-License-Identifier: Apache-2.0
 *
 * Used for conformance vectors, consent token payloads and policy documents. Never used on the engine hot
 * path. Every read is bounds-checked against the input length; nesting is limited to 64 levels; strings are
 * decoded including \uXXXX escapes and surrogate pairs (invalid surrogates are rejected). Raw bytes in strings must
 * be well-formed UTF-8 (RFC 8259 §8.1): no stray continuation bytes, overlong forms, encoded surrogates or code
 * points above U+10FFFF (battle 4 recheck F1: an id of 1001 bytes counted as 1 code point and was cut in flags).
 */
#include "json.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define JMAX_DEPTH 64

struct jblk { struct jblk *next; size_t used, cap; unsigned char mem[]; };

static void *jalloc(jarena *a, size_t n) {
    n = (n + 15u) & ~(size_t)15u;
    struct jblk *b = a->head;
    if (!b || b->used + n > b->cap) {
        size_t cap = n > 65536 ? n : 65536;
        b = (struct jblk *)malloc(sizeof(struct jblk) + cap);
        if (!b) return NULL;
        b->next = a->head; b->used = 0; b->cap = cap; a->head = b;
    }
    void *p = b->mem + b->used;
    b->used += n;
    memset(p, 0, n);
    return p;
}

void json_free(jarena *a) {
    struct jblk *b = a->head;
    while (b) { struct jblk *n = b->next; free(b); b = n; }
    a->head = NULL;
}

typedef struct { const char *p, *end; jarena *a; char *err; size_t errlen; int depth; } jp;

static int fail(jp *s, const char *msg) {
    if (s->err && s->errlen) snprintf(s->err, s->errlen, "json: %s", msg);
    return -1;
}
static void ws(jp *s) { while (s->p < s->end && (*s->p == ' ' || *s->p == '\t' || *s->p == '\n' || *s->p == '\r')) s->p++; }
static int lit(jp *s, const char *w) {
    size_t n = strlen(w);
    if ((size_t)(s->end - s->p) < n || memcmp(s->p, w, n) != 0) return 0;
    s->p += n; return 1;
}
static int hex4(jp *s, unsigned *out) {
    if (s->end - s->p < 4) return -1;
    unsigned v = 0;
    for (int i = 0; i < 4; i++) {
        char c = s->p[i]; v <<= 4;
        if (c >= '0' && c <= '9') v |= (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f') v |= (unsigned)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') v |= (unsigned)(c - 'A' + 10);
        else return -1;
    }
    s->p += 4; *out = v; return 0;
}
static int put_utf8(char *o, size_t *k, unsigned cp) {
    if (cp < 0x80) { o[(*k)++] = (char)cp; }
    else if (cp < 0x800) { o[(*k)++] = (char)(0xC0 | (cp >> 6)); o[(*k)++] = (char)(0x80 | (cp & 0x3F)); }
    else if (cp < 0x10000) { o[(*k)++] = (char)(0xE0 | (cp >> 12)); o[(*k)++] = (char)(0x80 | ((cp >> 6) & 0x3F));
                             o[(*k)++] = (char)(0x80 | (cp & 0x3F)); }
    else { o[(*k)++] = (char)(0xF0 | (cp >> 18)); o[(*k)++] = (char)(0x80 | ((cp >> 12) & 0x3F));
           o[(*k)++] = (char)(0x80 | ((cp >> 6) & 0x3F)); o[(*k)++] = (char)(0x80 | (cp & 0x3F)); }
    return 0;
}
/* Length of the well-formed UTF-8 sequence starting at p (lead byte >= 0x80), or 0 (RFC 3629 table 3-7). */
static size_t utf8_seq(const unsigned char *p, const unsigned char *end) {
    unsigned c = p[0];
    size_t n; unsigned lo = 0x80, hi = 0xBF;
    if (c >= 0xC2 && c <= 0xDF) n = 2;
    else if (c >= 0xE0 && c <= 0xEF) { n = 3; if (c == 0xE0) lo = 0xA0; if (c == 0xED) hi = 0x9F; }
    else if (c >= 0xF0 && c <= 0xF4) { n = 4; if (c == 0xF0) lo = 0x90; if (c == 0xF4) hi = 0x8F; }
    else return 0;
    if ((size_t)(end - p) < n) return 0;
    if (p[1] < lo || p[1] > hi) return 0;
    for (size_t i = 2; i < n; i++) if ((p[i] & 0xC0u) != 0x80u) return 0;
    return n;
}

static int pstr(jp *s, char **out, size_t *olen) {
    if (s->p >= s->end || *s->p != '"') return fail(s, "expected string");
    s->p++;
    const char *q = s->p; size_t max = 0;
    while (q < s->end && *q != '"') { if (*q == '\\') q++; q++; max++; }
    if (q >= s->end) return fail(s, "unterminated string");
    char *o = (char *)jalloc(s->a, max * 4 + 1);
    if (!o) return fail(s, "out of memory");
    size_t k = 0;
    while (s->p < s->end && *s->p != '"') {
        unsigned char c = (unsigned char)*s->p++;
        if (c < 0x20) return fail(s, "control character in string");
        if (c >= 0x80) {
            size_t n = utf8_seq((const unsigned char *)s->p - 1, (const unsigned char *)s->end);
            if (!n) return fail(s, "invalid UTF-8 in string");
            o[k++] = (char)c;
            for (size_t i = 1; i < n; i++) o[k++] = *s->p++;
            continue;
        }
        if (c != '\\') { o[k++] = (char)c; continue; }
        if (s->p >= s->end) return fail(s, "bad escape");
        char e = *s->p++;
        switch (e) {
        case '"': o[k++] = '"'; break; case '\\': o[k++] = '\\'; break; case '/': o[k++] = '/'; break;
        case 'b': o[k++] = '\b'; break; case 'f': o[k++] = '\f'; break; case 'n': o[k++] = '\n'; break;
        case 'r': o[k++] = '\r'; break; case 't': o[k++] = '\t'; break;
        case 'u': {
            unsigned cp;
            if (hex4(s, &cp)) return fail(s, "bad \\u escape");
            if (cp >= 0xD800 && cp <= 0xDBFF) {
                unsigned lo;
                if (s->end - s->p < 6 || s->p[0] != '\\' || s->p[1] != 'u') return fail(s, "lone high surrogate");
                s->p += 2;
                if (hex4(s, &lo) || lo < 0xDC00 || lo > 0xDFFF) return fail(s, "bad low surrogate");
                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
            } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                return fail(s, "lone low surrogate");
            }
            put_utf8(o, &k, cp);
            break;
        }
        default: return fail(s, "bad escape");
        }
    }
    if (s->p >= s->end) return fail(s, "unterminated string");
    s->p++;
    o[k] = 0; *out = o; *olen = k;
    return 0;
}

static int pval(jp *s, jv *v);

static int pnum(jp *s, jv *v) {
    const char *st = s->p;
    int is_int = 1;
    if (s->p < s->end && *s->p == '-') s->p++;
    if (s->p >= s->end) return fail(s, "bad number");
    if (*s->p == '0') s->p++;
    else if (*s->p >= '1' && *s->p <= '9') { while (s->p < s->end && *s->p >= '0' && *s->p <= '9') s->p++; }
    else return fail(s, "bad number");
    if (s->p < s->end && *s->p == '.') {
        is_int = 0; s->p++;
        if (s->p >= s->end || *s->p < '0' || *s->p > '9') return fail(s, "bad fraction");
        while (s->p < s->end && *s->p >= '0' && *s->p <= '9') s->p++;
    }
    if (s->p < s->end && (*s->p == 'e' || *s->p == 'E')) {
        is_int = 0; s->p++;
        if (s->p < s->end && (*s->p == '+' || *s->p == '-')) s->p++;
        if (s->p >= s->end || *s->p < '0' || *s->p > '9') return fail(s, "bad exponent");
        while (s->p < s->end && *s->p >= '0' && *s->p <= '9') s->p++;
    }
    char tmp[64]; size_t n = (size_t)(s->p - st);
    if (n >= sizeof tmp) return fail(s, "number too long");
    memcpy(tmp, st, n); tmp[n] = 0;
    v->t = J_NUM; v->n = strtod(tmp, NULL); v->is_int = is_int;
    if (!isfinite(v->n)) return fail(s, "number out of range");
    return 0;
}

static int pcontainer(jp *s, jv *v, int obj) {
    if (++s->depth > JMAX_DEPTH) return fail(s, "nesting too deep");
    s->p++;
    int cap = 8, n = 0;
    jv *kids = (jv *)jalloc(s->a, sizeof(jv) * (size_t)cap);
    char **keys = obj ? (char **)jalloc(s->a, sizeof(char *) * (size_t)cap) : NULL;
    if (!kids || (obj && !keys)) return fail(s, "out of memory");
    ws(s);
    if (s->p < s->end && *s->p == (obj ? '}' : ']')) { s->p++; goto done; }
    for (;;) {
        if (n == cap) {
            int nc = cap * 2;
            jv *nk = (jv *)jalloc(s->a, sizeof(jv) * (size_t)nc);
            char **nkey = obj ? (char **)jalloc(s->a, sizeof(char *) * (size_t)nc) : NULL;
            if (!nk || (obj && !nkey)) return fail(s, "out of memory");
            memcpy(nk, kids, sizeof(jv) * (size_t)n);
            if (obj) memcpy(nkey, keys, sizeof(char *) * (size_t)n);
            kids = nk; keys = nkey; cap = nc;
        }
        ws(s);
        if (obj) {
            size_t kl;
            if (pstr(s, &keys[n], &kl)) return -1;
            if (strlen(keys[n]) != kl) return fail(s, "NUL in object key");   /* keys are C strings (verifier V2) */
            ws(s);
            if (s->p >= s->end || *s->p != ':') return fail(s, "expected ':'");
            s->p++;
        }
        if (pval(s, &kids[n])) return -1;
        n++;
        ws(s);
        if (s->p < s->end && *s->p == ',') { s->p++; continue; }
        if (s->p < s->end && *s->p == (obj ? '}' : ']')) { s->p++; break; }
        return fail(s, obj ? "expected ',' or '}'" : "expected ',' or ']'");
    }
done:
    v->t = obj ? J_OBJ : J_ARR; v->kids = kids; v->keys = keys; v->len = n;
    s->depth--;
    return 0;
}

static int pval(jp *s, jv *v) {
    ws(s);
    if (s->p >= s->end) return fail(s, "unexpected end");
    switch (*s->p) {
    case '{': return pcontainer(s, v, 1);
    case '[': return pcontainer(s, v, 0);
    case '"': v->t = J_STR; return pstr(s, &v->s, &v->slen);
    case 't': if (lit(s, "true")) { v->t = J_BOOL; v->b = 1; return 0; } return fail(s, "bad literal");
    case 'f': if (lit(s, "false")) { v->t = J_BOOL; v->b = 0; return 0; } return fail(s, "bad literal");
    case 'n': if (lit(s, "null")) { v->t = J_NULL; return 0; } return fail(s, "bad literal");
    default: return pnum(s, v);
    }
}

jv *json_parse(jarena *a, const char *text, size_t len, char *err, size_t errlen) {
    jp s = { text, text + len, a, err, errlen, 0 };
    jv *v = (jv *)jalloc(a, sizeof(jv));
    if (!v) { fail(&s, "out of memory"); return NULL; }
    if (pval(&s, v)) return NULL;
    ws(&s);
    if (s.p != s.end) { fail(&s, "trailing data"); return NULL; }
    return v;
}

const jv *json_get(const jv *o, const char *key) {
    if (!o || o->t != J_OBJ) return NULL;
    for (int i = o->len - 1; i >= 0; i--)   /* last duplicate wins, like most decoders */
        if (strcmp(o->keys[i], key) == 0) return &o->kids[i];
    return NULL;
}
const jv *json_at(const jv *a, int i) { return (a && a->t == J_ARR && i >= 0 && i < a->len) ? &a->kids[i] : NULL; }

int json_equal(const jv *a, const jv *b, double tol) {
    if (!a || !b) return a == b;
    if (a->t != b->t) return 0;
    switch (a->t) {
    case J_NULL: return 1;
    case J_BOOL: return a->b == b->b;
    case J_NUM: return fabs(a->n - b->n) <= tol;
    case J_STR: return a->slen == b->slen && memcmp(a->s, b->s, a->slen) == 0;
    case J_ARR:
        if (a->len != b->len) return 0;
        for (int i = 0; i < a->len; i++) if (!json_equal(&a->kids[i], &b->kids[i], tol)) return 0;
        return 1;
    case J_OBJ:
        if (a->len != b->len) return 0;
        for (int i = 0; i < a->len; i++) if (!json_equal(&a->kids[i], json_get(b, a->keys[i]), tol)) return 0;
        return 1;
    }
    return 0;
}

int jw_raw(char *buf, size_t cap, size_t *pos, const char *s) {
    size_t n = strlen(s);
    if (*pos + n + 1 > cap) { if (cap) buf[*pos < cap ? *pos : cap - 1] = 0; return -1; }
    memcpy(buf + *pos, s, n); *pos += n; buf[*pos] = 0;
    return 0;
}
int jw_str(char *buf, size_t cap, size_t *pos, const char *s) {
    if (!s) return jw_raw(buf, cap, pos, "null");
    return jw_strn(buf, cap, pos, s, strlen(s));
}
/* B4-SEC-D01: by length, so a parsed string with an embedded U+0000 is written back whole (as \u0000). */
int jw_strn(char *buf, size_t cap, size_t *pos, const char *s, size_t n) {
    if (jw_raw(buf, cap, pos, "\"")) return -1;
    for (const unsigned char *p = (const unsigned char *)s, *end = p + n; p < end; p++) {
        char e[8];
        switch (*p) {
        case '"': strcpy(e, "\\\""); break; case '\\': strcpy(e, "\\\\"); break;
        case '\n': strcpy(e, "\\n"); break; case '\r': strcpy(e, "\\r"); break; case '\t': strcpy(e, "\\t"); break;
        case '\b': strcpy(e, "\\b"); break; case '\f': strcpy(e, "\\f"); break;
        default:
            if (*p < 0x20) snprintf(e, sizeof e, "\\u%04x", *p);
            else { e[0] = (char)*p; e[1] = 0; }
        }
        if (jw_raw(buf, cap, pos, e)) return -1;
    }
    return jw_raw(buf, cap, pos, "\"");
}
int jw_num(char *buf, size_t cap, size_t *pos, double v) {
    char t[40];
    if (!isfinite(v)) return jw_raw(buf, cap, pos, "null");
    if (v == floor(v) && fabs(v) < 1e15) snprintf(t, sizeof t, "%.1f", v);
    else snprintf(t, sizeof t, "%.17g", v);
    return jw_raw(buf, cap, pos, t);
}
int jw_u64(char *buf, size_t cap, size_t *pos, unsigned long long v) {
    char t[24]; snprintf(t, sizeof t, "%llu", v);
    return jw_raw(buf, cap, pos, t);
}
int jw_value(char *buf, size_t cap, size_t *pos, const jv *v) {
    switch (v->t) {
    case J_NULL: return jw_raw(buf, cap, pos, "null");
    case J_BOOL: return jw_raw(buf, cap, pos, v->b ? "true" : "false");
    case J_NUM:
        if (v->is_int && fabs(v->n) < 9.007199254740992e15) { char t[32]; snprintf(t, sizeof t, "%.0f", v->n); return jw_raw(buf, cap, pos, t); }
        return jw_num(buf, cap, pos, v->n);
    case J_STR: return jw_strn(buf, cap, pos, v->s, v->slen);
    case J_ARR:
        if (jw_raw(buf, cap, pos, "[")) return -1;
        for (int i = 0; i < v->len; i++) {
            if (i && jw_raw(buf, cap, pos, ",")) return -1;
            if (jw_value(buf, cap, pos, &v->kids[i])) return -1;
        }
        return jw_raw(buf, cap, pos, "]");
    case J_OBJ:
        if (jw_raw(buf, cap, pos, "{")) return -1;
        for (int i = 0; i < v->len; i++) {
            if (i && jw_raw(buf, cap, pos, ",")) return -1;
            if (jw_str(buf, cap, pos, v->keys[i]) || jw_raw(buf, cap, pos, ":") || jw_value(buf, cap, pos, &v->kids[i])) return -1;
        }
        return jw_raw(buf, cap, pos, "}");
    }
    return -1;
}
