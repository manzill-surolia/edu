"""
Topic 1.14 · Human-in-the-loop escalation design
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Escalation triggers should be explicit and checkable: risk/impact thresholds, irreversible
    actions, low confidence, repeated failures, policy exceptions, or the user asking for a human.
  - Approval gates: pause BEFORE a high-impact action, show the proposed action, act only on
    an explicit approve; a reject or timeout means "do not act".
  - The handoff to a human must carry enough context to decide without re-reading everything:
    what was asked, what the agent did, what it proposes, and why it stopped.
  - Escalation is a designed outcome, not a failure; measure the escalation rate.

KEY IDEAS
  - Too many escalations -> humans rubber-stamp; too few -> unsafe autonomy. Tune thresholds
    with data.
  - Build the approval gate in the harness (manual tool loop), where code can pause between
    the model's tool_use and its execution.
  - Distractor: "ask the model to 'check with the user if unsure'". The model's confidence is not
    a reliable trigger alone; combine with code-checked rules.
  - Distractor: "on timeout, proceed with the action". Default to the safe side.

RUN
  python 05-reliability/human_escalation.py     # offline; approvals are simulated
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


@dataclass
class ProposedAction:
    tool: str
    args: dict
    amount: float = 0.0
    irreversible: bool = False
    model_confidence: float = 1.0


@dataclass
class Case:
    request: str
    failures: int = 0
    user_asked_for_human: bool = False
    history: list[str] = field(default_factory=list)


def escalation_reasons(case: Case, action: ProposedAction) -> list[str]:
    """
    Code-checked triggers. Each one is cheap to evaluate and easy to audit.
    Any reason -> a human decides.
    """
    reasons = []
    if case.user_asked_for_human:
        reasons.append("user asked for a human")
    if action.amount > 500:
        reasons.append(f"amount ${action.amount:.0f} above $500 threshold")
    if action.irreversible:
        reasons.append("irreversible action")
    if action.model_confidence < 0.7:
        reasons.append(f"low confidence {action.model_confidence:.2f}")
    if case.failures >= 2:
        reasons.append(f"{case.failures} failed attempts")
    return reasons


def handoff_packet(case: Case, action: ProposedAction, reasons: list[str]) -> dict:
    """
    What the human sees: a structured summary, not the raw transcript.
    They should be able to approve or reject in under a minute.
    """
    return {
        "request": case.request,
        "agent_did": case.history[-3:],
        "proposed_action": {"tool": action.tool, "args": action.args},
        "why_escalated": reasons,
    }


def gate(case: Case, action: ProposedAction, ask_human: Callable[[dict], str | None]) -> str:
    """
    Approval gate between the model's tool_use and its execution.
    Only an explicit "approve" runs the action. "reject" and None (timeout) do not.
    """
    reasons = escalation_reasons(case, action)
    if not reasons:
        return f"auto-executed {action.tool}"
    decision = ask_human(handoff_packet(case, action, reasons))
    if decision == "approve":
        return f"executed {action.tool} after human approval ({'; '.join(reasons)})"
    if decision == "reject":
        return "not executed: human rejected; agent informs the customer"
    return "not executed: no answer before timeout (safe default)"


if __name__ == "__main__":
    case = Case("Refund my order", history=["looked up order", "checked policy", "computed refund"])
    approver_says = iter(["approve", None])
    human = lambda packet: (print("   -> to human:", packet["why_escalated"]), next(approver_says))[1]

    print(gate(case, ProposedAction("issue_refund", {"amount": 40}, amount=40), human))
    print(gate(case, ProposedAction("issue_refund", {"amount": 900}, amount=900), human))
    print(gate(case, ProposedAction("close_account", {"id": "C-1"}, irreversible=True, model_confidence=0.6), human))
