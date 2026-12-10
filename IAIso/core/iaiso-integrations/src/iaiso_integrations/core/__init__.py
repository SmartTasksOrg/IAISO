"""Shared semantics for every adapter (design_notes/hw/R1_design.md section 2)."""
from .actions import Action, Decision, Verdict, CheckResult, ActionDenied, ActionEscalated, ActionLocked, ActionRefused
from .approvals import ApprovalBroker, ApprovalError
from .audit import AuditChain, verify_chain
from .governor import ActionGovernor, SignalWatch
from .profiles import load_profile, compose_profiles, Profile

__all__ = ["Action", "Decision", "Verdict", "CheckResult", "ActionDenied", "ActionEscalated", "ActionLocked",
           "ActionRefused", "ApprovalBroker", "ApprovalError", "AuditChain", "verify_chain", "ActionGovernor",
           "SignalWatch", "load_profile", "compose_profiles", "Profile"]
