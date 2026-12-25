"""Every figure keeps its source and its date, and doubt stays visible.

Readers turn papers into findings; a synthesis writes the board report.
  - Each finding carries its source, exact words and dates throughout.
  - Code writes source and dates next to every figure in the report.

Run:
  python -m provenance.board_report          scripted replies, no key
  python -m provenance.board_report --live   real Claude (key in .env)
"""

from __future__ import annotations

from dataclasses import asdict

from backend.papers import Paper
from context.case_facts import quiet
from provenance.compare import PARTS, origins, part_of
from provenance.read_paper import Finding, read_paper
from provenance.synthesis import write_entries

# Names for the types below, from the inside out.
# Several findings, in a list.
Findings = list[Finding]

# Each question -> its findings: {"loan_cost": [finding, finding]}
FindingsByQuestion = dict[str, Findings]


def cite(f: Finding) -> str:
    """One figure, and where it comes from."""
    return (f"{f.value:g}% {f.source}, {f.published}" + (f", data of {f.measured}" if f.measured else "")
            + (f", repeats {f.repeats}" if f.repeats else ""))


class BoardReport:
    """Some questions and many papers, from the first paper to the report."""

    def __init__(self, client, questions: dict[str, str], log=quiet):
        self.client, self.questions, self.log = client, questions, log
        self.found: FindingsByQuestion = {question: [] for question in questions}
        self.not_read: dict[str, str] = {}  # paper -> why
        self.entries: dict[str, dict] = {}  # question -> what the model has written about it

    def read(self, papers: list[Paper]) -> None:
        for paper in papers:
            findings, why_not = read_paper(self.client, paper, self.questions, 1 + len(self.as_data()), self.log)
            if why_not:
                self.not_read[paper.name] = why_not
                self.log(f"[3] {paper.name}: NOT READ, the report says why")
            for f in findings:
                self.found[f.question].append(f)
        for question, findings in self.found.items():
            counted = f" ({len(findings)} figures, {len(origins(findings))} sources)" if findings else ""
            self.log(f"[4] {question}: {part_of(findings)}{counted}")

    def write(self) -> None:
        self.entries = write_entries(self.client, self.questions, self.found, self.not_read, self.log)

    #   Good practice: write each figure's source and date in code from the structured findings, not the model's draft; give people cited text and programs data rows.

    #   Bad practice: copying citations from the model's draft: a source or a date can be dropped or mixed up, and the reader can't tell where a figure came from.

    # as_text(): writes the report as lines of text, part by part.
    #   def as_text(self)  a function whose only input is the object
    #   -> list[str]       returns the lines; they are complete without the
    #                      model's words too: every figure, conflict and gap
    def as_text(self) -> list[str]:
        # Step 7:

        # We start with an empty list of lines.
        lines = []

        # We go through the parts of the report in PARTS' order, each with what it means.
        #   PARTS.items()             pairs: a part's name and what it means
        #   for part, meaning in ...  takes each pair apart into two names
        for part, meaning in PARTS.items():
            # We start an empty list, here, for the questions of this part.
            here = []

            # We go through each question with its findings.
            #   self.found.items()         pairs: a question, its findings
            #   for question, findings in  takes each pair apart
            for question, findings in self.found.items():
                # part_of(findings) decides the question's part from its findings again, not from the model's draft; if it is this part, we add the question's key to here.
                if part_of(findings) == part:
                    here.append(question)

            # If the part has questions, we add its heading in capitals, with what it means.
            #   part.replace('_', ' ')  each _ becomes a space
            #   .upper()                then capitals: "WELL ESTABLISHED"
            #   [f"...: {meaning}"]     a list with that one line
            #   lines += ...            adds it at the end of lines
            if here:
                lines += [f"{part.replace('_', ' ').upper()}: {meaning}"]

            # We go through each question of this part.
            for question in here:
                # The model's entry for the question, or {} when no entry passed the check (get() with a default).
                entry = self.entries.get(question, {})

                # We add the entry's text, or the question itself when there is none.
                #   entry.get('text')       the model's text, or None
                #   or self.questions[...]  then the question's own text
                #   [f"..."]                one line, two spaces in front
                #   lines += ...            adds it at the end of lines
                lines += [f"  {entry.get('text') or self.questions[question]}"]

                # One line per figure: cite(f) writes it with its source, date, data month and whom it repeats, from the Finding itself.
                #   for f in self.found[...]  the question's findings
                #   cite(f)                   "2.4% State Bulletin 7, ..."
                #   [f"..." for ...]          a line each, moved in 4 spaces
                lines += [f"    {cite(f)}" for f in self.found[question]]

                # If the entry says why the figures differ, we add that line too; without a reason, we add nothing.
                #   entry.get(...)  the value under "why_they_differ",
                #                   or None when the entry has none
                #   [f"..."]        a list with that one line
                #   lines += ...    adds it at the end of lines
                if entry.get("why_they_differ"):
                    lines += [f"    Why they differ: {entry['why_they_differ']}"]

        # We return the lines; every paper that could not be read is named at the end, with why.
        #   self.not_read.items()  pairs: a paper's name, why it wasn't read
        #   for paper, why in ...  takes each pair apart into two names
        #   f"NOT READ: ..."       one line for each such paper
        #   lines + [...]          the report's lines, then these
        return lines + [f"NOT READ: {paper}: {why}" for paper, why in self.not_read.items()]

    def as_data(self) -> list[dict]:
        """One row for each figure, for other programs."""
        return [{"part": part_of(findings), **asdict(f)} for findings in self.found.values() for f in findings]

    def where_from(self, figure: float) -> list[Finding]:
        return [f for findings in self.found.values() for f in findings if f.value == figure]


