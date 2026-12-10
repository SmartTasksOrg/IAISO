#!/usr/bin/env bash
# iaiso-arm gate runner for CI and for any Linux machine (x86_64 or Arm).
#
#   bash tools/ci_run.sh host <out-dir>   native build: every gate, probe, auto-provider check, bench
#   bash tools/ci_run.sh qemu <out-dir>   aarch64 cross-build run under qemu-user (EMULATED, not silicon)
#
# Writes <out-dir>/results.json (same gate names as evidence/silicon/*/run-on-pi.sh, plus sanitize, tsan and fuzz),
# run.log, probe.json, conformance.json, bench.json and summary.md; appends summary.md to $GITHUB_STEP_SUMMARY when
# set. Exits 1 if any gate fails. The benchmark and the auto-provider check are recorded, never gated.
# SPDX-License-Identifier: Apache-2.0
set -uo pipefail
MODE="${1:?usage: ci_run.sh host|qemu <out-dir>}"
OUT="${2:?usage: ci_run.sh host|qemu <out-dir>}"
case "$MODE" in host|qemu) ;; *) echo "mode must be host or qemu" >&2; exit 2;; esac
PORT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$OUT" && OUT="$(cd "$OUT" && pwd)"
LOG="$OUT/run.log"; GATES="$OUT/gates.txt"
: > "$LOG"; : > "$GATES"
PY="${PYTHON:-python3}"

gate() {  # gate <name> <command...>: run, log, record pass/fail
    local name="$1"; shift
    echo "--- [$name] \$ $*" >> "$LOG"
    if "$@" >> "$LOG" 2>&1; then echo "$name=pass" >> "$GATES"; echo "[$name] pass"
    else echo "$name=fail" >> "$GATES"; echo "[$name] FAIL (see run.log)"; fi
}

cd "$PORT" || exit 2
make clean > /dev/null 2>&1

PARANOID="$(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo unknown)"
# B3 verifier F02: this script no longer changes kernel settings unless asked. CI runners (throwaway VMs) set
# IAISO_CI_TUNE_PERF=1; anywhere else, including fleet-lab jobs (whose environment the node agent filters), the
# setting is left alone and the perf gates simply report what this machine allows. When it is changed, it is put
# back on exit.
if [ "${IAISO_CI_TUNE_PERF:-0}" = 1 ] && [ "$MODE" = host ] && [ "$PARANOID" != unknown ] && [ "$PARANOID" -gt 1 ] 2>/dev/null; then
    # shellcheck disable=SC2024  # the log is ours; only sysctl needs root
    if sudo -n sysctl -qw kernel.perf_event_paranoid=1 >> "$LOG" 2>&1; then
        echo "perf_event_paranoid $PARANOID -> 1 (IAISO_CI_TUNE_PERF=1; restored on exit)" >> "$LOG"
        trap 'sudo -n sysctl -qw kernel.perf_event_paranoid="$PARANOID" >/dev/null 2>&1 || true' EXIT
    fi
fi

AUTO="not run"
if [ "$MODE" = host ]; then
    gate build make all
    gate build_tests make build/host/test_core build/host/test_hw build/host/test_profile build/host/probe build/host/test_win \
        build/host/test_energy build/host/test_amd build/host/fake_nvml.so build/host/fake_nvml_old.so build/host/fake_nvml_impostor.so \
        build/host/fake_amdsmi.so
    gate conformance ./build/host/conformance ../spec --json build/host/conformance.json
    gate test_core ./build/host/test_core
    gate test_hw ./build/host/test_hw tests/fixtures
    gate test_profile ./build/host/test_profile profiles
    gate test_win ./build/host/test_win   # battle 3: EMI parser, Windows providers refused off Windows
    # B3-CI-D01: the energy and AMD tests ran only inside `make test` and the sanitizer gate; now they are gates of their own
    gate test_energy ./build/host/test_energy "$PWD/build/host/fake_nvml.so" "$PWD/build/host/fake_nvml_old.so" "$PWD/build/host/fake_nvml_impostor.so"
    gate test_amd ./build/host/test_amd "$PWD/build/host/fake_amdsmi.so"
    ./build/host/probe > "$OUT/probe.json" 2>> "$LOG" || echo '{}' > "$OUT/probe.json"
    gate python_diff make test-python PYTHON="$PY"
    gate sanitize make sanitize
    gate tsan make tsan
    gate fuzz env FUZZ_SECONDS="${FUZZ_SECONDS:-60}" make fuzz
    # which provider the Python governor's provider="auto" really picks on this machine (record only)
    AUTO="$(IAISO_ARM_LIB="$PORT/build/host/libiaiso_arm.so" PYTHONPATH="$PORT/python" "$PY" -c \
        "from iaiso_arm import Governor
try:
    print(Governor(physical={}, provider='auto').provider_name)
except Exception as e:
    print('refused: ' + str(e)[:160])" 2>> "$LOG" || echo "error")"
    make -s bench 2>> "$LOG" | tail -1 > "$OUT/bench.json"
    cp build/host/conformance.json "$OUT/" 2>/dev/null
    mkdir -p "$OUT/fuzz"; cp build/fuzz/crash-* build/fuzz/leak-* build/fuzz/timeout-* "$OUT/fuzz/" 2>/dev/null
