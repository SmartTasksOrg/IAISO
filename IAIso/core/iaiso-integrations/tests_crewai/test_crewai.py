"""CrewAI adapter (runs in its own venv: crewai pins openai<3, which conflicts with the OpenAI Agents SDK)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tests"))
from conftest import keys  # noqa: F401,E402
from agent_conformance import CALLS, add, delete_all, make_gate  # noqa: E402

pytest.importorskip("crewai")


def test_crewai_tool(keys, tmp_path):  # noqa: F811
    from crewai.tools import tool as crew_tool
    from iaiso_integrations.agents.crewai import govern_crewai_tool
    gate = make_gate(keys, tmp_path)
    t_add = govern_crewai_tool(crew_tool("add")(add), gate)
    t_del = govern_crewai_tool(crew_tool("delete_all")(delete_all), gate)
    assert t_add.run(a=2, b=3) == 5
    out = t_del.run(path="/")
    assert "IAIso refused" in str(out) and ("delete_all", "/") not in CALLS
