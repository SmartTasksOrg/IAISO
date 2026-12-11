#!/usr/bin/env bash
# iaiso-arm test runner — runs ON a Raspberry Pi (Pi 3 / Pi 5), native build = REAL SILICON.
# This is the real-silicon evidence the design note lists as not-yet-proven (ARM-R09):
# QEMU is emulated; a Pi is a real Cortex-A core with a real PMU.
#
# What it does, honestly labelled:
#   1. fingerprint the board (arch, CPU, OS, 32/64-bit)
#   2. native build of libiaiso_arm + the test binaries (cc on the Pi)
#   3. gate G1: conformance vectors (arch-independent; must pass identically to x86)
#   4. C unit tests (core, hw, profile) and the hardware probe (which providers are REAL here)
#   5. python differential test vs the iaiso reference (if iaiso + pytest present)
#   6. micro-benchmark (Pi 3 vs Pi 5 comparison)
#   7. write results/<host>.json + a human summary; exit non-zero if any gate fails
#
# Usage (on the Pi, in the unpacked bundle dir):   bash run-on-pi.sh
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PORT="$HERE/iaiso-arm"
SPEC="$HERE/spec"
OUT="$HERE/results"
HOST="$(hostname)"
mkdir -p "$OUT"
RES="$OUT/$HOST.json"
LOG="$OUT/$HOST.log"
: > "$LOG"
say() { echo "$@" | tee -a "$LOG"; }

# --- 1. board fingerprint ---------------------------------------------------
ARCH="$(uname -m)"
BITS=$(getconf LONG_BIT 2>/dev/null || echo "?")
CPU="$(grep -m1 -E 'model name|Model' /proc/cpuinfo 2>/dev/null | cut -d: -f2- | sed 's/^ //')"
[ -z "$CPU" ] && CPU="$(tr -d '\0' </proc/device-tree/model 2>/dev/null)"
PART="$(grep -m1 'CPU part' /proc/cpuinfo | awk '{print $NF}')"
case "$PART" in
  0xd03) CORE="Cortex-A53 (Pi 3 class)";;
  0xd08) CORE="Cortex-A72 (Pi 4 class)";;
  0xd0b) CORE="Cortex-A76 (Pi 5 class)";;
  *)     CORE="part $PART";;
esac
OSREL="$( . /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-unknown}")"
say "== iaiso-arm on $HOST =="
say "arch=$ARCH bits=$BITS core=$CORE"
say "cpu=$CPU"
say "os=$OSREL"

# --- helpers to run a gate and record pass/fail -----------------------------
declare -A GATE
run_gate() { # name, command...
  local name="$1"; shift
  say ""; say "--- [$name] \$ $*"
  if "$@" >>"$LOG" 2>&1; then GATE[$name]=pass; say "[$name] PASS";
  else local rc=$?; GATE[$name]=fail; say "[$name] FAIL (rc=$rc)"; fi
}

# --- 2. toolchain check -----------------------------------------------------
MISSING=""
for t in cc make; do command -v "$t" >/dev/null || MISSING="$MISSING $t"; done
if [ -n "$MISSING" ]; then
  say "!! missing build tools:$MISSING  — install with: sudo apt-get install -y build-essential"
fi

# --- 3. try to enable real PMU reads at EL0 (best-effort, needs sudo) --------
# perf PMU counters at EL0 require perf_event_paranoid <= 1; without it the probe
# degrades to the monotonic timer (still valid, just fewer 'measured' providers).
PARANOID_BEFORE="$(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo '?')"
if [ "$PARANOID_BEFORE" != '?' ] && [ "$PARANOID_BEFORE" -gt 1 ] 2>/dev/null; then
  sudo sysctl -w kernel.perf_event_paranoid=1 >>"$LOG" 2>&1 && say "set perf_event_paranoid=1 (was $PARANOID_BEFORE)" \
    || say "could not lower perf_event_paranoid (no sudo?) — probe will use the timer fallback"
fi

# --- 4. build + gates -------------------------------------------------------
cd "$PORT" || { say "port dir missing"; exit 2; }
make clean >/dev/null 2>&1 || true
run_gate build make all
# build every test binary BEFORE running any (make all only builds the lib + conformance)
run_gate build_tests make build/host/test_core build/host/test_hw build/host/test_profile build/host/probe
run_gate conformance ./build/host/conformance "$SPEC" --json "$PORT/build/host/conformance.json"
run_gate test_core ./build/host/test_core
run_gate test_hw ./build/host/test_hw tests/fixtures
run_gate test_profile ./build/host/test_profile profiles

# the probe: capture which providers are REAL on this silicon
PROBE_JSON="$("$PORT"/build/host/probe 2>>"$LOG")"
say ""; say "probe: $PROBE_JSON"

# --- 5. python differential test (optional) ---------------------------------
PYOK="skipped"
if command -v python3 >/dev/null && python3 -c "import iaiso" 2>/dev/null && python3 -c "import pytest" 2>/dev/null; then
  if IAISO_ARM_LIB="$PORT/build/host/libiaiso_arm.so" PYTHONPATH="$PORT/python" \
       python3 -m pytest -q -p no:cacheprovider "$PORT/python/tests" >>"$LOG" 2>&1; then
    PYOK="pass"; GATE[python_diff]=pass; say "[python_diff] PASS"
  else PYOK="fail"; GATE[python_diff]=fail; say "[python_diff] FAIL"; fi
else
  say "[python_diff] skipped (need: pip install iaiso pytest)"
fi

# --- 6. benchmark (Pi3 vs Pi5 comparison point) -----------------------------
BENCH=""
if make bench >>"$LOG" 2>&1; then BENCH="$(tail -3 "$LOG" | tr '\n' ' ')"; say "bench captured"; fi

# --- 7. results json + verdict ---------------------------------------------
CONF_TOTAL="$(grep -oE 'TOTAL[[:space:]]+[0-9]+/[0-9]+' "$LOG" | tail -1 | awk '{print $2}')"
FAILS=0; for k in "${!GATE[@]}"; do [ "${GATE[$k]}" = fail ] && FAILS=$((FAILS+1)); done
gates_json=""; for k in "${!GATE[@]}"; do gates_json="$gates_json\"$k\":\"${GATE[$k]}\","; done
gates_json="${gates_json%,}"
cat > "$RES" <<EOF
{
  "host": "$HOST",
  "arch": "$ARCH", "bits": "$BITS", "core": "$CORE",
  "cpu": "$CPU", "os": "$OSREL",
  "perf_event_paranoid": "$PARANOID_BEFORE",
  "conformance_total": "${CONF_TOTAL:-unknown}",
  "gates": { $gates_json },
  "probe": $PROBE_JSON,
  "python_diff": "$PYOK",
  "fails": $FAILS
}
EOF
say ""; say "== SUMMARY ($HOST) =="
say "conformance: ${CONF_TOTAL:-?}   gate failures: $FAILS   python_diff: $PYOK"
say "results written: $RES"
[ "$FAILS" -eq 0 ] && { say "RESULT: PASS on real $CORE silicon"; exit 0; } || { say "RESULT: FAIL ($FAILS gate(s))"; exit 1; }
