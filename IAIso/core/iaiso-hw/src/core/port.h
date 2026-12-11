/* Freestanding shims (ARM-D05). In a freestanding build (-ffreestanding -DIAISO_FREESTANDING) there is no libc:
 * the few memory functions crypto.c needs map to compiler builtins, which GCC and Clang lower to inline code or
 * to the memcpy/memset symbols every bare-metal runtime provides. Only crypto.c is freestanding-clean in 0.1.x;
 * the engine, policy and JSON code need snprintf/strtod and therefore a C library (newlib or picolibc).
 * SPDX-License-Identifier: Apache-2.0 */
#ifndef IAISO_PORT_H
#define IAISO_PORT_H
#ifdef IAISO_FREESTANDING
#define memcpy(d, s, n) __builtin_memcpy((d), (s), (n))
#define memset(d, c, n) __builtin_memset((d), (c), (n))
#else
#include <string.h>
#endif
#endif
