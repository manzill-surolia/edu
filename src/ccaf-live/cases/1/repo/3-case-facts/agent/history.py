"""
The history, condensed: where exact values get lost.

A long conversation doesn't fit in the context window for ever.
  - So older messages are replaced by a recap that Claude writes.
  - Claude Code and the Agent SDK do the same: they call it compaction.
  - A recap is short on purpose: "$47.50 too much" becomes "overcharged".
  - And the next recap is made from this one.
"""

from __future__ import annotations

from agent.prompts import RECAP
from claude_env import MODEL

LIMIT = 300  # characters. Tiny, so this short case gets there; a real agent sets it near the context window


def as_text(messages: list[dict], facts: bool = True) -> str:
    """The messages as plain text. With facts=False the <case_facts> blocks are left out."""
    lines = []
    for message in messages:
        for part in message["content"]:
            kind = part["type"] if isinstance(part, dict) else part.type
            if message["role"] == "assistant" and kind == "text":
                lines.append(f"agent: {part.text}")
            elif message["role"] == "assistant" and kind == "tool_use":
                lines.append(f"agent calls {part.name}: {part.input}")
            elif kind == "tool_result":
                lines.append(f"result: {part['content'][0]['text']}")
            elif kind == "text" and (facts or not part["text"].startswith("<case_facts>")):
                lines.append(f"customer: {part['text']}")
    return "\n".join(lines)


def condense(client, messages: list[dict], log) -> str:
    """A recap of the whole history once it is longer than LIMIT. '' means: keep the history as it is."""
    old = as_text(messages, facts=False)  # the facts travel on their own, so the recap doesn't need them
    if len(old) <= LIMIT:
        return ""

    # Step 1: Show the progressive summarization risks: condense old messages into a recap, and exact values turn vague.
    #
    #   A long conversation can't grow for ever, so older messages are replaced by a short recap that Claude writes. A recap is short on purpose, and that is the risk: "charged $47.50 too much, refund R-001" becomes "they were overcharged", and the next recap is made from this one, so a value lost once stays lost.
    #
    #   Good practice: When a long conversation gets shortened (compaction in Claude Code and the Agent SDK), keep exact amounts, IDs, dates and statuses in a block that is never cut.
    #   Bad practice: Counting on a better recap prompt to keep every number: each new recap is made from the last one, so a single dropped amount or reference is gone for good.
    #
    #   So this is where the problem lives, and the fix does not try to make the recap perfect: condense(client, messages, log) recaps the talk, and the exact values travel beside it.
    # Claude gets the old messages as plain text with the RECAP prompt; nothing here can promise an amount survives.
    answer = client.messages.create(model=MODEL, max_tokens=16000, system=RECAP, messages=[{"role": "user", "content": old}])
    recap = "".join(b.text for b in answer.content if b.type == "text").strip()
    # Cut off or refused: the complete history is better than half a recap, so "" keeps it as it is.
    if answer.stop_reason != "end_turn" or not recap:
        return ""
    # The run prints the recap, so you can see which exact values it dropped.
    log(f'[1] {len(old):,} characters of history -> "{recap}"')
    return recap
