"""
C3.4 · The team before the fix: everything a subagent read and thought goes to the coordinator

Kept to compare. The subagents, their work and the coordinator's loop are the same. Only the hand-over is different, and
nobody looks into a manifest. It runs with scripted replies only: --live starts with the team after the fix.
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
        # Step 1: This is the problem. The subagent's whole conversation becomes the result: the pages with menus and
        # cookie notices, its thoughts, every finding. The coordinator carries it along in each later request.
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
