"""Shared parsing for the CCAF workbooks.

Each sheet is a markdown-ish document pasted one line per row, so no cell ever
contains a newline and code blocks are runs of consecutive rows. Sections are
delimited by two or more blank rows.

Both outputs use this module, so a heuristic change here changes the site and
the PDFs together:
  parse_sheet(ws)       -> [Block(kind=heading|prose|code|table, ...)]
  comment_spans(lines)  -> per-line (text, is_comment) runs for colouring code
  mine_meta(lead_lines) -> serial, title, group and sort key of a sheet
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, time

# Running count of non-empty cells parsed; xlsx_to_pdf.py prints it next to
# the number of audited fragments as a rough "did anything go missing" check.
PARSE_STATS = {"cells": 0}


# ---------------------------------------------------------------- values


def fmt_value(cell) -> str:
    """Reproduce what Excel displays, not what Python reprs."""
    v = cell.value
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"  # Excel's spelling, not Python's True/False
    nf = cell.number_format or "General"
    if isinstance(v, datetime):
        if nf == "d-mmm":
            return f"{v.day}-{v.strftime('%b')}"  # e.g. "5-Mar", as the sheet shows it
        if v.time() == time(0, 0):
            return v.strftime("%Y-%m-%d")  # a plain date: no midnight timestamp
        return v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, (int, float)):
        if "%" in nf:
            # Percent formats: as many decimals as the format has zeros after ".".
            decimals = nf.count("0", nf.find(".") + 1) if "." in nf else 0
            return f"{v * 100:.{decimals}f}%"
        if "#,##0" in nf:
            return f"{v:,.0f}"  # thousands separators
        if isinstance(v, int):
            return str(v)
        return str(int(v)) if float(v).is_integer() else str(v)  # 3.0 shows as 3
    return str(v)


# ---------------------------------------------------------------- classify

# Box-drawing characters (\u2500 \u2502 \u250c \u251c \u2514 \u2026): ASCII diagrams and file trees, always code.
BOX_DRAWING = re.compile(r"[\u2500-\u257f]")

# Lines that look like code to CODE_PATTERNS but are document text.
NOT_CODE = [
    re.compile(r"^[A-Z]\)\s"),  # MCQ options: "A) \u2026"
    # Answer rationales ("Why B is correct: …", "A: Few-shot examples …") quote
    # code like `stop_reason == "end_turn"` but are explanations, not code.
    re.compile(r"^(\*\*)?(Why\s+(not\s+)?[A-H]\b|[A-H]:\s)"),
    re.compile(
        r"^(CASE STUDY|QUESTION|CORRECT ANSWER|Problem Statement|Inline Explanation|"
        r"Developer Implementation Steps|Scenario\s|Step\s\d|Domain\s|Task Statement)",
        re.I,
    ),
]

# Any match makes a line code. The first code line of a section starts a code
# run (see _text_blocks), so a false positive here swallows the prose after it.
CODE_PATTERNS = [
    re.compile(r"^\s{2,}\S"),  # [0] indented two or more spaces
    re.compile(r"^\s*(#|//|/\*|\*/|<!--)"),  # [1] starts with a comment marker
    re.compile(  # [2] starts with a Python / JavaScript keyword
        r"^\s*(from|import|class|def|return|if|elif|else|for|while|try|except|finally|"
        r"with|async|await|raise|yield|const|let|var|function|export|public|private)\b"
    ),
    re.compile(r"^\s*[\{\}\[\]]"),  # [3] starts with a bracket (JSON, dicts, lists)
    re.compile(r'^\s*"[^"]*"\s*:'),  # [4] a quoted JSON key
    re.compile(r"^\s*[\w.\[\]\"']+\s*[:=]\s*\S"),  # [5] key: value / name = value (see LABEL)
    re.compile(r"\w\([^)]*\)\s*[:{;]?\s*$"),  # [6] ends in a call or signature: foo(x):
    re.compile(r"(->|=>|==|!=|&&|\|\||::)"),  # [7] operators prose rarely uses
    re.compile(r"^\s*\$\s"),  # [8] a shell prompt
    re.compile(r"^\s*(npm|pip|git|python|node|curl|cd|export|echo|docker)\s"),  # [9] a shell command
    # A bare directory path such as `src/payment/validation/`, the root of a tree listing.
    re.compile(r"^\s*[\w.~-]+(/[\w.~-]+)*/\s*$"),
]

# Document structure words that make a short line a heading (optionally **bold**).
HEADING = re.compile(
    r"^(\*\*)?(CASE STUDY|MCQ\s+Case\s+Stud(y|ies)|QUESTION\s*\d|CORRECT ANSWER|Step\s+\d+\s*:|"
    r"Problem Statement|Inline Explanation|Developer Implementation Steps|Scenario\s+(\d+|[A-Z])\s*:|"
    r"Task Statement|Domain\s+\d|CCAF\b)",
    re.I,
)

# Numbered titles stay headings even when a long question is spelled out in full.
NUMBERED_HEADING = re.compile(
    r"^(\*\*)?((MCQ\s+)?Case\s+Study\s*#?\s*\d+|(MCQ\s+)?Question\s*#?\s*\d|"
    r"Step\s+\d+\s*[:\-–—.])",
    re.I,
)

# Document headings that turn up after a code run without the blank rows that
# would end its section; they end the code block instead of joining it.
CODE_BREAK = re.compile(
    r"^(#{2,6}\s+)?(\*\*)?(Step\s+\d+\s*[:\-–—.]|Correct\s+Answer|Inline\s+Explanations?\b)",
    re.I,
)

OPTION = re.compile(r"^[A-H]\)\s")  # an MCQ answer option

# "Situation: Your agent…", "File: .claude/rules/x.md", "BEFORE: Minimal tools":
# a capitalised one-word label followed by plain text. CODE_PATTERNS[5] reads
# these as `key: value`, but they are document labels, not YAML or a dict.
LABEL = re.compile(r"^([A-Z][A-Za-z]*)\s*:\s+(\S.*)$")
LABEL_CODE_VALUE = re.compile(r"""^["'`\{\[]|//|=>|[;,\{]\s*$""")
KEY_VALUE = 5  # index of the `key: value` / `key = value` pattern in CODE_PATTERNS

