/* Concurrency: consent verification from many threads at once (IAISO_CONSENT_VERIFY_REENTRANT) and one engine per
 * thread. Build with -fsanitize=thread to check for data races. SPDX-License-Identifier: Apache-2.0 */
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include "iaiso_arm.h"

#define THREADS 8
static char tokens[THREADS][1024];
static int bad[THREADS];

static double clk(void *c) { (void)c; return 0.0; }

static void *worker(void *arg) {
    int id = (int)(long)arg;
    char who[16]; snprintf(who, sizeof who, "user-%d", id);
    for (int i = 0; i < 2000; i++) {
        iaiso_consent_scope sc; char err[IAISO_ERR_LEN];
        if (iaiso_consent_verify(tokens[id], (const uint8_t *)"k-0123456789abcdef0123456789abcdef", 32, "iaiso", 1010, 0, NULL, NULL, NULL, &sc, err) != IAISO_CONSENT_OK
            || strcmp(sc.sub, who)) bad[id]++;
    }
    iaiso_config c; iaiso_config_default(&c);
    iaiso_engine e; char err[IAISO_ERR_LEN];
    iaiso_engine_init(&e, &c, who, clk, NULL, NULL, NULL, err);
    iaiso_step_input in = {100, 1, 0, NULL, NULL};
    for (int i = 0; i < 2000; i++) { if (iaiso_engine_step(&e, &in) == IAISO_LOCKED) iaiso_engine_reset(&e); }
    return NULL;
}

int main(void) {
    const char *sc[] = {"tools"};
    for (int i = 0; i < THREADS; i++) {
        char who[16]; snprintf(who, sizeof who, "user-%d", i);
        iaiso_consent_issue((const uint8_t *)"k-0123456789abcdef0123456789abcdef", 32, "iaiso", who, sc, 1, NULL, NULL, 1000, 60, "j", tokens[i], sizeof tokens[i]);
    }
    pthread_t t[THREADS];
    for (long i = 0; i < THREADS; i++) pthread_create(&t[i], NULL, worker, (void *)i);
    int fails = 0;
    for (int i = 0; i < THREADS; i++) { pthread_join(t[i], NULL); fails += bad[i]; }
    printf("test_threads: %s (%d crossed or failed verifications of %d)\n", fails ? "FAILED" : "ok", fails, THREADS * 2000);
    return fails ? 1 : 0;
}
