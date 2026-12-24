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
        # Step 1: Show the problem: the coordinator's context fills with intermediate reasoning chains from all subagents.
        #
        #   A token is a short piece of text, a word or part of one, and the coordinator's context is all the text it is sent with each request, up to a fixed limit. In the scripted run web-search-1 hands over its whole conversation, some 4,345 tokens of pages with menus and cookie notices, thoughts and findings; it all stays in the context, which reaches 96% of this demo's small limit. The scripted coordinator then acts out what a crowded context leads to (recall drops as the context grows): it tells synthesis that fraud detection and risk analysis are uncovered, though both have findings, and never says that nobody searched hybrid protocols.
        #
        #   Good practice: have each subagent return a short summary, not its whole conversation, because everything in a tool result is sent again with every later request.
        #   Bad practice: Before.hand_over in coordinator/before.py returns the subagent's full conversation, pages and thoughts, so the coordinator's context nearly fills up.
        #
        #   This is the team before the fix, kept to compare with it; the fix hands over a summary instead: Before.hand_over(done) is the old hand-over.
        # done.conversation.messages is every request and reply of the subagent, whole pages and thoughts included, made into plain JSON.
        everything = {"output": json.loads(json.dumps(done.conversation.messages, default=vars))}
        # tokens(everything) estimates its size; library.read_again() counts pages read a second time, as when a search is repeated.
        self.report(f"[1] {done.who} hands over {tokens(everything):,} tokens")
        if library.read_again() > self.read_again:
            self.report(f"[1]   {library.read_again() - self.read_again} of its pages were read before")
            self.read_again = library.read_again()
        # All of it becomes the tool result, so the coordinator carries it in each later request.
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