# After a blank row, a line at column 0 that is one of these always returns the
# document to prose: answer options, answer rationales, and exam-style questions.
PROSE_RESUME = re.compile(
    r"^(\*\*)?([A-H]\)\s|[A-H]:\s|Why\s+(not\s+)?[A-H]\b|Correct\b|Explanation\b|Answer\s*:|"
    r"(What|Which|How|Why|When|Where|Who)\b.*\?\**$)"
)

# A short capitalised label that introduces the prose after a listing:
# "Why others fail:", "Problems:", "Production impact:". Too short to count as
# a sentence, and Python keywords and YAML keys are lowercase.
PROSE_LABEL = re.compile(r"^(\*\*)?[A-Z][A-Za-z'’-]*(\s+[A-Za-z'’-]+){0,4}:(\*\*)?\s*$")
# A markdown heading or list item: a label right after one belongs to the listing.
MARKDOWN_ITEM = re.compile(r"^\s*(#{2,6}\s|[-*•]\s|\d+[.)]\s)")
# A bracketed note in an example ("[Retries after 1-2 second delay]"): it opens
# with a bracket, but it is not evidence that the run is a programming language.
BRACKET_NOTE = re.compile(r"^\s*\[[A-Z][^\]\[{}]*\]\s*$")

# Code that is clearly a programming language (not a markdown or YAML listing).
# Only inside such a run may a plain English sentence or label end the code block.
STRONG_CODE = [CODE_PATTERNS[i] for i in (2, 3, 4, 6)] + [
    re.compile(r"^\s*[\w.\[\]]+\s*=\s*\S")  # an assignment
]
# Used to blank out strings and comments before counting brackets.
STRING_LIT = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'')
TRAILING_COMMENT = re.compile(r"(^|\s)(#|//).*$")
# Delimiters of multi-line strings and markdown code fences.
TRIPLE = re.compile(r"(\"\"\"|'''|```)")


def _outside_triple(text: str, state: str | None) -> tuple[str, str | None]:
    """The parts of `text` outside triple-quoted strings / fences, and the state after it."""
    out: list[str] = []
    # The capturing group in TRIPLE makes split() keep the delimiters as parts.
    for part in TRIPLE.split(text):
        if TRIPLE.fullmatch(part):
            # Open a string, close the matching one, or ignore a different
            # delimiter that appears inside the open string.
            state = part if state is None else (None if state == part else state)
        elif state is None:
            out.append(part)
    return " ".join(out), state