def main() -> None:
    import textwrap

    from backend.papers import PAPERS, names_with
    from backend.planning import planning_table
    from claude_env import LIVE, get_client
    from demo.board_day import QUESTIONS, SCRIPT, set_up
    from explain import explained
    from provenance.old_synthesis import old_report

    say = explained({
        1: "Only a claim and a number go on. Which paper has it gets lost right here.",
        2: "Claude copies the sentence. Code adds the paper's name, link and date.",
        3: "A quote has to stand in its paper word for word, and the figure in the quote.",
        4: "Code compares the figures of each question: same time or not, and who repeats whom.",
        5: "Conflicts and gaps are required parts. They can be empty, but not left out.",
        6: "A shape can't tell what is true. Code compares each text with the figures of its findings.",
        7: "Code writes source and dates next to every figure, so none of them gets lost.",
    })

    def show(line: str) -> None:
        indent = " " * (len(line) - len(line.lstrip()) + 2)
        say(textwrap.fill(line, 58, subsequent_indent=indent, break_on_hyphens=False, break_long_words=False))

    print("The board of Reedmoor Bank decides about its savings rate.\nIt wants a report about the market. There are seven papers.")
    if not LIVE:
        set_up()
        print("\nBEFORE: a claim and a number from each paper")
        old = old_report(get_client(SCRIPT), PAPERS, QUESTIONS, say)
        show(f"report: {old['text']}")
        for made_up in sorted({f["value"] for f in old["figures"] if not names_with(f["value"])}):
            print(f"Papers that say {made_up:g}%: none")
        print("Another team loads the figures into its planning table:")
        print("\n".join(f"  {line}" for line in planning_table(old["figures"])))
        print("Wrong: nobody has measured 2.9%, 31% and 58% are from two\ndifferent years, and credit unions are not mentioned.")

    set_up()
    print("\nAFTER: the same papers")
    board = BoardReport(get_client(SCRIPT), QUESTIONS, show)
    board.read(PAPERS)
    board.write()
    show("[7] the report")
    for line in board.as_text():
        show(line)
    print("The same planning table with the new data:")
    print("\n".join(f"  {line}" for line in planning_table(board.as_data())))
    contested = [f for findings in board.found.values() if part_of(findings) == "contested" for f in findings]
    for f in sorted(contested, key=lambda f: f.value)[:1]:
        print(f"The board asks for the source of {f.value:g}%.")
        for same in board.where_from(f.value):
            show(f"  {same.number}, {same.source}, {same.published}: \"{same.quote}\"")
            print(f"  {same.url}")


if __name__ == "__main__":
    main()
