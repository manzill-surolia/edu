"""3A.04 · Adding and Managing Context Effectively

Problem: Everything Claude Code loads at launch costs context in every session,
before you type a word, and you can't see how much that is or which files are
paying for it. A CLAUDE.md that grows past about 200 lines, or a chain of
@imports, takes that space from every conversation.

Solution: This report shows the launch cost for the current folder, and which
files wait until they're needed. At launch: the managed, user and project
CLAUDE.md files, CLAUDE.local.md, rules without `paths:`, @imports (up to 4 hops
deep) and the first 200 lines / 25 KB of auto memory's MEMORY.md. On demand:
CLAUDE.md files in subfolders (loaded when Claude reads a file there), rules with
`paths:` (when Claude reads a matching file) and skills (descriptions at launch,
body when used). Block HTML comments are stripped before injection, so they're
not counted, and token counts are a rough 4-characters-per-token estimate. What
isn't needed in every session belongs in the on-demand places; during a session,
manage the rest with the commands below.

Flow:
  At launch: managed + user files -> root to cwd folders -> rules without paths -> @imports (4 hops)
  Count:     strip HTML comments -> lines + ~tokens -> MEMORY.md (200 lines) -> total tokens
  On demand: rules with paths -> subfolder CLAUDE.md files

Managing context during a session:
  @path/to/file      pull one file into the conversation
  /context           see what's using the context window right now
  /compact <focus>   summarise the conversation, keeping what <focus> names
  /clear             start fresh when you switch to an unrelated task
  --add-dir <dir>    give Claude access to another directory
  subagents          do heavy reading in a separate context, return a summary

Run: python 3A.04.py [project-dir]  (default: the current directory)
"""

# Standard library only: the report reads files and asks git for the repo root.
import platform    # which OS, to find the managed CLAUDE.md
import re          # @imports, HTML comments and frontmatter
import subprocess  # git rev-parse, for the project root
import sys         # the optional project-dir argument
from pathlib import Path

# What the report looks for in each file.
LINE_LIMIT = 200  # the docs' target size for one CLAUDE.md
IMPORT = re.compile(r"(?<![\w`])@((?:~|\.{1,2})?[\w./\\-]+)")  # an @path import
COMMENT = re.compile(r"<!--.*?-->", re.S)  # block HTML comments, stripped before loading
# Where IT deploys the organisation-wide managed CLAUDE.md on each OS.
MANAGED = {
    "Windows": Path(r"C:\Program Files\ClaudeCode\CLAUDE.md"),
    "Darwin": Path("/Library/Application Support/ClaudeCode/CLAUDE.md"),  # macOS
    "Linux": Path("/etc/claude-code/CLAUDE.md"),
}


# Step 5: the text Claude actually sees, so stripped comments aren't counted.
def visible_text(path: Path) -> str:
    """The text Claude sees: HTML comments outside code fences removed."""
    text = path.read_text(encoding="utf-8", errors="replace")
    parts = re.split(r"(```.*?```)", text, flags=re.S)  # keep code fences apart
    return "".join(p if p.startswith("```") else COMMENT.sub("", p) for p in parts)


# True for a rule whose frontmatter has `paths:`: it loads on demand, not at launch.
def has_paths_frontmatter(path: Path) -> bool:
    text = path.read_text(encoding="utf-8", errors="replace")
    match = re.match(r"---\s*\n(.*?)\n---", text, re.S)  # the leading --- block
    return bool(match and re.search(r"^paths\s*:", match.group(1), re.M))


# Step 4: follows @imports, which load with the file that names them.
def with_imports(path: Path, depth=0, seen=None) -> list[tuple[Path, int]]:
    """The file plus everything it @imports, to the documented 4-hop limit."""
    seen = seen if seen is not None else set()
    if path in seen or not path.is_file():
        return []  # already counted, or the file doesn't exist
    seen.add(path)
    found = [(path, depth)]  # this file, at its import depth
    if depth < 4:
        # An @ inside a code span or fence isn't an import, so drop those first.
        prose = re.sub(r"```.*?```|`[^`]*`", "", visible_text(path), flags=re.S)
        for ref in IMPORT.findall(prose):
            # A relative import starts from the importing file's folder.
            target = Path(ref).expanduser()
            target = target if target.is_absolute() else path.parent / target
            found += with_imports(target.resolve(), depth + 1, seen)  # one hop deeper
    return found


