"""Python binding for iaiso-arm (ctypes over libiaiso_arm.so's flat C API, include/iaiso_capi.h).

    from iaiso_arm import Governor
    g = Governor(logical={"escalation_threshold": 0.8}, physical={}, provider="auto")
    outcome = g.step(tokens=500, tool_calls=1)      # "ok" | "escalated" | "released" | "locked"
    g.events                                          # [(kind, execution_id, timestamp, data_dict), ...]

`to_iaiso_events()` converts the captured events to `iaiso.audit.AuditEvent` objects so they can go to any sink
of the Python SDK (JSONL, webhook, SIEM). The library is found through IAISO_ARM_LIB or next to this package.
"""
from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path

__all__ = ["Governor", "IaisoArmError", "library_version"]

OUTCOMES = ("ok", "escalated", "released", "locked")
LIFECYCLES = ("init", "running", "escalated", "released", "locked")
_EVENT_FN = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_double, ctypes.c_char_p)


class IaisoArmError(RuntimeError):
    pass


def _load() -> ctypes.CDLL:
    cands = [os.environ.get("IAISO_ARM_LIB", "")]
    here = Path(__file__).resolve().parent
    cands += [str(here / "libiaiso_arm.so"), str(here.parents[1] / "build" / "host" / "libiaiso_arm.so")]
    for c in cands:
        if c and Path(c).exists():
            lib = ctypes.CDLL(c)
            break
    else:
        raise IaisoArmError("libiaiso_arm.so not found (set IAISO_ARM_LIB or run `make` in iaiso-arm)")
    lib.iaiso_capi_new.restype = ctypes.c_void_p
    lib.iaiso_capi_new.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
                                   _EVENT_FN, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
    lib.iaiso_capi_step.restype = ctypes.c_int
    lib.iaiso_capi_step.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64,
                                    ctypes.c_char_p, ctypes.c_char_p]
    for name, res, args in (("iaiso_capi_set_time", None, [ctypes.c_void_p, ctypes.c_double]),
                            ("iaiso_capi_set_timestamp_zero", None, [ctypes.c_void_p]),
                            ("iaiso_capi_reset", None, [ctypes.c_void_p]),
                            ("iaiso_capi_pressure", ctypes.c_double, [ctypes.c_void_p, ctypes.c_int]),
                            ("iaiso_capi_lifecycle", ctypes.c_int, [ctypes.c_void_p, ctypes.c_int]),
                            ("iaiso_capi_layer0_locked", ctypes.c_int, [ctypes.c_void_p]),
                            ("iaiso_capi_provider_kind", ctypes.c_char_p, [ctypes.c_void_p]),
                            ("iaiso_capi_canonical", ctypes.c_int, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t]),
                            ("iaiso_capi_free", None, [ctypes.c_void_p]),
                            ("iaiso_capi_version", ctypes.c_char_p, [])):
        f = getattr(lib, name)
        f.restype, f.argtypes = res, args
    return lib


_LIB: ctypes.CDLL | None = None


def _lib() -> ctypes.CDLL:
    global _LIB
    if _LIB is None:
        _LIB = _load()
    return _LIB


def library_version() -> str:
    return _lib().iaiso_capi_version().decode()


def _count(name: str, v) -> int:
    # same rule as spec/pressure/hostile.json: a non-negative int, never bool/float/str/None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > 2**53 - 1:
        raise ValueError(f"{name} must be a non-negative int <= 2**53-1, got {v!r}")
    return v


class Governor:
    """One governed execution: the logical spec engine, plus Layer 0 when `physical` is given."""

    def __init__(self, logical: dict | None = None, physical: dict | None = None, provider: str = "auto",
                 execution_id: str = "exec", manual_clock: bool = False):
        self.events: list = []
        self._cb = _EVENT_FN(self._on_event)    # keep a reference: ctypes callbacks must outlive the handle
        err = ctypes.create_string_buffer(256)
        self._h = _lib().iaiso_capi_new(json.dumps(logical or {}).encode(),
                                        None if physical is None else json.dumps(physical).encode(),
                                        provider.encode(), execution_id.encode(), int(manual_clock), self._cb, None,
                                        err, len(err))
        if not self._h:
            raise IaisoArmError(err.value.decode() or "iaiso_capi_new failed")

    def _on_event(self, _ctx, kind, execution_id, ts, data):
        self.events.append((kind.decode(), execution_id.decode(), ts, json.loads(data.decode())))

    def set_time(self, t: float) -> None:
        _lib().iaiso_capi_set_time(self._h, float(t))

    def zero_timestamps(self) -> None:
        _lib().iaiso_capi_set_timestamp_zero(self._h)

    def step(self, tokens: int = 0, tool_calls: int = 0, depth: int = 0, tag: str | None = None,
             model: str | None = None) -> str:
        o = _lib().iaiso_capi_step(self._h, _count("tokens", tokens), _count("tool_calls", tool_calls),
                                   _count("depth", depth), tag.encode() if tag else None,
                                   model.encode() if model else None)
        return OUTCOMES[o]

    def reset(self) -> None:
        _lib().iaiso_capi_reset(self._h)

    @property
    def pressure(self) -> float:
        return _lib().iaiso_capi_pressure(self._h, 0)

    @property
    def physical_pressure(self) -> float | None:
        p = _lib().iaiso_capi_pressure(self._h, 1)
        return None if p < 0 else p

    @property
    def lifecycle(self) -> str:
        return LIFECYCLES[_lib().iaiso_capi_lifecycle(self._h, 0)]

    @property
    def layer0_locked(self) -> bool:
        return bool(_lib().iaiso_capi_layer0_locked(self._h))

    @property
    def provider_kind(self) -> str:
        return _lib().iaiso_capi_provider_kind(self._h).decode()

    def canonical_config(self, profile_id: str = "") -> str:
        buf = ctypes.create_string_buffer(4096)
        n = _lib().iaiso_capi_canonical(self._h, profile_id.encode(), buf, len(buf))
        if n < 0:
            raise IaisoArmError("canonical config does not fit")
        return buf.value.decode()

    def to_iaiso_events(self) -> list:
        from iaiso.audit import AuditEvent
        return [AuditEvent(execution_id=x, kind=k, timestamp=ts, data=d) for k, x, ts, d in self.events]

    def close(self) -> None:
        if getattr(self, "_h", None):
            _lib().iaiso_capi_free(self._h)
            self._h = None

    def __del__(self):
        try:
            self.close()
        except Exception:  # noqa: BLE001 - interpreter shutdown
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
