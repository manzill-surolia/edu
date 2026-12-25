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


# What read_map() gives back: the new map, and what is wrong with it.
MapAndProblems = tuple[TopicMap, list[str]]


def same(value: object) -> str:
    return " ".join(value.lower().split()) if isinstance(value, str) else ""


def rows_in(args: object, key: str) -> list[dict]:
    """The entries of a list in the tool's input. An input that isn't as asked has none."""
    listed = args.get(key) if isinstance(args, dict) else None
    return [row for row in listed if isinstance(row, dict)] if isinstance(listed, list) else []


# read_map(): reads the map the model handed in, and lists what is wrong with it.
#   def read_map(...)   makes a function with this name; take_map() in
#                       coordinator/research.py calls it for each map
#   args: dict          input: the tool call's input: {"topic": ...,
#                       "identified_domains": [...], ...}
#   team: list[str]     input: the subagents there are:
#                       ["search-any-domain", "search-compliance", ...]
#   accepted: TopicMap  input: the map accepted before; empty at first
#   -> MapAndProblems   returns the new TopicMap and its problems;
#                       no problems means the map is accepted
def read_map(args: dict, team: list[str], accepted: TopicMap) -> MapAndProblems:
    # We start an empty TopicMap(); the new map is built in it.
    new = TopicMap()

    # We start an empty list of problems.
    problems = []

    # If the map has no domain entries (rows_in(args, "identified_domains") gives []), the first problem is "the map has no domain".
    if not rows_in(args, "identified_domains"):
        problems.append("the map has no domain")

    # We go through every domain entry of the map.
    for entry in rows_in(args, "identified_domains"):
        # If same() finds text in the entry's "domain", we tidy that name.
        if same(entry.get("domain")):
            # split() and join() turn the name's runs of spaces into one: "Medical   records" -> "Medical records".
            name = " ".join(entry["domain"].split())
        else:
            # If not, the name is "".
            name = ""

        # If the accepted map knows the name (accepted.find), we keep its spelling: one name for one domain, or its result would get lost.
        #   accepted.find(name)  the name as the accepted map writes it,
        #                        or None when it doesn't have it
        #   ... or name          when that is None, the name as it is
        name = accepted.find(name) or name

        # We start an empty list for the subjects of this domain's scope.
        scope = []

        # If the entry's scope is a list (isinstance), we read its subjects; a scope that is not a list leaves scope empty.
        if isinstance(entry.get("scope"), list):
            # We go through the subjects of the scope, in their order.
            for subject in entry["scope"]:
                # If same() finds text in the subject, we add it in lower case with single spaces: "privacy law"; an empty one is dropped.
                if same(subject):
                    scope.append(same(subject))

        # same() tidies the angle of the entry: "money".
        angle = same(entry.get("angle"))

        # same() also tidies the subagent the entry expects (expected_subagent): "search-blockchain-payments".
        who = same(entry.get("expected_subagent"))

        # An entry without a name or a scope, with an unknown angle or with a subagent not in team is a problem.
        #   {name or 'a domain'}  the name, or "a domain" when it is ""
        if not name or not scope or angle not in ANGLES or who not in team:
            problems.append(f"{name or 'a domain'}: needs a name, an angle, a scope and a subagent of the team")

        # A name that new already has (new.find) is a problem: the domain is there twice.
        elif new.find(name):
            problems.append(f"{name} is there twice")

        # Else the entry goes into new.domains under its name.
        else:
            new.domains[name] = {"angle": angle, "scope": scope, "expected_subagent": who}

    #   Good practice: have the model hand in its plan as a tool call with fixed fields, then check it in code: every angle has a domain or a reason, and no subject sits in two domains.

    #   Bad practice: trusting a plan because it has several subtasks: three domains can look thorough while whole angles get nothing and one subject is researched twice.

    # Step 2:

    # We start an empty set for the angles that the domains of the new map have.
    used_angles = set()

    # We go through the entries of the new map's domains (new.domains.values()).
    for entry in new.domains.values():
        # We add the entry's angle to used_angles; a set keeps each angle once.
        used_angles.add(entry["angle"])

    # We start an empty list for the angles that no domain has.
    empty = []

    # We go through every angle of ANGLES, in its order: "money", "data" ...
    for angle in ANGLES:
        # If no domain of the new map has this angle, we add it to empty.
        if angle not in used_angles:
            empty.append(angle)

    # We start an empty dict for the model's reasons: angle -> why the topic has nothing there.
    reasons = {}

    # We go through the rows of the model's "angles_without_a_domain" (rows_in gives only the rows that are dicts).
    for row in rows_in(args, "angles_without_a_domain"):
        # If the row's reason has no text (same() gives ""), we skip the row: continue goes on with the next one.
        if not same(row.get("reason")):
            continue

        # same() tidies the row's angle: "emerging".
        angle = same(row.get("angle"))

        # We keep the reason under its angle in reasons.
        reasons[angle] = row["reason"]

    # We start an empty dict for the empty angles that have a reason.
    left_out = {}

    # We go through the empty angles, in their order.
    for angle in empty:
        # If the model gave a reason for this angle, we keep it in left_out.
        if angle in reasons:
            left_out[angle] = reasons[angle]

    # The new map keeps them in new.left_out, for the coverage note.
    new.left_out = left_out

    # We start an empty list for the empty angles with no reason either.
    skipped = []

    # We go through the empty angles again, in their order.
    for angle in empty:
        # If the model gave no reason for this angle, we add it to skipped.
        if angle not in reasons:
            skipped.append(angle)

    # If anything was skipped, it becomes a problem that names those angles, and the map goes back to the model.
    if skipped:
        problems.append(f"no domain and no reason for: {', '.join(skipped)}")

    # taken collects each domain's scope in turn, as a set of subjects.
    taken: set[str] = set()

    # We go through the domains of the new map one by one, each with its entry.
    for name, entry in new.domains.items():
        # We start an empty list for the subjects of this domain that an earlier domain already has.
        twice = []

        # We go through the subjects of this domain's scope.
        for subject in entry["scope"]:
            # If an earlier domain already has the subject (it is in taken), we add it to twice.
            if subject in taken:
                twice.append(subject)

        # If any subject is in twice, it is named as a problem: it would be researched twice.
        if twice:
            problems.append(f"{name} has subjects of another domain: {', '.join(twice)}")

        # We add this domain's subjects to taken (`|=` joins two sets).
        taken |= set(entry["scope"])

    # We start an empty list for the domains of the accepted map that the new map dropped.
    dropped = []

    # We go through the domains of the accepted map: a later map may add a domain, but a forgotten subtask could hide by dropping one.
    for domain in accepted.domains:
        # If new.find() can't find the domain in the new map, we add it to dropped.
        if not new.find(domain):
            dropped.append(domain)

    # If any domain was dropped, it becomes a problem that names them.
    if dropped:
        problems.append(f"domains of the accepted map are gone: {', '.join(dropped)}")

    # We return the new map and its problems; an empty list of problems means the map is accepted.
    return new, problems


