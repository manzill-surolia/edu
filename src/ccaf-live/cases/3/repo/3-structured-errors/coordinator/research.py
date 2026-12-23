"""
C3.3 · Errors the coordinator can act on: no silent gap in the report
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - A search that failed and a search that found nothing are different.
    The first is an error, the second a success with an empty list.
  - A subagent hands over a structured error: the kind of failure, what
    it tried, partial results and what else could be tried.
  - The coordinator chooses with that: a narrower search, another
    source, or go on and name the gap. A bare "unavailable" or an empty
    list leaves it nothing to choose from.
  - Try again only where it can help. A timeout may pass, an expired
    key doesn't: that is what is_retryable says.
  - The report says which parts are well supported and which have gaps,
    and why.

KEY IDEAS
  - The reason is known only where the failure happens. Name it there,
    and pass it on with the documents that did arrive.
  - Distractor: "let the subagent retry, and say only 'timed out' when
    that fails too". Half right: the second try is good. The two bare
    words hide the query, the documents and the other source.
  - Distractor: "write the timeout to a log, and return the empty list
    so the report can go on". Wrong: the coordinator reads no log.
  - Distractor: "stop the whole run after a timeout". Wrong: that
    throws away what the other subagents found.

RUN
  python -m coordinator.research          scripted replies, no key
  python -m coordinator.research --live   real Claude (key in .env)
"""

from __future__ import annotations

import json

from backend.sources import SECTIONS, SOURCES, YEARS
from claude_env import MODEL
from coordinator.gaps import Section, notes, why
from coordinator.recovery import HANDLE_TOOL, read_decision
from subagents.runner import run_subagent, system_prompt
from subagents.search import quiet, spans

MAX_ROUNDS = 12  # safety net only
AGENT_TOOL = {  # Claude Code and the Agent SDK have it built in, without `section`: that field is ours
    "name": "Agent",
    "description": "Start a document-analysis subagent for one section. It sees only the prompt you write here. Start the "
                   "subagents of all sections in one reply.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "subagent_type": {"type": "string", "enum": ["document-analysis"]},
            "prompt": {"type": "string", "description": "The whole task: the section, one source and the years"},
            "section": {"type": "string", "enum": list(SECTIONS)}},
        "required": ["subagent_type", "prompt", "section"], "additionalProperties": False},
}


def many(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


class Research:
    """One report. The sections hold everything that happened, so the gaps in the report don't depend on Claude's words."""

    def __init__(self, client, question: str, log=quiet):
        self.client, self.question, self.log = client, question, log
        self.sections = {name: Section(name) for name in SECTIONS}

    def coordinate(self) -> None:
        """The coordinator's loop: it starts the subagents, reads what they hand over, and decides after an error."""
        def listed(items: dict[str, str]) -> str:
            return "\n".join(f"- {name}: {about}" for name, about in items.items())

        messages = [{"role": "user", "content": (
            f"{self.question}\n\nThe report has these sections. Each one needs the years {spans(YEARS)}:\n{listed(SECTIONS)}"
            f"\n\nThe sources:\n{listed(SOURCES)}")}]
        reminded = False
        for _ in range(MAX_ROUNDS):
            response = self.client.messages.create(model=MODEL, max_tokens=16000, system=system_prompt("research-coordinator"),
                                                   tools=[AGENT_TOOL, HANDLE_TOOL], messages=messages)
            if response.content:
                messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "tool_use":
                results = [self.run_call(block) for block in response.content if block.type == "tool_use"]
                messages.append({"role": "user", "content": results})
                continue
            undecided = [s.name for s in self.sections.values() if s.open]
            if response.stop_reason != "end_turn" or reminded or not undecided:
                return  # what is still missing now goes into the report as a gap
            reminded = True
            messages.append({"role": "user", "content": f"Not finished: {', '.join(undecided)}. Start the subagent if there is "
                                                        "none yet. Else decide with handle_subagent_error."})

    def run_call(self, block) -> dict:
        """One tool call of the coordinator, and its tool_result."""
        args = block.input if isinstance(block.input, dict) else {}
        run = {"Agent": self.start, "handle_subagent_error": self.recover}.get(block.name)
        result = run(args) if run else {"isError": True, "failure_description": f"no tool called {block.name}"}
        return {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result), "is_error": result["isError"]}

    def start(self, args: dict) -> dict:
        section, prompt = self.sections.get(str(args.get("section"))), args.get("prompt")
        if section is None or not isinstance(prompt, str) or not prompt.strip():
            return {"isError": True, "failure_description": f"Agent needs a prompt and a section: {', '.join(self.sections)}"}
        if section.searches:
            return {"isError": True, "failure_description": f"{section.name} has a hand-over already. Use handle_subagent_error"}
        return self.work(section, prompt)

    def recover(self, args: dict) -> dict:
        try:
            section, action, source, years = read_decision(args, self.sections)
        except ValueError as problem:
            self.log(f"[6] {args.get('subagent_id')}: {args.get('recovery_action')}, NOT DONE")
            self.log(f"[6]   {problem}")
            return {"isError": True, "failure_description": f"Not done: {problem}"}
        # Step 5: The coordinator has read the error and decides. Code carries it out: a new subagent for a changed
        # search, or a note that the gap stays. A section with a gap is finished only when there is a decision.
        what = f"{source} {spans(years)}" if source else f"without {spans(section.missing)}"
        self.log(f"[5] {section.name}: {action}, {what}")
        if source:
            return self.work(section, f"Section {section.name}: {SECTIONS[section.name]}. Search the {source}, {spans(years)}.")
        section.decision = action
        return {"isError": False, "still_missing": section.missing, "note": "The report will name these years."}

    def work(self, section: Section, task: str) -> dict:
        """Run one subagent for a section. Whatever happens, the section keeps it."""
        done = run_subagent(self.client, section.name, task, self.log)
        section.take(done)
        return {**done.as_result(), "still_missing": section.missing}

    def write(self) -> dict[str, list[str]]:
        """Synthesis writes a text for each section. Code puts its notes under it."""
        sections = self.sections.values()
        given = {s.name: {"about": SECTIONS[s.name], "findings": s.findings,
                          "documents": [f"{d['id']}, {d['published']}: {d['title']}" for d in s.documents],
                          "years_not_reached": s.missing, "decision": s.decision,
                          "subagent_errors": [search.error for search in s.searches if search.error]} for s in sections}
        self.log(f"[7] the report: {many(sum(len(s.documents) for s in sections), 'document')} "
                 f"read, {many(sum(bool(s.missing) for s in sections), 'section')} with a gap")
        texts = {name: {"type": "string", "description": "2-4 sentences"} for name in given}
        response = self.client.messages.create(
            model=MODEL, max_tokens=16000, system=system_prompt("synthesis"),
            messages=[{"role": "user", "content": f"{self.question}\n\n{json.dumps(given, indent=1)}"}],
            output_config={"format": {"type": "json_schema", "schema": {
                "type": "object", "properties": texts, "required": list(texts), "additionalProperties": False}}})
        written, report = read_texts(response), {}
        for name, section in self.sections.items():
            text = str(written.get(name) or "(synthesis wrote no text)")
            report[name] = [text, *notes(section, text)]
        return report


