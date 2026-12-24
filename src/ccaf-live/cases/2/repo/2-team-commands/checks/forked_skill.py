"""
Runs a skill as `context: fork` asks: in a conversation of its own.

  run_skill(client, skill, "loans", chat)  the skill's file: fork, or not
  ask(client, chat, "Which file first?")   your next message
  check_summary(summary)                   the summary, against the code

Only the answer comes back to your conversation.
  - A small model of Claude Code, on the Claude API,
    so that you can see and count both conversations.
  - Real Claude Code gives Explore its own prompt and tools,
    and in a terminal runs the subagent in the background.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from checks.discovery import Command
from checks.read_tools import TOOLS, run_tool, source_files
from checks.typed_text import prompt_for
from claude_env import MODEL

MAX_ROUNDS = 15  # safety net only
YOUR_SESSION = "You help a team with the code of their library's loan desk. Answer in at most three sentences."
SUBAGENT = "You search and read code for somebody else, and change nothing. They see only your last message."


@dataclass
class Run:
    """One run of the skill."""
    forked: bool
    answer: str | None = None  # None: the run ended without an answer
    calls: list[str] = field(default_factory=list)  # the tools used, in order
    conversation: list = field(default_factory=list)  # the messages it worked in


def size(messages: list) -> int:
    """The characters that Claude reads: texts, tool calls and tool results."""
    def part(block) -> int:
        if isinstance(block, str):
            return len(block)
        if isinstance(block, dict):  # a tool result
            return len(block["content"])
        return len(json.dumps(block.input)) if block.type == "tool_use" else len(getattr(block, "text", ""))

    return sum(part(m["content"]) if isinstance(m["content"], str) else sum(map(part, m["content"])) for m in messages)


def agent_loop(client, system: str, messages: list, calls: list[str]) -> str | None:
    """Call Claude until it ends its turn. Adds everything to `messages`. Returns the answer, or None without one."""
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=TOOLS, messages=messages)
        if response.stop_reason != "tool_use":
            answer = "".join(b.text for b in response.content if b.type == "text").strip()
            if response.stop_reason != "end_turn" or not answer:  # max_tokens, refusal, or a turn that says nothing
                return None
            messages.append({"role": "assistant", "content": response.content})
            return answer
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in (b for b in response.content if b.type == "tool_use"):
            text, wrong = run_tool(block.name, block.input)
            calls.append(block.name)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": text, "is_error": wrong})
        messages.append({"role": "user", "content": results})
    return None


def run_skill(client, skill: Command, typed: str, conversation: list) -> Run:
    """Type /skill in `conversation`. The skill file's `context` field decides where the work happens."""
    prompt = prompt_for(skill, typed)
    if skill.fields.get("context") != "fork":
        # Step 6: See verbose discovery output fill the main session: the skill runs here without context: fork.
        #
        #   Without a fork, every Glob, Grep and Read that the skill does lands in Dana's own conversation, and Claude reads all of it again with each message she sends next.
        #
        #   Good practice: run a skill that searches and reads many files with context: fork, so its tool results stay in a subagent and don't fill your own conversation.
        #   Bad practice: running such a skill in your main session: every search and file it reads stays in your context, and each later message carries all of it.
        #
        #   This is the run before the fix, the same skill with its context field emptied: run_skill(client, skill, typed, conversation) adds the prompt to her conversation.
        # The skill's prompt joins Dana's own messages, after what she said before.
        conversation.append({"role": "user", "content": prompt})
        run = Run(forked=False, conversation=conversation)
        # agent_loop(client, YOUR_SESSION, conversation, run.calls) works in that same list, so every tool result stays in it.
        run.answer = agent_loop(client, YOUR_SESSION, conversation, run.calls)
        return run

    run = Run(forked=True, conversation=[{"role": "user", "content": prompt}])  # nothing that you said before
    run.answer = agent_loop(client, SUBAGENT, run.conversation, run.calls)
    # Step 8: Bring back one message, as only the skill's summary returns to the main conversation.
    #
    #   The subagent may read every file of src/ to map the loans code, but Dana's conversation gets only its last answer, the short JSON summary that SKILL.md asks for, so her next message stays small.
    #
    #   Good practice: tell a forked skill to end with a short summary in a fixed shape, because only its final message comes back to your conversation.
    #   Bad practice: asking a forked skill to 'look around' with no answer format: its last message may be a passing remark, and the findings stay behind in the subagent.
    #
    #   So the run hands back one message and leaves its own conversation behind: run_skill(client, skill, typed, conversation) appends only the command and that answer.
    # A run with no answer says so, because an empty message would look like "nothing found".
    back = run.answer or "The skill ended without an answer. Run it again before you rely on it."
    # Dana's conversation gets the command she typed and the subagent's answer, and none of its searches or files.
    conversation.append({"role": "user", "content": f"/{skill.name} {typed}\n\nAnswer of the subagent:\n{back}"})
    return run


def ask(client, conversation: list, question: str) -> tuple[int, str | None]:
    """The next message in your conversation: (characters sent, Claude's answer)."""
    conversation.append({"role": "user", "content": question})
    return size(conversation), agent_loop(client, YOUR_SESSION, conversation, [])


def read_summary(answer: str | None) -> dict | None:
    """The JSON in the subagent's answer. None when there is none."""
    answer = answer or ""
    try:
        found = json.loads(answer[answer.find("{"):answer.rfind("}") + 1])
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


def findings_of(summary: dict) -> list[dict]:
    found = summary.get("key_findings")
    return [one for one in found if isinstance(one, dict)] if isinstance(found, list) else []


def check_summary(summary: dict) -> list[str]:
    """What in the summary doesn't agree with the code. You never saw what the subagent read, so check what you can."""
    files, findings, wrong = source_files(), findings_of(summary), []
    if summary.get("total_files") != len(files):
        wrong.append(f"total_files is {summary.get('total_files')!r}, src/ has {len(files)}")
    if not findings:
        wrong.append("no findings")
    for where, named in [("entry_points", summary.get("entry_points")), *((f.get("finding"), f.get("files")) for f in findings)]:
        if not isinstance(named, list) or not named:
            wrong.append(f"no files named for: {where}")
        else:
            wrong += [f"no such file: {name}" for name in named if name not in files]
    return wrong
