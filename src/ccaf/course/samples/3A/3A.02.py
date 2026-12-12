"""3A.02 · The Tool System — Reads, Bash, Edits, and Web Search

Problem: After a Claude Code session you see the outcome, not how it got there:
which tools Claude chose, how many calls failed, and whether it ever tried to
edit a file it hadn't read, which is how work it never saw gets overwritten.

Solution: Claude Code works through a small set of built-in tools, each with one
job: find, read, change, run, web or delegate (listed below). Edit and Write
refuse a file Claude hasn't read in this session; that rule, read before edit,
stops Claude from overwriting work it hasn't seen. This script audits your own
sessions offline. It reads a session transcript, counts the tools Claude chose,
counts failed calls, and lists any edit made to a file the session never read.
Transcripts live in ~/.claude/projects/<project>/<session-id>.jsonl. Their
format is internal to Claude Code and can change, so treat this as a learning
aid, not an API.

Flow:
  Find:   newest transcript for this folder -> read one JSON line at a time
  Audit:  record tool_use -> Read/Write marks file seen -> flag unseen edits -> count errors
  Report: calls by job -> failed calls -> read-before-edit verdict

The built-in tools, by job:
  find      Glob (names), Grep (contents)
  read      Read
  change    Edit (exact replacement), Write (whole file), NotebookEdit
  run       Bash / PowerShell
  web       WebSearch, WebFetch
  delegate  Agent (a subagent with its own context)

Run: python 3A.02.py [transcript.jsonl]
  (default: the newest transcript for the current directory's project)
"""

# Standard library only: the audit reads files on disk and never calls Claude.
import json                      # each transcript line is one JSON entry
import re                        # builds the project folder name from a path
import sys                       # the transcript argument, and exit messages
from collections import Counter  # tallies tools, jobs and errors
from pathlib import Path

# Claude Code's tools grouped by job, plus a few related names that can appear
# in transcripts. Anything not listed counts as "other".
GROUPS = {
    "find": {"Glob", "Grep"},                                  # search names, contents
    "read": {"Read"},                                          # read one file
    "change": {"Edit", "Write", "NotebookEdit", "MultiEdit"},  # change files
    "run": {"Bash", "PowerShell", "Monitor"},                  # run commands
    "web": {"WebSearch", "WebFetch"},                          # search and fetch pages
    "delegate": {"Agent", "Task", "SendMessage"},              # hand work to subagents
}
# Write is left out of EDITS: it can create a new file, so it needs no Read first.
EDITS = {"Edit", "MultiEdit", "NotebookEdit"}  # these need a prior Read


# Names the job a tool belongs to. MCP tools (mcp__server__tool) get their own group.
def group_of(tool: str) -> str:
    if tool.startswith("mcp__"):
        return "mcp"
    return next((g for g, names in GROUPS.items() if tool in names), "other")  # first match


# Normalises a path, so C:\x\File.py and c:/x/file.py count as the same file.
def norm(path: str) -> str:
    return path.replace("\\", "/").lower()


# Step 1: finds the newest transcript for the current folder's project, or for
# any project if this folder has none.
def newest_transcript() -> Path:
    projects = Path.home() / ".claude" / "projects"
    # Each project folder is named after its path, with every character that
    # isn't a letter or digit replaced by "-".
    key = re.sub(r"[^A-Za-z0-9]", "-", str(Path.cwd().resolve()))
    folder = projects / key
    pool = list(folder.glob("*.jsonl")) or list(projects.glob("*/*.jsonl"))  # else: all
    if not pool:
        sys.exit(f"No transcripts found under {projects}")
    return max(pool, key=lambda p: p.stat().st_mtime)  # the most recently written


# Reads one transcript and prints the tool mix, the failures and any blind edits.
def audit(path: Path) -> None:
    calls: dict[str, dict] = {}  # tool_use id -> {name, sub: made inside a subagent?}
    errors: Counter = Counter()  # tool name -> failed calls
    seen, blind_edits = set(), []  # files read or written so far; edits to unseen files
    # Step 2: a transcript is JSON Lines, one entry per line, in the order it happened.
    for line in path.open(encoding="utf-8"):
        entry = json.loads(line)  # one transcript entry
        content = (entry.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue  # a plain-text message carries no tool blocks
        for block in content:
            # Step 3: record each tool call by id, so its result can be matched later.
            if block.get("type") == "tool_use":
                name, args = block["name"], block.get("input") or {}
                # isSidechain is true for calls made inside a subagent.
                calls[block["id"]] = {"name": name, "sub": entry.get("isSidechain")}
                file = norm(args.get("file_path") or args.get("notebook_path") or "")
                # Step 4: a Read or a Write means the session has seen the file.
                if name in ("Read", "Write"):
                    seen.add(file)  # Write creates the file, so it counts as seen
                # Step 5: an edit to a file never seen breaks read before edit.
                elif name in EDITS and file not in seen:
                    blind_edits.append(file)
            # Step 6: count failed calls under the tool that made them.
            elif block.get("type") == "tool_result" and block.get("is_error"):
                call = calls.get(block.get("tool_use_id"), {"name": "?"})  # its call
                errors[call["name"]] += 1

    # Step 7: total the calls per tool, and count those made inside subagents.
    tools = Counter(c["name"] for c in calls.values())
    in_subagents = sum(1 for c in calls.values() if c["sub"])  # calls by subagents
    # Header: which transcript, and how many calls it holds.
    print(f"Transcript: {path}")
    print(f"{len(calls)} tool calls ({in_subagents} inside subagents)\n")
    # Fold the per-tool counts into one count per job.
    by_group = Counter()
    for name, n in tools.items():
        by_group[group_of(name)] += n
    # One row per job, busiest first, naming each tool with its count.
    for group, n in by_group.most_common():
        names = ", ".join(f"{t}×{tools[t]}" for t in sorted(tools)  # e.g. Read×4
                          if group_of(t) == group)
        print(f"  {group:<9}{n:>4}  {names}")
    # Step 8: the failed calls, if there were any.
    if errors:
        print("\nFailed calls:", ", ".join(f"{t}×{n}" for t, n in errors.items()))
    # Step 9: the read-before-edit verdict. Claude Code itself rejects blind edits.
    print("\nRead before edit:",
          "every edited file was read first" if not blind_edits  # the good case
          else f"{len(blind_edits)} edit(s) to unread files, which Claude Code "
               f"rejects: {sorted(set(blind_edits))}")


# Audit the transcript named on the command line, or the newest one for this folder.
if __name__ == "__main__":
    audit(Path(sys.argv[1]) if len(sys.argv) > 1 else newest_transcript())
