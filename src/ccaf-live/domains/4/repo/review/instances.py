"""
What each instance is sent: one file, all files, or the claims to judge.

The API keeps nothing between two requests: an instance is what you send.
  - Without the earlier messages, it can't know who wrote the code
    or what another pass has found.
  - Every function here builds one such request, with one question.
  - So each pass is a second independent Claude instance: it reviews
    generated code without the generator's reasoning context.
  - No request has tools: a reviewer reads. The tests of paydesk
    need a bank and a database, and a review has neither.
"""

from __future__ import annotations

import json
from pathlib import Path

from backend.changes import numbered
from criteria.request import LEAVE_OUT, LEVEL, REPORT, findings_schema, for_claude, parts, read_findings, review_request, without_notes

HERE = Path(__file__).resolve().parent
ACROSS, CHECK = HERE / "across.md", HERE / "check.md"
ONE_FILE = """Review this one file of a larger change. Other files call it and are called by it. What they do is not your
question, so don't guess it.

<change>
{change}
</change>"""
ALL_FILES = """These are all files of one change. Review how they work together.

<change>
{change}
</change>"""
CLAIMS = """These are all files of one change.

<change>
{change}
</change>

<claims>
{claims}
</claims>

Judge every claim."""


def ask(client, request: dict) -> list[dict]:
    """One new instance. A review that broke off raises NotReviewed, as in Task 4.1."""
    return read_findings(client.messages.create(**request))


# alone(): makes a pass a fresh instance: one message, and no history.
#   def alone(...)  makes a function with this name; file_request(),
#                   across_request() and check_request() call it
#   request: dict   input: a whole request, as review_request() builds it
#   message: str    input: the one question of this pass, with its code
#   -> dict         returns a new request, which pass_desk.py sends.
#                   Agent SDK: a new query() without resume.
#                   Claude Code: a new subagent or claude -p session
def alone(request: dict, message: str) -> dict:
    # We return the same request with this message as the only one, so nothing from an earlier pass comes along.
    #   request | {...}     a new dict with the keys of both; where both
    #                       have "messages", the right one wins
    #   "messages": [...]   a list with one message, and none before it
    #   "role": "user"      the message comes from us, not from the model
    #   "content": message  its text
    return request | {"messages": [{"role": "user", "content": message}]}


#   Good practice: give each file its own review request with the same rules and nothing else, so every file gets full attention and the verdicts stay consistent.

#   Bad practice: reviewing every file in one long conversation: each pass sees the last one's findings, so it judges the file by what came before, not on its own.

# file_request(): builds the request that reviews one file of a change.
#   def file_request(...)  makes a function with this name
#   pr: str                input: the pull request's number, "PR-68"
#   file: str              input: one of its files, "paydesk/refund.py"
#   -> dict                returns the request, for a fresh instance
def file_request(pr: str, file: str) -> dict:
    # Step 3:

    # for_claude() reads the rules of criteria/rules.md without the notes for people.
    rules = for_claude()

    # parts(rules) splits the rules into their parts, and [REPORT] takes the part "Report": each category's name -> its text.
    report_part = parts(rules)[REPORT]

    # list() keeps only the names of the categories, in their order: ["logic", ...].
    categories = list(report_part)

    # findings_schema(categories) gives the shape the findings must have: a finding's category must be one of these names.
    schema = findings_schema(categories)

    # The same request as for a whole review: review_request() puts the model's name, these rules as the system prompt, the whole change and the schema together.
    request = review_request(pr, rules, schema)

    # numbered(pr, only=file) gives the lines of this one file, each with its number in front.
    file_lines = numbered(pr, only=file)

    # ONE_FILE.format() puts those lines into the text ONE_FILE, in the place of {change}.
    message = ONE_FILE.format(change=file_lines)

    # We return the request with alone(): this file is its only message, so nothing from another pass comes along.
    return alone(request, message)


#   Good practice: add one separate pass that gets all the files and asks only about data that crosses between them, since a per-file pass can't see the other side.

#   Bad practice: relying on per-file passes alone: a value sent in dollars and read as cents in another file looks right in each file, so nobody reports it.

# across_request(): builds the one request that gets all files at once.
#   def across_request(...)  makes a function with this name
#   pr: str                  input: the pull request's number, "PR-68"
#   -> dict                  returns the request, for a fresh instance;
#                            it asks only what crosses between the files
def across_request(pr: str) -> dict:
    # Step 4:

    # across_rules() puts the rules of review/across.md together with the levels of criteria/rules.md.
    rules = across_rules()

    # parts(rules) splits these rules into their parts, and [REPORT] takes the part "Report": each category's name -> its text.
    report_part = parts(rules)[REPORT]

    # list() keeps only the names of the categories, in their order: ["contract", ...].
    categories = list(report_part)

    # two_places(categories) gives the shape of the answer: like a per-file pass's findings, but each finding can name a second file and a line in it.
    schema = two_places(categories)

    # review_request() puts the model's name, these rules as the system prompt, the whole change and the schema together.
    request = review_request(pr, rules, schema)

    # numbered(pr) gives the lines of all files of the change, each with its number in front.
    all_lines = numbered(pr)

    # ALL_FILES.format() puts those lines into the text ALL_FILES, in the place of {change}.
    message = ALL_FILES.format(change=all_lines)

    # We return the request with alone(): every file of the change is its only message, and nothing that a per-file pass found comes along.
    return alone(request, message)


def across_rules() -> str:
    """The rules for two files. The levels are those of Task 4.1, so that "high" means the same in every pass."""
    rules = f"{without_notes(ACROSS)}\n\n{for_claude()[for_claude().index(f'## {LEVEL}'):]}"
    if missing := [part for part in (REPORT, LEAVE_OUT) if not parts(rules).get(part)]:
        raise SystemExit(f"{ACROSS.name} has no part {', '.join(missing)}")
    return rules


def two_places(categories: list[str]) -> dict:
    """The findings of Task 4.1, with a second place in each. null: one place is enough to see it."""
    schema = findings_schema(categories)
    finding = schema["properties"]["findings"]["items"]
    second = {"other_file": {"type": ["string", "null"], "description": "The second file that it takes to see the problem, else null"},
              "other_line": {"type": ["integer", "null"], "description": "The line in the second file, else null"}}
    finding["properties"] = second | finding["properties"]  # "level" stays the last field
    finding["required"] = list(finding["properties"])
    return schema


def check_request(pr: str, claims: list[dict]) -> dict:
    """The claims go in without level and reasons: the check has to look at the code, not at how sure somebody sounded."""
    listed = json.dumps([{key: claim[key] for key in ("id", "file", "line", "problem")} for claim in claims], indent=1)
    return alone(review_request(pr, without_notes(CHECK), VERDICTS), CLAIMS.format(change=numbered(pr), claims=listed))


JUDGED = {
    "id": {"type": "string", "description": "The id of the claim"},
    "why": {"type": "string", "description": "What in the code decides it, in one short sentence"},
    "verdict": {"type": "string", "enum": ["confirmed", "rejected"]},
    "confidence": {"type": "number", "description": "0 to 1: how sure you are that the verdict is right"},
}
VERDICTS = {
    "type": "object", "required": ["findings"], "additionalProperties": False,
    "properties": {"findings": {"type": "array", "description": "One entry for every claim", "items": {
        "type": "object", "properties": JUDGED, "required": list(JUDGED), "additionalProperties": False}}}}
