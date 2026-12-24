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


# Makes each review pass a fresh instance: the request keeps only this message, no history.
# Used by file_request(), across_request() and check_request(); pass_desk.py sends them.
# Agent SDK: a new query() without resume. Claude Code: a new subagent or claude -p session.
def alone(request: dict, message: str) -> dict:
    """The request of Task 4.1 with another message. It is the only one, so nothing from an earlier pass comes along."""
    return request | {"messages": [{"role": "user", "content": message}]}


def file_request(pr: str, file: str) -> dict:
    # Step 3: Split large reviews into per-file local analysis passes, each file in a request of its own with the same rules.
    #
    #   In one big review a file at the end of the list gets less attention than the first one, and the same line can get two verdicts: attention dilution and contradictory findings. Focused per-file passes for local issues give every file a whole review to itself.
    #
    #   Good practice: give each file its own review request with the same rules and nothing else, so every file gets full attention and the verdicts stay consistent.
    #   Bad practice: reviewing every file in one long conversation: each pass sees the last one's findings, so it judges the file by what came before, not on its own.
    #
    #   So each file of the change gets its own request, with the rules of criteria/rules.md and nothing but that file: file_request(pr, file) builds it.
    # for_claude() gives the same rules to every file, and findings_schema() the same categories.
    rules = for_claude()
    request = review_request(pr, rules, findings_schema(list(parts(rules)[REPORT])))
    # alone(request, message) makes ONE_FILE, with only this file, the one message: nothing from another pass comes along.
    return alone(request, ONE_FILE.format(change=numbered(pr, only=file)))


def across_request(pr: str) -> dict:
    # Step 4: Add separate integration passes for cross-file data flow analysis: one request, all files, one question.
    #
    #   Some problems only show between two files: refund.py hands approval.needs_second() a $9,000 refund as 9000, which approval.py now reads as cents ($90), so no second person is asked. Independent review instances, without prior reasoning context, catch them best: no author notes, no per-file findings to look where others looked.
    #
    #   Good practice: add one separate pass that gets all the files and asks only about data that crosses between them, since a per-file pass can't see the other side.
    #   Bad practice: relying on per-file passes alone: a value sent in dollars and read as cents in another file looks right in each file, so nobody reports it.
    #
    #   So one more request gets every file and only the rules for two files; a line that a file pass named too is joined later by join(findings): across_request(pr) builds it.
    # across_rules() is review/across.md plus the levels of criteria/rules.md; two_places(categories) gives each finding a second file and line.
    rules = across_rules()
    return alone(review_request(pr, rules, two_places(list(parts(rules)[REPORT]))), ALL_FILES.format(change=numbered(pr)))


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
