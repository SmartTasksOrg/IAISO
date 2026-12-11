# Fleet evidence: battle sandbox, 2026-12-10

These runs went through the real fleet path: node agent 1.3.0, pairing, signed requests, allowlisted jobs, and
signed replies verified by `control_center.fleet_lab` before storage. They ran on the battle's build machine, a KVM
guest (CPUID `KVMKVMKVM`, Intel Xeon) with no perf, RAPL, GPU or energy source. The checkout was IAIso commit
`71d5fa6`, the round-5 state: 244 integrations tests at that commit, against 269 in the release.

They prove the fleet path. They validate no hardware provider.

- Signed with the round-5 reply signature (body only). The release binds the signature to the request (verifier
  F01), so these files would need a re-run to verify under the new scheme.
- Logs (`output.log`, `run.log`) are left out here and kept in the battle-3 proof of work (`pow/b3/r5/live`).