def is_label(line: str) -> bool:
    """A document label such as `Problem: …` that only looks like `key: value`."""
    m = LABEL.match(line)
    return bool(m) and not LABEL_CODE_VALUE.search(m.group(2))


def is_code(line: str) -> bool:
    """Whether a single-cell line reads as code. Order matters: box drawing
    always wins, then the NOT_CODE escape hatch, then CODE_PATTERNS."""
    if BOX_DRAWING.search(line):
        return True
    if any(p.match(line) for p in NOT_CODE):
        return False
    hits = [i for i, p in enumerate(CODE_PATTERNS) if p.search(line)]
    # Matched only as `key: value` and the key is a capitalised label word:
    # that's "Problem: …" prose, not YAML.
    if hits == [KEY_VALUE] and is_label(line):
        return False
    return bool(hits)


def _is_sentence(line: str) -> bool:
    """Plain English at column 0: a capital letter, several words, no code shape."""
    return (
        line[:1].isalpha()
        and line[:1].isupper()
        and len(line.split()) >= 4
        and not is_code(line)
    )


def _is_label(line: str, last: str) -> bool:
    """A prose label (PROSE_LABEL) that follows code, not a line of a markdown
    listing: not ALL CAPS like a prompt section, and not right after a markdown
    heading or list item."""
    return (
        bool(PROSE_LABEL.match(line))
        and any(c.islower() for c in line)
        and not MARKDOWN_ITEM.match(last)
    )


def _code_end(rest: list[tuple]) -> int | None:
    """Index in `rest` where the code run that starts at rest[0] ends, if it does.

    A run ends at a CODE_BREAK heading, or after a blank row at a column-0 line
    that returns to prose (PROSE_RESUME, or a plain sentence once the run has
    shown real code), provided no string, block comment or bracket is still open.
    """
    in_triple: str | None = None  # open """ / ''' / ``` delimiter, if any
    in_block_comment = False  # inside /* … */
    in_quote = False  # a "…" string (such as a quoted agent message) left open across lines
    depth = 0  # open ( [ { outside strings and comments
    strong = False  # seen a line that is unmistakably a programming language
    real = False  # the same, not counting bracketed notes such as "[Retries after 1-2 s]"
    prev_blank = False  # the previous row was blank
    last = ""  # the previous non-blank line
    for i, (kind, _, text) in enumerate(rest):
        if kind == "blank":
            prev_blank = True
            continue
        if i and kind == "single":  # never cut at rest[0], the line that opened the run
            if CODE_BREAK.match(text):
                return i
            # Only between statements can prose resume: after a blank row, at
            # column 0, with no string, comment or bracket left open.
            settled = (prev_blank and not in_triple and not in_block_comment
                       and not in_quote and depth == 0)
            if settled and not text[:1].isspace():
                if (PROSE_RESUME.match(text) or (strong and _is_sentence(text))
                        or (real and _is_label(text, last))):
                    return i
        prev_blank = False
        last = text

        # Carry string / comment / bracket state forward from this line.
        code, in_triple = _outside_triple(text, in_triple)
        if in_block_comment:
            if "*/" not in code:
                continue
            in_block_comment = False
            code = code.split("*/", 1)[1]
        if "/*" in code and "*/" not in code.split("/*", 1)[1]:
            in_block_comment = True
            code = code.split("/*", 1)[0]
        if any(p.search(code) for p in STRONG_CODE):
            strong = True
            if not BRACKET_NOTE.match(code):
                real = True
        # Count brackets with strings blanked and trailing comments removed, so
        # "(see below" in a comment or "[" in a string can't skew the depth.
        bare = TRAILING_COMMENT.sub("", STRING_LIT.sub('""', code))
        depth += sum(bare.count(c) for c in "([{") - sum(bare.count(c) for c in ")]}")
        depth = max(depth, 0)  # a stray closer must not leave the run permanently "open"
        if bare.count('"') % 2:  # an unpaired quote opens or closes a multi-line string
            in_quote = not in_quote
    return None


def is_heading(line: str) -> bool:
    """Whether a prose-area line is a heading."""
    # Numbered items stay headings even with the whole question spelled out.
    if NUMBERED_HEADING.match(line) and len(line) <= 220:
        return True
    if len(line) > 110:
        return False  # anything longer is a sentence
    if HEADING.match(line):
        return True
    # A short line in ALL CAPS ("WHEN TO USE THIS TOOL:") is a heading too.
    letters = [c for c in line if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters) and len(line) < 80


