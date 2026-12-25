"""
One schema for three sources: nullable fields, raw date, ISO date.

Claim forms from three sources go through the old schema, then the new.
  - The rigid schema rejects valid claims for their format.
  - The flexible one keeps them, and code checks every date.

Run:
  python -m extraction.extract          scripted replies, no key needed
  python -m extraction.extract --live   real Claude (key in .env)
"""

from __future__ import annotations

import json
from collections import Counter

from claude_env import MODEL
from prompts.load import date_rules, load
from schemas.claim_tool import FLEXIBLE_TOOL, RIGID_TOOL, may_be_null, schema_errors
from validation.routing import NOTE, PROCESS, REVIEW, Routed, route

MAX_TRIES = 2
TOOL_CHOICE = {"type": "auto", "disable_parallel_tool_use": True}
FIRMER = "\nYour whole reply must be one tool call. No text."
SHOWN = ("claimDateRaw", "claimDateNormalized", "dateConfidence", "dateNote")
RIGHT, WRONG, REJECTED, WAITS = "right date kept", "wrong or guessed date kept", "rejected", "waits for a person"


class NoRecord(RuntimeError):
    """Claude gave no usable record. The message says why."""


# extract(): asks the model for one claim form's record and returns the input of its tool call; it raises NoRecord when no try gives one.
#   def extract(...)  makes a function with this name; try_rigid() and
#                     run_flexible() call it for every claim form
#   client            input: the connection to the model
#   form: str         input: the form's text, with "claim_id  CLM-2001"
#   tool: dict        input: the tool the record must fit, FLEXIBLE_TOOL
#   system: str       input: the system prompt, prompts/flexible.md
#   -> dict           returns the record: the tool call's input
def extract(client, form: str, tool: dict, system: str) -> dict:
    # We write the request as an f-string: the form inside <claim_form> tags, and the ask to call the tool (tool['name']) once.
    #   <claim_form>...</claim_form>  where the form starts and ends
    #   {form}                        the form's text goes in here
    #   {tool['name']}                the tool's name, "extract_claim"
    ask = f"<claim_form>\n{form}\n</claim_form>\nRecord this claim by calling the {tool['name']} tool once."

    # why keeps the reason of the last failed try; it starts as an empty text.
    why = ""

    # We try at most MAX_TRIES (2) times; the _ means we don't need the try's number.
    for _ in range(MAX_TRIES):
        #   Good practice: take structured output from a tool_use block's input, and check the reply holds one before using it, because with tool_choice "auto" the model may answer in text.

        #   Bad practice: asking for JSON in plain text and cutting it out of the reply: it breaks when the model adds a sentence, and nothing holds the record to a schema.

        # Step 4:

        # We send the system prompt, the one tool and the request to the model with client.messages.create(); TOOL_CHOICE is "auto" with one tool call at most.
        #   model=MODEL              which model answers
        #   max_tokens=16000         the most tokens a reply may have
        #   system=system            the instructions, prompts/flexible.md
        #   tools=[tool]             a list with the one tool in it
        #   tool_choice=TOOL_CHOICE  the model may call it, once at most
        #   messages=[{...}]         one user message: the request, ask
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=[tool],
                                          tool_choice=TOOL_CHOICE, messages=[{"role": "user", "content": ask}])

        # The record is the input of a tool_use block, so we start an empty list for the tool calls of the reply.
        calls = []

        # We go through the blocks of the reply (response.content) one at a time, in their order.
        for block in response.content:
            # If the block is a tool call (its type is "tool_use"), we add it to calls; a text block is left out.
            if block.type == "tool_use":
                calls.append(block)

        # Only a reply that stopped for tool_use and holds a call counts: we return the first call's input, or an empty dict when it has none.
        #   calls[0].input  the record the model wrote into its first call
        #   ... or {}       {} when that input is empty or None
        if response.stop_reason == "tool_use" and calls:
            return calls[0].input or {}

        # If the reply ended (end_turn) or stopped for tool_use without a call, the reason is "no tool call".
        if response.stop_reason in ("end_turn", "tool_use"):
            # We note the reason in why.
            why = "no tool call"
        else:
            # Any other stop, such as "max_tokens", is its own reason: we keep the stop_reason in why.
            why = response.stop_reason

        # On a refusal, a max_tokens stop or a full context window, the same request would most likely stop the same way, so break ends the tries.
        if why in ("refusal", "max_tokens", "model_context_window_exceeded"):
            break

        # Otherwise we add FIRMER to the request ("Your whole reply must be one tool call. No text.") and the loop tries again if a try is left.
        ask += FIRMER

    # No try gave a record: we raise NoRecord with the reason in why.
    raise NoRecord(why)


def try_rigid(client, form: str, system: str) -> tuple[dict, list[str]]:
    """The old way: extract, check against the schema, and reject the claim when anything is refused."""
    try:
        record = extract(client, form, RIGID_TOOL, system)
    except NoRecord as why:
        return {}, [f"no record: {why}"]
    return record, schema_errors(RIGID_TOOL, record)


#   Good practice: score extraction against values a person read, counting wrong values and false rejections, since a record that passes the schema can still hold a guess.

#   Bad practice: counting every accepted record as right: the rigid run accepted a guessed 2024-03-04 for a date that can mean two days, and the count called it a success.

