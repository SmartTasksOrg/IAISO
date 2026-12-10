# Hardware kits: running iaiso-arm on your own equipment

Each kit runs read-only, labels every reading, and writes a results folder you can send back as evidence. Nothing
here changes your hardware's configuration except the optional permission step in section 1, which you run
yourself after reading the trade-off.

## 1. x86 Linux box (Intel or AMD): perf and RAPL energy

```bash
cd IAIso/core/iaiso-arm
bash tools/ci_run.sh host out-x86/      # every gate, the probe, provider="auto", bench
./build/host/probe                      # which providers exist here, and why the others do not
```

**RAPL permissions.** Since the RAPL power side-channel fixes (CVE-2020-8694 and related), most kernels make
`/sys/class/powercap/*/energy_uj` readable by root only. Without access the probe reports
`"rapl": "rapl: energy_uj is not readable by this user ..."` and the `rapl` provider refuses to start; nothing falls
back silently. To measure as a normal user, grant read access to one dedicated group, knowing that members of that
group regain the ability to observe fine-grained power (the side channel the fix closed):

```bash
sudo groupadd -f iaiso-energy && sudo usermod -aG iaiso-energy "$USER"
sudo tee /etc/udev/rules.d/90-iaiso-rapl.rules >/dev/null <<'RULE'
SUBSYSTEM=="powercap", ACTION=="add", RUN+="/bin/chgrp iaiso-energy /sys%p/energy_uj", RUN+="/bin/chmod g+r /sys%p/energy_uj"
RULE
sudo udevadm control --reload && sudo udevadm trigger --subsystem-match=powercap
```

Undo by deleting the rule file and rebooting. On a shared or multi-tenant host, prefer running the governed agent
as root-owned service instead of granting the group.

**What to send back:** `out-x86/results.json`, `run.log`, `probe.json`, `bench.json`, and the output of
`lscpu | head -20`.

## 2. NVIDIA GPU: NVML energy

Needs an NVIDIA driver that provides `libnvidia-ml.so.1` and a GPU that reports total energy (Volta or later).

```bash
./build/host/probe                                   # look for "provider":"nvml","kind":"measured"
IAISO_ARM_LIB=$PWD/build/host/libiaiso_arm.so PYTHONPATH=python python3 -c \
  "from iaiso_arm import Governor; g=Governor(physical={}, provider='combo:perf,nvml,thermal'); print(g.provider_name, g.provider_kind)"
```

If perf is not available to your user, use `provider='nvml'` alone. **Send back:** the probe output,
`nvidia-smi -q | head -40`, and `tools/ci_run.sh host` results.

## 3. PLC / OPC UA device, and 4. HEIDENHAIN control

These kits are in the `iaiso-integrations` package (`src/iaiso_integrations/kits/`, added in rounds 3 and 4 of
battle 2). They connect read-only. Step-by-step runbooks, pass criteria and what to send back:
`IAIso/core/iaiso-integrations/docs/KITS.md`. Package any results folder with
`python -m iaiso_integrations.kits.bundle <folder>` (redacts hosts, IPs and users; refuses keys).
