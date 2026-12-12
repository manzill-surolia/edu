"""3B.04 · Excluding Files and Content

Problem: A project holds files Claude should never read: .env files, keys,
secrets folders, cloud credentials. There is no .claudeignore (Claude Code
ignores that file if you create one), so without a rule Claude can open them like
any other file, and it's hard to tell which sensitive files your rules cover.

Solution: Add a Read deny rule to settings.json, as in 3B.04-1-settings.json. A
Read deny also blocks Edit and Write on the same path, and it covers Grep, Glob,
@-mentions and the shell commands Claude Code recognises (cat, head, tail, sed,
redirections). Patterns use gitignore syntax: a bare name (`.env`) or one folder
(`secrets/**`) matches at any depth, and a `!pattern` re-opens paths that an
earlier rule in the same file blocked. Deny wins everywhere: a deny in any scope
(managed, command line, local, project or user) beats an allow in any other. The
rule doesn't stop a script that opens the file itself, such as
`python -c "open('.env').read()"`. For that, add the sandbox's
filesystem.denyRead, which the OS enforces on every process; the sandbox runs on
macOS, Linux and WSL2, not native Windows. This checker lists files in a project
that look sensitive and shows which deny rule, if any, covers each one. It
mirrors the documented rules; Claude Code's own matcher is the final word.

Flow:
  Rules:  read three settings files -> keep Read deny rules -> anchor + glob to regex
  Scan:   walk project files -> apply rules in file order -> !pattern re-opens its file's block
  Report: sensitive-looking name? -> blocked, re-opened or NOT COVERED -> list unused rules

Where a pattern is anchored: `./x` and `x` are relative to the project, `/x` to
the settings file's scope, `~/x` to your home folder and `//x` to the filesystem
root.

Run: python 3B.04-2-check_excludes.py [project-dir]
  Reads the project's .claude/settings.json and settings.local.json, plus
  ~/.claude/settings.json.
"""

# Standard library only: the checker reads settings files and walks the project.
import json  # settings files are JSON
import re    # globs become regular expressions
import sys   # the optional project-dir argument
from pathlib import Path

# File names that usually hold secrets: .env files, keys and certificates,
# Terraform variables, SSH keys, and package-manager credential files.
SENSITIVE = re.compile(r"(^\.env(\..+)?$|\.(pem|key|p12|pfx|tfvars|keystore)$|"
                       r"^id_(rsa|ed25519|ecdsa)|secret|credential|token|"
                       r"^\.(npmrc|pypirc|netrc)$)", re.I)
# Folders the scan skips: version control, dependencies and build output.
SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"}


# Step 3: turns a gitignore-style glob into a regular expression, piece by piece.
def to_regex(glob: str) -> str:
    out, i = "", 0  # the regex so far, and the position in the glob
    while i < len(glob):
        if glob.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3  # **/ matches any folders, or none
        elif glob.startswith("/**", i) and i + 3 == len(glob):
            out, i = out + "(?:/.*)?", i + 3  # a final /** : the folder and all inside
        elif glob.startswith("**", i):
            out, i = out + ".*", i + 2  # ** matches anything, across folders
        elif glob[i] == "*":
            out, i = out + "[^/]*", i + 1  # * matches within one name only
        elif glob[i] == "?":
            out, i = out + "[^/]", i + 1  # ? matches one character
        else:
            out, i = out + re.escape(glob[i]), i + 1  # anything else is literal
    return out


# Rules are matched against POSIX paths, so Windows paths are converted first.
def posix(path: Path) -> str:
    """Windows paths are matched in POSIX form: C:\\x becomes /c/x."""
    text = path.as_posix()
    return f"/{text[0].lower()}{text[2:]}" if re.match(r"^[A-Za-z]:/", text) else text


