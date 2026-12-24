"""
D5.6 · Every figure keeps its source and its date, and doubt stays visible
Domain 5 · Context Management & Reliability (15%)

WHAT THE EXAM TESTS
  - Subagents return each claim with its source: address, name, the
    exact words and the date. A summary loses this link.
  - When credible sources disagree, the report keeps both figures with
    their sources, and says how each one was measured.
  - The date of publication or of the data is a field of its own. So
    two years of one figure don't look like a contradiction.
  - The report has separate parts for what is well established, what
    is contested, and what nobody could find out.

KEY IDEAS
  - What the first step drops, no later step can bring back. So the
    source stays with its claim from the first step to the last.
  - Distractor: "put a list of all sources at the end". Wrong: it shows
    what was read, not which figure comes from where.
  - Distractor: "write the average of the two figures". Wrong: no
    source has measured this number.
  - Distractor: "take the newest figure". Wrong: nobody learns that
    another credible source says something else.
  - Distractor: "tell the last agent to name its sources". Wrong: it
    can't name what it never got.

RUN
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


def cite(f: Finding) -> str:
    """One figure, and where it comes from."""
    return (f"{f.value:g}% {f.source}, {f.published}" + (f", data of {f.measured}" if f.measured else "")
            + (f", repeats {f.repeats}" if f.repeats else ""))


class BoardReport:
    """Some questions and many papers, from the first paper to the report."""

    def __init__(self, client, questions: dict[str, str], log=quiet):
        self.client, self.questions, self.log = client, questions, log
        self.found: dict[str, list[Finding]] = {question: [] for question in questions}
        self.not_read: dict[str, str] = {}  # paper -> why
        self.entries: dict[str, dict] = {}  # question -> what Claude has written about it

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

    def as_text(self) -> list[str]:
        """The report. It is complete without Claude's words too: every figure, every conflict and every gap is there."""
        # Step 7: Code writes source and dates next to every figure, from the same records that came from the readers.
        # The same records go on as data. So people and programs can look up each figure.
        lines = []
        for part, meaning in PARTS.items():
            here = [question for question, findings in self.found.items() if part_of(findings) == part]
            lines += [f"{part.replace('_', ' ').upper()}: {meaning}"] if here else []
            for question in here:
                entry = self.entries.get(question, {})
                lines += [f"  {entry.get('text') or self.questions[question]}"]
                lines += [f"    {cite(f)}" for f in self.found[question]]
                lines += [f"    Why they differ: {entry['why_they_differ']}"] if entry.get("why_they_differ") else []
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