else
    gate build_aarch64 make aarch64
    gate test_qemu make test-qemu
    "${QEMU:-qemu-aarch64-static}" -cpu max ./build/aarch64/probe > "$OUT/probe.json" 2>> "$LOG" || echo '{}' > "$OUT/probe.json"
    cp build/aarch64/conformance.json "$OUT/" 2>/dev/null
fi
[ -s "$OUT/bench.json" ] || echo '{}' > "$OUT/bench.json"

MODE="$MODE" PARANOID="$PARANOID" AUTO="$AUTO" OUT="$OUT" "$PY" - << 'EOF'
import json, os, platform, re, subprocess
out = os.environ["OUT"]
def sh(cmd):
    try: return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception: return ""
cpu = {}
for line in open("/proc/cpuinfo", encoding="utf-8", errors="replace"):
    k, _, v = line.partition(":")
    k = k.strip()
    if k in ("CPU implementer", "CPU part", "CPU architecture", "model name") and k not in cpu:
        cpu[k] = v.strip()
gates = dict(l.strip().split("=", 1) for l in open(os.path.join(out, "gates.txt")) if "=" in l)
log = open(os.path.join(out, "run.log"), encoding="utf-8", errors="replace").read()
totals = re.findall(r"TOTAL\s+(\d+/\d+)", log)
def load(name):
    try: return json.load(open(os.path.join(out, name)))
    except Exception: return {}
env = os.environ
res = {
    "mode": env["MODE"],
    "label": "(emulated, not silicon)" if env["MODE"] == "qemu" else "native",
    "machine": "aarch64 under QEMU on " + platform.machine() if env["MODE"] == "qemu" else platform.machine(),
    "cpu": {"implementer": cpu.get("CPU implementer"), "part": cpu.get("CPU part"),
            "architecture": cpu.get("CPU architecture"), "model_name": cpu.get("model name")},
    "virtualization": sh("systemd-detect-virt") or "unknown",
    "kernel": platform.release(),
    "os": sh(". /etc/os-release && echo $PRETTY_NAME"),
    "cc": (sh("cc --version").splitlines() or [""])[0],
    "perf_event_paranoid_before": env["PARANOID"],
    "conformance_total": totals[-1] if totals else "unknown",
    "gates": gates,
    "fails": sum(1 for v in gates.values() if v != "pass"),
    "probe": load("probe.json"),
    "auto_provider": env["AUTO"],
    "bench": load("bench.json"),
    "git_commit": env.get("GITHUB_SHA") or sh("git rev-parse HEAD"),
    "git_tree": sh("git rev-parse HEAD^{tree}"),
    "ci_run": (f'{env["GITHUB_SERVER_URL"]}/{env["GITHUB_REPOSITORY"]}/actions/runs/{env["GITHUB_RUN_ID"]}'
               if env.get("GITHUB_RUN_ID") else None),
    "runner": {"os": env.get("RUNNER_OS"), "arch": env.get("RUNNER_ARCH"), "image": env.get("ImageOS")},
}
json.dump(res, open(os.path.join(out, "results.json"), "w"), indent=1)
os.remove(os.path.join(out, "gates.txt"))
p = res["probe"].get("providers", []) if isinstance(res["probe"], dict) else []
b = res["bench"]
md = [f"### iaiso-arm: {res['machine']} {res['label']}", "",
      f"CPU implementer `{res['cpu']['implementer']}` part `{res['cpu']['part']}` · virtualization `{res['virtualization']}` · {res['os']}", "",
      "| gate | result |", "|---|---|"] + [f"| {k} | {v} |" for k, v in gates.items()] + ["",
      f"Conformance: **{res['conformance_total']}** · gate failures: **{res['fails']}**", "",
      "Providers: " + (", ".join(f"`{x.get('provider')}` {x.get('kind')}" + (f" (cycles Δ {x['cycles_delta']})" if 'cycles_delta' in x else "") for x in p) or "none")
      + (f" · unavailable: {', '.join(res['probe'].get('unavailable', []))}" if isinstance(res['probe'], dict) else ""),
      f"Governor `provider=\"auto\"`: `{res['auto_provider']}`"]
if b:
    md.append(f"Bench (one run, this runner only): engine step {b.get('engine_step_ns', 0)/1000:.2f} µs · governor step "
              f"{b.get('governor_step_ns', 0)/1000:.2f} µs · HS256 verify {b.get('hs256_verify_ns', 0)/1000:.2f} µs")
md.append("")
text = "\n".join(md)
open(os.path.join(out, "summary.md"), "w", encoding="utf-8").write(text)
if env.get("GITHUB_STEP_SUMMARY"):
    open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(text + "\n")
print(text)
EOF
FAILS="$(grep -c '"fail"' "$OUT/results.json" || true)"
[ "${FAILS:-0}" -eq 0 ] && exit 0 || exit 1