# ---------------------------------------------------------------- blocks


@dataclass
class Block:
    """One unit of a parsed sheet.

    kind is "heading" or "prose" (lines = its text lines), "code" (lines, with
    blank rows kept as ""), or "table" (rows = the full row of cell strings).
    """

    kind: str
    lines: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)


def _text_blocks(seg: list[tuple]) -> list[Block]:
    """Within a section, everything from the first code line onward is one code
    block, up to a document heading that interrupts it; the rest starts over."""
    out: list[Block] = []
    # Where the first code line is; everything before it is headings and prose.
    first = next(
        (i for i, (k, _, t) in enumerate(seg) if k == "single" and is_code(t)), None
    )
    head = seg if first is None else seg[:first]
    para: Block | None = None  # the prose block still accepting lines
    gap = False  # a blank row was seen since the last line
    for kind, _, text in head:
        if kind == "blank":
            gap = True
            continue
        if is_heading(text):
            out.append(Block("heading", lines=[text]))
            para = None
        elif para and (not gap or (OPTION.match(text) and OPTION.match(para.lines[-1]))):
            # Rows with no blank between them read as one paragraph of lines.
            # Answer options are each followed by a blank row but still belong together.
            para.lines.append(text)
        else:
            para = Block("prose", lines=[text])
            out.append(para)
        gap = False
    if first is None:
        return out

    rest = seg[first:]
    cut = _code_end(rest)  # where prose resumes, or None: code to the end
    run = rest if cut is None else rest[:cut]
    lines = ["" if k == "blank" else t for k, _, t in run]  # blank rows kept as gaps in the code
    while lines and not lines[-1].strip():
        lines.pop()  # but not trailing blanks
    if lines:
        out.append(Block("code", lines=lines))
    if cut is not None:
        out.extend(_text_blocks(rest[cut:]))  # the remainder may hold more prose and code
    return out


def parse_sheet(ws) -> list[Block]:
    """Turn one worksheet into an ordered list of Blocks."""
    ncols = ws.max_column
    # 1. Classify every row by how many cells are filled:
    #    ("blank", cells, ""), ("single", cells, text) or ("table", cells, "").
    rows: list[tuple[str, list[str], str]] = []
    for r in range(1, ws.max_row + 1):
        cells = [fmt_value(ws.cell(r, c)) for c in range(1, ncols + 1)]
        filled = [c for c in cells if c.strip()]
        PARSE_STATS["cells"] += len(filled)
        if not filled:
            rows.append(("blank", cells, ""))
        elif len(filled) >= 2:
            rows.append(("table", cells, ""))
        else:
            rows.append(("single", cells, filled[0]))

    # 2. Split into sections.
    # These documents delimit sections with two or more blank rows; a lone blank
    # row is just a gap inside a section, so it stays with its group.
    groups: list[list[tuple]] = []
    cur: list[tuple] = []
    i, n = 0, len(rows)
    while i < n:
        if rows[i][0] == "blank":
            j = i
            while j < n and rows[j][0] == "blank":
                j += 1
            if j - i >= 2:
                if cur:
                    groups.append(cur)
                    cur = []
            elif cur:
                cur.append(rows[i])
            i = j
            continue
        cur.append(rows[i])
        i += 1
    if cur:
        groups.append(cur)

    # 3. Within each section, consecutive table rows form one table; the text
    #    between tables goes through _text_blocks (headings, prose, code).
    blocks: list[Block] = []
    for g in groups:
        k, m = 0, len(g)
        while k < m:
            if g[k][0] == "table":
                run = []
                while k < m and g[k][0] == "table":
                    run.append(list(g[k][1]))
                    k += 1
                blocks.append(Block("table", rows=run))
                continue
            seg = []
            while k < m and g[k][0] != "table":
                seg.append(g[k])
                k += 1
            blocks.extend(_text_blocks(seg))

    return blocks


# ---------------------------------------------------------------- comments

# Which comment syntaxes apply depends on the language: `x // 2` is floor
# division in Python, and `#count` is a private field in JavaScript.
PY_MARK = re.compile(
    r"^\s*(def|class|elif|async\s+def|import\s+\w+\s*$|from\s+[\w.]+\s+import)\b|\bself\.|\bprint\("
)
JS_MARK = re.compile(
    r"^\s*(const|let|var|function|export)\b|=>|^\s*import\b.*\bfrom\s+['\"]|;\s*$"
)
BLOCK_CLOSE = {"/*": "*/", "<!--": "-->"}


