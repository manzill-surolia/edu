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


# after(): runs the team with a contract: findings go in, claims with their sources come out.
#   def after(...)  makes a function with this name; main() runs it
#   client          the connection to the model, or the scripted replies
#   brief: Brief    input: what to research: "blockchain in clinical
#                   trials", its domains and its documents
#   log=quiet       where the log goes; quiet writes it nowhere
#   -> Outcome      returns the run: the claims, the notes, the sources
def after(client, brief: Brief, log=quiet) -> Outcome:
    # contract.finding_format(brief.domains) gives the one format of a finding.
    finding = contract.finding_format(brief.domains)

    # out is an empty Outcome; the run fills it.
    out = Outcome()

    # found is an empty list for the accepted findings.
    found = []

    # We log how many fields the format has (its "properties") and how many of them are "required".
    log(f"[1] one format for all: {len(finding['properties'])} fields, {len(finding['required'])} of them required")

    #   Good practice: build each subagent's prompt from a template that code fills in with the topic, its scope and the fields to return, so no subagent is sent off missing a detail.

    #   Bad practice: writing "research the trial domain" and assuming the subagent knows the topic and format: it can't see the coordinator's conversation, so it guesses both.

    # Step 2:

    # files.sections() reads prompts/coordinator_subagent_context.md and cuts it at its ## headings: one prompt template per subagent.
    parts = files.sections("coordinator_subagent_context.md")

    # known holds the topic, the domains, the documents and the required fields of finding_format(domains), each list joined into one text.
    #   ", ".join(brief.domains)  "enrollment, trial data"
    #   finding["required"]       the fields every finding must have
    known = {"topic": brief.topic, "domains": ", ".join(brief.domains), "documents": ", ".join(brief.documents),
             "fields": ", ".join(finding["required"])}

    # files.fill(text, values) puts them into each part, so every member of TEAM gets a prompt that stands on its own.
    #   {name: ... for name in TEAM}  a dict: one prompt per subagent
    #   files.fill(parts[name], ...)  its template, with known filled in
    prompts = {name: files.fill(parts[name], known) for name in TEAM}

    # We log how many prompts were written and how many domains each one names.
    log(f"[2] {len(prompts)} prompts, each with the topic, {len(brief.domains)} domains and the fields")

    # We run the members of TEAM one after another.
    for name in TEAM:
        # check(): reads one hand-over of this subagent and returns its problems; run_subagent() calls it after each hand-over.
        #   def check(...)  makes a function with this name, inside after()
        #   text: str       input: the hand-over, '{"findings": [...]}'
        #   sources: dict   input: what the tool returned, by url
        #   -> list[str]    returns the problems; [] means it is accepted
        def check(text: str, sources: dict) -> list[str]:
            # contract.check() keeps the findings that keep the contract and lists what is wrong with the others.
            kept, problems = contract.check(text, sources, finding)

            # many() writes how many findings were accepted, with an s unless the number is 1: "2 findings".
            accepted = many(len(kept), 'finding')

            # many() writes how many problems there are: "0 problems".
            problem_count = many(len(problems), 'problem')

            # We log both for this subagent: "[3] web-search: 2 findings accepted, 0 problems".
            log(f"[3] {name}: {accepted} accepted, {problem_count}")

            # We log each problem on a line of its own.
            for problem in problems:
                log(f"[3]   {problem}")

            # We return the problems; an empty list means the hand-over is accepted.
            return problems

        # run_subagent() runs the subagent from its agent file with its prompt; schema= is the format of its hand-over, check= reads each hand-over.
        #   files.agent(name)            the subagent's .claude/agents file
        #   contract.hand_over(finding)  the hand-over's format: an object
        #                                with a list of findings
        result = run_subagent(client, files.agent(name), prompts[name], schema=contract.hand_over(finding),
                              check=check, log=log)

        # We check the last hand-over once more with contract.check(), for the findings to keep and the problems left.
        kept, problems = contract.check(result.text, result.sources, finding)

        # The accepted findings go into found (`+=` adds the list to the end).
        found += kept

        # Every source the subagent read joins out.sources (`|=` merges two dicts).
        out.sources |= result.sources

        # We keep what the subagent handed over, under its name.
        out.results[name] = result.text

        # missing_from() writes what this subagent didn't deliver, for the notes under the report.
        out.notes += missing_from(name, result, kept, problems)

    # merge() has synthesis turn all the findings into the claims of the report.
    return merge(client, brief, found, out, log)


