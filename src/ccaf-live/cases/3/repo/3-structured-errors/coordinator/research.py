"""
Errors the coordinator can act on: no silent gap in the report.

A failed search comes back as a structured error, not an empty list.
  - The coordinator decides what to do; code holds the limits.
  - The report names every gap and its reason.

Run:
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

    # recover(): carries out the coordinator's decision after an error.
    #   def recover(...)  makes a method with this name; run_call()
    #                     above runs it for each handle_subagent_error call
    #   self              the Research object: the report and its sections
    #   args: dict        input: the decision, {"subagent_id": ...}
    #   -> dict           returns the tool's result, {"isError": False, ...}
    def recover(self, args: dict) -> dict:
        # The try block reads the decision; read_decision() raises ValueError when it can't be carried out.
        try:
            # read_decision() gives the section, the action, and for a new search its source and years.
            #   section, action, ... =  fills four names, one per value
            #   args                    the decision as the model wrote it
            #   self.sections           every section of the report, by name
            section, action, source, years = read_decision(args, self.sections)

        # A decision that can't be carried out comes here, with the reason in problem.
        except ValueError as problem:
            # We log the section and the action, marked NOT DONE.
            #   args.get('subagent_id')      the section: "inspections"
            #   args.get('recovery_action')  the action it asked for
            self.log(f"[6] {args.get('subagent_id')}: {args.get('recovery_action')}, NOT DONE")

            # We log the reason on the next line.
            self.log(f"[6]   {problem}")

            # The coordinator gets an error (isError) that says why, so it can choose another way.
            return {"isError": True, "failure_description": f"Not done: {problem}"}

        #   Good practice: let the model choose the recovery through a tool with a fixed set of actions (retry narrower, another source, go on with partial, escalate), and carry it out in code.

        #   Bad practice: hard-coding "retry three times" for every error: a narrower request or another source would have worked, and an expired key is retried for nothing.

        # Step 5:

        # If there is a new search (source is not ""), what names its source and years, for the log: "register 2023-2024".
        if source:
            what = f"{source} {spans(years)}"
        else:
            # If not, what names the years the section goes on without: "without 2022".
            what = f"without {spans(section.missing)}"

        # We log the section, the action and what.
        self.log(f"[5] {section.name}: {action}, {what}")

        # A changed search, fewer years or another source, runs in a new subagent: Research.work(section, task).
        #   self.work(section, f"...")  runs a new subagent
        #   SECTIONS[section.name]      what the section is about
        #   {source}, {spans(years)}    "register, 2023-2024"
        if source:
            return self.work(section, f"Section {section.name}: {SECTIONS[section.name]}. Search the {source}, {spans(years)}.")

        # proceed_with_partial or escalate is kept as section.decision, so the section is no longer open and its notes name it.
        section.decision = action

        # The coordinator gets a success with the years still missing (section.missing) and a note that the report will name them.
        return {"isError": False, "still_missing": section.missing, "note": "The report will name these years."}

    def work(self, section: Section, task: str) -> dict:
        """Run one subagent for a section. Whatever happens, the section keeps it."""
        done = run_subagent(self.client, section.name, task, self.log)
        section.take(done)
        return {**done.as_result(), "still_missing": section.missing}

    def write(self) -> dict[str, list[str]]:
        """Synthesis writes a text for each section. Code puts its notes under it."""
        sections = self.sections.values()
        given = {}
        # For each section, what synthesis gets: its findings, one line per document, the years not reached and the errors.
        for s in sections:
            given[s.name] = {
                "about": SECTIONS[s.name],
                "findings": s.findings,
                "documents": [f"{d['id']}, {d['published']}: {d['title']}" for d in s.documents],
                "years_not_reached": s.missing,
                "decision": s.decision,
                "subagent_errors": [search.error for search in s.searches if search.error],
            }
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
