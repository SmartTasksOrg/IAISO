# iaiso — bound a cooperating AI agent in-process — pressure, consent & audit

**The reference SDK that bounds an agent's token/tool/step pressure from inside its own process and locks it when it runs away.**

```
pip install iaiso        # one command · imports out of the box
```

Keywords: bounded agent execution · AI agent pressure governance · runaway agent · token budget · in-process guardrail · consent-scoped execution · agent audit log · IAIso.

🏛 **Maps to:** NIST AI RMF MANAGE · ISO 42001 · EU AI Act Art.15 — supporting technical controls + audit evidence, **not** a compliance product (see COMPLIANCE-CROSSWALK.md; not legal advice).

---

## 🔎 Symptoms you may be seeing

- An agent **ran away — tokens, tool calls, loops** — and nothing in-process stopped it.
- You have **no bound on an agent's own resource use** per execution.
- You can't **scope an execution to a consent token** and have it enforced.
- You need an **audit trail of pressure and escalation**, not just logs.

## 👥 Who this is for

Agent framework authors and app teams who want a cooperating agent bounded from the inside (pair it with the out-of-process governor for a non-cooperating one).

## ⚠️  The problem

An agent that can loop will loop. Inside its own process, pressure from tokens, tool calls and depth has to accumulate to a threshold and lock the execution — before the loop becomes the incident.

## 🔥  The risk

| if this happens … | area | unchecked |
|---|---|:--:|
| token/tool/step runaway | Excessive Agency | ✕ unbounded |
| execution not consent-scoped | authorization | ✕ open |
| no escalation trail | audit | ✕ opaque |

## ✅  The solution

```python
from iaiso.core import PressureEngine, PressureConfig, StepInput
eng = PressureEngine(PressureConfig(escalation_threshold=0.6, max_total_tokens=100_000),
                     execution_id="exec-1", enforcement_mode="permissive")
eng.step(StepInput(tokens=3000, tool_calls=5, depth=3))   # pressure accumulates
eng.snapshot().lifecycle                                   # -> LOCKED once it escalates
```

## 🔌  Snaps into your stack

| you have | the one line |
|---|---|
| each agent step | `eng.step(StepInput(tokens=…, tool_calls=…, depth=…))` |
| the current state | `eng.snapshot()` → pressure + lifecycle |
| a consent token | `ConsentScope` / `ConsentVerifier` |
| an audit sink | `AuditSink` — every escalation recorded |

## ▶  Reproduce *your* symptom in 60 seconds

```
python -m pytest tests/test_symptoms.py -q
python tests/test_symptoms.py
```

## 🔬  Proof

```
 ✓ imports out of the box
 ✓ PressureEngine accumulates host-measurable pressure and LOCKS on escalation
 ✓ symptom tests pass — a runaway step loop locks the execution
```

## 🧩 The rest of the stack — this is one control; the family is the moat

| the gap this package doesn't close alone | the sibling that does |
|---|---|
| bound a NON-cooperating agent | **iaiso-layer0-governor** |
| wire into your framework / IdP | **iaiso-integrations** |
| turn a standard into its policy | **sf-smartpolicytranslator** |

Closure is a property of the **stack** (24 installable packages + `iaiso-layer0-governor`, the out-of-process Layer-0 enforcer) plus the infra you run (egress proxy, the hypervisor/KVM host) — not of any single package.

Part of the IAIso / Smart family. Apache-2.0.
