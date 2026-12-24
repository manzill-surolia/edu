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
            # Step 2: Compare each finding with the source it names.
            #   Why: the schema guarantees an excerpt is there, not that it is real.
            #   - A plain text comparison costs nothing.
            if reason := not_in_source(finding):
                self.rejected.append((finding, reason))
                problems.append(f"{reason}: {finding['content']['claim']}")
                continue

            # Step 3: Give each finding an id in code.
            #   Why: agents pass a short id, which is easy to check.
            #   - Address and date stay in this dictionary, where no agent
            #     can change them.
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