# One Read deny rule, parsed into an anchor folder plus a regular expression.
class Rule:
    # Step 3: parse rule text such as Read(./secrets/**) or Read(!.env.example).
    def __init__(self, text: str, source: Path, project: Path):
        self.text, self.source = text, source  # the rule as written, and its file
        pattern = text[len("Read("):-1]  # the part inside Read(...)
        self.negate = pattern.startswith("!")  # a !pattern re-opens paths
        pattern = pattern.lstrip("!")
        # Where the pattern is anchored depends on how it starts.
        if pattern.startswith("//"):
            anchor, pattern = "", pattern[2:]  # //x: the filesystem root
        elif pattern.startswith("~/"):
            anchor, pattern = posix(Path.home()), pattern[2:]  # ~/x: your home folder
        elif pattern.startswith("/") and not self.negate:
            # /x: the settings file's scope: ~/.claude for user settings, else the project.
            user = source == Path.home() / ".claude" / "settings.json"
            anchor = posix(Path.home() / ".claude" if user else project)
            pattern = pattern[1:]  # drop the leading /
        else:
            anchor, pattern = posix(project), pattern.removeprefix("./")  # x or ./x: project
        self.in_project = anchor == posix(project)  # used to report unused project rules
        # A bare name or a single folder matches at any depth, as in gitignore.
        one_dir = re.fullmatch(r"[^/]+/\*\*", pattern)
        if "/" not in pattern.rstrip("/") or one_dir:  # bare name or one folder
            pattern = "**/" + pattern
        # Anchor + "/" + glob, matched against the whole path.
        self.regex = re.compile(re.escape(anchor) + "/" + to_regex(pattern) + "$")

    # True if this rule's pattern matches the file's full path.
    def matches(self, path: Path) -> bool:
        return bool(self.regex.match(posix(path)))


# Reads the three settings files and keeps their Read deny rules, in file order.
def load_rules(project: Path) -> list[Rule]:
    # Step 1: project settings, local project settings, then user settings.
    files = [project / ".claude" / "settings.json",
             project / ".claude" / "settings.local.json",
             Path.home() / ".claude" / "settings.json"]
    rules = []  # every Read deny rule, in file order
    for file in files:
        if file.exists():
            deny = json.loads(file.read_text()).get("permissions", {}).get("deny", [])
            # Step 2: only Read(...) deny rules decide what Claude may read.
            rules += [Rule(r, file, project) for r in deny if r.startswith("Read(")]
    return rules


# Step 5: applies the rules in file order to find what blocks, or re-opens, a path.
def covering_rule(path: Path, rules: list[Rule]) -> tuple[Rule | None, Rule | None]:
    """Return (blocking rule, re-opening ! rule). Rules apply in file order."""
    hit = reopened = None
    for rule in rules:
        if rule.matches(path):
            # Step 6: a !rule re-opens the path only if its own file blocked it.
            if rule.negate and hit and hit.source == rule.source:
                hit, reopened = None, rule  # a !rule only re-opens its own file
            elif not rule.negate:
                hit, reopened = rule, None  # a later deny blocks it again
    return hit, reopened


# Scans the project and prints each sensitive-looking file with the rule covering it.
def main(project: Path) -> None:
    rules = load_rules(project)
    print(f"{len(rules)} Read deny rule(s) found.\n")
    used, exposed = set(), 0  # rules that matched something; uncovered sensitive files
    # Step 4: walk every file in the project, skipping tooling and build folders.
    for path in sorted(project.rglob("*")):
        parts = set(path.relative_to(project).parts)
        if not path.is_file() or parts & SKIP:
            continue  # not a file, or inside a skipped folder
        rel = path.relative_to(project).as_posix()
        rule, reopened = covering_rule(path, rules)  # which rule covers it, if any
        if rule:
            used.add(rule.text)
        # Step 7: only sensitive-looking files (by name, or under secrets/) are listed.
        if SENSITIVE.search(path.name) or "secrets" in parts:
            # Step 8: blocked, re-opened by a !rule, or not covered at all.
            status = (f"blocked by {rule.text}" if rule else
                      f"re-opened by {reopened.text}" if reopened else "NOT COVERED")
            exposed += not (rule or reopened)  # count the uncovered ones
            print(f"  {status:<33} {rel}")
    # Step 9: list the project's deny rules that matched no file at all.
    unused = [r.text for r in rules  # in-project deny rules that never matched
              if r.in_project and not r.negate and r.text not in used]
    if unused:
        print(f"\nRules matching nothing in this project: {', '.join(unused)}")
    # The bottom line: how many sensitive-looking files no rule covers.
    print(f"\n{exposed} sensitive-looking file(s) not covered by a deny rule. "
          "Some may be harmless (a token_utils.py); decide file by file.")


# Check the folder named on the command line, or the current one.
if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve())
