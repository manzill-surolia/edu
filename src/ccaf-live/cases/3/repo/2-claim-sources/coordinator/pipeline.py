"""
Findings, not prose: every claim in the report leads to its source.

The subagents hand over findings in one format; synthesis cites them.
  - Code checks each finding against its source on hand-over.
  - Code writes the sources under each claim of the report.

Run:
  python -m coordinator.pipeline          scripted replies, no key
  python -m coordinator.pipeline --live   real Claude (key in .env)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from prompts import files
from provenance import contract, report
from subagents.runner import Result, quiet, run_subagent

TEAM = ("web-search", "document-analysis", "clinical-research")


@dataclass
class Brief:
    """What to research: the topic, its domains, and the documents to read."""
    topic: str
    domains: list[str]
    documents: list[str]


@dataclass
class Outcome:
    """One run of the team."""
    claims: list[str] = field(default_factory=list)  # the report, one text per claim
    notes: list[str] = field(default_factory=list)  # what the report doesn't show, and why
    sources: dict[str, dict] = field(default_factory=dict)  # every source a subagent read, by url
    passed_on: str = ""  # all that synthesis got
    results: dict[str, str] = field(default_factory=dict)  # subagent -> what it handed over

    def count(self) -> str:
        """How many sources reached synthesis, and how many claims of the report lead to one."""
        return (f"{len(report.named_in(self.passed_on, self.sources))} of {len(self.sources)} sources passed on, "
                f"{report.traced(self.claims, self.sources)} of {len(self.claims)} claims traced")


def many(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def before(client, brief: Brief) -> Outcome:
    """The team as it was: summaries go in, a coherent report comes out, and nobody checks anything."""
    prompts, out = files.sections("before_the_fix.md"), Outcome()
    task = f"Topic: {brief.topic}\nDocuments: {', '.join(brief.documents)}"
    for name in TEAM:
        result = run_subagent(client, files.Definition(name, prompts["research"]), task)
        out.results[name] = result.text
        out.sources |= result.sources
    out.passed_on = "\n\n".join(out.results.values())
    written = run_subagent(client, files.Definition("synthesis", prompts["synthesis"]), out.passed_on)
    out.claims = re.split(r"(?<=[.!?])\s+", written.text.strip())
    return out


def after(client, brief: Brief, log=quiet) -> Outcome:
    """The team with a contract: findings go in, claims with their sources come out."""
    finding, out, found = contract.finding_format(brief.domains), Outcome(), []
    log(f"[1] one format for all: {len(finding['properties'])} fields, {len(finding['required'])} of them required")

    # Step 2: Create Coordinator Task Template: write each subagent's prompt out in full, with topic, domains and fields.
    #
    #   Subagent context must be explicitly provided in the prompt: a subagent starts with an empty conversation, so unless its prompt names the topic, blockchain in clinical trials, and the fields of a finding, it can't hand over the right ones.
    #
    #   Good practice: build each subagent's prompt from a template that code fills in with the topic, its scope and the fields to return, so no subagent is sent off missing a detail.
    #   Bad practice: writing "research the trial domain" and assuming the subagent knows the topic and format: it can't see the coordinator's conversation, so it guesses both.
    #
    #   The fix is one template per subagent in prompts/coordinator_subagent_context.md, filled in with what the coordinator knows: after(client, brief, log) builds the prompts.
    # files.sections("coordinator_subagent_context.md") cuts the template at its ## headings, one part per subagent.
    parts = files.sections("coordinator_subagent_context.md")
    # known holds the topic, the domains, the documents and the required fields of finding_format(domains).
    known = {"topic": brief.topic, "domains": ", ".join(brief.domains), "documents": ", ".join(brief.documents),
             "fields": ", ".join(finding["required"])}
    # files.fill(text, values) puts them into each part, so every member of TEAM gets a prompt that stands on its own.
    prompts = {name: files.fill(parts[name], known) for name in TEAM}
    log(f"[2] {len(prompts)} prompts, each with the topic, {len(brief.domains)} domains and the fields")

    for name in TEAM:
        def check(text: str, sources: dict) -> list[str]:
            kept, problems = contract.check(text, sources, finding)
            log(f"[3] {name}: {many(len(kept), 'finding')} accepted, {many(len(problems), 'problem')}")
            for problem in problems:
                log(f"[3]   {problem}")
            return problems

        result = run_subagent(client, files.agent(name), prompts[name], schema=contract.hand_over(finding),
                              check=check, log=log)
        kept, problems = contract.check(result.text, result.sources, finding)
        found += kept
        out.sources |= result.sources
        out.results[name] = result.text
        out.notes += missing_from(name, result, kept, problems)
    return merge(client, brief, found, out, log)


def missing_from(name: str, result: Result, kept: list[dict], problems: list[str]) -> list[str]:
    """What one subagent didn't deliver, for the notes under the report. Empty when nothing is missing."""
    unused = [url for url in result.sources if url not in {finding["source_url"] for finding in kept}]
    notes = [f"{name} stopped early: {result.stopped}"] if result.stopped else []
    notes += [f"Left out, {name}: {problem}" for problem in problems]
    notes += [f"Read by {name}, but no finding from it: {', '.join(unused)}"] if unused else []
    return notes + ([] if kept else [f"No finding from {name}"])


