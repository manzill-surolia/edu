"""
Keep the source on every claim, and both sides of a conflict.

Each finding carries its own source, and code checks it there.
  - provenance/conflicts.py keeps both sides of a disagreement.
  - Code adds the citation to every line, by finding id.

Run:
  python -m provenance.claims          scripted replies, no key needed
  python -m provenance.claims --live   real Claude (key in .env)
"""

from __future__ import annotations

from coordinator.brief import MEASURES
from sources import library
from subagents.runner import Subagent, quiet, run_subagent
from tools.schema import TEXT, json_format, obj
from tools.scoped import TOOLBOX

#   Good practice: have research agents return each claim as its own record, with its source, url, date and word-for-word quote, in a JSON format you define.

#   Bad practice: accepting a written summary with a source list at the end: no one can trace a claim to its source, and code can't check any of them.

# Step 1:

# FINDINGS, made by json_format(), asks for one record per claim: the claim, a word-for-word excerpt, source_name, url, the source's published date, measure and value to compare, data_year and method.
FINDINGS = json_format(findings={"type": "array", "items": obj(
    claim=TEXT,
    excerpt={"type": "string", "description": "Copied word for word from the source, no changes"},
    source_name=TEXT, url=TEXT,
    published={"type": "string", "description": "YYYY-MM-DD, as given by the source"},
    measure={"type": "string", "enum": MEASURES},
    value={"type": ["number", "null"]},
    data_year={"type": ["integer", "null"], "description": "Year the data describes; null if the source doesn't say"},
    method={"type": ["string", "null"], "description": "How, where and when it was measured"})})


#   Good practice: check in code that each quote is really in the named source and the date is the source's own, and drop records that fail: a model can quote text a source never had.

#   Bad practice: trusting a claim because it comes with a quote and a link: the quote can be made up, and a false claim reaches the report looking well sourced.

# problem_with(): says what is wrong with one finding, or None when its url, date and excerpt all match the source.
#   def problem_with(...)  makes a function with this name; collect() below
#                          runs it on every record a subagent returns
#   finding: dict          input: one record, with its claim, excerpt,
#                          url "https://example.org/street-trees-afternoon"
#                          and published "2025-06-12"
#   -> str | None          returns the problem, "unknown url", or None
#                          when the finding holds up
def problem_with(finding: dict) -> str | None:
    # Step 2:

    # library.source_at() looks up our source with the finding's url, or gives None when no source has that url.
    source = library.source_at(finding["url"])

    # If source is None (the url is none of our sources), we return the problem "unknown url".
    if source is None:
        return "unknown url"

    # If the published date isn't the source's own, we return that problem: it would put the claim in the wrong year.
    if finding["published"] != source["published"]:
        return "the date is not the source's date"

    # If the excerpt is not empty and stands word for word in the source's text, the finding holds up, and we return None (no problem).
    #   finding["excerpt"]     the quote; "" is empty, so it fails
    #   and                    both sides must be true
    #   ... in source["text"]  True when the quote is in the source
    if finding["excerpt"] and finding["excerpt"] in source["text"]:
        return None

    # Otherwise we return this problem. The mistake it catches: a model can quote text a source never had. Code checks the quote, not whether the claim reads it right.
    return "the excerpt is not in the source"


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


#   Good practice: let code write each citation (source name, date, url) from the record behind its id, so the citation is exactly what was checked.

#   Bad practice: having the model retype the date and url under each line: a wrong digit or letter points readers at the wrong year or a page that doesn't exist.

# cite(): writes the citation of one finding id from the record behind it: source name, date and url.
#   def cite(...)              makes a function with this name; as_text()
#                              in provenance/conflicts.py and left_out()
#                              in coordinator/pipeline.py call it
#   fid: str                   input: a finding's id, "F1"
#   findings: dict[str, dict]  input: each id -> its finding's record
#   -> str                     returns the citation: "(Northfield Climate
#                              Lab, 2025-06-12, https://example.org/...)"
def cite(fid: str, findings: dict[str, dict]) -> str:
    # Step 6:

    # findings.get(fid) gives the record behind the id, or None when there is none.
    f = findings.get(fid)

    # If there is a record, we return the citation built from the record itself, so it is exactly what code checked.
    #   f"(...)"            a text with a value in each { }
    #   {f['source_name']}  "Northfield Climate Lab"
    #   {f['published']}    "2025-06-12"
    #   {f['url']}          "https://example.org/street-trees-afternoon"
    if f:
        return f"({f['source_name']}, {f['published']}, {f['url']})"

    # An id that is no finding gets a note that says so, "(F9: no such finding)": a wrong id shows in the report, never hidden.
    return f"({fid}: no such finding)"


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
