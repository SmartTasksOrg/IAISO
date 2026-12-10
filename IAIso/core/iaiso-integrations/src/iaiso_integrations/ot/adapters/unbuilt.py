"""DNP3 and IEC 61850: interfaces only in iaiso-integrations 0.1.0 (battle 2 round 1 verdict ot-protocols: DEFER).
No maintained Python stack was in the pinned corpus; nothing here has been tested against a device. Implement
PlantAdapter over your DNP3 master (for example a C/Rust stack with Secure Authentication) or an IEC 61850 MMS
client, keep it read-only until reviewed, and run tests/test_ot_adapter_contract.py against it."""


class _Unbuilt:
    protocol = "?"

    def __init__(self, *a, **k):
        raise NotImplementedError(f"{self.protocol} adapter is not built in iaiso-integrations 0.1.0 (not proven); "
                                  "see IAIso/core/iaiso-integrations/docs/OT.md")


class Dnp3Adapter(_Unbuilt):
    protocol = "DNP3"


class Iec61850Adapter(_Unbuilt):
    protocol = "IEC 61850"
