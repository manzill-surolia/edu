"""
The risk desk as it was: every subagent, one history, the word TIMEOUT.

It started every subagent for every claim, in one long history.
Kept to compare with coordinator/risk_desk.py on the same queue.
  - The tests hold what it does wrong. No real claim runs through it.
  - Each call returns a line saying what it did.
  - What became of the claim is in the backend.
"""

from __future__ import annotations

import json
import re

from backend import risk_files, store
from coordinator.team import TEAM
from loop.agent_loop import run_agent
from tools import risk_tools
from tools.claim_tools import fail, ok


def ask(client, name: str, prompt: str, claim_id: str) -> str:
    """Run one subagent. It gives back its words, or TIMEOUT."""
    timed_out = []

    def call_tool(tool: str, args: dict) -> dict:
        if tool == "write_report":
            return ok(store.file_report(claim_id, args["rating"], args["reasons"], args["gaps"]))
        result = risk_tools.call_tool(tool, args)
        if result["isError"]:
            timed_out.append(tool)
            return fail("TIMEOUT")
        return result

    who = TEAM[name]
    run = run_agent(client, prompt, system=who.prompt, tools=[risk_tools.SUBAGENT_TOOLS[t] for t in who.tools],
                    call_tool=call_tool)
    return "TIMEOUT" if timed_out else run.answer  # WRONG: the query and the kind of failure are lost


def assess(client, claim_id: str, history: list[str]) -> str:
    """One claim. `history` is the desk's notes of the whole day, and it grows with every claim."""
    history.append(f"Claim {claim_id}:\n{json.dumps(risk_files.claim_file(claim_id))}")
    own = ""  # what the subagents found for this claim
    for name in TEAM:  # WRONG: the same three for every claim, before anybody has judged it
        prompt = "\n\n".join([*history, "Your question: what can you say about this claim?"])  # WRONG: all of the day's claims
        answer = ask(client, name, prompt, claim_id)
        if answer == "TIMEOUT":
            store.hand_over(claim_id, "TIMEOUT")  # WRONG: any failure ends the claim, even one that can go on
            return f"{name} gave no result"
        history.append(f"{name} found:\n{answer}")
        own += answer
    strange = [i for i in re.findall(r"IN-\d+", " ".join(store.REPORTS[claim_id]["reasons"])) if i not in own]
    return f"{len(TEAM)} subagents" + (f"\n    the report uses {', '.join(strange)}, found for another claim" if strange else "")
