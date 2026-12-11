# IAIso Pressure Gauge (IPG) — Normative Specification

**Version: 1.0** · Battle 4 (2026-12-11), decisions B4-IPG-D01…D13, clarified after the independent verifier (B4-VER)

The pressure gauge turns readings from any layer of a computing stack — a SoC's firmware flags, a switch's buffer
watermarks, a NIC's error counters, a hypervisor's CPU-ready time — into one number in `[0, 1]`, with the same
arithmetic in every implementation. Each signal says where its value came from and how trustworthy it is.

The gauge is a **read-only governance channel**. It does not change the pressure engine
([`../pressure/README.md`](../pressure/README.md)), and every existing vector is unchanged. It is not a safety
function: firmware thermal limits, PFC, AVS and operating-system schedulers stay in charge of protecting hardware.

Floating-point results are compared within `1e-9` absolute tolerance.

## 1. Reading

A **reading** is a `GaugeConfig` plus a list of **signals**. Evaluating a reading gives a `GaugeResult` (§6).

### 1.1 GaugeConfig

| Field                  | Type            | Default         | Rule                                  |
|------------------------|-----------------|-----------------|---------------------------------------|
| `now`                  | real (seconds)  | required        | finite                                |
| `max_age`              | real (seconds)  | `10`            | `> 0`                                 |
| `future_skew`          | real (seconds)  | `1`             | `≥ 0`                                 |
| `fail_policy`          | string          | `"fail_closed"` | `"fail_closed"` or `"exclude"`        |
| `required`             | list of ids     | `[]`            | each a valid id (§1.2 `id` rules)     |
| `elevated_threshold`   | real            | `0.5`           | `0 ≤ elevated < escalation ≤ 1`       |
| `escalation_threshold` | real            | `0.85`          | as above                              |

A config that breaks a rule is rejected as a whole (`config_error`); nothing is evaluated.

### 1.2 Signal (every class)

| Field        | Type   | Rule |
|--------------|--------|------|
| `id`         | string | non-empty, at most 128 characters (code points), no U+0000, not starting with `#` (reserved, §3), unique within the reading |
| `class`      | string | `occupancy`, `rate`, `state`, `work` or `metadata` |
| `provenance` | string | `measured`, `simulated`, `replayed` or `emulated` |
| `ts`         | real   | seconds, finite: when the value was read |
| `weight`     | real   | optional, default `1`, `0 ≤ weight ≤ 1` |
| `max_age`    | real   | optional, overrides the config's, `> 0` |
| `source`, `layer`, `unit`, `read_semantics` | string | optional, informational (`read_semantics` see §2.1) |

### 1.3 Reading documents and implementation limits

- A reading document is JSON text (RFC 8259) in UTF-8. Strings must be well-formed: no invalid UTF-8 and no lone
  surrogate (raw or as a `\u` escape). Object keys must not contain U+0000. NaN and Infinity are not JSON numbers.
- No duplicate keys in any object; behaviour for duplicate keys is undefined.
- "Integer" means a JSON number with an integral value: `5` and `5.0` are the same integer.
- Every number must fit IEEE-754 binary64: a number whose value overflows it (`1e309`, a 400-digit integer) makes
  the document invalid.
- An invalid document is rejected whole with an error, never evaluated: an implementation must never return a gauge
  for it. The Python reference does this in `iaiso.gauge.loads` / `evaluate_json`, the C reference in
  `iaiso_gauge_evaluate_json`.
- An implementation may also reject, whole and with an error, a valid document beyond its own limits. The C
  reference's limits: 4096 signals or required ids; nesting depth 64; a number token of at most 63 characters
  (so `1e70`, not a 70-digit integer). Conformance vectors stay inside these limits.

## 2. Signal classes

`occupancy`, `rate` and `state` **contribute** to the gauge. `work` and `metadata` are carried (listed under
`observed`) but **never contribute**: work counters keep feeding the physical channel of the pressure engine, and
temperature is metadata, because IAIso does not do thermal protection.

### 2.1 occupancy — a level against a capacity

Fields: `value` (real `≥ 0`), `capacity` (real `> 0`), `low` (default `0.5`), `high` (default `0.9`),
`0 ≤ low < high ≤ 1`, `read_semantics` (optional, below).

```
u = min(value / capacity, 1)
g = clamp((u - low) / (high - low), 0, 1)
```

`value > capacity` adds the flag `<id>:over_capacity`. Watermarks are occupancy. `read_semantics` is one of
`instantaneous` (default), `periodic_watermark` (the highest level since the last read, cleared on read) or
`persistent_watermark` (the highest level since a manual clear). A persistent watermark adds the flag
`<id>:persistent_watermark`, because it can hold an old peak for days; pressure should come from periodic ones.

### 2.2 rate — events per second from a counter

Fields: `count`, `prev_count` (non-negative integers), `prev_ts` (real), `width` (integer `1…64`, default `64`),
`scale` (real `> 0`, events per second). A counter is a JSON integer up to `2^53 − 1` (the largest a binary64 holds
exactly), or a string of 1 to 20 decimal digits for the full 64-bit range (implementations parse it exactly). Both
counts must be `< 2^width`.

