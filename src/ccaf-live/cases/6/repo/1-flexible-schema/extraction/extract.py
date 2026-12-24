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


def extract(client, form: str, tool: dict, system: str) -> dict:
    """The record of one claim form: the input of Claude's tool call. Raises NoRecord when there is none."""
    ask = f"<claim_form>\n{form}\n</claim_form>\nRecord this claim by calling the {tool['name']} tool once."
    why = ""
    for _ in range(MAX_TRIES):
        # Step 4: Ask for one extract_claim call per form, and take the structured data from the tool_use response.
        #
        #   When Claude calls a tool, the claim arrives as the tool's input, so there is no JSON to cut out of a sentence; only a strict tool such as FLEXIBLE_TOOL is held to its schema (RIGID_TOOL is checked after), and Claude is only asked to call it, not forced, so it may still answer in plain text.
        #
        #   Good practice: take structured output from a tool_use block's input, and check the reply holds one before using it, because with tool_choice "auto" Claude may answer in text.
        #   Bad practice: asking for JSON in plain text and cutting it out of the reply: it breaks when Claude adds a sentence, and nothing holds the record to a schema.
        #
        #   So each form goes out with the one tool and a request, in words, to call it once, and the reply is checked for a tool_use block: extract(client, form, tool, system) returns its input, or raises NoRecord(why).
        # client.messages.create(...) offers only this tool. TOOL_CHOICE is "auto": forcing it with {"type": "tool", ...} gives a 400 error on newer models, the default here too.
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=[tool],
                                          tool_choice=TOOL_CHOICE, messages=[{"role": "user", "content": ask}])
        # The record is the input of a tool_use block in response.content.
        calls = [block for block in response.content if block.type == "tool_use"]
        # Only a reply that stopped for tool_use and holds a call counts; otherwise the lines below ask once more or give up.
        if response.stop_reason == "tool_use" and calls:
            return calls[0].input or {}

        why = "no tool call" if response.stop_reason in ("end_turn", "tool_use") else response.stop_reason
        if why in ("refusal", "max_tokens", "model_context_window_exceeded"):
            break  # the same request would most likely stop the same way
        ask += FIRMER
    raise NoRecord(why)


def try_rigid(client, form: str, system: str) -> tuple[dict, list[str]]:
    """The old way: extract, check against the schema, and reject the claim when anything is refused."""
    try:
        record = extract(client, form, RIGID_TOOL, system)
    except NoRecord as why:
        return {}, [f"no record: {why}"]
    return record, schema_errors(RIGID_TOOL, record)


def outcome(day: str | None, label: str | None, stopped: str = "") -> str:
    # Step 7: Count false rejections and guessed dates: compare the date that was kept with the one a person read.
    #
    #   A claim that got through is not yet a right claim: the rigid schema let CLM-2002 through with 2024-03-04, although its 03/04/2024 can be two days, and it rejected CLM-2001, whose 01/15/2024 was perfectly readable.
    #
    #   Good practice: score extraction against values a person read, counting wrong values and false rejections, since a record that passes the schema can still hold a guess.
    #   Bad practice: counting every accepted record as right: the rigid run accepted a guessed 2024-03-04 for a date that can mean two days, and the count called it a success.
    #
    #   So both runs are held against documents/labels.json, the date a person read in each form or null, and a claim that waits for a person is counted apart: outcome(day, label, stopped) names what happened to one claim.
    # A stopped claim (rejected, or waiting for a person) keeps that outcome; otherwise the kept date is RIGHT only when it equals the label.
    return stopped or (RIGHT if day == label else WRONG)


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
