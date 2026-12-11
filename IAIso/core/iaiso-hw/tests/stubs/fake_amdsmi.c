/* Test stub for the amdsmi provider (battle 3 round 4). NOT AMD SMI: it exports iaiso_fake_amdsmi, so readings are
 * labelled simulated. One socket with an AMD CPU (ignored) and two AMD GPUs. GPU 0: 15.3 uJ per count, +1000 counts
 * per read. GPU 1: 1.0 uJ per count, +250 counts per read. Env: IAISO_FAKE_AMDSMI_BACKWARDS=1 makes GPU 0's counter go
 * backwards; IAISO_FAKE_AMDSMI_NOENERGY=1 makes GPU 1 report "not supported" (a VM guest).
 * SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <stdlib.h>

int iaiso_fake_amdsmi = 1;
static uint64_t acc[2] = {5000, 100};
static int sock_tag, h[3];

int amdsmi_init(uint64_t flags) { return (flags & 2) ? 0 : 2; }
int amdsmi_shut_down(void) { return 0; }
int amdsmi_get_socket_handles(uint32_t *n, void **out) { if (out && *n >= 1) out[0] = &sock_tag; *n = 1; return 0; }
int amdsmi_get_processor_handles(void *s, uint32_t *n, void **out) {
    if (s != &sock_tag) return 2;
    if (out && *n >= 3) { out[0] = &h[0]; out[1] = &h[1]; out[2] = &h[2]; }
    *n = 3; return 0;
}
int amdsmi_get_processor_type(void *p, int *t) { *t = p == &h[0] ? 2 /* AMD CPU */ : 1 /* AMD GPU */; return 0; }
int amdsmi_get_energy_count(void *p, uint64_t *e, float *res, uint64_t *ts) {
    int g = p == &h[1] ? 0 : p == &h[2] ? 1 : -1;
    if (g < 0) return 2;
    if (g == 1 && getenv("IAISO_FAKE_AMDSMI_NOENERGY")) return 2;
    if (g == 0 && getenv("IAISO_FAKE_AMDSMI_BACKWARDS")) acc[0] -= 10; else acc[g] += g ? 250 : 1000;
    *e = acc[g]; *res = g ? 1.0f : 15.3f; *ts = 0; return 0;
}
