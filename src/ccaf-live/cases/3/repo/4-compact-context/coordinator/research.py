"""
Summaries for the coordinator, full findings in files.

Each subagent saves its findings to a file and hands over a summary.
  - The coordinator decides from the summaries alone.
  - The manifest records what is done, so a new session goes on.

Run:
  python -m coordinator.research          scripted replies, no key
  python -m coordinator.research --live   real Claude (key in .env)
"""

from __future__ import annotations

import json
from pathlib import Path

from claude_env import MODEL
from session.compact import tokens
from session.manifest import RESEARCHERS, Manifest
from subagents.research import HandOver, research
from subagents.runner import quiet, system_prompt, tool_result

MAX_ROUNDS = 15  # safety net only
MAX_DOMAINS = 3  # for one subagent, so that its own context stays small too
WINDOW = 14_000  # tokens. Tiny, so that a short run fills it. A real context window holds 200,000 or 1,000,000


def agent_tool(domains: tuple[str, ...]) -> dict:
    """Claude Code and the Agent SDK have this tool built in, without `domains`: that field is ours."""
    return {
        "name": "Agent",
        "description": "Start a research subagent. It sees only the prompt you write here. It returns a summary; its full "
                       "findings are in a file that synthesis reads later. web-search searches the web, document-analysis "
                       "reads papers and official documents. Independent subagents can start in one reply.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "subagent_type": {"type": "string", "enum": list(RESEARCHERS)},
                "prompt": {"type": "string", "description": "The whole task: the topic and what to look for"},
                "domains": {"type": "array", "items": {"type": "string", "enum": list(domains)},
                            "description": f"The domains this subagent covers, 1 to {MAX_DOMAINS}"}},
            "required": ["subagent_type", "prompt", "domains"], "additionalProperties": False}}


