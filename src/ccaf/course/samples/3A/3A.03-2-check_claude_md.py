"""3A.03 · Starting a Project — Setup, Onboarding Claude to a Codebase (checker)

/init writes a good first draft, but it can name a path that doesn't exist or
a command your machine doesn't have. Claude trusts CLAUDE.md, so a wrong path
or command sends it the wrong way in every session. This checker reads a
CLAUDE.md and verifies two kinds of claim:
  paths     every `backticked/path` that looks like a file or folder exists
            (git-ignored paths, such as build output, are skipped)
  commands  the first word of each line in a ```bash or ```powershell block is
            on PATH, and `python x.py`, `npm run x` and `make x` targets exist
It exits 1 if anything is missing, so it can run in CI or a pre-commit hook.
For a deeper review that also finds stale or conflicting instructions, run
/doctor prompt-audit inside Claude Code.

Run: python 3A.03-2-check_claude_md.py [path/to/CLAUDE.md]  (default ./CLAUDE.md)
"""

# Standard library only, so the checker can run in CI with no installs.
import json        # reads package.json to look up npm scripts
import re          # finds code fences and `backticked` tokens
import shutil      # shutil.which answers "is this command on PATH?"
import subprocess  # asks git whether a missing path is ignored
import sys         # the CLAUDE.md argument, and the exit code
from pathlib import Path

# Patterns for reading CLAUDE.md.
FENCE = re.compile(r"^```(\w*)\s*$")  # a ``` fence line, with its language if any
TICKED = re.compile(r"`([^`\s]+)`")   # a `backticked` token with no spaces in it
# A token looks like a path if it contains a slash, or if it's a bare file name
# with a known extension.
LOOKS_LIKE_PATH = re.compile(r"^[\w.~-]*[/\\][\w./\\-]*$|^[\w-]+\.(py|md|json|toml|"
                             r"ya?ml|js|ts|css|html|txt|cfg|ini|lock|sh|ps1)$")
# Fence languages whose lines are shell commands, checked as commands.
SHELLS = {"bash", "sh", "shell", "console", "powershell", "pwsh", "ps1", "zsh"}


# Decides whether a backticked token claims that a file or folder exists.
def is_path_claim(token: str, root: Path) -> bool:
    """Skip URLs, globs, placeholders and owner/repo slugs; keep real paths."""
    if token.startswith(("http:", "https:")) or any(c in token for c in "*<>{}$"):
        return False  # a URL, glob or placeholder, not one real path
    if not LOOKS_LIKE_PATH.match(token):
        return False
    # With no extension and no trailing slash, it counts only if its first part
    # exists, which skips owner/repo slugs.
    first = re.split(r"[/\\]", token)[0]
    has_ext = "." in Path(token).name
    return token.endswith(("/", "\\")) or has_ext or (root / first).exists()


# Step 5: checks one path claim. Returns the problem, or None if the path is fine.
def check_path(token: str, root: Path) -> str | None:
    token = token.rstrip(".,:;)")  # drop punctuation that ends a sentence
    path = Path(token).expanduser()  # ~ means the home folder
    full = path if path.is_absolute() else root / path  # relative to CLAUDE.md
    if full.exists():
        return None
    if "/" not in token and "\\" not in token and any(root.rglob(token)):
        return None  # a bare file name that exists somewhere in the repo
    # A missing path that git ignores (build output, say) isn't an error.
    ignored = subprocess.run(["git", "check-ignore", "-q", token], cwd=root,
                             capture_output=True).returncode == 0
    return None if ignored else f"path {token!r} does not exist"


# Step 6: checks one line from a shell block: the program, then its target.
def check_command(line: str, root: Path) -> str | None:
    """Return a problem description, or None if the command looks runnable."""
    words = line.split("#")[0].split()  # drop a trailing comment, split into words
    if not words or words[0] in ("cd", "export", "set", "$env:", "#"):
        return None  # shell built-ins aren't programs on PATH
    first = words[0]
    if shutil.which(first) is None:
        return f"{first!r} is not on PATH"
    # python x.py or node x.js: the script must exist.
    if first in ("python", "python3", "py", "node") and len(words) > 1:
        script = words[1]  # the file to run, unless it's a flag
        if not script.startswith("-") and not (root / script).exists():
            return f"script {script!r} not found"
    # npm run x: x must be a script in package.json.
    if first == "npm" and words[1:2] == ["run"] and len(words) > 2:
        package = root / "package.json"
        scripts = (json.loads(package.read_text()).get("scripts", {})  # name -> command
                   if package.exists() else {})
        if words[2] not in scripts:
            return f"npm script {words[2]!r} not in package.json"
    # make x: x must be a target in the Makefile.
    if first == "make" and len(words) > 1:
        makefile = root / "Makefile"
        targets = (re.findall(r"^([\w.-]+):", makefile.read_text(), re.M)  # "name:" lines
                   if makefile.exists() else [])
        if words[1] not in targets:
            return f"make target {words[1]!r} not in Makefile"
    return None  # every check passed


# Step 4: reads CLAUDE.md line by line and sends each claim to the right check.
def check(claude_md: Path) -> int:
    root = claude_md.resolve().parent  # paths in CLAUDE.md are relative to its folder
    problems, checked, lang = [], 0, None  # lang: the open block's language, or None
    for n, line in enumerate(claude_md.read_text(encoding="utf-8").splitlines(), 1):
        # A fence line opens or closes a code block.
        fence = FENCE.match(line.strip())
        if fence:
            lang = None if lang is not None else fence.group(1).lower()  # close or open
            continue
        # Inside a shell block, each non-empty line is a command (step 6).
        if lang is not None:
            if lang in SHELLS and line.strip():
                checked += 1  # one more claim
                if problem := check_command(line.strip(), root):
                    problems.append((n, problem))
            continue  # lines in other code blocks are skipped
        # In prose, each backticked token that looks like a path is a claim (step 5).
        for token in TICKED.findall(line):
            if is_path_claim(token, root):
                checked += 1  # one more claim
                if problem := check_path(token, root):
                    problems.append((n, problem))
    # Step 7: print each problem with its line number, then a summary.
    for n, problem in problems:
        print(f"{claude_md}:{n}: {problem}")
    print(f"{checked} claims checked, {len(problems)} problem(s).")
    return 1 if problems else 0  # exit 1 fails CI or a pre-commit hook


# Check the CLAUDE.md named on the command line (default ./CLAUDE.md), exit with the result.
if __name__ == "__main__":
    sys.exit(check(Path(sys.argv[1] if len(sys.argv) > 1 else "CLAUDE.md")))
