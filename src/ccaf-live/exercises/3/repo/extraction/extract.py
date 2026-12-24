"""
Turns one paper into a study record through a single tool call.

The record_study schema lets Claude say "not in the document" with null.
  - The record is read only from a finished tool call.
  - verify.py then checks that gaps stay null and values are in the text.

Run:
  python -m extraction.extract          scripted replies, no key needed
  python -m extraction.extract --live   real Claude reads three papers:
                                        3 calls
"""

from __future__ import annotations

from claude_env import MODEL
from schemas.study_record import TOOL

SYSTEM = ("You turn research papers into study records. Read the document, then call record_study once. Use null for "
          "anything the document does not state. Never guess and never use outside knowledge.")


def ask(document: str) -> str:
    return f"<document>\n{document}\n</document>\n\nCall record_study once with what this document states."


def request_for(content: str, system: str = SYSTEM, tool: dict = TOOL, max_tokens: int = 16000) -> dict:
    # Step 4: Ask for one strict tool call with tool_choice: "auto", where the model may return text instead of calling a tool.
    #
    #   tool_choice says how free Claude is to call a tool: "any" or a named tool forces a call, while "auto" only allows one, so Claude may answer in plain words instead. Here SYSTEM and ask(document) both ask for record_study once, and the tool's strict flag holds its arguments to the schema, so a call that comes back has the record's shape.
    #
    #   Good practice: force the call with tool_choice "any" or a named tool when you always need structured output; with "auto", handle a reply that is plain text.
    #   Bad practice: using "auto" and assuming a tool call always comes back: Claude may answer in words, and code that reads the tool input finds nothing.
    #
    #   So every request carries the record_study tool and "auto", and extract(client, content) asks a second time when no tool call comes back: request_for(content, system, tool, max_tokens) builds each request.
    # One tool, TOOL from schemas/study_record.py, whose input_schema is the record and whose strict flag holds Claude to it.
    return {"model": MODEL, "max_tokens": max_tokens, "system": system, "tools": [tool],
            # auto allows a tool call without forcing it; disable_parallel_tool_use keeps it to one record per paper.
            "tool_choice": {"type": "auto", "disable_parallel_tool_use": True},
            # The one user message: the paper in <document> tags, as ask(document) wraps it.
            "messages": [{"role": "user", "content": content}]}


def read_record(message) -> dict | None:
    # Step 5: Take the structured data from the tool_use response, only when stop_reason is "tool_use".
    #
    #   A reply can end in several ways. When it stops with "tool_use", Claude finished its call to record_study and the arguments are the whole record. When it stops at max_tokens the arguments may be cut off halfway, and after a refusal there is no record at all: reading those would put broken data in the database.
    #
    #   Good practice: read the tool input only when stop_reason is "tool_use", and treat every other stop (max_tokens, refusal, end_turn) as no record.
    #   Bad practice: taking the tool input whatever the stop_reason: a reply cut off at max_tokens can put a half-written record in your database.
    #
    #   So the reason the reply stopped is checked first, and only then is the tool call's input taken as the record: read_record(message) does both.
    # Any other stop (max_tokens, refusal, or a plain-text end_turn) gives no record: None.
    if message.stop_reason != "tool_use":
        return None
    # The record is the input of the first tool_use block in message.content, or None if there is none.
    return next((b.input for b in message.content if b.type == "tool_use"), None)


def extract(client, content: str, **options) -> dict | None:
    """One record, or None after two tries: with "auto", a reply without a tool call is possible."""
    for _ in range(2):
        message = client.messages.create(**request_for(content, **options))
        found = read_record(message)
        if found is not None or message.stop_reason == "refusal":
            return found
    return None


def main() -> None:
    from jsonschema import Draft202012Validator

    from claude_env import LIVE, get_client
    from demo import extract_replies
    from demo.checks import check
    from explain import explained
    from extraction.verify import absent_fields, filled_gaps, not_in_source
    from papers.library import PAPERS
    from schemas.study_record import ALWAYS, OPTIONAL, TYPE

    say = explained({
        1: "Every paper has these, so the schema simply requires them. A list of citations can be empty, so it needs no null.",
        2: "A closed list keeps the data easy to count. other catches the rest, and a detail field keeps the paper's own words.",
        3: "A paper may not state these, so the schema allows null. Without it, Claude could only obey by making a value up.",
        4: "With auto a tool call is allowed, not forced, so the prompt asks for one. strict holds the record to the schema.",
        5: "Read the record only when stop_reason is tool_use. After a cut-off or a refusal it could be incomplete.",
        6: "A person noted which fields each paper leaves out. They must be null: a value there can't come from the paper.",
        7: "Now the other way round: what Claude filled in must be in the text. This needs no person, so it works on new papers.",
    })
    say("[1] always there: " + ", ".join(ALWAYS))
    say("[2] study_type: " + ", ".join(TYPE["study_type"]["enum"]))
    say("[3] may be absent: " + ", ".join(OPTIONAL))
    for name, schema in (("integer", {"type": "integer"}), ("integer or null", {"type": ["integer", "null"]})):
        allowed = Draft202012Validator(schema).is_valid(None)
        print(f"      sample_size as {name}: null is {'allowed' if allowed else 'REJECTED'}")
    say("[4] tool_choice auto + strict, one record per paper")

    client = get_client(extract_replies.SCRIPT)
    records, absent, filled, invented = {}, [], [], []
    for paper in PAPERS:
        found = extract(client, ask(paper["text"]))
        if found is None:
            say(f"[5] {paper['id']}: no record")
            continue
        records[paper["id"]] = found
        say(f"[5] {paper['id']}: {found['study_type']}, n={found['sample_size']}")
        gaps, not_null = absent_fields(paper["gold"]), filled_gaps(found, paper["gold"])
        say(f"[6]   absent from the text: {', '.join(gaps) or 'nothing'}")
        if not_null:
            say(f"[6]   but not null: {', '.join(not_null)}")
        made_up = not_in_source(found, paper["text"])
        say(f"[7]   values not in the text: {', '.join(made_up) or 'none'}")
        absent, filled, invented = absent + gaps, filled + not_null, invented + made_up

    print(f"\n{'Real Claude' if LIVE else 'Scripted replies: this tests the code. --live tests Claude'}")
    check("every paper produced a record", len(records) == len(PAPERS))
    check(f"absent fields are null ({len(absent) - len(filled)} of {len(absent)})", bool(absent) and not filled)
    check("no value is missing from its document", bool(records) and not invented)
    detail_fits = [(r["study_type"] == "other") == bool(r["study_type_detail"]) for r in records.values()]
    check("'other' has a detail, listed types have none", bool(records) and all(detail_fits))
    fake = {**PAPERS[1]["gold"], "sample_size": 120, "published": "2023-11"}
    caught = not_in_source(fake, PAPERS[1]["text"])
    check("a made-up sample size and month would be caught", caught == ["sample_size", "published"])


if __name__ == "__main__":
    main()
