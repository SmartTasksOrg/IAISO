# CNC machine tools: readers and governed program upload

**Boundary.** IAIso decides whether an AI-written NC program may be **stored** on a machine. It never selects,
starts or edits a running program, and never touches overrides, axes or safety functions. The operator starts the
program at the control, after the shop's usual verification (CAM simulation, dry run, first part).

## Reading machine state (read-only)

| Source | Module | Tested against |
|---|---|---|
| MTConnect agent `/current` | `cnc.mtconnect.MTConnectReader` | a local HTTP stub serving MTConnect 2.0 streams (SIMULATED) |
| OPC UA for Machine Tools (umati, OPC 40501) | `cnc.machinetool.MachineToolReader` | a local asyncua server with the umati browse names (SIMULATED; not a conformant umati server) |
| HEIDENHAIN OPC UA NC Server | same reader + a mapping | **not tested**: see "HEIDENHAIN" below |

MTConnect is read-only by design. Documents with a DTD or entity declarations are refused before parsing, size is
capped, and only `http(s)` URLs are fetched. The umati reader resolves configured browse paths (instance names
differ per machine) and maps `ChannelState` through the enumeration in the pinned nodeset (0 Active, 1 Interrupted,
2 Reset).

## Governed upload

```python
from iaiso_integrations.cnc import GovernedUploader, LocalDirectoryTransport, ProgramRules
from iaiso_integrations.cnc.machinetool import MachineToolReader, OpcUaFileSystemTransport

rules = ProgramRules(max_feed_mm_min=4000, max_spindle_rpm=10000,
                     envelope={"X": (-400, 400), "Y": (-250, 250), "Z": (-200, 100)}, forbidden_m=("M50",))
reader = await MachineToolReader("opc.tcp://vmc1:4840", ["Machines", "VMC1"], security="...").connect()
up = GovernedUploader(gov, OpcUaFileSystemTransport(reader), "VMC1", rules, state=reader.state,
                      require_program_hash_in_token=True, allow_send=False)     # dry run until reviewed
res = await up.propose_upload("cam-agent", "PART7.h", program_bytes, token=token)
```

What happens:
1. SHA-256 of the exact bytes; the action names machine, program and hash; approvals bind that digest.
2. Static checks (`cnc.program.check_program`), ISO G-code and a basic HEIDENHAIN Klartext subset:
   - **deny:** forbidden codes (`G10`, `G92`, macro writes `#n=`, `FN 17` SYSWRITE, `FN 19`, shop M codes), feed or
     spindle above ceiling, absolute moves outside the envelope, non-ASCII/NUL/oversize programs, names that are paths;
   - **escalate (a person approves):** subprogram calls (`M98`, `M198`, `CALL PGM`), incremental moves (`G91`, `IX`),
     machine-coordinate moves (`G53`, Klartext `M91`/`M92`), machine faults.
   - inch programs (`G20`/`G70`, Klartext `INCH`) are converted to millimetres before the envelope and feed checks.
3. Machine state: replacing the program the machine is running is refused; if the state cannot be read the upload
   is refused (fail closed). After an OPC UA transfer the file's `Size` is compared with the bytes sent when the
   control exposes it.
4. Consent scope `cnc.upload.<machine>`; with `require_program_hash_in_token=True` the token's metadata must carry
   `program_sha256` of these bytes, so a token issued for one program cannot upload another.
5. Pressure, escalation, release as everywhere in IAIso. The bytes checked are the bytes sent.

Transports: `LocalDirectoryTransport` (a DNC drop folder: atomic rename, no overwrite by default) and
`OpcUaFileSystemTransport` (the umati `FileSystem`: CreateFile, Write, Close).

The program checker is syntactic. It is not a simulator, not a collision check, and its Klartext subset must be
confirmed on a programming station before you rely on it.

## HEIDENHAIN (TNC7, TNC 640, TNC 620)

The OPC UA NC Server option (56-61) provides program transfer, program control, tool data and machine messages
over OPC UA with SignAndEncrypt and X.509. Its node identifiers are **not** in this repository and were never read
from a control. `src/iaiso_integrations/cnc/mappings/heidenhain_opcua_nc_server.template.json` is marked
UNVERIFIED and lists the procedure:

```bash
python -m iaiso_integrations.kits.cnc_kit browse --url opc.tcp://<tnc>:<port> --security 'Basic256Sha256,SignAndEncrypt,client.der,client.pem' --depth 6
# fill machine_path / paths / upload in a copy of the template, then:
python -m iaiso_integrations.kits.cnc_kit state --url ... --mapping my-tnc.json
python -m iaiso_integrations.kits.cnc_kit check --file PART7.h --dialect heidenhain
python -m iaiso_integrations.kits.cnc_kit dryrun --file PART7.h --machine TNC1
```

Send back the `iaiso-cnc-kit-results` folder. Until then, the DNC share (`LocalDirectoryTransport`) is the
documented path for HEIDENHAIN uploads.

## Profile

`cnc/eu-machinery-regulation-2023-1230` (draft; applies from 20 Jan 2027): obligation -> mechanism -> test rows.
