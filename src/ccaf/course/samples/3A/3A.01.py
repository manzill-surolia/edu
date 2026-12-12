"""3A.01 · What Claude Code Is and How It Works

Problem: You ask Claude Code about a folder and get an answer, but the steps in
between stay hidden: what it decided to do, which tools it called, what each one
returned, and whether a call was allowed to run at all.

Solution: Claude Code is an agent loop. It reads the task, decides on a step,
calls a tool, reads the result, and repeats until it can answer. Every tool call
first passes the permission layers: hooks, deny rules, ask rules, the permission
mode, allow rules, and finally a prompt (or, with nobody to ask, a denial). This
script runs one headless session in a throwaway folder and labels each event in
the stream with the phase of the loop it belongs to. It runs in dontAsk mode with
a read-only allow list, so anything that would need a prompt is denied instead.
The LEAN flags keep scripted runs small and cheap: no MCP servers, only the tools
the task needs, and a system prompt that's identical in every folder, so repeat
runs hit the prompt cache.

Flow:
  Start:     write demo files -> run claude -p headless -> SETUP from init event
  Each step: REASON text -> ACT tool call -> permission layers -> OBSERVE result ↺
  Finish:    result event -> DONE with turns and cost

The labels this script prints, one per phase of the loop:
  SETUP    the init event: model, permission mode, tools Claude can see
  REASON   text Claude writes between steps
  ACT      a tool call
  OBSERVE  the tool result Claude reads before its next step
  DONE     the final result, with turns and cost

Run: install Claude Code and log in (or set ANTHROPIC_API_KEY), then
  python 3A.01.py ["your question about the demo folder"]
"""

# Standard library only: the script drives the claude CLI rather than an SDK.
import json        # each line of the stream is one JSON event
import shutil      # finds the claude binary on PATH
import subprocess  # runs claude and reads its output as it arrives
import sys         # the question from the command line, and exiting with a message
import tempfile    # a throwaway folder for the demo project
from pathlib import Path

# The question asked when none is given on the command line.
PROMPT = "Which file in this folder is largest, and what is it for? Two lines."
# Flags that keep scripted runs small and cheap.
LEAN = [
    "--strict-mcp-config",                       # no MCP servers
    "--exclude-dynamic-system-prompt-sections",  # same prompt in every folder
    "--no-session-persistence",                  # don't save throwaway sessions
]
# The demo project written into the throwaway folder: file name -> contents.
FILES = {
    "README.md": "# Tiny shop\nA demo shop with an API and a worker.\n",  # what the shop is
    # api.py repeats its two lines 20 times, so it's clearly the largest file.
    "api.py": "def total(items):\n    return sum(i['price'] for i in items)\n" * 20,
    "worker.py": "import time\n\nwhile True:\n    time.sleep(60)\n",  # a background loop
}


# Shortens any value to one line of at most `width` characters, for tidy output.
def short(value, width=70) -> str:
    text = value if isinstance(value, str) else json.dumps(value)  # dicts become JSON
    text = " ".join(text.split())  # collapse newlines and runs of spaces
    return text if len(text) <= width else text[: width - 1] + "…"


# Maps one event from the stream to the phase of the loop it belongs to.
def label(event: dict) -> list[str]:
    """Turn one stream-json event into labelled lines."""
    kind = event.get("type")  # system, assistant, user or result
    # Step 3: the init event opens the stream. It names the model, the permission
    # mode and the tools Claude can see.
    if kind == "system" and event.get("subtype") == "init":
        return [f"SETUP    model={event.get('model')} "
                f"mode={event.get('permissionMode')} "
                f"tools={len(event.get('tools', []))}"]  # count, not the full list
    lines = []  # the labelled lines for this event
    # Assistant and user events carry a list of content blocks; label each one.
    for block in (event.get("message") or {}).get("content") or []:
        if not isinstance(block, dict):
            continue  # skip anything that isn't a content block
        # Step 4: text Claude writes between tool calls is its reasoning.
        if kind == "assistant" and block.get("type") == "text":
            lines.append(f"REASON   {short(block['text'])}")
        # Step 5: a tool_use block is an action Claude chose. Before it runs,
        # Claude Code checks it against the permission layers (step 6).
        elif kind == "assistant" and block.get("type") == "tool_use":
            lines.append(f"ACT      {block['name']}({short(block['input'], 55)})")
        # Step 7: the result comes back in a user event, and Claude reads it before
        # its next step. is_error marks a call that failed or was denied.
        elif kind == "user" and block.get("type") == "tool_result":
            flag = " [error]" if block.get("is_error") else ""
            lines.append(f"OBSERVE  {short(block.get('content', ''))}{flag}")
    # Step 8: the result event ends the stream, with the turn count and the cost.
    if kind == "result":
        lines.append(f"DONE     {event.get('subtype')}: {event.get('num_turns')} "
                     f"turns, ${event.get('total_cost_usd') or 0:.4f}")
        lines.append(f"         {short(event.get('result') or '', 200)}")  # the answer
    return lines


# Runs one headless session in a throwaway folder and prints each labelled event.
def run(prompt: str) -> None:
    # Find the claude CLI first; without it there's nothing to run.
    claude = shutil.which("claude")
    if not claude:
        sys.exit("Claude Code isn't on PATH. Install it first.")
    # Step 1: write the demo files into a fresh folder that's deleted afterwards.
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp).resolve()  # long path, so reads count as in-project
        for name, body in FILES.items():
            (workdir / name).write_text(body)
        # Step 2: the headless command. -p runs one prompt with nobody at the
        # keyboard, and stream-json prints every event as it happens.
        command = [
            claude, "-p", prompt,  # one prompt, then exit
            "--output-format", "stream-json", "--verbose",  # one JSON event per line
            # Step 6: the permission layers this run sets. Only read-only tools
            # exist and run unasked; dontAsk denies anything that would prompt.
            "--tools", "Read,Glob,Grep",         # the tools Claude can see
            "--allowedTools", "Read,Glob,Grep",  # the tools that run unasked
            "--permission-mode", "dontAsk",      # anything else is denied
            "--max-turns", "8",                  # a cap on loop turns
            "--max-budget-usd", "0.50",          # and a cap on spend
            *LEAN,                               # the cost-saving flags above
        ]
        # Start claude and read its event stream line by line while it runs.
        with subprocess.Popen(command, cwd=workdir, stdout=subprocess.PIPE,
                              text=True, encoding="utf-8") as proc:
            for line in proc.stdout:
                if line.strip():  # skip blank lines between events
                    for text in label(json.loads(line)):
                        print(text)  # one labelled line per phase


# Ask the question from the command line, or PROMPT if none was given.
if __name__ == "__main__":
    run(" ".join(sys.argv[1:]) or PROMPT)
