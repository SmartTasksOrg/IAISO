import socket
import time

import pytest
from iaiso import ConsentIssuer, ConsentVerifier, PressureConfig, generate_hs256_secret

from iaiso_integrations.core import ActionGovernor, ApprovalBroker, AuditChain


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class FakeClock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


@pytest.fixture
def keys():
    k = generate_hs256_secret()
    return ConsentIssuer(k, algorithm="HS256", audience="test"), ConsentVerifier(k, algorithm="HS256", audience="test")


@pytest.fixture
def make_gov(tmp_path, keys):
    def make(execution_id="exec-1", verifier=True, **cfg):
        base = dict(escalation_threshold=0.5, release_threshold=0.8, tool_coefficient=0.1, token_coefficient=0.0001,
                    dissipation_per_step=0.0, post_release_lock=True, max_total_steps=10000)
        base.update(cfg)
        return ActionGovernor(execution_id, config=PressureConfig(**base), verifier=keys[1] if verifier else None,
                              audit=AuditChain(str(tmp_path / f"{execution_id}.jsonl")), approvals=ApprovalBroker(ttl_seconds=60))
    return make
