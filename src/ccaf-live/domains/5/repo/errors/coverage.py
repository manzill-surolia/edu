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

# Names for the types below, from the inside out.
# One answered call: did it find something, and what: (True, "3 found")
Answer = tuple[bool, str]

# Each call -> its answer: {"search_rates savings account": (True, "3 found")}
Answers = dict[str, Answer]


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
    answers: Answers = field(default_factory=dict)  # call -> did it find something, and what in a few words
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


#   Good practice: add coverage notes (what was answered, what has gaps) to a report in code, so a missing area never depends on the model remembering to say so.

#   Bad practice: letting the model write the whole report from its findings: an area with no findings can simply be left out, and the report looks complete.

# write_report(): builds the report, one section for each area.
#   def write_report(...)  makes a function with this name
#   client                 the connection to the model
#   areas: list[Area]      input: the areas of the question, as Area objects
#   log=quiet              where the log goes; quiet writes it nowhere
#   -> list[dict]          returns the sections, one dict for each area
def write_report(client, areas: list[Area], log=quiet) -> list[dict]:
    # Step 7:

    # We start an empty list for the areas that have findings.
    found = []

    # We go through all the areas, in their order.
    for area in areas:
        # If the area has any findings, we add it to found with append(); an area without findings is left out here.
        if area.findings:
            found.append(area)

    # The shape that the model's answer must have: one text field for each area with findings.
    #   {area.name: TEXT for ...}  a dict: {"savings": TEXT, "loans": TEXT}
    #   TEXT                       says that a field holds a text
    #   **{...}                    passes each key as a named argument
    #   shape(...)                 an object with exactly these fields
    wanted = shape(**{area.name: TEXT for area in found})

    # If no area has findings, the model has nothing to write about: we make no call, and texts is None.
    if not found:
        texts = None
    else:
        # We start an empty list for the message: it gets one dict for every area.
        message = []

        # We go through every area, also those without findings, so the model sees the gaps of all of them.
        for area in areas:
            # append() adds the area's result with its gaps: a new dict from the two.
            #   area.as_result()         status, findings, calls, errors
            #   | {"gaps": area.gaps()}  a | b: a new dict, gaps added
            message.append(area.as_result() | {"gaps": area.gaps()})

        # json.dumps() writes the list as JSON text, the message the model reads.
        message_text = json.dumps(message)

        # One call to the model, ask_in_shape(), writes a text for each area with findings, in the shape wanted made above, by the SYNTHESIS instructions.
        texts = ask_in_shape(client, SYNTHESIS, message_text, wanted)

    # We log how many areas there are and how many have findings.
    log(f"[7] the report: {len(areas)} areas, {len(found)} with findings")

    # Code adds the coverage annotations to every area: its status, the calls that answered and its gaps; an area nobody could answer still gets its section.
    sections = []

    # We go through every area, also those without findings.
    for area in areas:
        # The section's text: the model's text for the area, or else the area's own findings.
        #   (texts or {})     texts, or an empty dict without an answer
        #   .get(area.name)   the model's text for this area, or None
        #   or " ".join(...)  else the findings, a space between them
        #   one_line(...)     takes out the line breaks and double spaces
        text = one_line((texts or {}).get(area.name) or " ".join(area.findings))

        # A short for loop: each call that answered, written as "call: what".
        #   area.answers.items()  pairs: a call, and (True, "3 found")
        #   for call, (_, what)   takes a pair apart; "_" is not used
        #   f"{call}: {what}"     "search_rates savings account: 3 found"
        asked = [f"{call}: {what}" for call, (_, what) in area.answers.items()]

        # append() adds the area's section, a dict, at the end of the list.
        #   "area": area.name      the area's name: "loans"
        #   "status": area.status  "answered", "partial", "failed", ...
        #   "text": text           the text made above
        #   "asked": asked         the calls that answered
        #   "gaps": area.gaps()    the calls that got no answer, and why
        sections.append({"area": area.name, "status": area.status, "text": text, "asked": asked, "gaps": area.gaps()})

    # We return the sections, one per area.
    return sections
