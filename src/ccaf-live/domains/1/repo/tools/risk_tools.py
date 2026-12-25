"""
The tools of the risk desk: three for the coordinator, four for subagents.

The coordinator can judge a claim, start a subagent or call a person.
  - It can't search or read a policy: every finding comes via a subagent.
  - No subagent has start_subagent, so they can't start each other.
"""

from __future__ import annotations

import json

from backend import risk_files
from tools.claim_tools import fail, ok, schema, text_in

KINDS = ("routine", "unusual")  # of claims, as the coordinator judges them
TEXT = {"type": "string"}
POLICY_ID = {"type": "string", "description": "From the claim, for example P-22"}

SUBAGENT_TOOLS = {t["name"]: t for t in [
    {"name": "search_incidents",
     "description": "Search the incident archive for one kind of damage in one area. Returns the incidents with source and "
                    "date. An empty list is an answer: nothing is on record. An error means that the archive was not "
                    "searched. When isRetryable is true, try the same search once more, not more often.",
     "input_schema": schema(damage={"type": "string", "enum": [*risk_files.DAMAGE]},
                            area={"type": "string", "description": "As the claim file has it"})},
    {"name": "read_policy",
     "description": "Read a policy: which kinds of damage it covers, up to which amount, and its clauses. on_file false means "
                    "that there is no such policy on file.",
     "input_schema": schema(policy_id=POLICY_ID)},
    {"name": "read_building",
     "description": "Read what is on file about the insured building: its area, when it was built and when its roof was "
                    "renewed. Use it only when the question needs one of these.",
     "input_schema": schema(policy_id=POLICY_ID)},
    {"name": "write_report",
     "description": "File the risk report of the claim you were given, once. The desk adds which findings it was made from.",
     "input_schema": schema(rating={"type": "string", "enum": ["low", "medium", "high"]},
                            reasons={"type": "array", "items": TEXT, "description": "One finding each, with its source and date"},
                            gaps={"type": "array", "items": TEXT, "description": "Questions the findings leave open and a "
                                  "subagent could answer. Empty when there are none"})},
]}


# coordinator_tools(): makes the coordinator's whole set of tools: three.
#   def coordinator_tools(...)  makes a function with this name
#   team: dict                  input: TEAM of coordinator/team.py, each
#                               subagent under its name
#   -> list[dict]               returns a list: one dict for each tool
def coordinator_tools(team: dict) -> list[dict]:
    # We return the three tools; the model reads each description to know what the tool is for and when it fits.
    #   [{...}, {...}, {...}]     a list of three dicts, one for each tool
    #   "name": "judge_claim"     the name the model calls the tool by
    #   "description": "..."      what it is for, in words for the model
    #   "..." "..."               two texts in a row make one long text
    #   "\n".join(... for ...)    one line for each subagent in team
    #   who.name                  a subagent's name: "incident-search"
    #   who.description           what it is for, and when to start it
    #   "input_schema": schema()  the inputs the tool takes, by name
    #   "enum": [*KINDS]          the only values allowed: the two kinds
    #   "enum": list(team)        the only values allowed: the names in team
    return [
        {"name": "judge_claim",
         "description": "Say how much work a claim needs, before any subagent starts. routine: everyday damage, such as a "
                        "burst pipe or broken glass, for an amount to be expected. unusual: storm, flood, fire or theft, or "
                        "anything about the claim that doesn't fit.",
         "input_schema": schema(kind={"type": "string", "enum": [*KINDS]},
                                reason={"type": "string", "description": "In a few words, from this claim"})},
        {"name": "start_subagent",
         "description": "Start one subagent on the claim. It gets the claim, your question and, for synthesis, the findings so "
                        "far; it does not see this conversation. Start only the ones this claim needs:\n"
                        + "\n".join(f"- {who.name}: {who.description}" for who in team.values())
                        + "\nAn error says what failed, what was tried and what was found all the same. When only the "
                          "incidents are missing and the claim is below $10,000, go on: the report will say that they are "
                          "missing. From $10,000 they matter, and without the policy no claim can be rated: use hand_to_person.",
         "input_schema": schema(subagent={"type": "string", "enum": list(team)},
                                question={"type": "string", "description": "What it should find out, about this claim only"})},
        {"name": "hand_to_person",
         "description": "Give the claim to a person at the desk instead of a report: an important part is missing, and no "
                        "subagent can supply it.",
         "input_schema": schema(reason={"type": "string", "description": "What is missing, and why it matters for this claim"})},
    ]


def failure(category: str, description: str, *, retryable: bool, **more) -> dict:
    """An error a reader can decide with: what kind it is, and whether another try can help."""
    info = {"errorCategory": category, "isRetryable": retryable, "description": description, **more}
    return {"content": [{"type": "text", "text": json.dumps(info)}], "isError": True}


def call_tool(name: str, args: dict) -> dict:
    """Run a tool that only reads. write_report belongs to one claim, so coordinator/risk_desk.py runs that one."""
    try:
        if name == "search_incidents":
            damage, area = text_in(args, "damage"), text_in(args, "area")
            try:
                return ok({"incidents": risk_files.search_archive(damage, area)})
            except TimeoutError as problem:  # never an empty list: that would say that nothing is on record
                return failure("transient", str(problem), retryable=True, attempted_query=f"{damage}, {area}")
        if name == "read_policy":
            return ok(risk_files.policy(text_in(args, "policy_id")))
        if name == "read_building":
            return ok(risk_files.building(text_in(args, "policy_id")))
        return fail(f"no tool called {name}")
    except KeyError as missing:
        return fail(f"the input has no {missing}")
    except LookupError as problem:
        return fail(str(problem))
