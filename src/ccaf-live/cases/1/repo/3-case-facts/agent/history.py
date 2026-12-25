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


# condense(): a recap of the whole history, once it is longer than LIMIT.
#   def condense(...)     makes a function with this name; send() in
#                         agent/conversation.py calls it for each message
#   client                the connection to the model
#   messages: list[dict]  input: the history so far, [{"role": "user", ...}]
#   log                   where the log goes; say() in main() prints it
#   -> str                returns the recap, "The customer had two issues.
#                         ...", or "" to keep the history as it is
def condense(client, messages: list[dict], log) -> str:
    # We write the messages as plain text with as_text(); facts=False leaves out the <case_facts> blocks: the facts travel on their own, so the recap doesn't need them.
    old = as_text(messages, facts=False)

    # If that text is no longer than LIMIT (300 characters), we return '' and keep the history as it is.
    if len(old) <= LIMIT:
        return ""

    #   Good practice: When a long conversation gets shortened (compaction in Claude Code and the Agent SDK), keep exact amounts, IDs, dates and statuses in a block that is never cut.

    #   Bad practice: Counting on a better recap prompt to keep every number: each new recap is made from the last one, so a single dropped amount or reference is gone for good.

    # Step 1:

    # We send the old history as one user message to the model with client.messages.create(), with the RECAP prompt as the system prompt.
    #   model=MODEL       which model answers
    #   max_tokens=16000  the reply's upper limit, in tokens
    #   system=RECAP      the prompt that asks for a recap
    #   messages=[{...}]  one user message: the whole history as text
    answer = client.messages.create(model=MODEL, max_tokens=16000, system=RECAP, messages=[{"role": "user", "content": old}])

    # We start an empty list for the texts of the reply.
    texts = []

    # We go through the blocks of the reply (answer.content) one at a time, in their order.
    for block in answer.content:
        # If the block is text (its type is "text"), we add its text to texts.
        if block.type == "text":
            texts.append(block.text)

    # We join the texts into one recap ("".join) and strip() the spaces and line breaks at both ends.
    recap = "".join(texts).strip()

    # If the reply was cut off or refused (stop_reason is not "end_turn"), or is empty, we return "": the complete history is better than half a recap.
    if answer.stop_reason != "end_turn" or not recap:
        return ""

    # We log the recap, so the run shows which exact values it dropped: "[1] 1,442 characters of history -> ...".
    #   {len(old):,}  the history's length; `:,` writes it with commas
    #   {recap}       the recap, between quote marks
    log(f'[1] {len(old):,} characters of history -> "{recap}"')

    # We return the recap; send() puts it in place of the old messages.
    return recap
