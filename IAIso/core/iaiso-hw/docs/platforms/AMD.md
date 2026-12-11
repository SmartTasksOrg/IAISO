# AMD GPUs

**Status:** implemented and tested against a stub library only; not yet read on Radeon or Instinct hardware. AMD
processors are covered in [X86.md](X86.md).

## Code

| What | Where |
|---|---|
| Layer 0 energy provider in C (AMD SMI loaded at run time; Linux bare metal) | [`iaiso-hw/src/gpu/amd/amdsmi.c`](../../src/gpu/amd/amdsmi.c) |
| `AmdSmiBackend` in Python | [`iaiso-integrations/.../gpu/amd/amdsmi.py`](../../../iaiso-integrations/src/iaiso_integrations/gpu/amd/amdsmi.py) |

Readings are labelled `measured` only when the library is root-owned, not writable by others, and not the test stub.

## Tested in CI

| Job | What runs |
|---|---|
| `iaiso-hw (x86_64)` | `tests/test_amd.c` against a stub AMD SMI (index handling, missing counters, partial reads) |
| `iaiso-integrations (main)` | `tests/test_amd.py` |

## Not proven yet

- Any reading on Radeon or Instinct hardware.
- AMD documents the energy counter for bare-metal Linux only; in a VM guest the provider reports that no energy counter
  is available rather than guessing.
- Windows Radeon (ADLX) is not built.
