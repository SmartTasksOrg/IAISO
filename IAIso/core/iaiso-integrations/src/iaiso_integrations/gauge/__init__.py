"""Pressure Gauge adapters (battle 4): turn a layer's telemetry into IAIso Pressure Gauge 1.0 signals.

    from iaiso_integrations.gauge.broadcom.soc import SocAdapter
    reading = SocAdapter().read()             # AdapterReading(signals=[...], unavailable={...})
    result = reading.evaluate(now=time.time()) # iaiso.gauge.evaluate -> {"gauge": ..., "band": ..., ...}

Contract (B4-SOC-D07): an adapter never raises because a source is missing and never invents a value. What it could
not read is listed in `unavailable` with the reason; with the gauge's default `fail_closed` policy, a signal the
operator lists as required and the adapter could not read drives the gauge to 1.

Provenance (B4-SOC-D06, the iaiso-hw rule): "measured" only from the host's default devices and /sys; any root or
device override is "simulated"; parsing captured text is "replayed".
"""
from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar

__all__ = ["AdapterReading", "label_for", "strict_input", "finite", "MALFORMED"]

# Exceptions that hostile or malformed input can raise from parsing code (independent verifier M6). A parser
# (parse_*, from_sonic, from_json, report_from_gpu_sample) turns them into ValueError; a reader or sampler that
# documents "never raises" turns them into an `unavailable` entry instead.
MALFORMED = (TypeError, AttributeError, KeyError, IndexError, RecursionError, OverflowError, ValueError)
_F = TypeVar("_F", bound=Callable[..., Any])


def strict_input(fn: _F) -> _F:
    """Parsers raise ValueError, and only ValueError, on malformed input (B4-VER-M6)."""
    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except ValueError:
            raise
        except MALFORMED as e:
            raise ValueError(f"malformed input: {type(e).__name__}: {str(e)[:120]}") from e
    return wrapper  # type: ignore[return-value]


def finite(x: Any) -> bool:
    """A JSON number usable as a binary64: int or float, not bool, finite. Never raises (10**400 is not finite)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(float(x))
    except OverflowError:
        return False


@dataclass
class AdapterReading:
    signals: list[dict] = field(default_factory=list)
    unavailable: dict[str, str] = field(default_factory=dict)

    def extend(self, other: "AdapterReading") -> "AdapterReading":
        self.signals.extend(other.signals)
        self.unavailable.update(other.unavailable)
        return self

    def evaluate(self, now: float, **config: Any) -> dict:
        """Evaluate these signals with iaiso.gauge (spec/gauge). config: GaugeConfig fields other than now."""
        from iaiso.gauge import evaluate
        return evaluate({"now": now, **config}, self.signals)


def label_for(default: bool, replayed: bool = False) -> str:
    """Provenance for an adapter reading: replayed > simulated (non-default source) > measured."""
    if replayed:
        return "replayed"
    return "measured" if default else "simulated"
