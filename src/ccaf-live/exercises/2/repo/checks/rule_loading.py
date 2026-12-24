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


# We define matches(): it says, as True or False (-> bool), whether a `paths` glob fits a file; both are paths from the folder that holds .claude/.
def matches(pattern: str, file: str) -> bool:
    # We look for a pair of braces such as {ts,tsx} in the pattern with re.search(); `brace` is None when there is none.
    brace = re.search(r"\{([^{}]*)\}", pattern)

    # If there are braces, each option stands for one pattern: we put each option in their place, call matches() again, and any() is True when one fits.
    if brace:
        return any(matches(pattern[:brace.start()] + option + pattern[brace.end():], file) for option in brace[1].split(","))

    #   Good practice: write a rule's paths with **/ to follow a file type anywhere (such as **/*.test.*), so the model gets the rule wherever such a file lives.

    #   Bad practice: writing paths from memory and never testing them: a glob that misses a folder fails silently, and the model works on those files without the rule.

    # Step 2:

    # If the pattern has no "/", we put "**/" in front of it, so a bare name such as *.md matches in any folder.
    if "/" not in pattern:
        pattern = "**/" + pattern

    # We start with an empty regular expression (regex) and build it up piece by piece below.
    regex = ""

    # re.split() cuts the glob at each wildcard and keeps the wildcards too (the round brackets in its pattern); lstrip("/") first drops a "/" at the start.
    for part in re.split(r"(\*\*/|\*\*|\*|\?)", pattern.lstrip("/")):
        # We add each part to regex with +=: the dict's .get() turns **/ into any folders or none, ** anything, * any characters in one folder name, ? one character; re.escape(part) keeps other text as written.
        regex += {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(part, re.escape(part))

    # re.fullmatch() needs the whole path to fit; the (?:/.*)? at the end lets a pattern that matches a folder cover everything in it.
    return re.fullmatch(regex + "(?:/.*)?", file) is not None


def rules_for(file: str, rules: dict = RULES) -> list[str]:
    return [name for name, paths in rules.items() if paths and any(matches(p, file) for p in paths)]


# We define run_session(): it follows one session's tool calls (actions) and returns the rules in context at the end, in the order they arrived (-> list[str]).
def run_session(actions: list[tuple[str, str]], rules: dict = RULES, log=print) -> list[str]:
    # The rules with no paths load at launch, so the context starts with them (the brackets are a short for loop).
    context = [name for name, paths in rules.items() if not paths]

    # With log() we print how many CLAUDE.md files memory_at_launch('carla') loads, and the rules already in context, or "no rule".
    log(f"[3] launch: {len(memory_at_launch('carla'))} CLAUDE.md + {', '.join(context) or 'no rule'}")

    # We go through the session's tool calls one by one: the tool's name and the file it works on.
    for tool, file in actions:
        #   Good practice: let the model change files with its own Read and Edit tools, not sed or other shell commands, so the rules scoped to those files load first.

        #   Bad practice: asking the model to 'just run a sed over the API files': no API rule loads, so the change can break conventions the model was never shown.

        # Step 3:

        # Only Read, Edit and Write load rules: rules_for(file, rules) gives the matching ones and we keep those not in context yet; any other tool, such as sed in Bash, loads none ([]).
        new = [n for n in rules_for(file, rules) if n not in context] if tool in ("Read", "Edit", "Write") else []

        # We add the new rules with +=: a rule joins the context once and stays there for the rest of the session.
        context += new

        # We print the call and the rules it brought in, or "nothing new" (an if … else inside the f-string).
        log(f"[3] {tool} {file}\n      -> {'loads ' + ', '.join(new) if new else 'nothing new'}")

    # We return the rules in context at the end, in the order they arrived.
    return context


#   Good practice: test rule globs with files that must get no rule as well as files that must, because a glob that is too wide fills the model's context silently.

#   Bad practice: checking only the files a rule should match: a too-wide glob would load the API rule during work on the booking form, and nobody would notice.

# Step 4:

# We list the rules each file must get: a handler in src/api/ api.md, a test elsewhere testing.md (**/*.test.*), a test in src/api/ both, the last two none (a glob that matched them is too wide).
EXPECTED = {
    "src/api/bookings.ts": ["api.md"],
    "src/lib/nights.test.ts": ["testing.md"],
    "src/api/bookings.test.ts": ["api.md", "testing.md"],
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
