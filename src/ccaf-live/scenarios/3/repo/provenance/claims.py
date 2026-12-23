"""
S3.4 · Keep the source on every claim, and both sides of a conflict
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Subagents return findings as records: claim, exact excerpt, source
    name, url, date. Prose summaries lose track of which source said
    what.
  - When credible sources disagree, the report keeps both values with
    their sources and says how each was measured.
  - Dates matter: two different numbers from 2022 and 2024 may be a
    change over time, not a contradiction.
  - A synthesis report should give each kind of content its own shape
    (costs in a table, news as prose, technical findings as a list),
    not one format for all. The reports here are only sentences with
    their sources.

KEY IDEAS
  - Provenance has to be in every hand-off. What the first step drops,
    no later step can bring back.
  - Distractor: "average the two numbers". Wrong: the result is a number
    that no source measured.
  - Distractor: "keep the newer or more reliable one". Wrong: that hides
    the disagreement from the reader. Mark it and explain the difference
    in method.
  - Distractor: "add a list of sources at the end of each summary".
    Wrong: it shows what was read, not which claim came from where.

RUN
  python -m provenance.claims          scripted replies, no key needed
  python -m provenance.claims --live   real Claude (key in .env)
"""

from __future__ import annotations

from coordinator.brief import MEASURES
from sources import library
from subagents.runner import Subagent, quiet, run_subagent
from tools.schema import TEXT, json_format, obj
from tools.scoped import TOOLBOX

# Step 1: The record every research subagent must return. The source travels with each single claim, not as a
# list at the end. data_year and method are what later explains why two values differ.
FINDINGS = json_format(findings={"type": "array", "items": obj(
    claim=TEXT,
    excerpt={"type": "string", "description": "Copied word for word from the source, no changes"},
    source_name=TEXT, url=TEXT,
    published={"type": "string", "description": "YYYY-MM-DD, as given by the source"},
    measure={"type": "string", "enum": MEASURES},
    value={"type": ["number", "null"]},
    data_year={"type": ["integer", "null"], "description": "Year the data describes; null if the source doesn't say"},
    method={"type": ["string", "null"], "description": "How, where and when it was measured"})})


def problem_with(finding: dict) -> str | None:
    # Step 2: Check each record against its source in code. An excerpt that isn't in the source, or a date
    # that doesn't match, means the claim can't be trusted, however good it sounds. Code can't tell whether
    # the claim says what the excerpt says.
    source = library.source_at(finding["url"])
    if source is None:
        return "unknown url"
    if finding["published"] != source["published"]:
        return "the date is not the source's date"
    return None if finding["excerpt"] and finding["excerpt"] in source["text"] else "the excerpt is not in the source"


def collect(client, who: Subagent, prompt: str, log=quiet, toolbox: dict = TOOLBOX) -> tuple[list[dict], int]:
    """Ask one subagent for records. Returns the ones that hold up, and how many were dropped."""
    records = run_subagent(client, who, prompt, FINDINGS, toolbox)["findings"]
    log(f"[1] {who.name}: {len(records)} findings, each with source, date and excerpt")
    kept = []
    for record in records:
        if problem := problem_with(record):
            log(f"[2]   dropped: {record['claim']} ({problem})")
        else:
            kept.append(record)
    log(f"[2]   kept {len(kept)} of {len(records)}")
    return kept, len(records) - len(kept)


def with_ids(records: list[dict]) -> dict[str, dict]:
    """F1, F2 ... From here on Claude refers to a finding by its id."""
    return {f"F{n}": record for n, record in enumerate(records, 1)}


def cite(fid: str, findings: dict[str, dict]) -> str:
    # Step 6: Code adds the source and date to every line by id. Claude never retypes a url, so a citation
    # can't be mistyped or lost on the way.
    f = findings.get(fid)
    return f"({f['source_name']}, {f['published']}, {f['url']})" if f else f"({fid}: no such finding)"


def main() -> None:
    from claude_env import get_client
    from demo import two_studies
    from explain import explained
    from provenance.conflicts import as_text, compare, write_conclusions
    from subagents.runner import AgentStopped
    from subagents.team import TEAM

    say = explained({
        1: "The source travels with every single claim. A list of sources at the end wouldn't show which claim came from where.",
        2: "Code finds each excerpt and date in its source and drops a record that doesn't match, however good its claim sounds.",
        3: "Two values for one measure: from one source in two years, a change over time; from two sources, a conflict.",
        4: "Synthesis gets every finding in full, conflicts marked. It has to keep settled and contested points apart.",
        5: "Code checks each draft: does it show both sides of every conflict and use every finding? If not, it asks again.",
        6: "Code adds source and date to every line. Claude never retypes a url, so no citation is mistyped or lost on the way.",
    })
    client, records = get_client(two_studies.SCRIPT), []
    try:
        for name, prompt in two_studies.TASKS:
            records += collect(client, TEAM[name], prompt, log=say)[0]
        findings = with_ids(records)
        conflicts, changes = compare(findings)
        say(f"[3] conflicts: {conflicts}   changes over time: {changes}")
        conclusions, problems = write_conclusions(client, findings, conflicts, changes, log=say)
    except AgentStopped as exc:
        print(f"[stopped early: {exc}]")
        return
    say("[6] the report")
    print("\n".join(as_text(conclusions, problems, findings)))


if __name__ == "__main__":
    main()
