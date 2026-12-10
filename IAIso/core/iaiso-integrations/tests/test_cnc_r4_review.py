"""Round 4 judge review defects CNC-D01..D05 (each failed on STAPP-IAISO-INT-CNC)."""
import pytest

from iaiso_integrations.cnc import GovernedUploader, LocalDirectoryTransport, check_program, parse_streams
from iaiso_integrations.cnc.mtconnect import UnsafeXML
from iaiso_integrations.core import Decision
from conftest import free_port


def test_d01_inch_programs_are_converted_before_envelope_and_feed_checks():
    r = check_program(b"G20 G90\nG01 X30 F300\nM30\n")            # 30 in = 762 mm, 300 in/min = 7620 mm/min
    assert any("X762 outside" in d for d in r.denials) and any("feed F7620" in d for d in r.denials)
    assert check_program(b"G21 G90\nG01 X30 F300\nM30\n").ok
    k = check_program(b"0 BEGIN PGM P INCH\n1 L X+30 F300\n2 END PGM P INCH\n")
    assert any("X762 outside" in d for d in k.denials)


def test_d02_machine_coordinate_moves_escalate():
    assert any("G53" in e for e in check_program(b"G90\nG53 G00 Z0\nM30\n").escalations)
    assert any("M91" in e for e in check_program(b"0 BEGIN PGM P MM\n1 L Z-10 R0 FMAX M91\n2 END PGM P MM\n").escalations)


def test_d03_dtd_after_padding_is_still_refused():
    padded = b"<?xml version='1.0'?>" + b"<!--" + b"x" * 70000 + b"-->" + b'<!DOCTYPE MTConnectStreams SYSTEM "http://evil/x.dtd"><MTConnectStreams/>'
    with pytest.raises(UnsafeXML):
        parse_streams(padded)


async def test_d04_transfer_size_is_verified():
    pytest.importorskip("asyncua")
    from iaiso_integrations.cnc.machinetool import MachineToolReader, OpcUaFileSystemTransport
    from iaiso_integrations.cnc.sim import SimMachine, opcua_machine_server
    m, port = SimMachine(), free_port()
    m.truncate_writes = 3                                            # the simulated control drops the last 3 bytes
    async with opcua_machine_server(m, port):
        r = await MachineToolReader(f"opc.tcp://127.0.0.1:{port}/iaiso/vmc/", ["Machines", "VMC1"], label="simulated").connect()
        try:
            with pytest.raises(IOError, match="size"):
                await OpcUaFileSystemTransport(r).send("SHORT.nc", b"G90\nG01 X10 F500\nM30\n")
        finally:
            await r.close()


async def test_d05_state_failure_fails_closed(make_gov, keys, tmp_path):
    def broken():
        raise ConnectionError("machine unreachable")
    g = make_gov(tool_coefficient=0.01)
    up = GovernedUploader(g, LocalDirectoryTransport(str(tmp_path)), "VMC1", state=broken, allow_send=True)
    tok = keys[0].issue("agent-1", ["cnc.upload.VMC1"], execution_id="exec-1").token
    r = await up.propose_upload("agent-1", "P.nc", b"G90\nG01 X1 F100\nM30\n", token=tok)
    assert r.verdict.decision == Decision.DENY and "machine state unavailable" in r.verdict.reason and not r.sent
