"""For sessions/long_claim.py, sessions/old_desk.py and the tests: a scripted Claude that works on CL-313 for several days.

It knows what stands in the request, and nothing else: the documents it has read, the summary it was given. When two
versions of a text are there, it uses the later one. It reads a document again only when a message says that it was
replaced, because nothing else could tell it. One mistake is on purpose: when a settlement was worked out before in the
same conversation, it takes the days over from that one. How often a real model does that is not measured here."""

import re

from claude_env import reply, text, tool_use
from tools.claim_tools import read_result

QUESTION = "Which orders wait for the press?"

# What it looks for in a text. The last match counts: a later message, or a newer version.
PATTERNS = {
    "bought": r"bought the press new in December (\d{4})", "age": r"age: (\d+) years", "standstill": r"pays \$([\d,.]+\d) for each day",
    "less": r"less (\d+)% for each year", "orders": r"(\S+ school calendars) wait", "due": r"They are due on (\S+\d)",
    "repair price": r"work included: \$([\d,.]+\d)", "repair days": r"runs again after (\d+) days",
    "new price": r"set up in the shop: \$([\d,.]+\d)", "new days": r"Delivery takes (\d+) days",
}


def field(block, name: str):
    """A saved conversation comes back as dicts, a reply of this run as objects."""
    return block.get(name) if isinstance(block, dict) else getattr(block, name, None)


def known(messages: list[dict]) -> dict[str, str]:
    """Everything it can read in the conversation, by what it is about."""
    parts = []
    for message in messages:
        if isinstance(message["content"], str):
            parts.append(message["content"])
        elif message["role"] == "user":
            parts += ["\n".join(read_result(r["content"]).get("lines", [])) for r in message["content"]]
    all_of_it = "\n".join(parts)
    return {what: found[-1] for what, pattern in PATTERNS.items() if (found := re.findall(pattern, all_of_it))} | {
        "rollers": "rollers have rusted" in all_of_it}


def findings(facts: dict) -> dict[str, dict]:
    def one(says: str, *documents: str) -> dict:
        return {"says": says, "documents": [*documents]}

    years = 2026 - int(facts["bought"]) if "bought" in facts else int(facts["age"])
    value = float(facts["new price"].replace(",", "")) * (100 - int(facts["less"]) * years) / 100
    return {"damage": one("motor and rollers" if facts["rollers"] else "the motor", "REPORT"),
            "repair": one(f"${facts['repair price']}, {facts['repair days']} days", "QUOTE"),
            "new press": one(f"${facts['new price']}, {facts['new days']} days", "OFFER"),
            "age": one(f"{years} years", "STATEMENT"),
            "value": one(f"${value:,.2f}", "STATEMENT", "POLICY", "OFFER"),
            "standstill": one(f"${facts['standstill']} a day", "POLICY")}


def scripted_claude(**request):
    messages = request["messages"]
    start = max(i for i, m in enumerate(messages) if isinstance(m["content"], str))
    message, facts = messages[start]["content"], known(messages)
    asked = [(b, i) for i, m in enumerate(messages) if m["role"] == "assistant" for b in m["content"] if field(b, "type") == "tool_use"]
    done = [field(b, "name") for b, i in asked if i > start]

    def call(name: str, *inputs: dict):
        return reply("tool_use", *[tool_use(f"t{len(messages)}-{n}", name, args) for n, args in enumerate(inputs, 1)])

    if way := re.search(r"one settlement: (\w+)", message):
        if "propose_settlement" in done:
            return reply("end_turn", text(f"The settlement is filed: {way[1]}."))
        earlier = [field(b, "input")["days"] for b, i in asked if i < start and field(b, "name") == "propose_settlement"]
        price, days = (("repair price", "repair days") if way[1] == "repair" else ("", "new days"))
        machine = facts[price] if price else findings(facts)["value"]["says"][1:]
        return call("propose_settlement", {"way": way[1], "machine": float(machine.replace(",", "")), "days": earlier[-1] if earlier else int(facts[days])})

    if message == QUESTION:
        return reply("end_turn", text(f"{facts['orders']}, due on {facts['due']}."))

    replaced = re.search(r"^Replaced: ([A-Z, ]+)\.", message)
    whole_folder = re.search(r"whole folder \(([A-Z, ]+)\)", message)
    if "read_document" not in done:
        wanted = (replaced or whole_folder)[1].split(", ") if replaced or whole_folder else ["POLICY"]  # after a summary only the rule is missing
        return call("read_document", *[{"document": name} for name in wanted])
    if "save_findings" not in done:
        every = findings(facts)
        still_open = re.findall(r"^- ([a-z ]+):", message.partition("Open now:")[2], re.M)
        wanted = [about for about, f in every.items() if set(f["documents"]) & set(replaced[1].split(", "))] if replaced else still_open or [*every]
        return call("save_findings", {"findings": [{"about": about, **every[about]} for about in wanted]})
    return reply("end_turn", text(f"The findings are saved: {', '.join(findings(facts))}."))


SCRIPT = [scripted_claude] * 80  # one per call to Claude; more than the program needs