def read_texts(response) -> dict:
    """Synthesis's text for each section. {} when it was cut off or refused: the notes under the report are still true."""
    parts = [b.text for b in response.content if b.type == "text"] if response.stop_reason == "end_turn" else []
    try:
        texts = json.loads(parts[-1]) if parts else {}  # the JSON is in the last text block
    except ValueError:
        return {}
    return texts if isinstance(texts, dict) else {}


def main() -> None:
    import textwrap

    from claude_env import LIVE, get_client
    from coordinator import before
    from demo.scripted_claude import LATER, QUESTION, SCRIPT
    from explain import explained

    say = explained({
        1: "The failure is caught and thrown away. What is left looks like: nothing was published.",
        2: "The search names its failure, keeps what has arrived, and says which years are missing.",
        3: "Code writes the error into the hand-over, so a subagent can't forget to mention it.",
        4: "The source answered all years. No documents is a true result here, not an error.",
        5: "The coordinator decides: fewer years, another source, go on with a gap, or a person.",
        6: "Code refuses a search that can't help, such as a second one with an expired key.",
        7: "Under each section, code writes what was read, and each gap with its reason.",
        8: "Somebody finds a document later. The records say why it is not in the report.",
    })

    def show(text: str, first: str = "") -> None:
        """Print each line of a text, wrapped for a narrow terminal."""
        for line in text.splitlines():
            deeper = " " * (len(line) - len(line.lstrip()) + 4)
            say(textwrap.fill(line, 60, initial_indent=first, subsequent_indent=first + deeper, break_on_hyphens=False))

    client, old = get_client(SCRIPT), {}
    show(QUESTION)
    if not LIVE:  # the problem first: the team before the fix, on scripted replies
        print("\nBEFORE: a failed search comes back as an empty success")
        old, report = before.run(client, QUESTION, show)
        show(f"report: {report}", "    ")
        print("\nAFTER: a failed search comes back as an error with fields")

    research = Research(client, QUESTION, show)
    research.coordinate()
    for name, lines in research.write().items():
        print(f"{name}:")
        show("\n".join(lines), "  ")

    section, year, found = LATER
    show(f"[8] {found} is found later ({section}, {year}). Why was it missed?")
    if old:
        show(f"[8]   before: {old[section]['status']}, {len(old[section]['documents'])} documents")
    show(f"[8]   after: {why(research.sections[section], year)}")


if __name__ == "__main__":
    main()
