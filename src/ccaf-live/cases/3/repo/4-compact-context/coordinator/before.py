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

    #   Good practice: have each subagent return a short summary, not its whole conversation, because everything in a tool result is sent again with every later request.

    #   Bad practice: Before.hand_over in coordinator/before.py returns the subagent's full conversation, pages and thoughts, so the coordinator's context nearly fills up.

    # hand_over(): the hand-over before the fix: the subagent's whole conversation, which becomes the coordinator's tool result.
    #   def hand_over(...)  makes a function with this name; run_call() in
    #                       coordinator/research.py runs it after a subagent
    #   self                the Before object it works on
    #   done: HandOver      input: what one subagent did, web-search-1's
    #                       name, summary and whole conversation
    #   -> dict             returns {"output": [...every message...]}
    def hand_over(self, done: HandOver) -> dict:
        # Step 1:

        # json.dumps writes all of done.conversation.messages as one JSON text.
        #   done.conversation.messages  all messages: pages, thoughts
        #   default=vars                writes a reply's block by its fields
        messages_as_json = json.dumps(done.conversation.messages, default=vars)

        # json.loads turns that text back into plain lists and dicts.
        plain_messages = json.loads(messages_as_json)

        # The mistake: all of it goes into the hand-over, under "output", though the coordinator needs only a summary.
        everything = {"output": plain_messages}

        # tokens(everything) estimates its size, and we log it with commas between the thousands (`:,`): "[1] web-search-1 hands over 4,345 tokens".
        self.report(f"[1] {done.who} hands over {tokens(everything):,} tokens")

        # library.read_again() counts the pages read a second time, as when a search is repeated; if it went up since the last hand-over, we say so.
        if library.read_again() > self.read_again:
            # We log how many of this subagent's pages had been read before.
            self.report(f"[1]   {library.read_again() - self.read_again} of its pages were read before")

            # We keep the new count in self.read_again, for the next hand-over.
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
