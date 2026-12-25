"""What the CCAF task workbook says, for the domain pages (build_live.py):

    domains/N   one program per task statement of domain N; each names the case studies and questions of that
                task's sheet in ../ccaf/CCAF Tasks.xlsx that it covers

A page quotes the workbook (the names a program covers), and the build checks every quoted line against the sheet, so
the code pages can't drift from the sheets the practice assessments draw on. The sheets are read with the library's
own parser (../ccaf/ccaf_parse.py).
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

CCAF = Path(__file__).resolve().parent.parent / "ccaf"
BOOKS = {"Task": "CCAF Tasks.xlsx"}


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
        raise SystemExit(f"error: domains/ pages are checked against the workbooks: pip install openpyxl ({err})")
    out = {}
    for ws in openpyxl.load_workbook(CCAF / book).worksheets:
        meta = ccaf_parse.mine_meta(ccaf_parse.lead_lines(ws))
        if meta:
            out[meta["serial"]] = ccaf_parse.parse_sheet(ws)
    return out


def _lines(block) -> list[str]:
    rows = [" ".join(str(c) for c in row if c) for row in block.rows] if block.kind == "table" else block.lines
    return [clean(x) for x in rows if clean(x)]


def task_headings(task: str) -> list[str]:
    """Every heading of a task statement's sheet: its case studies, questions and steps, as the task page shows them."""
    blocks = _sheets(BOOKS["Task"]).get(f"Task {task}", [])
    return [clean(b.lines[0]) for b in blocks if b.kind == "heading"]


def quoted(text: str, lines: list[str]) -> bool:
    """Is this text in the sheet, word for word? It may be a whole line or a run of words inside one."""
    want = clean(text)
    return bool(want) and any(want in line for line in lines)


def main() -> None:
    """Print a sheet as an author needs it:  python workbook.py task 1.5"""
    what, *rest = sys.argv[1:] or [""]
    if what == "task" and len(rest) == 1:
        for b in _sheets(BOOKS["Task"]).get(f"Task {rest[0]}", []):
            print(*([f"\n## {x}" for x in _lines(b)] if b.kind == "heading" else _lines(b)), sep="\n")
    else:
        print(main.__doc__)


if __name__ == "__main__":
    main()
