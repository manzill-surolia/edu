"""5A.03 · Why Summaries Lose Facts

Problem: A long support conversation about an e-bike that stopped charging has
to be condensed before the next turn. A summary keeps the story and drops the
details, and the details are what the next turn needs: ids, amounts, dates, a
constraint mentioned once. A naive summary of a transcript with ten planted facts
puts all of them at risk.

Solution: Extract first. Pull every identifier, amount, date, commitment and
constraint out verbatim into a schema-checked fact block, keep only the facts
whose quote really appears in the transcript, and only then summarize the
narrative. The sample condenses the same transcript both ways and counts which
of the ten facts survive each one.

Flow:
  Naive:         one summary call -> three-sentence story
  Extract-first: extract facts verbatim -> drop unverified facts -> summarize the story -> facts block + summary
  Score:         look for each planted fact -> kept or LOST per method

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the extracted facts.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The support transcript to condense. Ten facts are planted in it: ids, a date, an
# amount, a commitment and the customer's constraints.
TRANSCRIPT = """\
Customer: Hi, my e-bike from order A-7731 stopped charging last week.
Agent: Sorry to hear that. Can you read me the serial number under the battery?
Customer: It's SN-48213-K. I bought it on 2026-09-14 and paid $1,249.00.
Agent: Thanks. I've opened case CS-55120 for you. Have you tried another charger?
Customer: Yes, my neighbour's Bosch charger didn't work either.
Agent: Then it's likely the battery management board. We'll replace the battery.
Customer: OK. Please don't phone me, I'm on night shifts. Email only.
Agent: Noted. The courier can collect the old battery. Any delivery notes?
Customer: Use the side entrance; the front door buzzer is broken.
Agent: Will do. Because of the hassle I've added discount code FIX15 to your account.
Customer: Thanks. When will the replacement come?
Agent: The warehouse promises dispatch by October 20.
Customer: And I don't want store credit if it can't be fixed, I want my money back.
Agent: Understood, I've recorded that you'd want a refund, not store credit.
"""

# The ten planted facts. A condensed text keeps a fact if its value still appears.
FACTS = ["A-7731", "SN-48213-K", "2026-09-14", "$1,249.00", "CS-55120", "email",
         "side entrance", "FIX15", "October 20", "store credit"]

# The extraction schema: a list of facts, each with a kind, the exact value, and the
# transcript words it came from (the quote lets code check the value is real).
FACT_SCHEMA = {
    "type": "object",
    "properties": {"facts": {"type": "array", "items": {  # a list of fact objects
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["identifier", "amount", "date",  # 5 kinds
                                                "commitment", "constraint"]},
            "value": {"type": "string"},  # the fact itself, copied exactly
            "quote": {"type": "string", "description": "The exact transcript words"},
        },
        "required": ["kind", "value", "quote"],  # every fact has all three
        "additionalProperties": False,
    }}},
    "required": ["facts"],  # the reply is always {"facts": [...]}
    "additionalProperties": False,
}


# One call to Claude. With a schema, the reply is JSON guaranteed to match it.
def ask(system: str, text: str, schema: dict | None = None) -> str:
    # Only when a schema is given: ask for JSON that matches it.
    extra = {"format": {"type": "json_schema", "schema": schema}} if schema else {}
    response = client.messages.create(
        model=MODEL, max_tokens=4000, system=system,
        output_config={"effort": "low", **extra},  # low effort, plus the format if any
        messages=[{"role": "user", "content": text}])
    # A reply cut short would be missing facts, so fail loudly instead.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return "".join(b.text for b in response.content if b.type == "text")  # JSON or prose


# Step 1: the naive approach, one summary call over the whole transcript.
def naive(transcript: str) -> str:
    return ask("Summarize this support conversation in three sentences.", transcript)


# The extract-first approach: the facts first, verbatim and verified; the story second.
def extract_first(transcript: str) -> str:
    # Step 3 (EXTRACT): every identifier, amount, date, commitment and constraint, verbatim.
    raw = ask("List every identifier, amount, date, commitment and constraint in this "
              "conversation. Copy values exactly as written; never paraphrase them.",
              transcript, FACT_SCHEMA)  # the schema fixes the reply's shape
    facts = json.loads(raw)["facts"]
    # Step 4 (SCHEMA CHECK): the schema fixed the shape; the quote proves the value is real.
    kept = [f for f in facts if f["quote"] in transcript]
    # Report each fact whose quote isn't in the transcript: it may be invented.
    for f in facts:
        if f not in kept:
            print(f"  dropped (quote not in transcript): {f['value']}")
    # Step 5 (SUMMARIZE) the narrative only; the facts no longer depend on it.
    story = naive(transcript)
    # Step 6: the fact block, one line per kept fact, followed by the story.
    block = "\n".join(f"- [{f['kind']}] {f['value']}" for f in kept)
    return f"<facts>\n{block}\n</facts>\n<summary>{story}</summary>"


# Step 7: which planted facts still appear in a condensed text (ignoring case).
def survival(text: str) -> list[bool]:
    return [fact.lower() in text.lower() for fact in FACTS]


# Condense the transcript both ways, print both, then a fact-by-fact survival table.
if __name__ == "__main__":
    results = {"naive summary": naive(TRANSCRIPT),  # Steps 1-2
               "extract-first": extract_first(TRANSCRIPT)}  # Steps 3-6
    # Print each condensed version with its length.
    for label, text in results.items():
        print(f"\n--- {label} ({len(text)} chars)\n{text}")
    # The table header: one column per method.
    print(f"\n{'fact':<16}" + "".join(f"{label:>16}" for label in results))
    columns = [survival(text) for text in results.values()]  # Step 7, per method
    # Step 8: one row per fact, kept or LOST in each column.
    for i, fact in enumerate(FACTS):
        print(f"{fact:<16}" + "".join(f"{'kept' if c[i] else 'LOST':>16}"
                                      for c in columns))
    # The totals: how many of the ten facts each method kept.
    print(f"{'survived':<16}" + "".join(f"{sum(c):>13}/{len(FACTS)}" for c in columns))
