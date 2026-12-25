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


# run_skill(): types /skill in your conversation; the skill file's `context` field decides where the work happens.
#   def run_skill(...)  makes a function with this name; main() in
#                       checks/team_commands.py runs it, and the tests
#   client              input: the connection to the model
#   skill: Command      input: the skill's file, /analyze-codebase
#   typed: str          input: what was typed after its name, "loans"
#   conversation: list  input: your conversation so far, Dana's messages
#   -> Run              returns a Run: forked or not, its answer, the
#                       tools it used and the conversation it worked in
def run_skill(client, skill: Command, typed: str, conversation: list) -> Run:
    # prompt_for(skill, typed) gives the text the skill sends: its file's text with what the person typed after the name.
    prompt = prompt_for(skill, typed)

    # If the skill's `context` field is not "fork", the work happens in your own conversation.
    #   skill.fields.get("context")  the value: "fork", "" or None
    #   != "fork"                    True when it is anything else
    if skill.fields.get("context") != "fork":
        #   Good practice: run a skill that searches and reads many files with context: fork, so its tool results stay in a subagent and don't fill your own conversation.

        #   Bad practice: running such a skill in your main session: every search and file it reads stays in your context, and each later message carries all of it.

        # Step 6:

        # We append the skill's prompt to your conversation, as a user message.
        conversation.append({"role": "user", "content": prompt})

        # We make a Run that is not forked and works in that same conversation list.
        run = Run(forked=False, conversation=conversation)

        # agent_loop(client, YOUR_SESSION, conversation, run.calls) works in that same list, so every tool result stays in it.
        run.answer = agent_loop(client, YOUR_SESSION, conversation, run.calls)

        # We return the run; your conversation now holds all of its work.
        return run

    # A forked run starts a new conversation that holds only the skill's prompt, nothing that you said before.
    #   Run(forked=True, ...)  a Run that is forked
    #   conversation=[{...}]   a new list with one message in it
    #   "role": "user"         the message comes from the user's side
    #   "content": prompt      its words: the skill's prompt
    run = Run(forked=True, conversation=[{"role": "user", "content": prompt}])

    # agent_loop() runs the subagent (system prompt SUBAGENT) in that new list, and keeps the tools it used in run.calls.
    run.answer = agent_loop(client, SUBAGENT, run.conversation, run.calls)

    #   Good practice: tell a forked skill to end with a short summary in a fixed shape, because only its final message comes back to your conversation.

    #   Bad practice: asking a forked skill to 'look around' with no answer format: its last message may be a passing remark, and the findings stay behind in the subagent.

    # Step 8:

    # We keep the subagent's answer in back; if it gave none (None), a note to run it again takes its place.
    #   run.answer  the subagent's last message, or None
    #   or "..."    the note, when run.answer is None or empty
    back = run.answer or "The skill ended without an answer. Run it again before you rely on it."

    # Your conversation gets the command you typed and the subagent's answer (back), and none of its searches or files.
    #   conversation.append({...})  adds one user message at the end
    #   f"/{skill.name} {typed}"    the command: "/analyze-codebase loans"
    #   \n\n                        an empty line between the two parts
    #   {back}                      the subagent's answer, or the note
    conversation.append({"role": "user", "content": f"/{skill.name} {typed}\n\nAnswer of the subagent:\n{back}"})

    # We return the run, with its own conversation, its answer and the tools it used.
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
