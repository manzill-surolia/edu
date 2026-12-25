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


#   Good practice: force the call with tool_choice "any" or a named tool when you always need structured output; with "auto", handle a reply that is plain text.

#   Bad practice: using "auto" and assuming a tool call always comes back: the model may answer in words, and code that reads the tool input finds nothing.

# request_for(): builds the arguments of one Messages API call, as a dict.
#   def request_for(...)  makes a function with this name; extract() calls
#                         it for each try, batch/submit.py for each paper
#   content: str          input: the user message, ask(paper["text"]):
#                         the paper in <document> tags
#   system: str = SYSTEM  input: the system prompt; left out: SYSTEM
#   tool: dict = TOOL     input: the tool; left out: record_study
#   max_tokens: int       input: the reply's upper limit, in tokens
#   = 16000               when it is left out: 16000
#   -> dict               returns the arguments that
#                         client.messages.create(**...) takes
def request_for(content: str, system: str = SYSTEM, tool: dict = TOOL, max_tokens: int = 16000) -> dict:
    # Step 4:

    # We return the call's arguments as one dict; "auto" allows a tool call without forcing it, which is why SYSTEM asks for one.
    #   "model": MODEL                     which model answers
    #   "tools": [tool]                    one tool: record_study
    #   "type": "auto"                     a call is allowed, not forced
    #   "disable_parallel_tool_use": True  at most one call: one record
    #   "messages": [{...}]                one user message: content
    return {"model": MODEL, "max_tokens": max_tokens, "system": system, "tools": [tool],
            "tool_choice": {"type": "auto", "disable_parallel_tool_use": True},
            "messages": [{"role": "user", "content": content}]}


#   Good practice: read the tool input only when stop_reason is "tool_use", and treat every other stop (max_tokens, refusal, end_turn) as no record.

#   Bad practice: taking the tool input whatever the stop_reason: a reply cut off at max_tokens can put a half-written record in your database.

# read_record(): takes the record out of the model's reply, or None.
#   def read_record(...)  makes a function with this name; extract() calls
#                         it on each reply, and so do batch/failures.py
#                         and batch/pipeline.py on batch results
#   message               input: the model's reply, with stop_reason and
#                         its content blocks
#   -> dict | None        returns the record_study input as a dict, or
#                         None when there is no finished tool call
def read_record(message) -> dict | None:
    # Step 5:

    # If the reply did not stop for a tool call (stop_reason is not "tool_use"), it may be cut off or a refusal, so we return None.
    if message.stop_reason != "tool_use":
        return None

    # We go through the blocks of the reply (message.content) one at a time, in their order.
    for block in message.content:
        # If the block is a tool call (its type is "tool_use"), its input is the record: we return the first one we meet.
        if block.type == "tool_use":
            return block.input

    # If no block was a tool call, there is no record: we return None.
    return None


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
