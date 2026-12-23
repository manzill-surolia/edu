"""For subagents/approval_note.py and subagents/old_team.py: one claim, and a scripted Claude in five roles.

One function answers for the coordinator and its four subagents. Each role uses what is in its own request and nothing
else: the coordinator does what its prompt and the Agent tool's text tell it, a researcher answers in the format its
definition asks for, and the writer can only use the findings that stand in its prompt."""

import json
import re

from claude_env import reply, text, tool_use
from demo.risk_queue import latest, results
from subagents.definitions import NOTE_TEAM, RESEARCHERS

CLAIM_ID = "CL-303"
QUESTIONS = {
    "incident-search": "Did a storm hit this area, and is anything on record that speaks against such a claim?",
    "policy-analysis": "Is this storm damage covered, and is the roof young enough for the clause?",
    "shop-check": "What is on record about the shop that sent the invoice, and from when is it?",
}


def coordinator(request: dict, claim: dict, done: list, calls):
    told = request["system"] + request["tools"][0]["description"]
    back = {r["subagent"]: r for _, r, failed in done if not failed and "subagent" in r}
    if done and done[-1][0] == "hand_to_person":
        return reply("end_turn", text(f"A person has {claim['claim_id']}."))
    if done and done[-1][2]:
        return calls(("hand_to_person", {"reason": f"no subagent could start: {done[-1][1]['error']}"}))
    if "note-writer" in back:
        return reply("end_turn", text(f"The note on {claim['claim_id']} is filed."))

    def agent(name: str, *parts: str) -> tuple[str, dict]:
        prompt = "\n\n".join([f"Claim {claim['claim_id']}:\n{json.dumps(claim)}", *parts])
        return "Agent", {"subagent_type": name, "description": f"{name} for {claim['claim_id']}", "prompt": prompt}

    if missing := [name for name in RESEARCHERS if name not in back]:
        return calls(*[agent(name, QUESTIONS[name]) for name in (missing if "same reply" in told else missing[:1])])
    if "sees only" not in told:
        return calls(agent("note-writer", "Write the approval note from what the others found."))
    found = [f for name in RESEARCHERS for f in (back[name]["findings"] if isinstance(back[name]["findings"], list) else [])]
    if found:
        return calls(agent("note-writer", "Write the approval note from these findings:\n" + json.dumps(found)))
    sentences = [re.sub(r" \([^()]*\)$", "", line) for name in RESEARCHERS for line in back[name]["findings"].split("\n")]
    return calls(agent("note-writer", "Write the approval note. This is what we found:\n" + "\n".join(sentences)))


def researcher(name: str, request: dict, claim: dict, done: list, calls):
    if not done:
        return calls(*{"incident-search": [("search_incidents", {"damage": claim["damage"], "area": claim["area"]})],
                       "policy-analysis": [("read_policy", {"policy_id": claim["policy_id"]}),
                                           ("read_building", {"policy_id": claim["policy_id"]})],
                       "shop-check": [("read_shop", {"shop": claim["shop"]})]}[name])
    facts = []  # (claim, evidence, source, date, confidence)
    for _, got, _ in done:
        facts += [(i["text"], i["text"], f"{i['source']}, {i['incident_id']}", i["date"],
                   "medium" if "notice board" in i["source"] else "high") for i in got.get("incidents", [])]
        facts += [(c["text"], c["text"], f"policy {got['policy_id']}, clause {c['clause']}", None, "high")
                  for c in got.get("clauses", [])]
        if "roof_renewed" in got:
            facts.append((f"The roof was renewed in {got['roof_renewed']}.", f"roof_renewed: {got['roof_renewed']}",
                          f"building file of {got['policy_id']}", None, "high"))
        facts += [(e["text"], e["text"], e["source"], e["date"], "high") for e in got.get("entries", [])]
    if "is JSON" not in request["system"]:
        return reply("end_turn", text("\n".join(f"{fact} ({source}, {date or 'no date'})" for fact, _, source, date, _ in facts)))
    fields = ("claim", "evidence", "source", "date", "confidence")
    return reply("end_turn", text(json.dumps({"findings": [dict(zip(fields, fact)) for fact in facts], "not_covered": ""})))


def note_writer(prompt: str, done: list, calls):
    if done:
        return reply("end_turn", text("The note could not be filed." if done[-1][2] else "The note is filed."))
    as_json = re.search(r"^\[\{.*\}\]$", prompt, re.M)
    if as_json:
        points = [{"text": f["claim"] + ("" if f["confidence"] == "high" else f" (confidence: {f['confidence']})"),
                   "source": f["source"], "date": f["date"]} for f in json.loads(as_json[0])]
    else:  # sentences, or nothing at all: then only what is true of every such claim is left to say
        lines = prompt.partition("This is what we found:\n")[2].splitlines() or ["Storm damage to a roof is usually covered."]
        points = [{"text": line, "source": None, "date": None} for line in lines]
    return calls(("file_note", {"points": points}))


def scripted_claude(**request):
    messages = request["messages"]
    (prompt, claim), done = latest(messages), results(messages)

    def calls(*wanted: tuple[str, dict]):
        return reply("tool_use", *[tool_use(f"t{len(messages)}-{i}", name, args) for i, (name, args) in enumerate(wanted, 1)])

    # A definition may have a format at its end or not, so the start of its prompt says who is asked.
    role = next((n for n, who in NOTE_TEAM.items() if request["system"].startswith(who.prompt.partition(".")[0])), None)
    if role is None:
        return coordinator(request, claim, done, calls)
    return note_writer(prompt, done, calls) if role == "note-writer" else researcher(role, request, claim, done, calls)


SCRIPT = [scripted_claude] * 120  # one per call to Claude; more than the program needs