def usable(call, team: list[str]) -> bool:
    """An Agent call names a domain and a subagent of the team, and has a prompt."""
    asked = call.input if isinstance(call.input, dict) else {}
    return bool(same(asked.get("domain")) and same(asked.get("prompt"))) and asked.get("subagent_type") in team


# check_calls(): lists what is wrong with the Agent calls of one reply.
#   def check_calls(...)  makes a function with this name; start() in
#                         coordinator/research.py calls it for each reply
#   calls: list           input: the reply's Agent calls (tool_use blocks)
#   topic_map: TopicMap   input: the accepted map
#   team: list[str]       input: the subagents there are:
#                         ["search-any-domain", "search-compliance", ...]
#   done: set[str]        input: the domains that already have findings:
#                         {"Payments and claims"}
#   started: set[str]     input: every domain started so far
#   -> list[str]          returns the problems; [] means: go ahead
def check_calls(calls: list, topic_map: TopicMap, team: list[str], done: set[str], started: set[str]) -> list[str]:
    # If no map has been accepted yet (topic_map.domains is empty), we return one problem that asks for a map with the THINK tool.
    if not topic_map.domains:
        return [f"there is no accepted map yet. Hand one in with {THINK}"]

    # We start an empty list of problems.
    problems = []

    # here will hold the domains that the calls of this reply start, an empty set to begin with.
    here = set()

    #   Good practice: check the subagent calls of each reply against the accepted plan before any runs, so a forgotten or doubled domain is caught before the searches are paid for.

    #   Bad practice: running whatever Agent calls the model sends: five subagents for six domains, and the missing one shows up only as a gap after all the work is done.

    # Step 3:

    # We check the Agent calls of the reply one by one.
    for call in calls:
        # If usable(call, team) accepts the call, topic_map.find() looks up its domain in the map (None when the map doesn't know it).
        if usable(call, team):
            domain = topic_map.find(call.input["domain"])
        else:
            # If not, domain is None.
            domain = None

        # A call must be usable(call, team) and name a domain that the map knows; otherwise we add a problem that says which.
        if not usable(call, team):
            problems.append("a call needs a domain, a prompt and a subagent of the team")
        elif domain is None:
            problems.append(f"{call.input['domain']} is not a domain of the map")

        # It also must not repeat a domain of this reply (here) or one that already has findings (done).
        elif domain in here or domain in done:
            problems.append(f"{domain} already has a subagent")

        # If the call names a known domain, we add it to here, so a second call for it is caught.
        if domain:
            here.add(domain)

    # We join the domains of this reply and the ones started before into one set (`|` joins two sets).
    all_started = here | started

    # We start an empty list for the domains of the map that nobody has started.
    missing = []

    # We go through the domains of the map, in their order.
    for domain in topic_map.domains:
        # If no reply has started this domain, we add it to missing.
        if domain not in all_started:
            missing.append(domain)

    # If no domain is missing, we return the problems as they are (a guard clause).
    if not missing:
        return problems

    # We return the problems plus one that names the missing domains; one problem of any kind and Research.start() holds back the whole reply.
    return problems + [f"no subagent for: {', '.join(missing)}"]
