"""5D.07 · Conflict Annotation — Surfacing Disagreement in Synthesis

Problem: When sources disagree, a smooth synthesis that quietly picks one side is
a defect. Three dated sources (a press release, a trade magazine and a regulatory
filing) disagree on the Volt 3's launch date and its first-year unit count, and a
plain summary would hide that.

Solution: Structured output returns the agreed claims (each with its sources) and
a conflicts list: each source's position, a resolution (unresolved, prefer_newer
or prefer_authoritative) and a reason. A validator rejects conflicts that aren't
real conflicts, resolutions without a reason, claims without a source and any
synthesis that hides a conflict. The result is rendered with conflict markers.

Flow:
  Synthesize: tag each source -> structured claims + conflicts -> synthesis marked [C1], [C2]
  Validate:   two real positions? -> resolved with reason? -> marked [Cn]? -> claims sourced?
  Render:     print the synthesis -> each conflict's positions -> agreed claims + validation

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the structured synthesis.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Three dated sources as id -> (title, authority, text). They disagree on the
# launch date and on the first-year unit count.
SOURCES = {
    "S1": ("Press release, 2026-03-02", "company", "The Volt 3 cargo bike "  # the oldest
           "launches on 2026-05-15. 12,000 units are planned for the first year."),
    "S2": ("Trade magazine, 2026-06-10", "press", "Dealers say the Volt 3 "  # dealer reports
           "slipped to 2026-07-01. First-year volume is still 12,000 units."),
    "S3": ("Regulatory filing, 2026-08-20", "regulator", "The Volt 3 "  # newest; official
           "first shipped on 2026-07-08. Planned first-year production: 9,500 units."),
}

# One source's position in a conflict: which source, and what it says.
POSITION = {"type": "object",  # e.g. {"source_id": "S3", "value": "9,500 units"}
            "properties": {"source_id": {"type": "string", "enum": list(SOURCES)},
                           "value": {"type": "string"}},
            "required": ["source_id", "value"], "additionalProperties": False}
# The whole result: agreed claims, the conflicts list, and prose with markers.
SCHEMA = {
    "type": "object",
    "properties": {
        "claims": {"type": "array", "items": {  # what the sources agree on
            "type": "object",
            "properties": {"text": {"type": "string"},
                           "source_ids": {"type": "array", "items": {  # its sources
                               "type": "string", "enum": list(SOURCES)}}},
            "required": ["text", "source_ids"], "additionalProperties": False}},
        "conflicts": {"type": "array", "items": {  # where they disagree
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "C1, C2, ..."},
                "topic": {"type": "string"},  # e.g. the launch date
                "positions": {"type": "array", "items": POSITION},  # every source's view
                "resolution": {"type": "string", "enum": [  # how it was settled, if at all
                    "unresolved", "prefer_newer", "prefer_authoritative"]},
                "reason": {"type": "string"}},
            "required": ["id", "topic", "positions", "resolution", "reason"],  # all five
            "additionalProperties": False}},
        "synthesis": {"type": "string",  # the prose a reader sees
                      "description": "Prose that marks each conflict as [C1], [C2]"},
    },
    "required": ["claims", "conflicts", "synthesis"],  # all three, always
    "additionalProperties": False,
}

# The rule for the model: never pick a side silently.
SYSTEM = ("Synthesize the sources. Where they disagree, never pick a side silently: "
          "record a conflict with every source's position, mark it in the synthesis "
          "as [C1], [C2] and so on, and resolve it only with a stated reason.")


# One structured call over the tagged sources, returned as a dict.
def synthesize() -> dict:
    # Step 1: each source tagged with its id, its title (which carries the date) and
    # its authority, so the model can prefer the newer or the more authoritative one.
    sources = "\n".join(
        f'<source id="{sid}" title="{t}" authority="{a}">{text}</source>'
        for sid, (t, a, text) in SOURCES.items())
    # Step 2: structured output returns claims, conflicts and synthesis per SCHEMA.
    response = client.messages.create(
        model=MODEL, max_tokens=8000, system=SYSTEM,
        output_config={"effort": "medium",  # weighing sources needs some care
                       "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": f"{sources}\n\nWhen did the Volt 3 "
                   "launch, and how many units are planned in year one?"}])  # the question
    # Step 3: a complete reply, parsed; its synthesis marks each conflict as [C1], [C2].
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return json.loads("".join(b.text for b in response.content if b.type == "text"))


# Checks the result against the rules and returns every problem found.
def validate(result: dict) -> list[str]:
    problems = []
    for c in result["conflicts"]:
        values = {p["value"].strip().lower() for p in c["positions"]}  # distinct values
        if len(c["positions"]) < 2 or len(values) < 2:  # Step 4 - A REAL DISAGREEMENT
            problems.append(f"{c['id']}: a conflict needs two different positions")
        # Step 5: a conflict may be resolved only with a stated reason.
        if c["resolution"] != "unresolved" and not c["reason"].strip():
            problems.append(f"{c['id']}: a resolution needs a reason")
        if f"[{c['id']}]" not in result["synthesis"]:  # Step 6 - NO HIDDEN CONFLICTS
            problems.append(f"{c['id']} is not marked in the synthesis")
    for claim in result["claims"]:  # Step 7: every agreed claim names its sources
        if not claim["source_ids"]:
            problems.append(f"claim without a source: {claim['text']!r}")
    return problems


# Synthesize, validate, then render the synthesis with its conflicts and claims.
if __name__ == "__main__":
    result = synthesize()  # Steps 1-3
    problems = validate(result)  # Steps 4-7
    print(result["synthesis"], "\n")  # Step 8: the prose, with its [C1], [C2] markers
    # Step 9: each conflict, with its resolution and every source's position.
    for c in result["conflicts"]:
        print(f"[{c['id']}] {c['topic']}: {c['resolution']} - {c['reason']}")
        for p in c["positions"]:
            title = SOURCES[p["source_id"]][0]  # the source's title, with its date
            print(f"      {p['source_id']} ({title}): {p['value']}")
    # Step 10: the agreed claims with their sources, then the validation result.
    print("\nAgreed claims:")
    for claim in result["claims"]:
        print(f"  {claim['text']}  [{', '.join(claim['source_ids'])}]")
    print("\nValidation:", "; ".join(problems) or "passed")  # the validator's verdict
