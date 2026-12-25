"""
The coordinator's two tools, and which Agent calls of a reply may start.

Claude Code and the Agent SDK have the Agent tool built in (once Task).
  - Ours adds `covers`, so code can tell what a search is for.
  - publish_report belongs to this project.
"""

from __future__ import annotations

from coordinator.coverage import Brief, Coverage

SEARCH, SYNTHESIS, ALL = "web-search", "synthesis", "whole report"


def tools(brief: Brief) -> list[dict]:
    text = {"type": "string"}
    fields = {"subagent_type": {"type": "string", "enum": [SEARCH, SYNTHESIS]},
              "covers": {"type": "string", "enum": [*brief.needs, ALL],
                         "description": f"The area or region this search is for. For synthesis: {ALL}"},
              "prompt": {**text, "description": "The whole task. The subagent sees nothing else of this conversation"}}
    return [
        {"name": "Agent", "strict": True,
         "description": "Start a subagent. web-search finds sources for one area or one region. synthesis writes the report "
                        "from all findings (the program adds them to its prompt) and names the gaps. Searches don't need each "
                        "other's results, so send all of them in one reply: they then run at the same time.",
         "input_schema": {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}},
        {"name": "publish_report", "strict": True,
         "description": "Publish the last report of synthesis. It can't be taken back. Read its coverage_gaps first: a gap "
                        "needs a search of its own, and then synthesis again.",
         "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}}]


def usable(call, brief: Brief) -> bool:
    """A call names a subagent, has a prompt, and a search says what it is for."""
    args = call.input if isinstance(call.input, dict) else {}
    kind, prompt, covers = (args.get(field) for field in ("subagent_type", "prompt", "covers"))
    return isinstance(prompt, str) and bool(prompt.strip()) and (kind == SYNTHESIS or kind == SEARCH and covers in brief.needs)


# held_back(): finds the Agent calls of one reply that must not start yet.
#   def held_back(...)  makes a function with this name;
#                       Research.held_back() in research.py calls
#                       it for each reply
#   calls: list         input: the Agent calls of one reply, such as the
#                       one search for "devices" (id "search-devices")
#   coverage: Coverage  input: the report's state; coverage.open lists
#                       what needs a search now: "devices", "liability"...
#   -> dict[str, str]   returns call id -> why it waits; a call that is not
#                       in it starts, together with the others
def held_back(calls: list, coverage: Coverage) -> dict[str, str]:
    # We start an empty dict of call id -> why the call waits.
    reasons = {}

    # We go through the Agent calls of the reply, in their order.
    for call in calls:
        # If usable() refuses the call, it gets a reason that says what an Agent call needs.
        if not usable(call, coverage.brief):
            reasons[call.id] = "Agent needs a subagent_type, a prompt, and an area or a region in covers"

    # We start an empty list for the calls without a reason.
    good = []

    # We go through the calls again, in their order.
    for call in calls:
        # If the call has no reason in reasons, we keep it in good.
        if call.id not in reasons:
            good.append(call)

    # We start an empty list for the good calls for a web-search subagent.
    searches = []

    # We go through the good calls.
    for call in good:
        # If the call asks for a web-search subagent (SEARCH), we keep it in searches.
        if call.input["subagent_type"] == SEARCH:
            searches.append(call)

    # names lists what each search covers, an area or a region (the brackets are a short for loop).
    #   c.input["covers"]  what one search is for: "devices"
    #   for c in searches  once for each search, in their order
    names = [c.input["covers"] for c in searches]

    #   Good practice: hold back a coordinator reply that leaves out an independent task, and say which tasks to add, so the model sends them all in one reply.

    #   Bad practice: only asking for parallel calls in the prompt: the model may still start one subagent per reply, and each later one waits a full turn for no reason.

    # Step 3:

    # We start an empty list for what still needs a search but has none in this reply.
    missing = []

    # We go through every name in coverage.open, in its order.
    for name in coverage.open:
        # If no search of this reply covers the name, we add it to missing.
        if name not in names:
            missing.append(name)

    # If the reply has searches and one is missing, none of the reply's usable calls starts: they would only run one after another, so the reason asks for all of them in one reply.
    if searches and missing:
        # We return the reasons with one more for each good call (`|` merges two dicts, the brackets are a short for loop).
        #   reasons | {...}       reasons, and the new dict after it
        #   c.id: f"..."          each good call's id -> the reason
        #   {', '.join(missing)}  the names: "patient data, liability"
        return reasons | {c.id: f"Not started. These need a search too: {', '.join(missing)}. Send all of them in one reply"
                          for c in good}

    # We go through the searches with their names, numbered by enumerate.
    #   zip(searches, names)  pairs each search with the name it covers
    #   enumerate(...)        numbers the pairs: 0, 1, 2...
    #   n, (call, name)       the number, then the search and its name
    for n, (call, name) in enumerate(zip(searches, names)):
        # A search is held back if an earlier one of this reply covers the same name, or if its name is no longer open and was searched already.
        #   name in names[:n]          an earlier search covers it too
        #   name not in coverage.open  nothing about it is open now
        #   coverage.searches[name]    and it was searched at least once
        if name in names[:n] or (name not in coverage.open and coverage.searches[name]):
            reasons[call.id] = f"Not started. {name} has its search already"

    # We start an empty list for the good calls for synthesis.
    syntheses = []

    # We go through the good calls.
    for call in good:
        # If the call asks for synthesis (SYNTHESIS), we keep it in syntheses.
        if call.input["subagent_type"] == SYNTHESIS:
            syntheses.append(call)

    # We go through the synthesis calls, numbered by enumerate (n is 0 for the first).
    for n, call in enumerate(syntheses):
        # Synthesis needs the results of the searches, so it waits while searches run in this reply or are still due.
        if searches or coverage.open:
            reasons[call.id] = "Not started. synthesis needs the results of the searches: start it when they are back"

        # If not, a second synthesis call of the same reply (n above 0) doesn't start either.
        elif n:
            reasons[call.id] = "Not started. One synthesis is enough"

        # If not, a synthesis with no finding to write from doesn't start.
        elif not coverage.findings:
            reasons[call.id] = "Not started. There is no finding to write from"

    # We return the reasons; a call without one starts.
    return reasons
