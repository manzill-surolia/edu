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


def read_map(args: dict, team: list[str], accepted: TopicMap) -> tuple[TopicMap, list[str]]:
    """The map Claude handed in, and what is wrong with it."""
    new = TopicMap()
    problems = [] if rows_in(args, "identified_domains") else ["the map has no domain"]
    for entry in rows_in(args, "identified_domains"):
        name = " ".join(entry["domain"].split()) if same(entry.get("domain")) else ""
        name = accepted.find(name) or name  # one name for one domain, or its result would get lost
        scope = [same(s) for s in entry["scope"] if same(s)] if isinstance(entry.get("scope"), list) else []
        angle, who = same(entry.get("angle")), same(entry.get("expected_subagent"))
        if not name or not scope or angle not in ANGLES or who not in team:
            problems.append(f"{name or 'a domain'}: needs a name, an angle, a scope and a subagent of the team")
        elif new.find(name):
            problems.append(f"{name} is there twice")
        else:
            new.domains[name] = {"angle": angle, "scope": scope, "expected_subagent": who}

    # Step 2: Use 'think_about_decomposition' tool first to map the full landscape, and check that map in code.
    #
    #   The first map for blockchain in healthcare had three domains and nothing at all for rules, emerging uses or what only healthcare does, and hospital administration took billing and patient files that the other two already had.
    #
    #   Good practice: have Claude hand in its plan as a tool call with fixed fields, then check it in code: every angle has a domain or a reason, and no subject sits in two domains.
    #   Bad practice: trusting a plan because it has several subtasks: three domains can look thorough while whole angles get nothing and one subject is researched twice.
    #
    #   The fix checks the map itself, not the number of subtasks: every angle needs a domain or a reason, and no subject may be in two domains, to minimize duplication: read_map(args, team, accepted).
    # empty lists the ANGLES that no domain of the new map was given.
    empty = [a for a in ANGLES if a not in {entry["angle"] for entry in new.domains.values()}]
    # rows_in(args, "angles_without_a_domain") gives Claude's reasons; an angle with a reason is kept in new.left_out for the coverage note.
    reasons = {same(r.get("angle")): r["reason"] for r in rows_in(args, "angles_without_a_domain") if same(r.get("reason"))}
    new.left_out = {a: reasons[a] for a in empty if a in reasons}
    # An angle with neither a domain nor a reason is a problem, and the map goes back to Claude.
    skipped = [a for a in empty if a not in reasons]
    problems += [f"no domain and no reason for: {', '.join(skipped)}"] if skipped else []
    # taken collects each domain's scope in turn, so a subject that an earlier domain has is named: it would be researched twice.
    taken: set[str] = set()
    for name, entry in new.domains.items():
        if twice := [subject for subject in entry["scope"] if subject in taken]:
            problems.append(f"{name} has subjects of another domain: {', '.join(twice)}")
        taken |= set(entry["scope"])

    # A later map may add a domain.
    # It may not drop one: a forgotten subtask could be hidden that way.
    dropped = [d for d in accepted.domains if not new.find(d)]
    problems += [f"domains of the accepted map are gone: {', '.join(dropped)}"] if dropped else []
    return new, problems


def usable(call, team: list[str]) -> bool:
    """An Agent call names a domain and a subagent of the team, and has a prompt."""
    asked = call.input if isinstance(call.input, dict) else {}
    return bool(same(asked.get("domain")) and same(asked.get("prompt"))) and asked.get("subagent_type") in team


def check_calls(calls: list, topic_map: TopicMap, team: list[str], done: set[str], started: set[str]) -> list[str]:
    """What is wrong with the Agent calls of one reply. `done`: domains with findings. `started`: every domain so far."""
    if not topic_map.domains:
        return [f"there is no accepted map yet. Hand one in with {THINK}"]
    problems, here = [], set()
    # Step 3: Emit multiple Task calls in single response to spawn all subagents in parallel, one for each domain of the map.
    #
    #   A map is only a plan: Claude could still start five subagents for six domains, or two for one domain, and a forgotten domain would show only as a gap at the end, after every search was paid for.
    #
    #   Good practice: check the subagent calls of each reply against the accepted plan before any runs, so a forgotten or doubled domain is caught before the searches are paid for.
    #   Bad practice: running whatever Agent calls Claude sends: five subagents for six domains, and the missing one shows up only as a gap after all the work is done.
    #
    #   The fix compares the Agent calls of one reply (the Task tool is now called Agent) with the accepted map before any of them runs: check_calls(calls, topic_map, team, done, started).
    for call in calls:
        # A call must be usable(call, team), name a domain that topic_map.find(name) knows, and not repeat a domain of this reply or one with findings.
        domain = topic_map.find(call.input["domain"]) if usable(call, team) else None
        if not usable(call, team):
            problems.append("a call needs a domain, a prompt and a subagent of the team")
        elif domain is None:
            problems.append(f"{call.input['domain']} is not a domain of the map")
        elif domain in here or domain in done:
            problems.append(f"{domain} already has a subagent")
        here |= {domain} if domain else set()
    # missing is every domain of the map that no reply has started; one problem of any kind and Research.start() holds back the whole reply.
    missing = [d for d in topic_map.domains if d not in here | started]
    return problems + ([f"no subagent for: {', '.join(missing)}"] if missing else [])
