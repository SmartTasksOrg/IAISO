"""Simulated machine tool for tests: an MTConnect agent stub and an OPC UA server shaped like the umati MachineTool
model (browse names only; not a conformant umati server). Everything it serves is SIMULATED."""
from .machine import SimMachine, mtconnect_agent, opcua_machine_server

__all__ = ["SimMachine", "mtconnect_agent", "opcua_machine_server"]
