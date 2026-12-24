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

# Step 1: Require subagents to output structured claim-source mappings: the record every research subagent returns.
#
#   If web-search wrote "trees cool streets by 1.6 °C" and listed its sources at the end, nobody could tell later which claim came from Northfield Climate Lab and which from Harbour University: the source is lost once findings are summarized.
#
#   Good practice: have research agents return each claim as its own record, with its source, url, date and word-for-word quote, in a JSON format you define.
#   Bad practice: accepting a written summary with a source list at the end: no one can trace a claim to its source, and code can't check any of them.
#
#   So each finding is one record that carries its own claim, excerpt, source name, url, date, measure, value, data year and method: json_format(findings=...) defines FINDINGS.
FINDINGS = json_format(findings={"type": "array", "items": obj(
    # The claim and its excerpt, copied word for word, travel in one record with the source's name and url.
    claim=TEXT,
    excerpt={"type": "string", "description": "Copied word for word from the source, no changes"},
    source_name=TEXT, url=TEXT,
    # The published date is the source's own, so code can check it and a reader can see how recent the claim is.
    published={"type": "string", "description": "YYYY-MM-DD, as given by the source"},
    # measure and value let code compare two findings; data_year and method later explain why two values differ.
    measure={"type": "string", "enum": MEASURES},
    value={"type": ["number", "null"]},
    data_year={"type": ["integer", "null"], "description": "Year the data describes; null if the source doesn't say"},
    method={"type": ["string", "null"], "description": "How, where and when it was measured"})})


def problem_with(finding: dict) -> str | None:
    # Step 2: Check each record's relevant excerpts and publication date against its source, in code.
    #
    #   In the scripted run web-search says pale pavement cools the air by 5 °C, but the excerpt it quotes is nowhere in the page it names: however good the claim sounds, nothing backs it, so it must not reach the report.
    #
    #   Good practice: check in code that each quote is really in the named source and the date is the source's own, and drop records that fail: a model can quote text a source never had.
    #   Bad practice: trusting a claim because it comes with a quote and a link: the quote can be made up, and a false claim reaches the report looking well sourced.
    #
    #   So code looks the url up, compares the record's date with the source's, and looks for the excerpt in the source's text: problem_with(finding) returns what is wrong, or None.
    # library.source_at(finding["url"]) finds the source; a url that isn't one of ours is a problem at once.
    source = library.source_at(finding["url"])
    if source is None:
        return "unknown url"
    # A date that isn't the source's own would put the claim in the wrong year.
    if finding["published"] != source["published"]:
        return "the date is not the source's date"
    # The excerpt must be in the source word for word; code checks the quote, not whether the claim reads it right.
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
    # Step 6: Build cited reports: add the source and date to every line by finding id, in code.
    #
    #   If Claude retyped each url into the report, one wrong letter would send a reader to a page that doesn't exist, and a dropped citation would leave a line with no source; with only an id such as F1 to copy, neither can happen.
    #
    #   Good practice: let code write each citation (source name, date, url) from the record behind its id, so the citation is exactly what was checked.
    #   Bad practice: having Claude retype the date and url under each line: a wrong digit or letter points readers at the wrong year or a page that doesn't exist.
    #
    #   So the conclusions name findings by id, and code looks each id up and writes the source's name, date and url under the line: cite(fid, findings) does it.
    # findings.get(fid) finds the record behind the id that synthesis cited.
    f = findings.get(fid)
    # The citation comes from the record itself; an id that is no finding is shown as such, never hidden.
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
