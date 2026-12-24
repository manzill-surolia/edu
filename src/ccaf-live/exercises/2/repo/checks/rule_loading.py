"""Work out which rules in .claude/rules/ load, and for which files.

A rule with `paths` waits for a matching file; one without loads at once.
  - Globs are matched the way Claude Code matches them.
  - A session is followed file by file, as Claude reads and edits.

Run:
  python -m checks.rule_loading          works out which rules load, no
                                         key needed
  python -m checks.rule_loading --live   real Claude Code reads three
                                         files; a hook records what it
                                         loaded
"""

from __future__ import annotations

import re

from checks.team import PROJECT, check, read_frontmatter, split_frontmatter
from checks.team_memory import memory_at_launch
from explain import explained

RULES_FOLDER = PROJECT / ".claude" / "rules"
RULES = {path.name: read_frontmatter(path)[0].get("paths") for path in sorted(RULES_FOLDER.glob("*.md"))}


def matches(pattern: str, file: str) -> bool:
    """Does a `paths` glob match this file? Both are relative to the folder that holds .claude/."""
    brace = re.search(r"\{([^{}]*)\}", pattern)
    if brace:  # {ts,tsx} stands for one pattern per option
        return any(matches(pattern[:brace.start()] + option + pattern[brace.end():], file) for option in brace[1].split(","))

    #   Good practice: write a rule's paths with **/ to follow a file type anywhere (such as **/*.test.*), so Claude gets the rule wherever such a file lives.

    #   Bad practice: writing paths from memory and never testing them: a glob that misses a folder fails silently, and Claude works on those files without the rule.

    # Step 2:

    if "/" not in pattern:
        pattern = "**/" + pattern
    regex = ""
    # re.split() cuts the glob at each wildcard: **/ becomes any folders or none, ** anything, * any characters inside one folder name, ? one character.
    for part in re.split(r"(\*\*/|\*\*|\*|\?)", pattern.lstrip("/")):
        # Everything between the wildcards is matched as written, with re.escape(part).
        regex += {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(part, re.escape(part))
    # re.fullmatch() needs the whole path to fit; the (?:/.*)? at the end lets a pattern that matches a folder cover everything in it.
    return re.fullmatch(regex + "(?:/.*)?", file) is not None


def rules_for(file: str, rules: dict = RULES) -> list[str]:
    return [name for name, paths in rules.items() if paths and any(matches(p, file) for p in paths)]


def run_session(actions: list[tuple[str, str]], rules: dict = RULES, log=print) -> list[str]:
    """Follow one session. Returns the rules in context at the end, in the order they arrived."""
    context = [name for name, paths in rules.items() if not paths]
    log(f"[3] launch: {len(memory_at_launch('carla'))} CLAUDE.md + {', '.join(context) or 'no rule'}")
    for tool, file in actions:
        #   Good practice: let Claude change files with its own Read and Edit tools, not sed or other shell commands, so the rules scoped to those files load first.

        #   Bad practice: asking Claude to 'just run a sed over the API files': no API rule loads, so the change can break conventions Claude was never shown.

        # Step 3:

        new = [n for n in rules_for(file, rules) if n not in context] if tool in ("Read", "Edit", "Write") else []
        # A rule joins the context once and stays there for the rest of the session.
        context += new
        # The printed line names the call and the rules it brought in, or "nothing new".
        log(f"[3] {tool} {file}\n      -> {'loads ' + ', '.join(new) if new else 'nothing new'}")
    return context


#   Good practice: test rule globs with files that must get no rule as well as files that must, because a glob that is too wide fills Claude's context silently.

#   Bad practice: checking only the files a rule should match: a too-wide glob would load the API rule during work on the booking form, and nobody would notice.

# Step 4:

EXPECTED = {
    # A handler in src/api/ gets the API conventions, api.md, and nothing else.
    "src/api/bookings.ts": ["api.md"],
    # A test file outside src/api/ gets testing.md only, through its **/*.test.* glob.
    "src/lib/nights.test.ts": ["testing.md"],
    # A test file in src/api/ matches both globs, so it gets both rules.
    "src/api/bookings.test.ts": ["api.md", "testing.md"],
    # The last two must get no scoped rule: a glob that matched them would be too wide.
    "src/lib/nights.ts": [],
    "src/ui/BookingForm.tsx": [],
}


def main() -> None:
    say = explained({
        1: "A rule with paths waits until Claude works on a matching file. Without paths it loads in every session.",
        2: "Two stars cross folders, one star stays inside a folder. So a rule can follow a file type wherever it is.",
        3: "Reading, editing or writing a matching file loads its rule once. Changing it with a shell command does not.",
        4: "Compare with what we expect. The last two files prove the most, because no rule with paths may load for them.",
    })

    for name, paths in RULES.items():
        say(f"[1] {name}: {', '.join(paths) if paths else 'no paths, always loaded'}")
    for pattern, file in [("**/*.test.*", "src/lib/nights.test.ts"), ("src/lib/*.ts", "src/lib/old/nights.ts")]:
        say(f"[2] {pattern} {'matches' if matches(pattern, file) else 'does not match'} {file}")

    after_other = run_session([("Edit", "src/lib/nights.ts"), ("Bash sed -i", "src/api/bookings.ts")], log=say)
    after_edits = run_session([("Edit", "src/api/bookings.ts"), ("Edit", "src/api/bookings.test.ts")], log=say)

    results = {file: rules_for(file) for file in EXPECTED}
    for file, got in results.items():
        say(f"[4] {file}: {', '.join(got) or 'none'}")

    renamed = (RULES_FOLDER / "api.md").read_text(encoding="utf-8").replace("paths:", "globs:")
    mistyped = {**RULES, "api.md": split_frontmatter(renamed)[0].get("paths")}  # the same rule with the wrong field name
    check("both scoped rules have a `paths` field", bool(RULES["api.md"] and RULES["testing.md"]))
    check("each file gets exactly the rules it should", results == EXPECTED)
    check("editing other files loads no scoped rule", after_other == ["privacy.md"])
    check("editing API and test files loads both, once each", sorted(after_edits) == ["api.md", "privacy.md", "testing.md"])
    check("a misnamed field would load the rule at launch", [n for n, p in mistyped.items() if not p] == ["api.md", "privacy.md"])


async def live() -> None:
    """The InstructionsLoaded hook (checks/log_instructions.py) reports each load and its reason."""
    from checks.claude_code import claude_code

    for file in ("src/lib/nights.ts", "src/lib/nights.test.ts", "src/api/bookings.test.ts"):
        s = await claude_code(f"Read {file} with the Read tool, then stop. Open no other file.",
                              tools=["Read"], strict_mcp_config=True, max_turns=4)
        scoped = sorted(name for name, reason in s.loaded() if reason == "path_glob_match")
        opened = [i.get("file_path", "") for name, i, _ in s.calls if name == "Read"]
        print(f"\nlive read {file}: {', '.join(scoped) or 'no scoped rule'} loaded")
        if any(file not in path.replace("\\", "/") for path in opened) or not opened:
            print(f"      not a fair test: Claude opened {opened}")
            continue
        check("Claude Code loaded the predicted rules", scoped == EXPECTED[file])


if __name__ == "__main__":
    from claude_env import LIVE

    main()
    if LIVE:
        import asyncio

        asyncio.run(live())
