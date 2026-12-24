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


def held_back(calls: list, coverage: Coverage) -> dict[str, str]:
    """The Agent calls of one reply that don't start: call id -> why. All others start together."""
    reasons = {c.id: "Agent needs a subagent_type, a prompt, and an area or a region in covers"
               for c in calls if not usable(c, coverage.brief)}
    good = [c for c in calls if c.id not in reasons]
    searches = [c for c in good if c.input["subagent_type"] == SEARCH]
    names = [c.input["covers"] for c in searches]
    # Step 3: Insist on emitting multiple Task tool calls in a single coordinator response: hold back a reply that lacks one.
    #
    #   In the scripted run the coordinator's first reply starts only devices; if code let it run, patient data, liability and daily use would each wait a turn, though none needs another's result.
    #
    #   Good practice: hold back a coordinator reply that leaves out an independent task, and say which tasks to add, so Claude sends them all in one reply.
    #   Bad practice: only asking for parallel calls in the prompt: Claude may still start one subagent per reply, and each later one waits a full turn for no reason.
    #
    #   The fix holds back every call of a reply that leaves out a search still in coverage.open (the Task tool is now Agent): held_back(calls, coverage).
    # missing is every area or region in coverage.open that no search call of this reply covers.
    missing = [name for name in coverage.open if name not in names]
    # If one is missing, none of the reply's usable calls starts, and the reason asks for all of them in one reply.
    if searches and missing:
        return reasons | {c.id: f"Not started. These need a search too: {', '.join(missing)}. Send all of them in one reply"
                          for c in good}

    for n, (call, name) in enumerate(zip(searches, names)):
        if name in names[:n] or (name not in coverage.open and coverage.searches[name]):
            reasons[call.id] = f"Not started. {name} has its search already"
    for n, call in enumerate(c for c in good if c.input["subagent_type"] == SYNTHESIS):  # this one does need results
        if searches or coverage.open:
            reasons[call.id] = "Not started. synthesis needs the results of the searches: start it when they are back"
        elif n or not coverage.findings:
            reasons[call.id] = "Not started. One synthesis is enough" if n else "Not started. There is no finding to write from"
    return reasons
