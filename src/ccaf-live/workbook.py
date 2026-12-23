"""What the CCAF workbooks say, for the two kinds of page that are built from them (build_live.py):

    cases/N     one project per case study of scenario N's sheet in ../ccaf/CCAF Cases.xlsx
    domains/N   one program per task statement of domain N; each names the case studies and questions of that
                task's sheet in ../ccaf/CCAF Tasks.xlsx that it covers

A page quotes the workbook (a case study's title and problem, the names a program covers), and the build checks every
quoted line against the sheet, so the code pages can't drift from the library pages made from the same sheets. The
sheets are read with the library's own parser (../ccaf/ccaf_parse.py).
"""
from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

CCAF = Path(__file__).resolve().parent.parent / "ccaf"
BOOKS = {"Scenario": "CCAF Cases.xlsx", "Task": "CCAF Tasks.xlsx"}
CASE = re.compile(r"^(?:MCQ\s+)?Case\s+Study\s*#?\s*(\d+)\s*[:\-\u2013\u2014.]?\s*(.*)$", re.I)


def clean(text: str) -> str:
    """A line as the reader sees it: no ** marks, single spaces."""
    return " ".join(text.replace("**", "").split())


@lru_cache(maxsize=None)
def _sheets(book: str) -> dict[str, list]:
    """{serial: blocks} for every sheet of a workbook the library publishes ("Scenario 1", "Task 1.1")."""
    sys.path.insert(0, str(CCAF))
    try:
        import openpyxl
        import ccaf_parse
    except ImportError as err:  # the root build installs openpyxl for the library; this builder needs it too
        raise SystemExit(f"error: cases/ and domains/ pages are checked against the workbooks: pip install openpyxl ({err})")
    out = {}
    for ws in openpyxl.load_workbook(CCAF / book).worksheets:
        meta = ccaf_parse.mine_meta(ccaf_parse.lead_lines(ws))
        if meta:
            out[meta["serial"]] = ccaf_parse.parse_sheet(ws)
    return out


def _lines(block) -> list[str]:
    rows = [" ".join(str(c) for c in row if c) for row in block.rows] if block.kind == "table" else block.lines
    return [clean(x) for x in rows if clean(x)]


def case_studies(scenario: int) -> list[dict]:
    """The case studies of a scenario's sheet, in order: {n, title, lines}. `lines` is every line of its section."""
    blocks = _sheets(BOOKS["Scenario"]).get(f"Scenario {scenario}", [])
    out: list[dict] = []
    for b in blocks:
        m = CASE.match(clean(b.lines[0])) if b.kind == "heading" else None
        if m:
            out.append({"n": int(m[1]), "title": m[2].strip(), "lines": []})
        elif out:
            out[-1]["lines"] += _lines(b)
    return out


def task_headings(task: str) -> list[str]:
    """Every heading of a task statement's sheet: its case studies, questions and steps, as the task page shows them."""
    blocks = _sheets(BOOKS["Task"]).get(f"Task {task}", [])
    return [clean(b.lines[0]) for b in blocks if b.kind == "heading"]


def quoted(text: str, lines: list[str]) -> bool:
    """Is this text in the sheet, word for word? It may be a whole line or a run of words inside one."""
    want = clean(text)
    return bool(want) and any(want in line for line in lines)


def main() -> None:
    """Print a sheet as an author needs it:  python workbook.py case 1 2   or   python workbook.py task 1.5"""
    what, *rest = sys.argv[1:] or [""]
    if what == "case" and len(rest) == 2:
        case = case_studies(int(rest[0]))[int(rest[1]) - 1]
        print(f"Case Study {case['n']}: {case['title']}", *case["lines"], sep="\n")
    elif what == "task" and len(rest) == 1:
        for b in _sheets(BOOKS["Task"]).get(f"Task {rest[0]}", []):
            print(*([f"\n## {x}" for x in _lines(b)] if b.kind == "heading" else _lines(b)), sep="\n")
    else:
        print(main.__doc__)


if __name__ == "__main__":
    main()
