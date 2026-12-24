"""
Runs the research subagents and checks each finding against its source.

  - collect() takes fixed briefs, not a coordinator's,
    so the findings are tested and nothing else.
  - coordinator/pipeline.py uses the same parts with a coordinator.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from coordinator.loop import AgentStopped, json_format, read_json
from errors.context import error_context
from findings.schema import FINDINGS_SCHEMA
from sources.library import BY_SOURCE
from subagents.runner import run_subagent


def not_in_source(finding: dict) -> str:
    """Why this finding can't be trusted, or an empty string."""
    meta, evidence = finding["metadata"], finding["content"]["evidence"]
    page = BY_SOURCE.get(meta["source"])
    if not page:
        return "no such source"
    excerpt = " ".join(evidence.split()).strip(" .\"")
    if not excerpt or excerpt not in page["text"]:
        return "the excerpt is not in the source"
    return "" if meta["published"] == page["published"] else "wrong or missing publication date"


@dataclass
class Research:
    """What the research subagents brought back."""
    findings: dict[str, dict] = field(default_factory=dict)  # checked findings by id
    rejected: list[tuple[dict, str]] = field(default_factory=list)  # a finding, and why it can't be trusted
    conflicts: list[dict] = field(default_factory=list)  # sources a subagent marked as disagreeing
    failed: list[dict] = field(default_factory=list)  # one error per subagent that gave no findings

    def add(self, output: dict) -> list[str]:
        """Take over one subagent's output. Returns what was wrong with it."""
        problems = []
        for finding in output["findings"]:
            # Step 2: Check each finding's evidence excerpt against the source it names, before keeping it.
            #
            #   A schema makes sure every finding has an excerpt, not that the excerpt is real. In the scripted run the document analyst reports "Mentors prefer to meet in person." from mentoring-review.pdf, with an excerpt that the review does not contain.
            #
            #   Good practice: check in code that every quote Claude returns is really in the source it names; a schema guarantees the field exists, not that its text is true.
            #   Bad practice: trusting any finding that matches the schema: Claude can return a plausible quote the source never had, and it reaches the report as fact.
            #
            #   So code looks for each excerpt in the source the finding names, and compares its date too, a plain text check with no call to Claude; not_in_source(finding) says what is wrong, or nothing.
            # not_in_source(finding) gives a reason, such as "the excerpt is not in the source", or an empty string when the finding matches.
            if reason := not_in_source(finding):
                # A finding that fails is kept apart in self.rejected, with its reason, and never gets an id.
                self.rejected.append((finding, reason))
                # problems tells the caller in words what was wrong, claim by claim.
                problems.append(f"{reason}: {finding['content']['claim']}")
                continue

            # Step 3: Keep structured claim-source mappings: give each finding an id in code.
            #
            #   A claim-source mapping ties each claim to where it came from. If every agent retyped "https://example.org/studies/hybrid-trial, 2025-03-10" each time, one wrong digit would move a claim to another source or date, and nobody would see it.
            #
            #   Good practice: give each checked finding a short id in code and have agents cite the id, because Claude can mistype a URL or a date when it copies one.
            #   Bad practice: passing sources between agents as text they rewrite: each copy is a chance to alter a link or a date, and no check catches it.
            #
            #   So code gives each checked finding a short id, F1, F2 and so on, and keeps the finding, address and date included, where no agent can change them; Research.add(output) does it.
            # self.findings maps each id to its whole finding. From here on, agents name a finding by its id alone, in finding_ids.
            self.findings[f"F{len(self.findings) + 1}"] = finding

        self.conflicts += output["conflicts"]
        return problems


def ask_for_findings(client, name: str, brief: str, **extra) -> dict:
    """Run one research subagent. Returns its findings and the conflicts it marked, in the shape of FINDINGS_SCHEMA."""
    return read_json(run_subagent(client, name, brief, output_config=json_format(FINDINGS_SCHEMA), **extra))


def collect(client, briefs: list[tuple[str, str]]) -> Research:
    """Run one subagent per (name, brief), and check what comes back."""
    research = Research()
    for name, brief in briefs:
        try:
            research.add(ask_for_findings(client, name, brief))
        except AgentStopped as exc:  # costs this subagent's work, not the whole run
            research.failed.append(error_context(name, exc.kind, brief, [], str(exc)))
    return research
