# Running the kits on your own equipment

Four kits, one per kind of equipment. Each one is read-only, labels every reading (`measured`, `simulated`,
`replayed`, `emulated`), and writes a results folder. Package the folder with the bundler before you send it:

```bash
python -m iaiso_integrations.kits.bundle <results-folder> --host <name-of-your-plc-or-control>
```

The bundler refuses private keys, keystores, `.env` files, binary files and symbolic links; replaces URL credentials,
settings and XML elements whose name suggests a secret (password, passphrase, token, key, pin, ...), command-line
`-p` passwords, .netrc-style passwords, IPv4 and IPv6 addresses, the host names you pass (and their short names), user names and e-mail addresses
with placeholders, in file contents and file names; and leaves `audit.jsonl` untouched so it still verifies. It only
finds what it recognises: pass every host name with `--host` and read `REDACTION_REPORT.txt` before sending.

Setup for all kits, from your clone:

```bash
python -m venv .venv && . .venv/bin/activate
python -m pip install -c IAIso/core/iaiso-integrations/constraints/tested.txt "./IAIso/core/iaiso-python" "./IAIso/core/iaiso-integrations[opcua,modbus]"
```

## 1. x86 Linux box (perf and RAPL energy)

Follow `IAIso/core/iaiso-arm/docs/HARDWARE_KITS.md` section 1 (`tools/ci_run.sh host out-x86/` and the probe). RAPL
needs root or the opt-in udev group rule described there, with its side-channel trade-off. **Pass:** the probe shows
`"provider":"rapl","kind":"measured"` and every gate in `results.json` is `ok`. **Send:** the bundled `out-x86`.

## 2. NVIDIA GPU (NVML energy)

`HARDWARE_KITS.md` section 2. Needs the NVIDIA driver (`libnvidia-ml.so.1`) and a Volta or later GPU. **Pass:** the
probe shows `"provider":"nvml","kind":"measured"`. **Send:** the bundled probe output and `nvidia-smi -q | head -40`.

## 3. PLC or OPC UA device

Before you start: run against a test PLC, a simulator of your line, or a standby unit first. Get the OPC UA endpoint
URL, a read-only user if your server supports one, and the client certificate if the server requires SignAndEncrypt.

```bash
python -m iaiso_integrations.kits.ot_kit browse --url opc.tcp://<plc>:4840 --security 'Basic256Sha256,SignAndEncrypt,client.der,client.pem'
# write nodes.json: {"Pump1.Speed": "ns=3;s=...", ...} using only node ids the browse printed
python -m iaiso_integrations.kits.ot_kit sample --url ... --map nodes.json --seconds 60
# write policy.json (min, max, max_step, max_rate_per_s, approval_step, writable per tag) and proposals.json
python -m iaiso_integrations.kits.ot_kit dryrun --url ... --map nodes.json --policy policy.json --propose proposals.json
```

The kit has no write mode: `dryrun` evaluates and audits each proposal and never writes. **Pass:** `sample` shows no
gaps longer than your `max_age_s`, every tag has a source timestamp, and `dryrun` refuses out-of-bounds and
oversized-step proposals. **Send:** the bundled `iaiso-ot-kit-results`.

Modbus TCP devices: the kit is OPC UA only; use `ModbusAdapter` from Python against an isolated segment (see `docs/OT.md`).

## 4. HEIDENHAIN control (TNC7, TNC 640, TNC 620)

Needs the OPC UA NC Server software option and a client certificate registered on the control. Start on a programming
station if you have one. Program upload is never attempted by the kit.

```bash
python -m iaiso_integrations.kits.cnc_kit browse --url opc.tcp://<tnc>:<port> --security 'Basic256Sha256,SignAndEncrypt,client.der,client.pem' --depth 6
# copy src/iaiso_integrations/cnc/mappings/heidenhain_opcua_nc_server.template.json, fill it from the browse output
python -m iaiso_integrations.kits.cnc_kit state --url ... --mapping my-tnc.json
python -m iaiso_integrations.kits.cnc_kit check --file PART7.h --dialect heidenhain
python -m iaiso_integrations.kits.cnc_kit dryrun --file PART7.h --machine TNC1
```

**Pass:** `state` reports the channel state and program name the control shows on its screen; `check` and `dryrun`
agree with what your programmer expects for a known-good and a known-bad program. **Send:** the bundled
`iaiso-cnc-kit-results` and your filled mapping (the bundler redacts its host names). That mapping is what lets the
template lose its UNVERIFIED mark.

If the control has an MTConnect adapter instead: `python -m iaiso_integrations.kits.cnc_kit mtconnect --url http://<agent>:5000`.