def _language(lines: list[str]) -> str:
    """Guess a block's language: "py", "js", or "any" (both or neither seen)."""
    py = any(PY_MARK.search(ln) for ln in lines)
    js = any(JS_MARK.search(ln) for ln in lines)
    return "py" if py and not js else "js" if js and not py else "any"


def _comment_start(s: str, lang: str, triple: str | None) -> tuple[int | None, str, str | None]:
    """Find where a comment begins in `s`, outside string literals.

    Returns (index or None, the opening token, triple-quote state at the end of
    the scanned text). A Python triple-quoted string may stay open across lines.
    """
    quote: str | None = None  # the open single-line quote character, if any
    i, n = 0, len(s)
    while i < n:
        if triple:
            # Inside a """…""" string: skip to its end, or the whole line is string.
            j = s.find(triple, i)
            if j < 0:
                return None, "", triple
            i, triple = j + 3, None
            continue
        ch = s[i]
        if quote:
            if ch == "\\":
                i += 2  # skip the escaped character, e.g. \" inside "…"
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if s.startswith(('"""', "'''"), i):
            triple = s[i : i + 3]
            i += 3
            continue
        if ch in "\"'`":
            quote = ch
            i += 1
            continue
        at_start = not s[:i].strip()  # only indentation before this point
        after_space = i > 0 and s[i - 1].isspace()
        nxt = s[i + 1] if i + 1 < n else ""
        # "#": a whole-line comment anywhere; trailing only as " # " (so CSS
        # colours like "#fff" and URL fragments stay code), and never in JS.
        if ch == "#" and (at_start or (lang != "js" and after_space and nxt in " \t#!")):
            return i, "#", triple
        # "//": trailing only after a space (so "https://" stays code), never in Python.
        if s.startswith("//", i) and (at_start or (lang != "py" and after_space)):
            return i, "//", triple
        # "/*": only at a word boundary, so a glob like "**/*.py" stays code.
        if lang != "py" and s.startswith("/*", i) and (at_start or after_space):
            return i, "/*", triple
        if s.startswith("<!--", i):
            return i, "<!--", triple
        i += 1
    return None, "", triple


def comment_spans(lines: list[str]) -> list[list[tuple[str, bool]]]:
    """Split each code line into (text, is_comment) segments.

    Recognises `#` and `//` line and trailing comments, `/* … */` and
    `<!-- … -->` blocks (which may span lines). Docstrings and other strings are
    code, not comments. Joining a line's segments gives back the line exactly.
    """
    lang = _language(lines)
    out: list[list[tuple[str, bool]]] = []
    open_block: str | None = None  # closing token of a block comment still open
    triple: str | None = None  # a Python triple-quoted string still open
    for line in lines:
        segs: list[tuple[str, bool]] = []
        rest = line
        while rest:
            if open_block:
                j = rest.find(open_block)
                if j < 0:
                    segs.append((rest, True))
                    rest = ""
                    break
                k = j + len(open_block)
                segs.append((rest[:k], True))
                rest, open_block = rest[k:], None
                continue
            i, tok, triple = _comment_start(rest, lang, triple)
            if i is None:
                segs.append((rest, False))  # no comment in the rest of the line
                break
            if i:
                segs.append((rest[:i], False))  # code before the comment
            if tok in BLOCK_CLOSE:
                # A block comment: closes on this line (and code may follow) or stays open.
                close = BLOCK_CLOSE[tok]
                j = rest.find(close, i + len(tok))
                if j < 0:
                    segs.append((rest[i:], True))
                    open_block = close
                    break
                k = j + len(close)
                segs.append((rest[i:k], True))
                rest = rest[k:]
                continue
            segs.append((rest[i:], True))  # a line comment runs to the end of the line
            break
        out.append(segs)
    return out


# ---------------------------------------------------------------- titles

# How a sheet names itself in its first lines.
SCENARIO_RE = re.compile(r"^Scenario\s+(\d+)\s*[:\-\u2013\u2014]\s*(.+)", re.I)  # "Scenario 3: Title"
TASK_RE = re.compile(r"Task(?:\s+Statement)?\s+(\d+)\.(\d+)", re.I)  # "Task Statement 1.1"
DOMAIN_RE = re.compile(r"Domain\s+(\d+)\.(\d+)", re.I)  # "Domain 1.1"

