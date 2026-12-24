"""
The map of the topic, and the two checks before a subagent starts.

Claude hands the map in with the tool think_about_decomposition.
  - read_map(): is every angle answered, is no subject in two domains?
  - check_calls(): does this reply start one subagent per domain?
Both say what is wrong in words that Claude can act on.
An empty list of problems means: go ahead.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from subagents.tools import obj, string, tool

THINK = "think_about_decomposition"
# The sides to look at a topic from.
# They are questions, not domains: the domains come from the topic.
ANGLES = {
    "money": "payments, insurance, costs",
    "data": "records, sharing, privacy",
    "operations": "daily work, development, supply",
    "rules": "laws, inspections, proof for an auditor",
    "emerging": "new uses that are only starting",
    "industry": "what only this industry does",
}


def think_tool(team: list[str]) -> dict:
    angle = {"type": "string", "enum": list(ANGLES)}
    domain = obj(angle=angle, domain=string("A short name, 2-6 words"),
                 scope={"type": "array", "items": {"type": "string"},
                        "description": "The subjects that belong to this domain and to no other"},
                 rationale=string("Why the report needs this domain"),
                 expected_subagent={"type": "string", "enum": team})
    empty_angle = obj(reason=string("Why this topic has nothing here"), angle=angle)
    return tool(THINK,
                "Hand in the map of the topic. Do this first: no subagent starts before a map is accepted. Every angle needs a "
                "domain or a reason why it has none, and no subject may be in two domains. If the map comes back with "
                "problems, correct them and hand in the whole map again.",
                topic=string("The research topic"),
                identified_domains={"type": "array", "items": domain},
                angles_without_a_domain={"type": "array", "items": empty_angle})


@dataclass
class TopicMap:
    domains: dict[str, dict] = field(default_factory=dict)  # name -> its entry
    left_out: dict[str, str] = field(default_factory=dict)  # angle -> the reason it has no domain

    def find(self, name: object) -> str | None:
        """The domain with this name, whatever its capitals and spaces."""
        return next((d for d in self.domains if same(d) == same(name)), None)


def same(value: object) -> str:
    return " ".join(value.lower().split()) if isinstance(value, str) else ""


def rows_in(args: object, key: str) -> list[dict]:
    """The entries of a list in the tool's input. An input that isn't as asked has none."""
    listed = args.get(key) if isinstance(args, dict) else None
    return [row for row in listed if isinstance(row, dict)] if isinstance(listed, list) else []


# We define read_map(): it reads the map the model handed in and returns it as a TopicMap together with the list of what is wrong with it (-> tuple[TopicMap, list[str]]).
def read_map(args: dict, team: list[str], accepted: TopicMap) -> tuple[TopicMap, list[str]]:
    # We start an empty TopicMap(); the new map is built in it.
    new = TopicMap()

    # rows_in(args, "identified_domains") gives the domain entries; if there are none, the first problem is "the map has no domain" (`if ... else`).
    problems = [] if rows_in(args, "identified_domains") else ["the map has no domain"]

    # We go through every domain entry of the map.
    for entry in rows_in(args, "identified_domains"):
        # split() and join() turn the domain name's runs of spaces into one; if same() finds no text in it, the name is "".
        name = " ".join(entry["domain"].split()) if same(entry.get("domain")) else ""

        # If the accepted map knows the name (accepted.find), we keep its spelling: one name for one domain, or its result would get lost.
        name = accepted.find(name) or name

        # same() makes each subject of the scope lower case with single spaces, and empty ones are dropped; a scope that is not a list gives [].
        scope = [same(s) for s in entry["scope"] if same(s)] if isinstance(entry.get("scope"), list) else []

        # same() also tidies the angle and the subagent the entry expects (expected_subagent).
        angle, who = same(entry.get("angle")), same(entry.get("expected_subagent"))

        # An entry without a name or a scope, with an unknown angle or a subagent not in team is a problem; a name already in new is a problem; else the entry goes into new.domains.
        if not name or not scope or angle not in ANGLES or who not in team:
            problems.append(f"{name or 'a domain'}: needs a name, an angle, a scope and a subagent of the team")
        elif new.find(name):
            problems.append(f"{name} is there twice")
        else:
            new.domains[name] = {"angle": angle, "scope": scope, "expected_subagent": who}

    #   Good practice: have the model hand in its plan as a tool call with fixed fields, then check it in code: every angle has a domain or a reason, and no subject sits in two domains.

    #   Bad practice: trusting a plan because it has several subtasks: three domains can look thorough while whole angles get nothing and one subject is researched twice.

    # Step 2:

    # empty lists every angle of ANGLES that no domain of the new map has (the brackets are a short for loop).
    empty = [a for a in ANGLES if a not in {entry["angle"] for entry in new.domains.values()}]

    # rows_in(args, "angles_without_a_domain") gives the model's reasons: a dict of angle -> reason, for the rows whose reason is not empty.
    reasons = {same(r.get("angle")): r["reason"] for r in rows_in(args, "angles_without_a_domain") if same(r.get("reason"))}

    # An empty angle with a reason is kept in new.left_out, for the coverage note.
    new.left_out = {a: reasons[a] for a in empty if a in reasons}

    # skipped is every empty angle with no reason either.
    skipped = [a for a in empty if a not in reasons]

    # If anything was skipped, it becomes a problem that names those angles, and the map goes back to the model.
    problems += [f"no domain and no reason for: {', '.join(skipped)}"] if skipped else []

    # taken collects each domain's scope in turn, as a set of subjects.
    taken: set[str] = set()

    # We go through the domains of the new map one by one, each with its entry.
    for name, entry in new.domains.items():
        # A subject that an earlier domain already has goes into twice (`:=`) and is named as a problem: it would be researched twice.
        if twice := [subject for subject in entry["scope"] if subject in taken]:
            problems.append(f"{name} has subjects of another domain: {', '.join(twice)}")

        # We add this domain's subjects to taken (`|=` joins two sets).
        taken |= set(entry["scope"])

    # A later map may add a domain, but dropped lists every domain of the accepted map that new.find() can't find: a forgotten subtask could be hidden that way.
    dropped = [d for d in accepted.domains if not new.find(d)]

    # If any domain was dropped, it becomes a problem that names them.
    problems += [f"domains of the accepted map are gone: {', '.join(dropped)}"] if dropped else []

    # We return the new map and its problems; an empty list of problems means the map is accepted.
    return new, problems


def usable(call, team: list[str]) -> bool:
    """An Agent call names a domain and a subagent of the team, and has a prompt."""
    asked = call.input if isinstance(call.input, dict) else {}
    return bool(same(asked.get("domain")) and same(asked.get("prompt"))) and asked.get("subagent_type") in team


# We define check_calls(): it lists what is wrong with the Agent calls of one reply (-> list[str]); done holds the domains with findings, started every domain so far.
def check_calls(calls: list, topic_map: TopicMap, team: list[str], done: set[str], started: set[str]) -> list[str]:
    # If no map has been accepted yet (topic_map.domains is empty), we return one problem that asks for a map with the THINK tool.
    if not topic_map.domains:
        return [f"there is no accepted map yet. Hand one in with {THINK}"]

    # problems starts empty, and here will hold the domains the calls of this reply start.
    problems, here = [], set()

    #   Good practice: check the subagent calls of each reply against the accepted plan before any runs, so a forgotten or doubled domain is caught before the searches are paid for.

    #   Bad practice: running whatever Agent calls the model sends: five subagents for six domains, and the missing one shows up only as a gap after all the work is done.

    # Step 3:

    # We check the Agent calls of the reply one by one.
    for call in calls:
        # topic_map.find() looks up the call's domain in the map, but only for a call that usable(call, team) accepts; otherwise domain is None.
        domain = topic_map.find(call.input["domain"]) if usable(call, team) else None

        # A call must be usable(call, team) and name a domain that the map knows; otherwise we add a problem that says which.
        if not usable(call, team):
            problems.append("a call needs a domain, a prompt and a subagent of the team")
        elif domain is None:
            problems.append(f"{call.input['domain']} is not a domain of the map")

        # It also must not repeat a domain of this reply (here) or one that already has findings (done).
        elif domain in here or domain in done:
            problems.append(f"{domain} already has a subagent")

        # A known domain is added to here (`|=` joins two sets), so a second call for it is caught.
        here |= {domain} if domain else set()

    # missing is every domain of the map that no reply has started (here | started joins the two sets).
    missing = [d for d in topic_map.domains if d not in here | started]

    # We return the problems, plus one that names the missing domains; one problem of any kind and Research.start() holds back the whole reply.
    return problems + ([f"no subagent for: {', '.join(missing)}"] if missing else [])
