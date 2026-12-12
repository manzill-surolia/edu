"""Comment colouring for code samples.

`comment_spans()` splits each code line into (text, is_comment) runs, so the
site can draw comments blue and code white. It is language-aware: `lang` is the
sample's language from the page JSON (bash, powershell, bicep, json, kql, ...).
Shell and PowerShell use `#`; Bicep, KQL and JSON-with-comments use `//`.
Strings are never comments, and joining a line's runs gives back the line.
"""

from __future__ import annotations

import re

# Box-drawing characters (ASCII diagrams): such lines explain themselves.
BOX_DRAWING = re.compile(r"[\u2500-\u257f]")

# The comment family of each language the pages use: "py" means `#` comments
# (and `//` is code unless it opens the line), "js" means `//` comments.
LANG_FAMILY = {
    "bash": "py", "shell": "py", "azcli": "py", "powershell": "py", "yaml": "py", "text": "py",
    "bicep": "js", "kql": "js", "json": "js", "jsonc": "js",
}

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


def comment_spans(lines: list[str], lang: str | None = None) -> list[list[tuple[str, bool]]]:
    """Split each code line into (text, is_comment) segments.

    Recognises `#` and `//` line and trailing comments, `/* … */` and
    `<!-- … -->` blocks (which may span lines). Docstrings and other strings are
    code, not comments. Joining a line's segments gives back the line exactly.
    """
    lang = LANG_FAMILY.get((lang or "").lower()) or _language(lines)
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
