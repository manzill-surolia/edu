"""3B.06 · Writing Instructions Claude Follows — 3 of 3: linter

CLAUDE.md is loaded into every session and costs context on every turn, so
each line should change what Claude does. This linter flags the patterns that
usually don't:
  vague        words with no checkable meaning ("properly", "best practices")
  hedged       "try to", "if possible", "as needed": Claude can't tell when
               they apply
  shouting     IMPORTANT, NEVER, MUST and "!!". Current models follow plain,
               specific instructions; emphasis adds noise
  tool's job   formatting rules a formatter or linter already enforces
  no commands  a project file with no fenced command block, so Claude has to
               guess how to build and test
  too long     over 200 lines: split into .claude/rules/ or skills
Block HTML comments are skipped, as Claude Code strips them before loading.

Run: python 3B.06-3-lint_claude_md.py [file ...]   (default: ./CLAUDE.md)
  e.g. python 3B.06-3-lint_claude_md.py 3B.06-1-before-CLAUDE.md \
         3B.06-2-after-CLAUDE.md
"""

# Standard library only, so the linter runs anywhere Python does.
import re  # every check is a regular expression
import sys  # the file arguments, and the exit code
from pathlib import Path

# The line-level checks as (name, pattern). Every match in a prose line is a finding.
CHECKS = [
    # Words with no checkable meaning.
    ("vague", r"\b(properly|appropriately|clean|high-quality|best practices|good "
              r"(naming|code)|be careful|correctly|robust)\b"),
    # Hedges: Claude can't tell when they apply.
    ("hedged", r"\b(try to|if possible|as needed|when appropriate|etc\.?|"
               r"and so on|where it makes sense)\b"),
    # Capitals and "!!": emphasis that only adds noise. Matched case-sensitively.
    ("shouting", r"\b(IMPORTANT|CRITICAL|NEVER|ALWAYS|MUST|DO NOT|DON'T)\b|!!"),
    # Formatting rules that a formatter or linter already enforces.
    ("tool's job", r"\b(\d+ spaces|tabs? (for|instead)|semicolons?|single quotes|"
                   r"double quotes|trailing (whitespace|commas?)|sort(ed)? imports|"
                   r"line length|max(imum)? line)\b"),  # spacing, quotes, imports
]


# Step 5: Claude Code strips block HTML comments before loading, so the linter does too.
def strip_comments(text: str) -> str:
    """Blank out <!-- --> blocks but keep line numbers."""
    return re.sub(r"<!--.*?-->", lambda m: "\n" * m.group().count("\n"), text,
                  flags=re.S)


# Lints one file: prints each finding with its line number and returns the count.
def lint(path: Path) -> int:
    text = strip_comments(path.read_text(encoding="utf-8"))
    lines = text.splitlines()
    findings, in_code = [], False  # (line, check, matched text); inside a ``` block?
    for n, line in enumerate(lines, 1):
        # Step 6: skip fenced code blocks; the commands in them aren't prose.
        if line.strip().startswith("```"):
            in_code = not in_code  # a fence opens or closes a block
            continue
        if in_code:
            continue
        # Step 7: run the four checks on the prose that's left.
        prose = re.sub(r"`[^`]*`|https?://\S+", "", line)  # code spans and URLs
        for name, pattern in CHECKS:
            flags = 0 if name == "shouting" else re.I  # shouting is about capitals
            findings += [(n, name, m.group()) for m in re.finditer(pattern, prose,
                                                                   flags)]
    # Step 8: whole-file checks. A project file should name its commands in a fenced
    # shell block (user-level files under ~/.claude are exempt), and stay short.
    user_level = path.resolve().is_relative_to(Path.home() / ".claude")
    has_block = re.search(r"^```(bash|sh|shell|console|powershell|pwsh)?\s*$", text,
                          re.M)
    if not user_level and not has_block:  # project files should name commands
        findings.append((0, "no commands", "add a ```bash block with test/build"))
    if len(lines) > 200:  # over the target size for one CLAUDE.md
        findings.append((0, "too long", f"{len(lines)} lines"))
    # Step 9: print every finding, then a count for the file.
    for n, name, hit in findings:
        print(f"{path}:{n}: {name}: {hit!r}")
    print(f"{path}: {len(findings)} finding(s)\n")
    return len(findings)  # the caller adds these up across files


# Lint each file named on the command line (default ./CLAUDE.md); exit 1 on any finding.
if __name__ == "__main__":
    files = [Path(a) for a in sys.argv[1:]] or [Path("CLAUDE.md")]
    sys.exit(1 if sum(lint(f) for f in files) else 0)