# outcome(): says what happened to one claim's date, compared with the date a person read.
#   def outcome(...)   makes a function with this name; run_rigid()
#                      and main() call it for every claim
#   day: str | None    input: the date that was kept, "2024-01-15",
#                      or None when none was
#   label: str | None  input: the date a person read, from
#                      documents/labels.json; None for no date
#   stopped: str = ""  input: REJECTED or WAITS when the claim was
#                      stopped; "" when it went through
#   -> str             returns one of RIGHT, WRONG, REJECTED, WAITS
def outcome(day: str | None, label: str | None, stopped: str = "") -> str:
    # Step 7:

    # A stopped claim (rejected or waiting) keeps that outcome, so we return it first.
    if stopped:
        return stopped

    # If the kept date equals the date a person read, the outcome is RIGHT.
    if day == label:
        return RIGHT

    # Otherwise the kept date is not the one a person read (or a guess where the form has none), so we return WRONG.
    return WRONG


def show(value) -> str:
    return "null" if value is None else str(value)


def run_rigid(client, claims: dict, labels: dict) -> list[str]:
    """Every claim the old way: the date in the record, and whether the claim got through. Returns the outcomes."""
    system, outcomes = load("rigid"), []
    for claim_id, form in claims.items():
        record, errors = try_rigid(client, form, system)
        outcomes.append(outcome(record.get("claimDate"), labels[claim_id], REJECTED if errors else ""))
        verdict = {REJECTED: "REJECTED: " + ", ".join(error.split(":")[0] for error in errors), RIGHT: "accepted",
                   WRONG: f"accepted, but {'a GUESS' if labels[claim_id] is None else 'WRONG'}"}[outcomes[-1]]
        print(f"  {claim_id}  {show(record.get('claimDate')):<13} {verdict}")
    return outcomes


def run_flexible(client, claims: dict, system: str, log) -> dict[str, Routed]:
    """Every claim the new way: extract, check, route. A claim without a record goes to a person too."""
    routed = {}
    for claim_id, form in claims.items():
        try:
            record = extract(client, form, FLEXIBLE_TOOL, system)
        except NoRecord as why:
            log(f"[4] {claim_id} no record: {why}")
            routed[claim_id] = Routed(None, REVIEW, [f"no record: {why}"])
            continue
        raw, day, sure, note = (record.get(name) for name in SHOWN)
        log(f"[4] {claim_id} {json.dumps(raw)} -> {show(day)}, {show(sure)}")
        if note:
            print(f"      note: {note}")
        routed[claim_id] = route(record, form)
    return routed


def main() -> None:
    from claude_env import LIVE, get_client
    from demo import scripted_claims as demo
    from documents.reader import read_claims, read_labels
    from explain import explained

    say = explained({
        1: "Every field needs a value and the date must be ISO. A date in another format is refused, and so is null.",
        2: "Only the id must have a value. The date is kept as printed and as ISO. null and unclear are true answers.",
        3: "The prompt says how to convert each format, with a reason, and when the right answer is null.",
        4: "One form, one tool call. The call's input is the record: date as printed -> ISO date, confidence.",
        5: "Code reads the printed text again. It keeps a date only if there is one reading and Claude gave the same.",
        6: "The route follows from what was kept. A gap leads to a question for somebody, never to a rejected claim.",
        7: "Both runs are compared with the dates a person read. A wrong date that was kept is worse than a rejection.",
    })
    claims, labels = read_claims(), read_labels()

    print(f"BEFORE: {len(claims)} valid claims, the rigid schema")
    say(f"[1] required: {', '.join(RIGID_TOOL['input_schema']['required'])}")
    before = run_rigid(get_client(demo.RIGID), claims, labels)

    print("\nAFTER: the same claims, the flexible schema")
    optional = may_be_null(FLEXIBLE_TOOL)
    say(f"[2] needs a value: {', '.join(name for name in FLEXIBLE_TOOL['input_schema']['properties'] if name not in optional)}")
    print(f"    may be null: the other {len(optional)} fields")
    system = load("flexible")
    rules = date_rules(system)
    say(f"[3] {len(rules)} date rules in prompts/flexible.md, for example:")
    for printed, day, sure, _ in rules:
        if "07/08/2023" in printed:  # the same date twice: once the form prints the order, once it doesn't
            print(f"    {printed} -> {day}, {sure}")

    routed = run_flexible(get_client(demo.FLEXIBLE), claims, system, say)
    kept = {claim_id: (r.record or {}).get("claimDateNormalized") for claim_id, r in routed.items()}
    say(f"\n[5] one reading, same date: {', '.join(c for c in kept if kept[c]) or 'none'}")
    for claim_id, r in routed.items():
        if r.route == REVIEW:
            say(f"[5] {claim_id}: {'; '.join(r.reasons)}")
            if r.dropped:
                print(f"      so Claude's {r.dropped} is not kept: the date is null")

    print()
    for name in (PROCESS, NOTE, REVIEW):
        say(f"[6] {name}: {', '.join(c for c, r in routed.items() if r.route == name) or 'none'}")
        for claim_id, r in routed.items():
            if r.route == name == NOTE:
                print(f"      {claim_id}: {'; '.join(r.reasons)}")

    after = [outcome(kept[c], labels[c], WAITS if r.route == REVIEW else "") for c, r in routed.items()]
    print()
    say(f"[7] {'':<28}rigid  flexible")
    for name in (REJECTED, WRONG, RIGHT, WAITS):
        print(f"    {name:<28}{Counter(before)[name]:>5}  {Counter(after)[name]:>8}")
    if not LIVE:
        print("\nThe replies are scripted. Add --live to see what Claude does.")


if __name__ == "__main__":
    main()
