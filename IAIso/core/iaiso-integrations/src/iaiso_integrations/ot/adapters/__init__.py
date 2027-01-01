"""Plant adapters. OPC UA (asyncua) and Modbus TCP (pymodbus) are implemented and tested against simulators.
DNP3, IEC 61850, BACnet/IP and EtherNet/IP are read-only adapters (readonly.py): the read path, addressing, scaling and
validation are built and tested against an in-process simulator, writes refuse until reviewed, and none is yet proven
against a real device - see readonly.py and docs/OT.md."""
