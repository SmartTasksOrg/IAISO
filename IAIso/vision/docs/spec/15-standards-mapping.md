# Section 15: External Systems & Standards Mappings

IAIso defines the "governance plumbing" for integrating mechanical containment into existing
enterprise infrastructure, and maps its controls to the AI-governance and security standards in
force as of December 2026.

> These are **reference designs** and standards mappings — supporting technical controls and audit
> evidence, **not** a compliance product, and not legal advice. The built, tested integrations live
> in [`core/iaiso-integrations`](../../../core/iaiso-integrations); the enterprise connectors below
> (Okta, Splunk, SAP, ServiceNow) are reference designs, not shipping packages.

## 1. Enterprise governance plumbing (reference designs)

Maps enterprise signals to the IAIso pressure model so agents operate within existing security
stacks.

| Category | Integration target | Pressure signal | Release action |
|---|---|---|---|
| Identity (IAM) | Okta / AWS IAM | `action_authority` | Revoke workload token & sever active session |
| Security (SIEM) | Splunk / Sentinel | `violation_count` | Trigger SOAR playbook & isolate compute node |
| Data (ERP) | SAP / DLP | `data_reach_score` | Wipe context buffer & lock record access |
| Platform (Ops) | Kubernetes | `compute_cap` | Kill pod / scale to zero / hard timeout |
| ITSM (Workflow) | ServiceNow / Jira | `escalation_status` | Create incident task & halt execution |

## 2. Standards alignment

IAIso's controls map to recognised AI-governance and security standards. Per-package crosswalks
live in each component's `COMPLIANCE-CROSSWALK.md`.

| IAIso element | Maps to | What it supports |
|---|---|---|
| Layer 0 containment + hardware-kill | NIST SC/SI · ISO 27001 A.8 · EU AI Act Art.15 | Out-of-process enforcement, measured boot, safe terminal tier |
| Escalation / multi-party approval | EU AI Act Art.14 · Colorado AI Act | A human approves high-impact actions before they execute |
| Pressure model (bounded accumulation) | NIST AI RMF (Measure / Manage) | Compute and action growth is capped, not merely monitored |
| Consent & permissions (fail-closed) | NIST AC-2 · ISO 27001 A.5.15–5.18 · ISO 42001 | Convergent, revocable, least-privilege agent access |
| Hash-chained audit | NIST AU · ISO 27001 A.5 · ISO 42001 | Tamper-evident "why was this allowed?" evidence |
| Agent-action gating | OWASP Agentic Top 10 (2026) | Irreversible-action control, excessive-agency limits |

> **Correction:** earlier drafts of this section referenced a "UN Planetary AI Insurance Consortium
> (PAIC)" and a "Planetary Mode." No such body or program exists; that framing has been removed and
> replaced with the real standards above.

Powered by SmartTasks.
