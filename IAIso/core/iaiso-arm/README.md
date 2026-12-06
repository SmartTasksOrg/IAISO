# iaiso-arm

IAIso for the Arm stack, in C99. Status: **0.1.0, experimental.**

It has two halves:

1. **A conformant core**: the pressure engine (1.x and 2.0 semantics), consent tokens (HS256), audit events and
   policy validation. It runs the same spec vectors as every other port.
2. **An Arm Layer 0**: hardware signal providers, a physical pressure channel, attestation binding and actuators.
   This half arrives in later rounds of the sprint battle; see `docs/DESIGN.md`.

## Build and test

```bash
make test         # host build + every conformance vector
make test-qemu    # aarch64 static build, run under qemu-aarch64 (emulated, not silicon)
make sanitize     # ASan + UBSan build and run
```

Requirements: a C99 compiler; for `test-qemu`, `aarch64-linux-gnu-gcc` and `qemu-aarch64-static`.

## Conformance

| Section | Vectors | x86_64 | aarch64 (QEMU user mode) |
|---|---|---|---|
| pressure (`vectors.json`, 1.x semantics) | 20 | 20 | 20 |
| pressure-v2 (`vectors-2.json`, 2.0 semantics) | 13 | 13 | 13 |
| hostile (`hostile.json`) | 22 | 22 | 22 |
| events | 7 | 7 | 7 |
| consent | 23 | 23 | 23 |
| policy | 22 | 22 | 22 |

What the vectors do not prove:

- **RS256 is not implemented.** `spec/consent/README.md` section 1 makes RS256 a MUST. iaiso-arm verifies HS256
  only and rejects every other `alg`, including `none`. It passes all consent vectors because they are HS256.
- **QEMU is not silicon.** The aarch64 column is emulated execution of real aarch64 code.
- **Freestanding scope.** Only `src/crypto.c` builds with `-ffreestanding` and no C library (`make freestanding`).
  The engine, JSON and policy code need `snprintf`/`strtod`, so firmware and RTOS targets need newlib or picolibc.
  That combination has not been built yet.

## Behaviour that differs from the Python reference

- Event tags longer than 200 bytes are cut on a UTF-8 boundary and the event carries `"tag_truncated": true`.
  The engine renders events into a fixed buffer and must not drop the audit fields.
- Lifetime totals saturate at 2^64-1 instead of wrapping, so a cap cannot be bypassed.
- Event timestamps are Unix wall time by default; conformance runs pin them to 0.

## Using the engine

```c
#include "iaiso_arm.h"

static double now(void *ctx) { (void)ctx; return monotonic_seconds(); }
static void sink(void *ctx, const iaiso_event *ev) { (void)ctx; puts(ev->data_json); }

iaiso_config cfg;
iaiso_config_default(&cfg);            /* 2.0 semantics */
iaiso_engine e;
char err[IAISO_ERR_LEN];
if (iaiso_engine_init(&e, &cfg, "exec-1", now, NULL, sink, NULL, err)) { /* err names the field */ }
iaiso_step_input in = { .tokens = 500, .tool_calls = 1 };
switch (iaiso_engine_step(&e, &in)) {
case IAISO_ESCALATED: /* ask a human */ break;
case IAISO_RELEASED: case IAISO_LOCKED: /* stop */ break;
default: break;
}
```

The engine never allocates in `iaiso_engine_step`. Events are rendered into a buffer inside the engine and passed
to the sink as complete JSON objects. One engine per execution; engines are not thread-safe.

## License

Apache-2.0, like the rest of IAIso.