def missing_from(name: str, result: Result, kept: list[dict], problems: list[str]) -> list[str]:
    """What one subagent didn't deliver, for the notes under the report. Empty when nothing is missing."""
    unused = [url for url in result.sources if url not in {finding["source_url"] for finding in kept}]
    notes = [f"{name} stopped early: {result.stopped}"] if result.stopped else []
    notes += [f"Left out, {name}: {problem}" for problem in problems]
    notes += [f"Read by {name}, but no finding from it: {', '.join(unused)}"] if unused else []
    return notes + ([] if kept else [f"No finding from {name}"])


# merge(): runs synthesis, which turns the findings of all subagents into the claims of the report.
#   def merge(...)     makes a function with this name; after() runs it
#   client             the connection to the model, or the scripted
#                      replies
#   brief: Brief       input: the topic, its domains and its documents
#   found: list[dict]  input: the accepted findings of all subagents
#   out: Outcome       input: the run so far, with its sources and notes
#   log                where the log goes
#   -> Outcome         returns out, with the claims and notes added
def merge(client, brief: Brief, found: list[dict], out: Outcome, log) -> Outcome:
    # If no finding was accepted (found is empty), there is nothing to write a report from.
    if not found:
        # We add a note that says so, under the report.
        out.notes.append("No report: there is no finding to write it from")

        # We return out as it is, without claims.
        return out

    #   Good practice: give synthesis the findings with short ids and have it cite only the ids; let code put the urls and dates back, so the model never retypes a source.

    #   Bad practice: handing synthesis summaries to rewrite: it merges them into claims of its own, and a writer that has to retype urls and dates can drop or invent them.

    # Step 5:

    # sorted() puts the findings in the order of the brief's domains.
    #   key=lambda f: ...         gives each finding a place to sort by
    #   brief.domains.index(...)  its domain's place: "enrollment" is 0
    in_order = sorted(found, key=lambda f: brief.domains.index(f["domain"]))

    # Each finding gets an id, F1, F2 and so on: the only thing that synthesis has to name.
    #   enumerate(in_order, 1)      numbers the findings from 1
    #   {f"F{n}": finding for ...}  a dict: "F1" -> the first finding
    findings = {f"F{n}": finding for n, finding in enumerate(in_order, 1)}

    # json.dumps(findings) keeps every field; out.passed_on is the findings part of synthesis's prompt, and Outcome.count() counts the sources named in it.
    out.passed_on = json.dumps(findings, ensure_ascii=False, indent=1)

    # many() writes how many findings synthesis gets: "5 findings".
    handed = many(len(findings), 'finding')

    # We log how many findings synthesis gets, each with all its fields.
    log(f"[5] synthesis gets {handed}, with all fields")

    # check(): reads one draft of synthesis and returns its problems; run_subagent() calls it after each draft.
    #   def check(...)  makes a function with this name, inside merge()
    #   text: str       input: the draft, '{"claims": [...], ...}'
    #   sources: dict   input: the sources read; synthesis reads none
    #   -> list[str]    returns the problems; [] means it is accepted
    def check(text: str, sources: dict) -> list[str]:
        # report.read_draft() checks the draft against the findings: the claims that hold, and the problems.
        draft = report.read_draft(text, findings)

        # many() writes how many claims were accepted: "3 claims".
        accepted = many(len(draft.claims), 'claim')

        # many() writes how many problems there are: "2 problems".
        problem_count = many(len(draft.problems), 'problem')

        # We log both: "[6] draft: 3 claims accepted, 2 problems".
        log(f"[6] draft: {accepted} accepted, {problem_count}")

        # We log each problem on a line of its own.
        for problem in draft.problems:
            log(f"[6]   {problem}")

        # We return the problems; an empty list means the draft is accepted.
        return draft.problems

    # files.fill() puts the topic and the findings into the synthesis part of prompts/coordinator_subagent_context.md.
    #   files.sections(...)["synthesis"]  the template for synthesis
    #   {"topic": ..., "findings": ...}   what goes into it
    prompt = files.fill(files.sections("coordinator_subagent_context.md")["synthesis"],
                        {"topic": brief.topic, "findings": out.passed_on})

    # run_subagent() runs synthesis with that prompt; its reply has the format report.DRAFT, and check= sends a faulty draft back.
    result = run_subagent(client, files.agent("synthesis"), prompt, schema=report.DRAFT, check=check, log=log)

    # We read the last draft once more with report.read_draft(), against the findings.
    draft = report.read_draft(result.text, findings)

    # report.write() writes the claims of the report, each with its sources, in code.
    out.claims = report.write(draft, findings)

    # If synthesis stopped early, a note says why, so the reader knows the report may be incomplete.
    if result.stopped:
        out.notes += [f"synthesis stopped early: {result.stopped}"]

    # report.left_over() adds what the claims don't show: findings in no claim, claims taken out, questions not covered.
    out.notes += report.left_over(draft, findings)

    # We return the Outcome with its claims and notes.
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
