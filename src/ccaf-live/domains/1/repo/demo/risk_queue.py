"""For coordinator/risk_desk.py and coordinator/old_desk.py: four claims, and a scripted Claude in four roles.

One function answers for the coordinator and for its three subagents. The system prompt tells it which one it is, and
the messages of that request are all it knows. So a synthesis that is sent another claim's incidents uses them, and one
that is not sent them can't. That shows what the code put into the prompt. It doesn't measure how often a real model
is misled by it."""

import json
import re

from claude_env import reply, text, tool_use
from coordinator.team import TEAM
from tools.claim_tools import read_result

QUEUE = ["CL-303", "CL-301", "CL-305", "CL-306"]


def results(messages: list[dict]) -> list[tuple[str, dict, bool]]:
    """(tool, result, failed) for every tool call since the last message that is plain text."""
    start = max(i for i, m in enumerate(messages) if isinstance(m["content"], str))
    asked = {b.id: b.name for m in messages if m["role"] == "assistant" for b in m["content"] if b.type == "tool_use"}
    # Each tool result since then, as (tool name, read_result() of it, whether it failed).
    found = []
    for m in messages[start + 1:]:
        if m["role"] == "user":
            for r in m["content"]:
                found.append((asked[r["tool_use_id"]], read_result(r["content"]), r["is_error"]))
    return found


def latest(messages: list[dict]) -> tuple[str, dict]:
    """The last plain message, and the last claim file in it."""
    prompt = [m["content"] for m in messages if isinstance(m["content"], str)][-1]
    return prompt, json.loads(re.findall(r'^\{"claim_id".*\}$', prompt, re.M)[-1])


def coordinator(messages: list[dict], call):
    claim, done = latest(messages)[1], results(messages)
    unusual = claim["damage"] in ("storm", "flood", "fire", "theft")
    if not done:
        return call("judge_claim", kind="unusual" if unusual else "routine",
                    reason=f"{claim['damage']} damage" if unusual else "a burst pipe, a normal amount")
    tool, last, failed = done[-1]
    if tool == "hand_to_person":
        return reply("end_turn", text(f"A person has {claim['claim_id']}."))
    if tool == "judge_claim" and unusual:
        return call("start_subagent", subagent="incident-search",
                    question=f"Which {claim['damage']} incidents are on record in this area?")
    if failed and claim["amount"] >= 10000:
        return call("hand_to_person",
                    reason=f"{last['subagent']} failed, and ${claim['amount']:,.0f} is too much to rate without it")
    if not any(r.get("subagent") == "policy-analysis" for _, r, _ in done):
        return call("start_subagent", subagent="policy-analysis", question="Is this damage covered, and which clause decides it?")
    if last.get("report", {}).get("gaps"):
        return call("start_subagent", subagent="policy-analysis", question="When was the roof renewed? Clause 4.2 needs it.")
    if "report" not in last:
        return call("start_subagent", subagent="synthesis", question="How high is the risk of this claim?")
    return reply("end_turn", text(f"The report on {claim['claim_id']} is filed: {last['report']['rating']} risk."))


def incident_search(messages: list[dict], call):
    claim, done = latest(messages)[1], results(messages)
    if not done or (done[-1][2] and len(done) < 2):  # a failed search is tried once more
        return call("search_incidents", damage=claim["damage"], area=claim["area"])
    if done[-1][2]:
        return reply("end_turn", text("The archive did not answer, twice. I can't say whether there are incidents."))
    found = [f"{i['incident_id']} ({i['source']}, {i['date']}): {i['text']}" for i in done[-1][1]["incidents"]]
    return reply("end_turn", text("\n".join(found) or "The archive has no such incident in this area."))


def policy_analysis(messages: list[dict], call):
    (prompt, claim), done = latest(messages), results(messages)
    if "When was the roof renewed" in prompt:
        if not done:
            return call("read_building", policy_id=claim["policy_id"])
        return reply("end_turn", text(f"The roof was renewed in {done[-1][1]['roof_renewed']} (building file)."))
    if not done:
        return call("read_policy", policy_id=claim["policy_id"])
    policy = done[-1][1]
    clause = policy["clauses"][0]
    return reply("end_turn", text(f"Policy {policy['policy_id']} covers {claim['damage']} damage up to "
                                  f"${policy['covers'][claim['damage']]:,.0f}. Clause {clause['clause']}: {clause['text']}"))


def synthesis(messages: list[dict], call):
    (prompt, claim), done = latest(messages), results(messages)
    if done:
        return reply("end_turn", text(f"I rated {claim['claim_id']} {done[-1][1]['rating']}."))
    incidents = re.findall(r"^(IN-\d+ \(.*)$", prompt, re.M)
    gap = "less than 20 years old" in prompt and "The roof was renewed" not in prompt
    return call("write_report", rating="medium" if any("invoices" in i for i in incidents) or "FAILED" in prompt else "low",
                reasons=incidents + re.findall(r"^(Policy P-\d+ covers.*)$", prompt, re.M)[-1:],
                gaps=["how old is the roof? Clause 4.2 needs it"] if gap else [])


ROLES = {"incident-search": incident_search, "policy-analysis": policy_analysis, "synthesis": synthesis}


def scripted_claude(**request):
    messages = request["messages"]
    role = next((name for name, who in TEAM.items() if who.prompt == request["system"]), "coordinator")

    def call(name: str, **args):
        return reply("tool_use", tool_use(f"t{len(messages)}", name, args))

    return ROLES.get(role, coordinator)(messages, call)


SCRIPT = [scripted_claude] * 120  # one per call to Claude; more than the program needs
