"""
After a failure: the coordinator's decision, and the limits on it.

Claude reads the error and decides with one tool, handle_subagent_error.
  - Code refuses a decision that can't help, and says why.
  - It carries out the others.
  - The error is not an input of the tool: code has it already.
"""

from __future__ import annotations

from backend.sources import SECTIONS
from coordinator.gaps import Section
from subagents.search import WHERE, read_where, spans

MAX_SEARCHES = 4  # for one section: the first one and three more
ACTIONS = {
    "retry_with_modification": "ask the same source again, for fewer years. Only when is_retryable is true",
    "use_alternative_source": "ask a source that was not asked yet for this section",
    "proceed_with_partial": "go on with the documents you have. The report names the missing years",
    "escalate": "a person has to do something first, for example renew a key. The report names the missing years",
}
HANDLE_TOOL = {
    "name": "handle_subagent_error",
    "description": "Decide what happens after a subagent handed over an error, or while a section still misses years. "
                   "The program carries your decision out and returns the new hand-over. The actions: "
                   + ". ".join(f"{name}: {about}" for name, about in ACTIONS.items()) + ".",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "subagent_id": {"type": "string", "enum": list(SECTIONS), "description": "The section the error is about"},
            "recovery_action": {"type": "string", "enum": list(ACTIONS)},
            "recovery_parameters": {
                "description": "The new search, for the first two actions. null for the other two",
                "anyOf": [{"type": "object", "properties": WHERE, "required": list(WHERE), "additionalProperties": False},
                          {"type": "null"}]},
        },
        "required": ["subagent_id", "recovery_action", "recovery_parameters"], "additionalProperties": False},
}


def read_decision(args: object, sections: dict[str, Section]) -> tuple[Section, str, str, list[int]]:
    """(section, action, source, years) from the tool call. Raises ValueError when the decision can't be carried out."""
    args = args if isinstance(args, dict) else {}
    name, action = str(args.get("subagent_id")), str(args.get("recovery_action"))
    if name not in sections:
        raise ValueError(f"subagent_id must be one of: {', '.join(sections)}")
    if action not in ACTIONS:
        raise ValueError(f"recovery_action must be one of: {', '.join(ACTIONS)}")
    section = sections[name]
    if not section.searches:
        raise ValueError("it has no hand-over yet. Start its subagent with Agent first")
    if not section.missing:
        raise ValueError("nothing is missing there, so there is nothing to recover")
    if action == "proceed_with_partial" and not section.documents:
        raise ValueError("there is no document to go on with. Ask another source, or escalate")
    source, years = read_where(args.get("recovery_parameters")) if action in list(ACTIONS)[:2] else ("", [])
    if source and (problem := no_use(section, source, years)):
        raise ValueError(problem)
    return section, action, source, years


# no_use(): says why a new search can't help; "" means go ahead.
#   def no_use(...)   makes a function with this name; read_decision()
#                     above calls it before a new search
#   section: Section  input: the section to search again, "inspections"
#   source: str       input: the source to ask, "register"
#   years: list[int]  input: the years to ask for, [2023, 2024]
#   -> str            returns the reason, or "" when nothing is in the way
def no_use(section: Section, source: str, years: list[int]) -> str:
    # We start before as an empty list: the searches of this section that already went to the same source.
    before = []

    # We go through the searches of the section, in their order.
    for search in section.searches:
        # If the search went to the same source, we add it to before.
        if search.source == source:
            before.append(search)

    #   Good practice: enforce retry limits in code and tell the model why a retry was refused, so it picks another way; a rule in the prompt alone doesn't stop it repeating a call.

    #   Bad practice: retrying a search with an expired key unchanged: it fails the same way every time, and with no cap the loop spends turns until a limit stops it.

    # Step 6:

    # We start refused at None: it will hold the first error of that source with is_retryable false.
    refused = None

    # We go through the searches in before, in their order.
    for search in before:
        # If the search failed and is_retryable is false, we keep its error in refused and stop looking (break).
        if search.error and not search.error["is_retryable"]:
            refused = search.error
            break

    # If that source refused once (an expired key), it will refuse again, so we return why it is not asked again.
    if refused:
        return f"is_retryable is false for the {source}: {refused['error_type']}"

    # A search that failed is not repeated for the same years or more: only for fewer years, or at another source.
    #   any(... for s in before)  True when one search of before fits
    #   s.error                   the search failed
    #   set(...) >= set(...)      the new years hold all of its years
    if any(s.error and set(years) >= set(s.years) for s in before):
        return f"the {source} failed on these years already. Ask for fewer, or ask another source"

    # A new search must ask for at least one year that section.missing still lists.
    #   set(years) & set(...)  the years both sets have: {2024}
    #   not ...                True when they have no year in common
    if not set(years) & set(section.missing):
        return f"these years are there. Missing: {spans(section.missing)}"

    # MAX_SEARCHES, 4 for one section, ends the tries: then only proceed_with_partial or escalate is left.
    if len(section.searches) >= MAX_SEARCHES:
        return f"{MAX_SEARCHES} searches were made. Choose proceed_with_partial or escalate"

    # Nothing stands in the way, so we return an empty text.
    return ""
