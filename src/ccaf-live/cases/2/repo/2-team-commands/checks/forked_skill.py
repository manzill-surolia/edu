"""
C2.2 · Runs a skill as `context: fork` asks: in a conversation of its own, and only the answer comes back

  run_skill(client, skill, "loans", conversation)   the skill's own file decides: fork, or your conversation
  ask(client, conversation, "Which file first?")    the next message in your conversation
  check_summary(summary)                            what the summary says, compared with the code

This is a small model of what Claude Code does, on the Claude API, so that you can see and count both conversations.
Real Claude Code gives Explore a prompt and tools of its own, and in a terminal it runs the subagent in the background.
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
        # Step 6: Without context: fork the skill's text is one more message in your conversation. Each file it reads
        # lands there too, and Claude gets all of it again with every message you send later.
        conversation.append({"role": "user", "content": prompt})
        run = Run(forked=False, conversation=conversation)
        run.answer = agent_loop(client, YOUR_SESSION, conversation, run.calls)
        return run

    run = Run(forked=True, conversation=[{"role": "user", "content": prompt}])  # nothing that you said before
    run.answer = agent_loop(client, SUBAGENT, run.conversation, run.calls)
    # Step 8: One message comes back: what the subagent said last. The searches and the files stay behind. A run
    # that ended without an answer says so, because an empty message would look like "nothing found".
    back = run.answer or "The skill ended without an answer. Run it again before you rely on it."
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
