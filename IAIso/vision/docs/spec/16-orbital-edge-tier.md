# Section 16: Orbital & disconnected-edge tier

The IAIso Layer-0 governor runs unchanged on compute that is power- and
thermal-bound, link-intermittent and physically unreachable — the defining
conditions of orbital and remote-edge nodes. This tier is a deployment profile and
three adapters, not a new core: the pressure engine, attestation anchor, egress
bridge, trust triage and hardware-kill tier already match these constraints.

> **Status.** The three adapters below have a working, stdlib-only reference
> implementation in [`iaiso-layer0-governor`](https://github.com/SmartTasksOrg/iaiso-layer0-governor)
> under `governor/orbital/`, with tests (`tests/test_orbital.py`). No satellite
> hardware is assumed — the telemetry reader degrades to safe defaults when nothing
> is bound. Constellation-scale deployment is forward-looking.

## Landscape (as of December 2026)

Orbital compute stopped being hypothetical in the last year: Axiom Space launched
orbital data-center nodes to low-Earth orbit in January 2026; Starcloud flew an
NVIDIA H100 in orbit; Google's Project Suncatcher put TPUs in orbit; and SpaceX has
filed for a large orbital-compute constellation, with deployment targeted from
around 2028. These nodes already buffer data and make decisions autonomously when
the ground link drops — which is exactly IAIso's premise.

## Why the primitives fit

| Governor primitive | Orbital / disconnected-edge constraint | What it governs |
|---|---|---|
| Energy/thermal pressure → graduated throttle | Solar power with eclipse cycling; radiative-only cooling, no water loop | Caps GPU/TPU draw by measured watts and junction temperature; sheds before thermal runaway |
| Autonomous, fail-closed decisions | Downlink drops for minutes to hours; no ground operator in the loop | Keeps governing locally; buffers and defers instead of failing open |
| Attestation / measured boot | Node is physically unreachable; no technician visit | Proves the node runs the pinned, unmodified image before admitting work |
| Trust triage (self / judge / jury) | Radiation bit-flips and single-event upsets; node compromise | Flags a node whose self-report diverges from independent measurement |
| Egress + consent gating | Scarce, costly downlink; data classification and sovereignty | Governs what leaves, at what risk tier, fail-closed on revoked consent |
| Hardware-kill terminal tier | Unrecoverable node; no drive to pull | Safe remote crypto-erase or attestation-revoke (power-off carries an availability cost) |

## The three adapters (reference implementation: `governor/orbital/`)

1. **`OrbitalTelemetryReader`** — maps a satellite's power/thermal envelope to the
   Layer-0 power/thermal pressure dimensions. Eclipse collapses the power cap to the
   battery budget, so the same load raises pressure. Unreadable or absent telemetry
   degrades to a nominal, zero-over-pressure state — never a false "all clear."
2. **`DownlinkGovernor`** — governs downlink egress by ground-station contact window,
   per-window bandwidth budget, endpoint risk tier × host pressure, and **fail-closed
   consent** (checked first). Outside a window or over budget it *defers* to the next
   contact rather than failing open.
3. **`ConstellationReconciler`** — flags a node whose self-report diverges from what
   its peers measure (a radiation-fault or compromise signal), composing the
   more-severe of the node's own verdict and the divergence verdict — the same
   compose rule used to reconcile a stateless verb with a stateful outcome.

## Near-term versus speculative

- **Near-term, real today.** Layer-0 as the on-node resource governor on existing
  orbital edge nodes (Axiom's nodes run Red Hat Device Edge, which the out-of-process
  governor sits under). Government and defense payloads are the strongest pull —
  attestation plus data-sovereignty governance is effectively mandatory where the
  node cannot be inspected. That path is ITAR / export-controlled and carries heavy
  compliance weight.
- **Speculative, 2028 and later.** Suncatcher- and SpaceX-scale constellations as one
  distributed compute fabric, with cross-node pressure reconciliation across a mesh.
  Economics still gate it: Google's own analysis put orbital power near $14,700 per
  kilowatt-year against $570–3,000 terrestrial.

## What it does not solve

Radiation hardening and radiative cooling remain the gating physics. The governor
governs *around* those limits; it does not remove them.

Powered by SmartTasks.