# Scenario headings run the title straight into the narrative description.
DESC_SPLIT = re.compile(r"\s+(?:You are|You're|You\u2019re|You have)\b")

# Title clean-up: strip a course-name prefix, a trailing "Case Studies", and a
# "(Domain \u2026)" suffix; BAD_TITLE rejects candidates that are not titles at all.
PREFIX = re.compile(
    r"^(CCAF[^:]*:|Claude Certified Architect[^:]*:|Detailed MCQ Case Studies:)\s*", re.I
)
TRAIL = re.compile(
    r"\s*[:\-\u2013\u2014]?\s*(Detailed\s+)?(MCQ\s+)?Case\s+Stud(y|ies)\s*$", re.I
)
PAREN_DOMAIN = re.compile(r"\s*\(\s*Domain[^)]*\)\s*$", re.I)

BAD_TITLE = re.compile(
    r"^(I['\u2019]ll\b|Scenario\b|Context\b|Case\s+Study\b|CASE\s+STUDY\b|MCQ\b|"
    r"Question\b|Detailed\s+MCQ\b|Claude\s+Certified\s+Architect\b|Domain\s+\d+\s*[:\-\u2013\u2014]|"
    r"Production\s+(Scenario|Context)\b|Realistic\s+Scenario\b|Overview\b)",
    re.I,
)


def _clean(s: str) -> str:
    """Strip prefixes, a "(Domain \u2026)" suffix and a trailing "Case Studies" from a title."""
    s = PREFIX.sub("", s.strip())
    s = PAREN_DOMAIN.sub("", s)
    s = TRAIL.sub("", s)
    return s.strip(" :-\u2013\u2014,")


def _usable(s: str) -> bool:
    """A plausible title: 12-120 characters and not a generic label."""
    return len(s) >= 12 and len(s) <= 120 and not BAD_TITLE.match(s)


def lead_lines(ws, limit: int = 10) -> list[str]:
    """The first `limit` non-empty lines of a sheet (first filled cell per row,
    looking at no more than 80 rows): where a sheet names itself."""
    out: list[str] = []
    for r in range(1, min(ws.max_row, 80) + 1):
        for c in range(1, ws.max_column + 1):
            v = ws.cell(r, c).value
            if v is not None and str(v).strip():
                out.append(str(v).strip())
                break  # one line per row
        if len(out) >= limit:
            break
    return out


def mine_meta(lines: list[str]) -> dict | None:
    """Recover the serial number and human title a sheet identifies itself by.

    Returns {group, serial, sort, title}, or None when the sheet names neither a
    Scenario nor a Task/Domain number (the site then leaves it out). The sort key
    puts Case Studies (0, n) before Task Statements (1, major, minor).
    """
    # "Scenario N: Title You are \u2026" -> a Case Study.
    for raw in lines[:8]:
        m = SCENARIO_RE.match(raw)
        if m:
            title = _clean(DESC_SPLIT.split(m.group(2))[0])
            return {
                "group": "Case Studies",
                "serial": f"Scenario {m.group(1)}",
                "sort": (0, int(m.group(1)), 0),
                "title": title,
            }

    # "Task 1.1" / "Task Statement 1.1" / "Domain 1.1" -> a Task Statement.
    for idx, raw in enumerate(lines[:8]):
        m = TASK_RE.search(raw) or DOMAIN_RE.search(raw)
        if not m:
            continue
        major, minor = int(m.group(1)), int(m.group(2))
        # A title above the number line is a heading; one below may be body text.
        # Try, in order: the rest of the number line, lines above (nearest
        # first), then up to three lines below.
        candidates = [raw[m.end():]]
        candidates += list(reversed(lines[:idx]))
        candidates += lines[idx + 1 : idx + 4]
        for cand in candidates:
            title = _clean(cand)
            if _usable(title):
                return {
                    "group": "Task Statements",
                    "serial": f"Task {major}.{minor}",
                    "sort": (1, major, minor),
                    "title": title,
                }
        # No candidate looked like a title: fall back to the first line, or the serial.
        return {
            "group": "Task Statements",
            "serial": f"Task {major}.{minor}",
            "sort": (1, major, minor),
            "title": _clean(lines[0]) or f"Task {major}.{minor}",
        }

    return None