```
dt = ts - prev_ts                      (dt ≤ 0 is invalid: bad_interval)
if count ≥ prev_count:  d = count - prev_count
elif width < 64:        d = count + 2^width - prev_count        (wrap)
else:                   reset: g = 0 for this interval, id listed under "resets"
r = d / dt
g = 1 - exp(-r / scale)
```

A 64-bit counter going backwards is a reset (a driver reload, a counter clear), not a wrap: treating it as a wrap
would turn a routine clear into a full-scale spike.

### 2.3 state — a named condition

Fields: `value` (string), `states` (object, name → real in `[0, 1]`; default `{"ok": 0, "degraded": 0.5, "failed": 1}`).
`g = states[value]`. A value not in the table is invalid (`unknown_state`).

### 2.4 work, metadata

`value` of any JSON type. Only `id` (step 1, including `duplicate_id`) and `class` are checked; a work or metadata
signal is never invalid for its other fields, never stale, never contributes, and does not count towards `provenance`.

## 3. Validation, staleness, missing signals

Each contributing signal is checked in this order. The first failure gives its reason code:

1. `id`: `missing_id` (the signal is then named `#<index>`, 0-based); `duplicate_id` (every signal sharing the id;
   the id is listed once)
2. `class`: `bad_class` · `provenance`: `bad_provenance` · `ts`: `bad_ts` · `weight`: `bad_weight` · `max_age`: `bad_max_age`
3. class fields in the order listed in §2: `bad_value`, `bad_capacity`, `bad_thresholds`, `bad_read_semantics`;
   `bad_count` (either count), `bad_width`, `bad_count` (a count `≥ 2^width`), `bad_scale`, `bad_interval`;
   `bad_states`, `unknown_state`
4. `ts > now + future_skew`: `future_timestamp`

A valid signal is **stale** when `now - ts > max_age`.

Each id in `required` that no signal carries (whatever its class) is **missing**.

With `fail_policy = "fail_closed"` an invalid, stale or missing signal contributes `w × 1`, where `w` is the signal's
`weight` if it is present and a number in `[0, 1]` (whatever else failed), else `1`; a `duplicate_id` contributes `1`,
and a missing required id `1`. With `"exclude"` it contributes nothing. Either way it is listed. Nothing is
silently zero.

## 4. Gauge value

```
contribution(s) = w × g     (or w × 1 / nothing, per §3)
G = max over contributions  (0 when there are none)
```

- `dominant`: the id with the largest contribution; ties go to the smallest id (code-point order); `null` when `G = 0`.
- `provenance`: the least trusted kind among valid contributing signals (fresh or stale), in the order
  `measured < simulated < replayed < emulated` (the iaiso-hw `iaiso_hw_kind` order); `null` when there are none.
- `band`: `high` when `G ≥ escalation_threshold − ε`, `elevated` when `G ≥ elevated_threshold − ε`, else `nominal`,
  with `ε = 1e-9` (B4-IPG-D12). A gauge that is exactly on a threshold in real arithmetic can be one rounding step
  below it in floating point (`(0.7 − 0.5) / 0.4 = 0.49999999999999994`); the tolerance makes every implementation
  agree on the band.

The maximum is deliberate: a gauge shows the worst bottleneck. A mean would hide one saturated queue behind many idle ones.

## 5. Aggregation

From device to node, the gauge is the maximum of the device gauges. Above a node — fleet, organisation, jurisdiction —
a **summary** is reported, and a policy profile chooses which statistic governs:

```
input:  readings [{gauge in [0,1], provenance or null}, ...] (n ≥ 1, each an object), threshold in [0, 1] (default 0.85)
n, max, mean = sum / n,
p95 = the k-th smallest gauge with k = ceil(0.95 × n)       (nearest rank)
count_at_or_above = number of gauges ≥ threshold − ε      (ε = 1e-9, as for bands)
provenance = least trusted non-null provenance, or null
```

An empty list, a reading that is not an object, a gauge outside `[0, 1]`, an unknown provenance or a threshold
outside `[0, 1]` is an error.

## 6. GaugeResult

```json
{"gauge": 0.75, "band": "elevated", "dominant": "q3",
 "provenance": "replayed",
 "contributions": {"q3": 0.75, "pfc": 0.1},
 "stale": [], "invalid": [{"id": "x", "reason": "bad_capacity"}], "missing": [],
 "resets": [], "flags": ["q3:over_capacity"], "observed": ["cpu_temp"]}
```

`contributions` holds every contributing id that contributed, including fail-closed ones. Lists are sorted (by id,
then reason). Schema: [`reading.schema.json`](reading.schema.json). Vectors: [`vectors.json`](vectors.json).

## 7. Conformance

An implementation conforms when it passes every vector in `vectors.json`:
- `kind: "evaluate"` vectors compare the whole `GaugeResult`, numbers within the tolerance;
- `kind: "config_error"` vectors expect the config to be rejected;
- `kind: "aggregate"` vectors compare the summary.

Reference implementations: `iaiso.gauge` (Python, `iaiso-python`) and `iaiso_gauge_evaluate_json` / `iaiso_gauge_aggregate_json` in `iaiso_hw.h` (C99, `iaiso-hw`).

## 8. What this does not claim

Default thresholds (`low`, `high`, `scale`) are placeholders until they are calibrated on real traces for each signal
family (B4-IPG-Q01). A gauge built from `simulated`, `replayed` or `emulated` signals says so in `provenance`. Nothing
here is validated on hardware unless an evidence report says so.