class Coordinator:
    """One conversation with the coordinator. The state of the research is in the manifest, so this object can be thrown
    away at any time."""

    def __init__(self, client, manifest: Manifest, log=quiet):
        self.client, self.manifest, self.log = client, manifest, log
        self.request = {"model": MODEL, "max_tokens": 16000, "system": system_prompt("research-coordinator"),
                        "tools": [agent_tool(manifest.domains)]}
        self.messages = [{"role": "user", "content": self.first_message()}]

    # We define first_message(): it writes the coordinator's first message as text (-> str): the topic and its domains, and on resume what the manifest says is done and open.
    def first_message(self) -> str:
        # state is the manifest, where the research so far is recorded.
        state = self.manifest

        # task names the topic and the domains the report needs, joined with commas.
        task = f"Research topic: {state.topic}\nThe report needs these domains: {', '.join(state.domains)}"

        # If no subagent has handed over yet (state.outputs is empty), the task alone is the first message.
        if not state.outputs:
            return task

        #   Good practice: on resume, start the new conversation with the saved summaries and what is still open, because the model keeps nothing between conversations.

        #   Bad practice: replaying the old conversation in full to resume: it brings back all the bulk the summaries were meant to drop, and the context is full from the start.

        # Step 7:

        # We take only the summary (compact_output) of every hand-over in the manifest, and json.dumps writes them as one text.
        done = json.dumps({who: entry["compact_output"] for who, entry in state.outputs.items()}, ensure_ascii=False)

        # We log how many tokens of summaries the new coordinator starts with (tokens(done)).
        self.log(f"[7] a new coordinator starts with {tokens(done):,} tokens of summaries")

        # We log the domains still open, or "nothing".
        self.log(f"[7]   still open: {', '.join(state.open()) or 'nothing'}")

        # state.open() names the domains still open, so the new coordinator starts with the task, the summaries and exactly what is left.
        return (f"{task}\n\nThis session has started already. The summaries so far:\n{done}\n\n"
                f"Still open: {', '.join(state.open()) or 'nothing'}")

    def size(self) -> int:
        """Everything the coordinator has in its context: instructions, tools and the whole conversation."""
        return tokens([self.request["system"], self.request["tools"], self.messages])

    # We define coordinate(): it lets the coordinator work until it ends its turn, and returns what it says then (-> str).
    def coordinate(self, rounds: int = MAX_ROUNDS) -> str:
        # reminded says whether the coordinator was already reminded of an open domain; once is enough.
        reminded = False

        # We go round at most rounds times, MAX_ROUNDS unless the caller gives another number.
        for _ in range(rounds):
            # We send the request and a copy of the messages so far (list()) to the model with client.messages.create() (`**` passes the dict as named arguments).
            response = self.client.messages.create(**self.request, messages=list(self.messages))

            # If the reply has content, we add it to the conversation as the assistant's message.
            if response.content:
                self.messages.append({"role": "assistant", "content": response.content})

            # If the model asked for tools (stop_reason "tool_use"), we run its calls.
            if response.stop_reason == "tool_use":
                # self.run_call() runs each Agent call of the reply and gives its tool result (the brackets are a short for loop).
                results = [self.run_call(block) for block in response.content if block.type == "tool_use"]

                #   Good practice: add only compact summaries as tool results to the coordinator, and watch its context size each round, so a long session stays within budget.

                #   Bad practice: appending each subagent's full output: one long tool result is paid for in every later request, and the model follows its instructions less well as the context fills.

                # Step 5:

                # All the results, summaries only, go back in one user message.
                self.messages.append({"role": "user", "content": results})

                # report_size() prints self.size(): instructions, tools and the whole conversation, all sent again with the next request.
                self.report_size()

                # continue starts the next round at once.
                continue

            # self.left_open() names the domains manifest.open() still lists.
            left = self.left_open()

            # When the coordinator ends its turn while a domain is still open, it is reminded once.
            if response.stop_reason == "end_turn" and left and not reminded:
                # We note that the reminder was given.
                reminded = True

                # The reminder names the open domains and asks for a subagent, or for the turn to end again.
                self.messages.append({"role": "user", "content": f"No findings yet, and not everybody has looked: {left}. "
                                                                 "Start a subagent for it, or end your turn again."})

                # continue starts the next round at once.
                continue

            # Cut off or refused (any stop_reason but "end_turn"): the coordinator stops here, and we log why, but the manifest still knows what is done.
            if response.stop_reason != "end_turn":
                self.log(f"    the coordinator stopped early: {response.stop_reason}")

            # We return the text blocks of the last reply, joined into one text.
            return "".join(block.text for block in response.content if block.type == "text")

        # After all the rounds without an end, there is nothing to return but an empty text.
        return ""

    def run_call(self, block) -> dict:
        args = block.input if isinstance(block.input, dict) else {}
        problem = self.problem(block.name, args)
        if problem:
            return tool_result(block, {"isError": True, "error": problem})
        domains = list(dict.fromkeys(args["domains"]))
        done = research(self.client, self.manifest, args["subagent_type"], args["prompt"], domains, self.log)
        return tool_result(block, self.hand_over(done))

    def problem(self, name: str, args: dict) -> str:
        """Why this call can't run. "" means: go ahead."""
        kind, prompt, domains = (args.get(field) for field in ("subagent_type", "prompt", "domains"))
        if name != "Agent" or kind not in RESEARCHERS or not isinstance(prompt, str) or not prompt.strip():
            return f"Use Agent with a prompt and one of these types: {', '.join(RESEARCHERS)}"
        known = self.manifest.domains
        if not isinstance(domains, list) or not 1 <= len(domains) <= MAX_DOMAINS or any(d not in known for d in domains):
            return f"domains must be a list of 1 to {MAX_DOMAINS} of these: {', '.join(known)}"
        return self.repeats(kind, domains)

    # --- what the team before the fix does differently (coordinator/before.py)

    def hand_over(self, done: HandOver) -> dict:
        """What the coordinator gets: the summary, and what is open in the whole session."""
        return {**done.compact_output, "open_in_this_session": self.manifest.open()}

    def repeats(self, kind: str, domains: list[str]) -> str:
        refusal = self.manifest.refusal(kind, domains)
        if refusal:
            self.log(f"[6] refused: {kind} for {', '.join(domains)}")
            self.log(f"[6]   {refusal.replace(self.manifest.folder + '/', '')}")
        return refusal

    def report_size(self) -> None:
        self.log(f"[5] coordinator's context: {fullness(self.size())}")

    def left_open(self) -> str:
        return ", ".join(self.manifest.open())


