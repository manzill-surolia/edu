"""
The team before the fix: all a subagent read goes to the coordinator.

Kept to compare. The subagents, their work and the loop are the same.
  - Only the hand-over differs, and nobody looks into a manifest.
It runs with scripted replies only: --live starts with the fix.
"""

from __future__ import annotations

import json

from backend import library
from coordinator.research import Coordinator, fullness
from session.compact import tokens
from session.manifest import Manifest
from subagents.research import HandOver
from subagents.runner import quiet


class Before(Coordinator):
    """The manifest is still written, but the coordinator never sees it. The run uses it to check what the coordinator says."""

    def __init__(self, client, manifest: Manifest, log=quiet):
        super().__init__(client, manifest)
        self.report, self.read_again = log, 0

    def hand_over(self, done: HandOver) -> dict:
        # Step 1: Show the problem: the whole conversation becomes the result.
        #   Why: the coordinator then carries all of it in each later request.
        #   - Pages with menus and cookie notices, thoughts, every finding.
        #   - This is the old hand-over, kept to compare with the fix.
        everything = {"output": json.loads(json.dumps(done.conversation.messages, default=vars))}
        self.report(f"[1] {done.who} hands over {tokens(everything):,} tokens")
        if library.read_again() > self.read_again:
            self.report(f"[1]   {library.read_again() - self.read_again} of its pages were read before")
            self.read_again = library.read_again()
        return everything

    def repeats(self, kind: str, domains: list[str]) -> str:
        return ""  # nobody checks

    def report_size(self) -> None:
        self.report(f"[1] coordinator's context: {fullness(self.size())}")

    def left_open(self) -> str:
        return ""  # nobody knows

    def compare(self, words: str) -> None:
        """What the coordinator tells synthesis, next to what was really saved."""
        self.report(f"[1] the coordinator to synthesis: {words}")
        named_open = words.partition("uncovered")[2]
        for domain in self.manifest.domains:
            if domain in named_open and self.manifest.count(domain):
                self.report(f"      {domain}: not true, there are {self.manifest.count(domain)} findings")
            elif domain not in named_open and domain in self.manifest.open():
                self.report(f"      {domain}: nobody has searched, and nobody says so")
