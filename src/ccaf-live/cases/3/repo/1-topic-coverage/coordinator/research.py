"""
C3.1 · Map the whole topic before you split it: no domain goes missing
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - The coordinator decides how a topic is split. A domain that is in no
    subtask is in no result, even if every subagent does its job.
  - A good split covers the whole topic, and each subagent has a part
    that no other subagent has.
  - When a report misses whole areas, read the coordinator's list of
    subtasks first, then the subagents.
  - Several Task calls in one reply start the subagents side by side.
    (Today the tool is named Agent; Task still works as an alias.)
  - The coordinator checks coverage before it reports, and the report
    says what is missing.

KEY IDEAS
  - First the map, then the split: name the topic's domains, then give
    each one a subagent. Code can check a map. It can't check a thought.
  - Distractor: "ask for at least five subagents". Wrong on its own:
    five narrow subtasks leave the same domains out.
  - Distractor: "give the whole topic to every subagent". Wrong: they
    repeat each other, and still nobody owns the missing domain.
  - Distractor: "let the last step fill the holes". Wrong: it has only
    what was found, so it would write from memory.

RUN
  python -m coordinator.research          scripted replies, no key
  python -m coordinator.research --live   real Claude (key in .env)
"""

from __future__ import annotations

import json

from claude_env import LIVE, MODEL
from coordinator.coverage import note
from coordinator.topic_map import ANGLES, THINK, TopicMap, check_calls, read_map, think_tool, usable
from prompts import files
from subagents.runner import Result, run_subagent
from subagents.tools import string, tool

MAX_ROUNDS = 12  # safety net only


def quiet(line: str) -> None:
    """The default log: say nothing."""


def listed(problems: list[str]) -> str:
    return "\n".join(f"- {problem}" for problem in problems)


def agent_tool(team: dict) -> dict:
    """The Agent tool, written out for the Messages API. The Agent SDK and Claude Code have it built in, without `domain`:
    that field is ours, so that code can tell which domain a call is for."""
    who = "\n".join(f"- {d.name}: {d.description}" for d in team.values())
    return tool("Agent",
                "Start a search subagent. It sees only the prompt you write here and sends back its findings. Start "
                f"independent subagents in the same reply. The team:\n{who}",
                subagent_type={"type": "string", "enum": list(team)},
                domain=string("The part of the topic it covers. If you made a map: the domain's name there"),
                description=string("3-5 words, for the log"),
                prompt=string("The whole task. It is all that the subagent sees"))


class Research:
    """One topic. `mapped=False` is the coordinator before the fix: no map, and its Agent calls run as they come."""

    def __init__(self, client, topic: str, *, mapped: bool = True, side_by_side: bool = LIVE, log=quiet):
        self.client, self.topic, self.mapped, self.side_by_side, self.log = client, topic, mapped, side_by_side, log
        self.team = files.team() if mapped else {files.GENERAL: files.agent(files.GENERAL)}
        self.map = TopicMap()  # the accepted map
        self.maps_handed_in = 0
        self.results: dict[str, Result] = {}  # domain -> what its subagent brought back
        self.report = ""

    def first_request(self) -> dict:
        """The system prompt, the tools and the first message. They stay the same for the whole conversation."""
        if not self.mapped:
            return {"system": files.prompt("coordinator_before"), "tools": [agent_tool(self.team)],
                    "messages": [{"role": "user", "content": f"Research topic: {self.topic}"}]}
        # Step 1: Ask for the whole topic. The system prompt says: map first. The request lists the angles to go
        # through, so Claude doesn't stop at the first domains that come to mind.
        angles = "\n".join(f"- {name}: {about}" for name, about in ANGLES.items())
        request = files.prompt("decomposition_template").replace("{topic}", self.topic).replace("{angles}", angles)
        self.log(f"[1] the request names {len(ANGLES)} angles and asks for a map first")
        return {"system": files.agent(files.COORDINATOR).prompt,
                "tools": [think_tool(list(self.team)), agent_tool(self.team)],
                "messages": [{"role": "user", "content": request}]}

    def run(self) -> str:
        """The coordinator's loop. Returns the report; after the fix it ends with the coverage note."""
        request = self.first_request()
        messages = request["messages"]
        for _ in range(MAX_ROUNDS):
            response = self.client.messages.create(model=MODEL, max_tokens=16000, **request)
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason != "tool_use":
                break
            blocks = [b for b in response.content if b.type == "tool_use"]
            messages.append({"role": "user", "content": self.run_calls(blocks)})

        words = "".join(b.text for b in response.content if b.type == "text").strip()
        why = {"end_turn": "the reply was empty", "tool_use": "round limit"}.get(response.stop_reason, response.stop_reason)
        self.report = words if words and response.stop_reason == "end_turn" else f"[no report: {why}]"
        return f"{self.report}\n\n{note(self.map, self.results, self.report)}" if self.mapped else self.report

    def run_calls(self, blocks: list) -> list[dict]:
        """All tool calls of one reply. Each gets one result with its id, and all results go back in one message."""
        answers = {}  # call id -> the text for Claude, and whether it is an error
        for block in blocks:
            if block.name == THINK and self.mapped:
                answers[block.id] = self.take_map(block.input)
            elif block.name != "Agent":
                answers[block.id] = f"no tool called {block.name}", True
        answers |= self.start([b for b in blocks if b.name == "Agent"])
        return [{"type": "tool_result", "tool_use_id": b.id, "content": answers[b.id][0], "is_error": answers[b.id][1]}
                for b in blocks]

    def take_map(self, args: dict) -> tuple[str, bool]:
        new, problems = read_map(args, list(self.team), self.map)
        self.maps_handed_in += 1
        self.log(f"[2] map {self.maps_handed_in}, {len(new.domains)} domains: {'NOT ACCEPTED' if problems else 'accepted'}")
        for problem in problems:
            self.log(f"[2]   {problem}")
        if problems:
            return f"Map not accepted, so nothing starts.\n{listed(problems)}\nHand in the whole map again.", True
        self.map = new
        for name, entry in new.domains.items():
            self.log(f"[2]   {entry['angle']}: {name}")
        return "Map accepted. Start one subagent for each domain, all in one reply.", False

    def start(self, calls: list) -> dict[str, tuple[str, bool]]:
        """The Agent calls of one reply: check them, then run them."""
        team = list(self.team)
        if not self.mapped:  # before the fix nobody compares the calls with the topic
            broken = "A call needs a domain, a prompt and a subagent of the team.", True
            return self.research([c for c in calls if usable(c, team)]) | {c.id: broken for c in calls if not usable(c, team)}
        if calls:
            done = {domain for domain, result in self.results.items() if result.findings}
            problems = check_calls(calls, self.map, team, done, set(self.results))
            self.log(f"[3] {len(calls)} Agent calls in one reply: {'HELD BACK' if problems else 'one for each domain, go'}")
            for problem in problems:
                self.log(f"[3]   {problem}")
            if problems:
                held = f"Not started.\n{listed(problems)}\nCorrect this and send all the calls again.", True
                return {call.id: held for call in calls}
            general = [call.input["domain"] for call in calls if call.input["subagent_type"] == files.GENERAL]
            self.log(f"[4] {len(calls)} subagents, each with one message: its own prompt")
            self.log(f"[4]   {files.GENERAL} takes: {', '.join(general) or 'nothing'}")
        return self.research(calls)

    def research(self, calls: list) -> dict[str, tuple[str, bool]]:
        """Run one subagent per call. Returns call id -> the text for the coordinator, and whether it is an error."""
        answers = {}
        for call, result in zip(calls, self.run_all(calls)):
            # Step 5: Keep each result under its domain, so every part of the topic can be traced. A subagent
            # that stopped early is an error, and one that found nothing says so: both leave a gap to name.
            domain = self.map.find(call.input["domain"]) or call.input["domain"]
            self.results[domain] = result
            self.log(f"[5] {domain}: {result.stopped or ' '.join(result.sources) or 'nothing found'}")
            back = {"domain": domain, "findings": result.findings or "searched, nothing found"}
            if result.stopped:
                back = {"domain": domain, "error": f"no result: {result.stopped}. You can start it again"}
            answers[call.id] = json.dumps(back, ensure_ascii=False), bool(result.stopped)
        return answers

    def run_all(self, calls: list) -> list[Result]:
        """Every call of the reply. With --live side by side; the browser has no threads, so there it is one by one."""
        def work(call) -> Result:
            return run_subagent(self.client, self.team[call.input["subagent_type"]], call.input["prompt"])

        if not self.side_by_side:
            return [work(call) for call in calls]
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=8) as pool:
            return list(pool.map(work, calls))


