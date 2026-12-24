"""What each area of the question rests on, and what is missing.

Code keeps this record from the calls themselves.
  - So a subagent can't forget to mention an error.
  - And the report can't hide one: write_report() puts the gaps under
    every section, whatever Claude has written above them.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from agent.answers import TEXT, ask_in_shape, shape
from context.case_facts import quiet
from errors.error_form import one_line

SYNTHESIS = """You write a report for Reedmoor Bank, a small bank. The message has several areas, each with its status, the \
findings, the calls it rests on and the gaps. Write two short sentences for each area in the answer's shape, only from the \
findings of that area. If an area has gaps, say what your sentences rest on. Never cover a gap with figures of another area or \
of your own. The program adds the gaps below your text."""


def as_call(tool: str, args: dict) -> str:
    """One call in words: "read_document MS-26 chapter 2"."""
    words = {name: one_line(value) for name, value in args.items()}
    if "chapter" in words:
        words["chapter"] = "all chapters" if words["chapter"] == "all" else f"chapter {words['chapter']}"
    return " ".join([tool, *words.values()])


@dataclass
class Area:
    """One area of the question: what was asked for it, and what came back."""
    name: str
    question: str
    answers: dict[str, tuple[bool, str]] = field(default_factory=dict)  # call -> did it find something, and what in a few words
    errors: dict[str, dict] = field(default_factory=dict)  # call -> its error, as long as nobody has repaired it
    repaired: list[str] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)  # what the subagents wrote

    def answered(self, tool: str, args: dict, data) -> None:
        call = as_call(tool, args)
        many = f"{len(data)} found" if isinstance(data, list) else f"1 of {data['chapters_in_study']} chapters"
        self.answers[call] = (bool(data), many if data else "nothing there")
        for earlier, error in list(self.errors.items()):
            wrong_input = error["category"] == "validation" and error["attempted"]["tool"] == tool
            whole_study = error["category"] == "context_exceeded" and error["attempted"] == {"tool": tool, **args, "chapter": "all"}
            if earlier == call or wrong_input or whole_study:
                self.repair(earlier)

    def repair(self, earlier: str) -> None:
        """An error that was overcome is no gap. It stays on record, because many of them are a sign of trouble."""
        if earlier in self.errors:
            self.repaired.append(f"{earlier}: {self.errors.pop(earlier)['category']}")

    @property
    def status(self) -> str:
        """By the calls, not by anybody's words. An error is never "nothing found", and neither is an area without a call."""
        if self.errors or not self.answers:
            return "partial" if self.answers else "failed"
        return "answered" if any(found for found, _ in self.answers.values()) else "nothing found"

    def gaps(self) -> list[str]:
        gaps = [f"{call}: {error['raw_error']} ({error['category']}, asked {error['attempts']}x)"
                + (f", a person has it: {error['person']}" if "person" in error else "") for call, error in self.errors.items()]
        return gaps or ([] if self.answers else ["no source was asked"])

    def as_result(self) -> dict:
        """What the coordinator and the synthesis get: results and errors together."""
        return {"area": self.name, "status": self.status, "findings": self.findings,
                "answered": [f"{call}: {what}" for call, (_, what) in self.answers.items()],
                "errors": [*self.errors.values()], "repaired": self.repaired}


def write_report(client, areas: list[Area], log=quiet) -> list[dict]:
    """One section for each area of the question."""
    # Step 7: Structure synthesis output with coverage annotations.
    #
    #   A report that only says what was found can look complete when it isn't. The reader must see which findings are well-supported, and which topic areas have gaps due to unavailable sources.
    #
    #   Good practice: add coverage notes (what was answered, what has gaps) to a report in code, so a missing area never depends on Claude remembering to say so.
    #   Bad practice: letting Claude write the whole report from its findings: an area with no findings can simply be left out, and the report looks complete.
    #
    #   So Claude writes the text only for areas where something was found, and code adds the coverage annotations to every area itself, so no gap depends on Claude remembering to mention it: write_report(client, areas, log) builds the report.
    # Only the areas with findings get a text from Claude.
    found = [area for area in areas if area.findings]
    wanted = shape(**{area.name: TEXT for area in found})
    # ask_in_shape(client, SYNTHESIS, ..., wanted) asks Claude for one text per area with findings, and shows it every area's status and gaps.
    texts = ask_in_shape(client, SYNTHESIS, json.dumps([area.as_result() | {"gaps": area.gaps()} for area in areas]), wanted) if found else None
    log(f"[7] the report: {len(areas)} areas, {len(found)} with findings")
    # Code adds the coverage annotations to every area: its status, the calls that answered and its gaps; an area nobody could answer still gets its section.
    sections = []
    for area in areas:
        # Claude's text for the area, or else its findings, put on one line by one_line().
        text = one_line((texts or {}).get(area.name) or " ".join(area.findings))
        # area.answers holds each call that answered and what it said.
        asked = [f"{call}: {what}" for call, (_, what) in area.answers.items()]
        sections.append({"area": area.name, "status": area.status, "text": text, "asked": asked, "gaps": area.gaps()})
    return sections
