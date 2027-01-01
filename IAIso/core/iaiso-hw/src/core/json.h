/* Minimal bounds-checked JSON reader/writer for iaiso-hw (internal). SPDX-License-Identifier: Apache-2.0 */
#ifndef IAISO_JSON_H
#define IAISO_JSON_H
#include <stddef.h>

typedef enum { J_NULL, J_BOOL, J_NUM, J_STR, J_ARR, J_OBJ } jtype;

typedef struct jv {
    jtype t;
    int b;          /* J_BOOL */
    double n;       /* J_NUM */
    int is_int;     /* J_NUM written without fraction or exponent */
    char *s;        /* J_STR, NUL-terminated (may contain NULs from \u0000: use slen) */
    size_t slen;
    int len;        /* J_ARR / J_OBJ element count */
    struct jv *kids;
    char **keys;    /* J_OBJ */
} jv;

typedef struct jarena { struct jblk *head; } jarena;

/* Parse text into a DOM allocated from arena. Returns NULL on error (err filled). Depth limit 64. */
jv *json_parse(jarena *a, const char *text, size_t len, char *err, size_t errlen);
void json_free(jarena *a);
const jv *json_get(const jv *obj, const char *key);
const jv *json_at(const jv *arr, int i);
int json_equal(const jv *a, const jv *b, double tol); /* structural equality, numbers within tol */

/* Writer: appends to buf[cap] at *pos; returns 0, or -1 when out of space (buf stays NUL-terminated). */
int jw_raw(char *buf, size_t cap, size_t *pos, const char *s);
int jw_str(char *buf, size_t cap, size_t *pos, const char *s);
int jw_strn(char *buf, size_t cap, size_t *pos, const char *s, size_t n); /* by length: keeps embedded NULs */
int jw_num(char *buf, size_t cap, size_t *pos, double v);
int jw_u64(char *buf, size_t cap, size_t *pos, unsigned long long v);
int jw_value(char *buf, size_t cap, size_t *pos, const jv *v); /* re-serialise a parsed value */
#endif