def main() -> None:
    import textwrap

    from claude_env import get_client
    from coordinator.coverage import by_label
    from demo.scripted_claude import SCRIPT, TOPIC
    from explain import explained

    say = explained({
        1: "The request asks for a map of the whole topic, from several sides, before anybody starts.",
        2: "Code checks the map: every angle has an answer, and no subject is in two domains.",
        3: "Code compares the calls with the map. If a domain is forgotten, none of them starts.",
        4: "A subagent sees only its own prompt. It can't know which domain was given to nobody.",
        5: "Each result is kept under its domain. A finding needs a source the subagent opened.",
        6: "Code writes the coverage under the report: what is in it, what is not, and why.",
        7: "Labels Claude never saw show what the report used. The real web has no such labels.",
    })

    def show(text: str, first: str = "", rest: str = "    ") -> None:
        """Print each line of a text, wrapped for a narrow terminal."""
        for line in text.splitlines():
            say(textwrap.fill(line, 60, initial_indent=first, subsequent_indent=rest, break_on_hyphens=False))

    client = get_client(SCRIPT)
    show(f"topic: {TOPIC}\n\n")
    reports = {}
    if not LIVE:  # the problem first: the coordinator before the fix, on scripted replies
        before = Research(client, TOPIC, mapped=False)
        before.run()
        print("BEFORE: the coordinator splits the topic, nobody checks it")
        print("  its subtasks, and the sources each subagent found:")
        seen: set[str] = set()
        for domain, result in before.results.items():
            old = " (not new)" if seen >= set(result.sources) else ""
            show(f"{domain}: {' '.join(result.sources)}{old}", "  ")
            seen |= set(result.sources)
        worked = [domain for domain, result in before.results.items() if result.findings]
        print(f"  {len(worked)} of {len(before.results)} subagents brought findings back")
        show(f"report: {before.report}", "  ")
        missing = [label for label, count in by_label(before.report).items() if not count]
        show(f"missing from it: {', '.join(missing)}", "  ")
        print("\nAFTER: a map of the topic first, checked by code")
        reports["before"] = before.report

    after = Research(client, TOPIC, log=show)
    show(f"[6] report: {after.run()}")
    reports["after"] = after.report

    counts = {when: by_label(report) for when, report in reports.items()}
    show("[7] sources in the report, by the library's own labels:")
    for label in counts["after"]:
        print(f"      {label:<27}" + ", ".join(f"{when} {count[label]}" for when, count in counts.items()))
    used = [f"{when} {sum(map(bool, count.values()))} of {len(count)}" for when, count in counts.items()]
    show(f"[7] domains covered: {', '.join(used)}")


if __name__ == "__main__":
    main()
