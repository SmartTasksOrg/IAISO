# Changelog

## 0.1.0 (experimental)

First release, built in battle 2 (rounds 1-7, every change a governed STAPP). See `docs/RELEASE_GATES.md` for the
release decision per package, the gates and the not-proven list.

- `core`: `ActionGovernor` over the `iaiso` engine; approvals (digest-bound, single use, expiring), hash-chained
  audit with `iaiso-audit verify`, tighten-only profiles.
- `ot`: `ConduitGateway` with OPC UA and Modbus adapters, one-way publisher, simulated plant and demo; four draft
  profiles. Review fixes OT-D01..D09.
- `cnc`: MTConnect and umati readers, NC program checks (ISO and a Klartext subset), governed upload over a DNC share
  or OPC UA FileSystem, HEIDENHAIN mapping template (unverified), EU Machinery Regulation draft profile. Review
  fixes CNC-D01..D07.
- `agents`: `ToolGate` and adapters for MCP, LangGraph, CrewAI, AutoGen, AG2, OpenAI Agents SDK, Claude Agent SDK and
  the SmartTasks family. Review fixes AG-D01..D05.
- `kits`: read-only OT and CNC kits; `bundle` for sending results back with redaction.
- Independent verification (round 7) found 12 defects, all fixed with tests that failed first: CNC-D08 (dialect
  chosen from a comment skipped every ISO check; arcs, transforms, offsets, modes, macros, Q parameters escalate),
  CNC-D09 (non-UTF-8 XML), OT-D10 (Modbus rounding past max and max_step), OT-D11 (rejected approval still
  valid; second approver overwrote the first), OT-D12 (NaN policy limits; a faulty tag did not block its site),
  AG-D06 (Claude hook failed open on a malformed approval), AG-D07 (escalation wording), AG-D08 (MCP name
  collisions), AG-D09 (dict schemas, injectable argument), KIT-D01 (bundler leaks), CI-D01 (test step could not fail).
- The verifier's re-check: CNC-D10 (I/J-only full circles, G90.1, G16, G12/G13, G59.x, G92.x, threading, codes from
  variables, arcs after G28; Klartext CC/C/CR/APPR/DEP arcs and unknown blocks; cycle 200-299 parameters checked
  instead of escalating every Q line; `G28 G91 Z0`; `ProgramRules.semicolon`), AG-D10 (one-to-one tool scopes: a
  token for `read_file` could run `read.file`), OT-D13 (empty or agent rejection), KIT-D02 (quoted and unknown
  secret settings, .netrc, URL credentials, zero-padded IPs, symbolic links).
- Third check: AG-D11 (hashed scopes of long names could be forged by a short name), CNC-D11 (incremental arcs after
  `G28 G91 Z0`, Klartext circles outside XY, radii and lengths from Q, SEL/CALL SELECTED PGM, FUNCTION blocks, S on
  any block, cycle 200-299 XY centre/size, Z planes and every feed checked, other cycle parameters escalate;
  `ProgramRules.machine` so G76 is fine boring on a mill), KIT-D03 (URL credentials before punctuation, a regression
  of KIT-D02; command-line, XML, escaped and pw/pin/hmac/response secrets).
- Final check: CNC-D12 (`CYCL CALL POS` coordinates checked against the envelope), KIT-D04 (GitHub, Slack, GitLab,
  Google and `sk-` style tokens, and `token <value>`, redacted without a setting name).
- **Scopes changed (AG-D10, AG-D11):** consent tokens for tool names containing `-` or any character other than
  letters, digits and `_` must be reissued with the scopes `tool_scope(name)` returns (`get-weather` ->
  `tool.get--weather`).
- Hardening: hypothesis fuzzing, concurrency and secret-leak tests, threat model, pinned constraints, CI job
  `integrations`, SC-D01 (install lines).