def merge(client, brief: Brief, found: list[dict], out: Outcome, log) -> Outcome:
    """Synthesis: the findings of all subagents become the claims of the report."""
    if not found:
        out.notes.append("No report: there is no finding to write it from")
        return out
    # Step 5: Merge by claim, not by rewriting: give synthesis every finding whole, each with an id.
    #
    #   Given three summaries, synthesis rewrote them into "blockchain reduces trial enrollment time" with no source at all; a writer who has to retype a url or a date can drop it, or make one up.
    #
    #   Good practice: give synthesis the findings with short ids and have it cite only the ids; let code put the urls and dates back, so Claude never retypes a source.
    #   Bad practice: handing synthesis summaries to rewrite: it merges them into claims of its own, and a writer that has to retype urls and dates can drop or invent them.
    #
    #   The fix hands synthesis the findings themselves, each under an id such as F1, so it answers with ids and never copies a source: merge(client, brief, found, out, log).
    # Sorted by brief.domains, the findings on one domain stand side by side, whichever subagent found them.
    in_order = sorted(found, key=lambda f: brief.domains.index(f["domain"]))
    # Each finding gets an id, F1, F2 and so on: the only thing that synthesis has to name.
    findings = {f"F{n}": finding for n, finding in enumerate(in_order, 1)}
    # json.dumps(findings) keeps every field; out.passed_on is the findings part of synthesis's prompt, and Outcome.count() counts the sources named in it.
    out.passed_on = json.dumps(findings, ensure_ascii=False, indent=1)
    log(f"[5] synthesis gets {many(len(findings), 'finding')}, with all fields")

    def check(text: str, sources: dict) -> list[str]:
        draft = report.read_draft(text, findings)
        log(f"[6] draft: {many(len(draft.claims), 'claim')} accepted, {many(len(draft.problems), 'problem')}")
        for problem in draft.problems:
            log(f"[6]   {problem}")
        return draft.problems

    prompt = files.fill(files.sections("coordinator_subagent_context.md")["synthesis"],
                        {"topic": brief.topic, "findings": out.passed_on})
    result = run_subagent(client, files.agent("synthesis"), prompt, schema=report.DRAFT, check=check, log=log)
    draft = report.read_draft(result.text, findings)
    out.claims = report.write(draft, findings)
    out.notes += [f"synthesis stopped early: {result.stopped}"] if result.stopped else []
    out.notes += report.left_over(draft, findings)
    return out


def main() -> None:
    import textwrap

    from claude_env import LIVE, get_client
    from demo import scripted_claude as demo
    from explain import explained

    say = explained({
        1: "One format for all subagents. A claim and its source are fields of one record.",
        2: "A subagent knows only its prompt, so topic, domains and fields are written into each one.",
        3: "Code checks each finding: is every field there, and is the excerpt really in the source?",
        4: "The subagent that made the mistake still has the source. The next step never had it.",
        5: "Synthesis gets whole findings and answers with their ids. It has no source to retype.",
        6: "No claim without a finding. No finding without a claim, or a conflict could get lost.",
        7: "Code writes the sources under each claim, the best first, and both sides of a conflict.",
        8: "A claim is traced when it names a source that a subagent really read.",
    })

    def show(text: str, first: str = "") -> None:
        """Print each line of a text, wrapped for a narrow terminal."""
        for line in text.splitlines():
            deeper = " " * (len(line) - len(line.lstrip()) + 4)
            say(textwrap.fill(line, 62, initial_indent=first, subsequent_indent=first + deeper, break_on_hyphens=False,
                              break_long_words=False))

    brief = Brief(demo.TOPIC, demo.DOMAINS, demo.DOCUMENTS)
    show(f"topic: {brief.topic}")
    counts = {}
    if not LIVE:  # the problem first: the team before the fix, on scripted replies
        old = before(get_client(demo.BEFORE), brief)
        print("\nBEFORE: the subagents hand over prose")
        for name, words in old.results.items():
            show(f"{name}: {words}", "  ")
        show(f"report: {' '.join(old.claims)}", "  ")
        named = report.named_in(" ".join(old.claims), old.sources)
        show(f"sources it names: {len(named)} of the {len(old.sources)} that were read", "  ")
        counts["before"] = old.count()
        print("\nAFTER: the subagents hand over findings")

    new = after(get_client(demo.AFTER), brief, log=show)
    show("[7] the report:")
    for text in new.claims + new.notes:
        show(text)
    counts["after"] = new.count()
    for when, count in counts.items():
        show(f"[8] {when}: {count}")


if __name__ == "__main__":
    main()
