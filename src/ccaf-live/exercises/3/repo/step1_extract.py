"""
E3.1 · A schema that lets Claude say "not in the document"
Exercise 3 · Build a Structured Data Extraction Pipeline

WHAT THE EXAM TESTS
  - An extraction tool's input_schema is the output format: the arguments Claude sends ARE the data.
  - A field the source may not state must be nullable. If the schema demands a value, the only way to obey is to
    make one up.
  - A closed list needs a way out: "other" plus a text field that says what the other thing was.

EXAM TRAP
  Making every field a required, non-null value "for complete data". That is what produces invented values.

EXAM WORDING, AND NOW
  The exam's way to guarantee a tool call is tool_choice "any" or a named tool. Current models answer that with a
  400 error. Use "auto", strict: true and a clear instruction, then check that the call was made.

RUN
  python step1_extract.py          scripted replies, no key needed
  python step1_extract.py --live   real Claude reads the three papers
"""

from __future__ import annotations

import re
from calendar import month_name

from jsonschema import Draft202012Validator

from claude_env import LIVE, MODEL, get_client, reply, tool_use
from papers import PAPERS


def nullable(kind: str, words: str) -> dict:
    return {"type": [kind, "null"], "description": words + " Null if the document does not state it."}


# Step 1: Facts every paper has are plain required values. A list of citations can be empty, so it needs no null.
ALWAYS = {
    "title": {"type": "string"},
    "cited_works": {"type": "array", "description": "Works the text cites. Empty if none.", "items": {
        "type": "object", "additionalProperties": False, "required": ["author", "year"],
        "properties": {"author": {"type": "string", "description": "First author's family name"},
                       "year": nullable("integer", "Year of the cited work.")}}}}

# Step 2: A closed list keeps the data easy to count. "other" catches what the list missed, and the detail field
# keeps the document's own words, so you can see which type to add next.
TYPE = {
    "study_type": {"type": "string", "enum": ["randomized_trial", "cohort", "case_control", "systematic_review", "other"]},
    "study_type_detail": nullable("string", "Only when study_type is other: the document's own words for the design.")}

# Step 3: The optional fields. They allow null but still sit in "required", so the key always comes back: null then
# means "looked and not there", which a missing key would not tell you.
OPTIONAL = {
    "published": nullable("string", "Publication month as YYYY-MM."),
    "sample_size": nullable("integer", "Number of people in the analysis."),
    "funder": nullable("string", "Who paid for the study."),
    "doi": nullable("string", "The DOI, starting with 10. and without https://doi.org/.")}

FIELDS = {**ALWAYS, **TYPE, **OPTIONAL}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}
TOOL = {"name": "record_study", "strict": True, "input_schema": SCHEMA,
        "description": "Save one study record. Every value must come from the document itself."}
SYSTEM = ("You turn research papers into study records. Read the document, then call record_study once. Use null for "
          "anything the document does not state. Never guess and never use outside knowledge.")


def ask(document: str) -> str:
    return f"<document>\n{document}\n</document>\n\nCall record_study once with what this document states."


def request_for(content: str, system: str = SYSTEM, tool: dict = TOOL, max_tokens: int = 16000) -> dict:
    # Step 4: "auto" is the only way to ask for a tool on current models, so the prompt names it. strict holds the
    # arguments to the schema. disable_parallel_tool_use keeps it to one record per document.
    return {"model": MODEL, "max_tokens": max_tokens, "system": system, "tools": [tool],
            "tool_choice": {"type": "auto", "disable_parallel_tool_use": True},
            "messages": [{"role": "user", "content": content}]}


def read_record(message) -> dict | None:
    # Step 5: Use the arguments only when stop_reason is "tool_use". After max_tokens, refusal or
    # schema_enforcement_failed the content can be cut short, so there is no record.
    if message.stop_reason != "tool_use":
        return None
    return next((b.input for b in message.content if b.type == "tool_use"), None)


def extract(client, content: str, **options) -> dict | None:
    """One record, or None after two tries: with "auto", a reply without a tool call is possible."""
    for _ in range(2):
        message = client.messages.create(**request_for(content, **options))
        found = read_record(message)
        if found is not None or message.stop_reason == "refusal":
            return found
    return None


def not_in_source(found: dict, document: str) -> list[str]:
    """Fields whose value can't be found in the document: the sign of an invented value."""
    text = document.casefold()

    def has(value) -> bool:
        return re.search(rf"(?<!\w){re.escape(str(value).casefold())}(?!\w)", text) is not None

    plain = ("title", "study_type_detail", "sample_size", "funder", "doi")
    missing = [f for f in plain if found[f] is not None and not has(found[f])]
    date = found["published"]
    if date is not None and not has(date):  # "2024-03" is in the text as "March 2024": look for the month and the year
        year, month = re.search(r"\d{4}", date), re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", date)
        if not (year and has(year.group()) and (not month or has(month_name[int(month[1])]))):
            missing.append("published")
    if not all(has(w["author"]) and (w["year"] is None or has(w["year"])) for w in found["cited_works"]):
        missing.append("cited_works")
    return missing


def check(name: str, ok: bool) -> None:
    print(("PASS " if ok else "FAIL ") + name)


SCRIPT = [reply("tool_use", tool_use(f"t{i}", "record_study", p["gold"])) for i, p in enumerate(PAPERS, 1)]


def main() -> None:
    print("[1] always there: " + ", ".join(ALWAYS))
    print("[2] study_type: " + ", ".join(TYPE["study_type"]["enum"]))
    print("[3] may be absent: " + ", ".join(OPTIONAL))
    for name, schema in (("integer", {"type": "integer"}), ("integer or null", {"type": ["integer", "null"]})):
        allowed = Draft202012Validator(schema).is_valid(None)
        print(f"      sample_size as {name}: null is {'allowed' if allowed else 'REJECTED'}")
    print("[4] tool_choice auto + strict, one record per paper")

    client = get_client(SCRIPT)
    records, right_nulls, expected_nulls, invented = {}, 0, 0, []
    for paper in PAPERS:
        found = extract(client, ask(paper["text"]))
        if found is None:
            print(f"[5] {paper['id']}: no record")
            continue
        records[paper["id"]] = found
        print(f"[5] {paper['id']}: {found['study_type']}, n={found['sample_size']}")

        # Step 6: The labels say which fields each paper leaves out. Those must be null.
        absent = [f for f in OPTIONAL if paper["gold"][f] is None]
        expected_nulls += len(absent)
        right_nulls += sum(found[f] is None for f in absent)
        print(f"[6]   absent from the text: {', '.join(absent) or 'nothing'}")

        # Step 7: The other direction, and it needs no labels: every value must be findable in the text.
        # Only study_type can't be checked this way, because its values are our own labels.
        made_up = not_in_source(found, paper["text"])
        invented += made_up
        print(f"[7]   values not in the text: {', '.join(made_up) or 'none'}")

    print(f"\n{'Real Claude' if LIVE else 'Scripted replies: this tests the code. --live tests Claude'}")
    check("every paper produced a record", len(records) == len(PAPERS))
    check(f"absent fields are null ({right_nulls} of {expected_nulls})", right_nulls == expected_nulls)
    check("no value is missing from its document", not invented)
    check("'other' has a detail, listed types have none",
          bool(records) and all((r["study_type"] == "other") == bool(r["study_type_detail"]) for r in records.values()))
    fake = {**PAPERS[1]["gold"], "sample_size": 120, "published": "2023-11"}
    check("a made-up sample size and month would be caught",
          not_in_source(fake, PAPERS[1]["text"]) == ["sample_size", "published"])


if __name__ == "__main__":
    main()
