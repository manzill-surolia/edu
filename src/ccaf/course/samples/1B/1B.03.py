"""1B.03 · Sequential Pipelines — Design and Tradeoffs

Problem: Turning raw research notes into a short brief means extracting facts,
outlining them and writing. Chain those steps naively and a bad intermediate
result (no facts at all, a fact with no source, too many points) flows silently
into the next prompt: the final brief is wrong and nothing records where it went
wrong.

Solution: A prompt chain: extract (raw notes to structured facts), transform
(facts to an outline), write (outline to a short brief). Each step hands the next
a typed dict. A validation gate in code checks every handoff (required keys, then
sanity limits) and stops the chain with a clear error rather than pass bad data
on. Every handoff goes into an audit log.

Flow:
  Chain: extract facts from notes -> transform facts to outline -> write brief from outline
  Gate:  required keys filled? -> sanity limits hold? -> log to audit -> pass on, or stop chain

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json carries the handoffs; typing describes each step's contract.
import json
from typing import Callable, TypedDict

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model and client every step uses, plus the run's shared audit log.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
AUDIT: list[dict] = []  # every handoff in order: what each step passed on
Check = Callable[[dict], bool]  # one sanity limit on a handoff


# THE CONTRACTS: each TypedDict is the exact shape one step hands the next.
class Facts(TypedDict):  # extract -> transform
    topic: str  # what the notes are about
    facts: list[dict]  # [{"claim": str, "source": str}]


class Outline(TypedDict):  # transform -> write
    headline: str  # one line for the buyer
    points: list[str]  # the brief's key points


class Brief(TypedDict):  # write -> caller
    text: str  # the finished brief


# Raised by the gate, so the caller can tell a stopped chain from a crash.
class GateError(Exception):
    """A handoff failed validation, so the chain stops here."""


# Builds a strict JSON schema, so structured output matches a contract exactly.
def obj(**props: dict) -> dict:
    """A strict JSON-schema object in which every property is required."""
    return {"type": "object", "properties": props, "required": list(props),
            "additionalProperties": False}


# The JSON schemas for the two structured steps, built from the pieces above.
STR = {"type": "string"}  # a plain string field
FACT = obj(claim=STR, source=STR)  # one claim and where it came from
FACTS_SCHEMA = obj(topic=STR, facts={"type": "array", "items": FACT})  # matches Facts
OUTLINE_SCHEMA = obj(headline=STR, points={"type": "array", "items": STR})  # matches Outline


# One model call that must finish normally. Returns its text.
def ask(prompt: str, **options: dict) -> str:
    response = client.messages.create(
        model=MODEL, max_tokens=16000,
        messages=[{"role": "user", "content": prompt}], **options,  # e.g. output_config
    )
    # A cut-off reply would pass broken data down the chain, so stop here.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return "".join(b.text for b in response.content if b.type == "text")  # text only


# EXTRACT: raw notes -> structured facts, each with the source the notes give.
def extract(notes: str) -> Facts:
    # Step 1, structured output: the next step gets fields, not prose to re-parse.
    text = ask("List the factual claims in these research notes, each with the "
               "source the notes give. Skip anything that is not a claim.\n\n" + notes,
               output_config={"format": {"type": "json_schema",
                                         "schema": FACTS_SCHEMA}})  # shaped like Facts
    return json.loads(text)


# TRANSFORM: facts -> a headline and a few points for a retail buyer.
def transform(facts: Facts) -> Outline:
    # Step 2 is simple, so low effort keeps the chain's total latency down.
    text = ask("Turn these facts into a headline and 3-5 points for a retail buyer. "
               "Use only these facts.\n\n" + json.dumps(facts),  # the gated handoff
               output_config={"effort": "low", "format": {"type": "json_schema",
                                                          "schema": OUTLINE_SCHEMA}})
    return json.loads(text)


# WRITE: outline -> a short brief in plain text.
def write(outline: Outline) -> Brief:
    # Step 3 sees only the outline: the handoff is the whole interface.
    return {"text": ask("Write a brief of about 120 words from this outline. Add "
                        "no new facts.\n\n" + json.dumps(outline))}


# The gate runs in code between steps, so bad data never reaches the next prompt.
def gate(step: str, handoff: dict, contract: type, checks: dict[str, Check]) -> None:
    """VALIDATION GATE: code checks a handoff before the next step can see it."""
    # Step 4: every key the contract requires must be present and non-empty.
    problems = [f"'{key}' missing or empty"
                for key in sorted(contract.__required_keys__) if not handoff.get(key)]
    # Step 5: the named sanity limits, so the error says which one failed.
    if not problems:  # sanity limits only make sense on a complete handoff
        problems = [name for name, ok in checks.items() if not ok(handoff)]
    # Step 6: log the handoff, passed or not, so a stopped chain can be traced.
    AUDIT.append({"step": step, "passed": not problems, "handoff": handoff})
    # Step 7: stop the chain with a clear error rather than pass bad data on.
    if problems:
        raise GateError(f"after {step}: {'; '.join(problems)}")


# The chain itself: each step's output is gated before the next step sees it.
def pipeline(notes: str) -> str:
    # The dependency graph is a straight line: each step needs the one before it.
    facts = extract(notes)  # Step 1
    gate("extract", facts, Facts, {  # Steps 4-7 on the extract handoff
        "at most 20 facts": lambda h: len(h["facts"]) <= 20,
        "every fact has a source": lambda h: all(f["source"] for f in h["facts"]),
    })
    outline = transform(facts)  # Step 2: runs only if the facts passed
    gate("transform", outline, Outline,
         {"3-5 points": lambda h: 3 <= len(h["points"]) <= 5})  # Steps 4-7 again
    brief = write(outline)  # Step 3
    gate("write", brief, Brief,
         {"under 200 words": lambda h: len(h["text"].split()) < 200})  # the last gate
    return brief["text"]  # only reached if every gate passed


# Demo research notes: four claims, each with the source the notes give.
NOTES = """\
- Germany sold 2.1M e-bikes in 2025 (industry association annual report).
- Median price EUR 2,800, flat on 2024 (online price tracker, Sept 2026).
- Pedelecs are capped at 25 km/h and 250 W (EU Regulation 168/2013).
- Two big chains are discounting 2024 stock (trade press, Aug 2026).
"""

# Run the chain twice: real notes pass every gate; junk notes stop at the first one.
if __name__ == "__main__":
    for notes in (NOTES, "lunch at 1, call Sam back"):  # the second has no facts
        try:
            print(pipeline(notes))  # the brief, if every gate passed
        except GateError as e:
            print(f"chain stopped {e}")  # Step 7: which gate stopped it, and why
        print()
    # The audit log shows every handoff, including the one that failed.
    print("audit log:")
    for entry in AUDIT:
        print(f"  {entry['step']:<9} passed={entry['passed']!s:<5} "
              f"{json.dumps(entry['handoff'])[:60]}")  # the first 60 characters