# Shortens a path for display: . for the project, ~ for the home folder.
def show(path: Path, cwd: Path) -> str:
    for base, prefix in ((cwd, "."), (Path.home(), "~")):
        if path.is_relative_to(base):  # inside the project, or home?
            return str(Path(prefix) / path.relative_to(base))
    return str(path)  # anywhere else: the full path


# The git repo root, which names the project's auto-memory folder.
def project_root(start: Path) -> Path:
    try:
        # git prints the repo's top folder; check=True raises outside a repo.
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start,
                             capture_output=True, text=True, check=True).stdout
        return Path(out.strip()).resolve()  # the repo's top folder
    except (OSError, subprocess.CalledProcessError):
        return start  # not a git repo, or no git: use the folder itself


# Lists the at-launch files in load order with their cost, then the on-demand files.
def report(cwd: Path) -> None:
    home = Path.home() / ".claude"  # the user's Claude Code folder
    launch: list[tuple[str, Path]] = []  # (scope, file) in load order
    # Step 1: managed policy first, then the user's CLAUDE.md and rules without paths.
    managed = MANAGED.get(platform.system())
    if managed and managed.exists():
        launch.append(("managed", managed))
    launch.append(("user", home / "CLAUDE.md"))  # ~/.claude/CLAUDE.md
    launch += [("user rule", p) for p in sorted((home / "rules").rglob("*.md"))
               if not has_paths_frontmatter(p)]
    # Step 2: each folder from the filesystem root down to cwd. CLAUDE.local.md
    # comes right after CLAUDE.md in the same folder.
    for folder in reversed([cwd, *cwd.parents]):  # root first, cwd last
        for name in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md"):
            launch.append(("local" if "local" in name else "project", folder / name))
    # Step 3: the project's rules without `paths:` load at launch as well.
    rules = sorted((cwd / ".claude" / "rules").rglob("*.md"))
    launch += [("rule", p) for p in rules if not has_paths_frontmatter(p)]
    # Auto memory lives in a folder named after the repo root's path.
    key = re.sub(r"[^A-Za-z0-9]", "-", str(project_root(cwd)))
    memory = home / "projects" / key / "memory" / "MEMORY.md"

    total, seen = 0, set()  # a file reached twice (e.g. ~ is an ancestor) loads once
    print(f"Loaded at launch for {cwd}\n")
    print(f"  {'scope':<10}{'lines':>6}{'~tokens':>9}  file")
    for scope, path in launch:
        # Step 4: each file brings its @imports along, indented by depth.
        for file, depth in with_imports(path.resolve(), seen=seen):
            # Steps 5-6: count only the visible text: lines, and ~4 characters a token.
            text = visible_text(file)
            lines, tokens = text.count("\n") + 1, len(text) // 4
            total += tokens
            name = ("  " * depth + "@ " if depth else "") + show(file, cwd)  # indent imports
            warn = "  <- over 200 lines" if lines > LINE_LIMIT else ""  # flag big files
            print(f"  {scope if not depth else 'import':<10}{lines:>6}"
                  f"{tokens:>9}  {name}{warn}")
    # Step 7: auto memory loads its first 200 lines, capped at 25 KB.
    if memory.exists():
        text = "\n".join(memory.read_text(encoding="utf-8").splitlines()[:200])
        tokens = len(text[:25_000]) // 4  # only the first 25 KB count
        total += tokens
        print(f"  {'memory':<10}{text.count(chr(10)) + 1:>6}{tokens:>9}  "
              f"{show(memory, cwd)}")
    # Step 8: the total, paid in every session before you type anything.
    print(f"\n  Total: about {total:,} tokens before your first prompt.\n")

    # Files that wait until Claude reads something they cover.
    print("Loaded on demand")
    # Step 9: rules with `paths:` load when Claude reads a matching file.
    lazy = [("rule", p) for p in rules if has_paths_frontmatter(p)]
    # Step 10: subfolder CLAUDE.md files load when Claude reads a file in their folder.
    skip = {".git", "node_modules", ".venv", "__pycache__", ".claude"}  # not searched
    nested = [p for p in cwd.rglob("CLAUDE.md")
              if p.parent != cwd and not skip & set(p.relative_to(cwd).parts)]
    lazy += [("subfolder", p) for p in sorted(nested)[:20]]  # show at most 20
    for scope, path in lazy:
        print(f"  {scope:<10}{show(path, cwd)}")
    # Say so when nothing waits on demand.
    if not lazy:
        print("  (nothing found)")


# Report on the folder named on the command line, or the current one.
if __name__ == "__main__":
    report(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve())
