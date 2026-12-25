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

    # add(): takes one subagent's output into this Research, and says what was wrong with it.
    #   def add(...)  makes a function with this name; collect() below and
    #                 run_calls() in coordinator/pipeline.py call it
    #   self          the Research it adds to
    #   output: dict  input: one subagent's output, {"findings":
    #                 [{"content": {...}, "metadata": {...}}, ...],
    #                 "conflicts": []}
    #   -> list[str]  returns a line per finding that failed the check:
    #                 "the excerpt is not in the source: Mentors prefer..."
    def add(self, output: dict) -> list[str]:
        # We start problems as an empty list; it gets one line for every finding that fails the check.
        problems = []

        # We go through the findings of the output one by one.
        for finding in output["findings"]:
            #   Good practice: check in code that every quote the model returns is really in the source it names; a schema guarantees the field exists, not that its text is true.

            #   Bad practice: trusting any finding that matches the schema: the model can return a plausible quote the source never had, and it reaches the report as fact.

            # Step 2:

            # not_in_source(finding) gives the reason this finding can't be trusted, or "" when it is fine; we keep it in reason.
            reason = not_in_source(finding)

            # If there is a reason (an empty text counts as False), the finding failed the check.
            if reason:
                # We keep the failed finding apart in self.rejected, paired with its reason in a tuple, so it never gets an id.
                self.rejected.append((finding, reason))

                # We add a line to problems that tells the caller in words what was wrong: the reason, then the claim.
                #   {reason}             "the excerpt is not in the source"
                #   {finding[...][...]}  its claim: "Mentors prefer to..."
                problems.append(f"{reason}: {finding['content']['claim']}")

                # The finding is not stored: continue skips to the next finding.
                continue

            #   Good practice: give each checked finding a short id in code and have agents cite the id, because the model can mistype a URL or a date when it copies one.

            #   Bad practice: passing sources between agents as text they rewrite: each copy is a chance to alter a link or a date, and no check catches it.

            # Step 3:

            # We make the next id in code, from the number of findings stored so far: F1, F2 ...
            #   len(self.findings) + 1  one more than the findings so far
            #   f"F{...}"               the id as text: "F1"
            finding_id = f"F{len(self.findings) + 1}"

            # We store the checked finding in self.findings under its id; from here on agents name it by the id alone.
            self.findings[finding_id] = finding

        # We add the conflicts the subagent marked to self.conflicts (+= adds the items of one list to another).
        self.conflicts += output["conflicts"]

        # We return the problems, an empty list when every finding passed.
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