def fullness(size: int) -> str:
    return f"{size:,} of {WINDOW:,} tokens ({size / WINDOW:.0%})"


def main() -> None:
    import tempfile
    import textwrap
    from contextlib import nullcontext

    from backend import library
    from backend.library import DOMAINS, TOPIC
    from claude_env import LIVE, get_client
    from coordinator.before import Before
    from demo import scripted_claude as demo
    from explain import explained
    from subagents.synthesis import write_report

    say = explained({
        1: "All that a subagent read and thought goes into the coordinator's context, and stays there.",
        2: "Findings go into a file while the subagent works. The file has room for all of them.",
        3: "The hand-over is a summary: key findings, what is covered, what is not, and the file.",
        4: "Code writes down who covered what. Nobody has to remember it.",
        5: "Only summaries add to the coordinator's context. Each request sends it all again.",
        6: "The same search would read the same pages again. The manifest knows, so code says no.",
        7: "A new conversation, an empty context. The manifest has all it needs to go on.",
        8: "Synthesis needs the details, so it opens the files itself. The coordinator never sees them.",
    })

    def show(text: str) -> None:
        """Print each line of a text, wrapped for a narrow terminal."""
        for line in text.splitlines():
            deeper = " " * (len(line) - len(line.lstrip()) + 4)
            say(textwrap.fill(line, 60, subsequent_indent=deeper, break_on_hyphens=False, break_long_words=False))

    columns: dict[str, list[int]] = {}
    show(f"topic: {TOPIC}, {len(DOMAINS)} domains")
    print(f"files: projects/{demo.SESSION}/")
    if not LIVE:  # the problem first: the team before the fix, on scripted replies
        print("\nBEFORE: a subagent hands over all that it read and thought")
        with tempfile.TemporaryDirectory() as folder:
            team = Before(get_client(demo.before()), Manifest(folder, demo.SESSION, TOPIC, DOMAINS), show)
            team.compare(team.coordinate())
            columns["before"] = [team.size(), library.read_again(), len(team.manifest.open())]
        print("\nAFTER: a subagent hands over a summary")

    library.reset()
    # A scripted run works in a temporary folder.
    # A --live run keeps its files in projects/, so it can go on later.
    with nullcontext(Path(__file__).resolve().parents[1]) if LIVE else tempfile.TemporaryDirectory() as folder:
        client = get_client(demo.after())
        team = Coordinator(client, Manifest(folder, demo.SESSION, TOPIC, DOMAINS), show)
        team.coordinate(rounds=MAX_ROUNDS if LIVE else demo.CLOSED_AFTER)
        largest = team.size()
        if not LIVE:
            print("\n(the program is closed here: this conversation is gone)\n")
            team = Coordinator(client, Manifest(folder, demo.SESSION, TOPIC, DOMAINS), show)
            team.coordinate()
        report = write_report(client, team.manifest, show)
        columns["after"] = [max(largest, team.size()), library.read_again(), len(team.manifest.open())]
    for heading in ("error correction", "hybrid protocols"):
        show(f"  {heading}: {report[heading]}")
    if LIVE:
        print(f"the whole report: projects/{demo.SESSION}/report.md")

    print("\n" + " " * 40 + "".join(f"{name:>8}" for name in columns))
    for n, row in enumerate(("coordinator's context, tokens (estimate)", "pages read again", "domains still open")):
        print(f"{row:<40}" + "".join(f"{values[n]:>8,}" for values in columns.values()))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:  # Ctrl+C in a --live run
        print("\nStopped. The manifest knows what is done: run the same command again, and it goes on.")
