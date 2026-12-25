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

# One tool call of a session: the tool and its file, ("Edit", "src/lib/nights.ts").
FileCall = tuple[str, str]

# A session: its tool calls, in the order they are made.
SessionCalls = list[FileCall]


# matches(): says whether a `paths` glob fits a file; both are paths
# from the folder that holds .claude/.
#   def matches(...)  makes a function with this name; rules_for() and
#                     main() call it, and it calls itself for {a,b}
#   pattern: str      input: the glob, "**/*.test.*"
#   file: str         input: the file, "src/lib/nights.test.ts"
#   -> bool           returns True when the glob fits the file
def matches(pattern: str, file: str) -> bool:
    # We look for a pair of braces such as {ts,tsx} in the pattern with re.search(); `brace` is None when there is none.
    #   r"\{([^{}]*)\}"  braces with no braces inside them
    #   ( ... )          keeps what is between them: brace[1] is "ts,tsx"
    brace = re.search(r"\{([^{}]*)\}", pattern)

    # If there are braces, each option in them stands for one pattern of its own, and we try them in turn.
    if brace:
        # We cut the text between the braces at each comma with split(): "ts,tsx" gives ["ts", "tsx"].
        options = brace[1].split(",")

        # The text before the braces: pattern[:brace.start()] stops at the "{".
        before_braces = pattern[:brace.start()]

        # The text after the braces: pattern[brace.end():] starts after the "}".
        after_braces = pattern[brace.end():]

        # We go through the options one by one, in their order.
        for option in options:
            # We put this option in the braces' place: "src/*.{ts,tsx}" gives "src/*.ts".
            one_pattern = before_braces + option + after_braces

            # If this pattern fits (matches() calls itself), one option is enough: we return True and try no more.
            if matches(one_pattern, file):
                return True

        # No option fits, so we return False.
        return False

    #   Good practice: write a rule's paths with **/ to follow a file type anywhere (such as **/*.test.*), so the model gets the rule wherever such a file lives.

    #   Bad practice: writing paths from memory and never testing them: a glob that misses a folder fails silently, and the model works on those files without the rule.

    # Step 2:

    # If the pattern has no "/", we put "**/" in front of it, so a bare name such as *.md matches in any folder.
    if "/" not in pattern:
        pattern = "**/" + pattern

    # We start with an empty regular expression (regex) and build it up piece by piece below.
    regex = ""

    # lstrip("/") drops a "/" at the start of the glob, if there is one.
    glob = pattern.lstrip("/")

    # re.split() cuts the glob at each wildcard and keeps the wildcards too (the round brackets in its pattern).
    #   \*\*/|\*\*|\*|\?  a wildcard: **/ or ** or * or ?
    #   ( ... )           keeps each wildcard as a part of its own
    #   parts             "**/*.test.*" gives "", "**/", "", "*", ".test.",
    #                     "*", ""
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", glob)

    # We go through the parts one by one, in their order.
    for part in parts:
        # re.escape() writes the part so that a regex reads it as plain text: ".test." becomes "\.test\.".
        as_written = re.escape(part)

        # We add the part's regex to regex with +=: the dict's .get() turns each wildcard into its regex, and any other part stays as_written.
        #   "**/": "(?:.*/)?"  any folders, or none
        #   "**": ".*"         anything at all
        #   "*": "[^/]*"       any characters inside one folder name
        #   "?": "[^/]"        one character, never a "/"
        #   .get(part, ...)    the regex of this part; as_written when
        #                      the part is no wildcard
        regex += {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(part, as_written)

    # re.fullmatch() needs the whole path to fit; the (?:/.*)? at the end lets a pattern that matches a folder cover everything in it.
    #   regex + "(?:/.*)?"  the regex, then a "/" and anything, or nothing
    #   is not None         True when fullmatch() found a match
    return re.fullmatch(regex + "(?:/.*)?", file) is not None


def rules_for(file: str, rules: dict = RULES) -> list[str]:
    return [name for name, paths in rules.items() if paths and any(matches(p, file) for p in paths)]


# run_session(): follows one session's tool calls and returns the rules
# in context at the end, in the order they arrived.
#   def run_session(...)   makes a function with this name; main() runs
#                          it for two sessions
#   actions: SessionCalls  input: the session's tool calls,
#                          [("Edit", "src/api/bookings.ts"), ...]
#   rules: dict = RULES    input: each rule -> its paths, or None:
#                          {"privacy.md": None, ...}; RULES when left out
#   log=print              where the [3] lines go; main() passes say
#   -> list[str]           returns the rules in context:
#                          ["privacy.md", "api.md", "testing.md"]
def run_session(actions: SessionCalls, rules: dict = RULES, log=print) -> list[str]:
    # The context starts as an empty list.
    context = []

    # We go through each rule's name and its paths.
    for name, paths in rules.items():
        # A rule with no paths loads at launch, so we add it to the context now.
        if not paths:
            context.append(name)

    # memory_at_launch() gives the CLAUDE.md files that Carla's session loads at launch.
    launch_files = memory_at_launch("carla")

    # We count them with len().
    launch_count = len(launch_files)

    # We join the names of the rules already in context with ", ".
    loaded_at_launch = ", ".join(context)

    # If no rule is in context, the joined text is empty, so we write "no rule" instead.
    if not loaded_at_launch:
        loaded_at_launch = "no rule"

    # With log() we print how many CLAUDE.md files load at launch, and the rules already in context.
    log(f"[3] launch: {launch_count} CLAUDE.md + {loaded_at_launch}")

    # We go through the session's tool calls one by one: the tool's name and the file it works on.
    for tool, file in actions:
        #   Good practice: let the model change files with its own Read and Edit tools, not sed or other shell commands, so the rules scoped to those files load first.

        #   Bad practice: asking the model to 'just run a sed over the API files': no API rule loads, so the change can break conventions the model was never shown.

        # Step 3:

        # new starts empty: a tool other than Read, Edit or Write, such as sed in Bash, loads no rule.
        new = []

        # Only Read, Edit and Write load rules: Claude Code loads a rule when its own file tools touch a matching file.
        if tool in ("Read", "Edit", "Write"):
            # rules_for(file, rules) gives the rules whose paths fit this file.
            fitting = rules_for(file, rules)

            # We go through those rules one by one, in their order.
            for rule in fitting:
                # A rule not in context yet is new, so we add it to new; one already loaded doesn't load twice.
                if rule not in context:
                    new.append(rule)

        # We add the new rules with +=: a rule joins the context once and stays there for the rest of the session.
        context += new

        # If the call brought new rules, we name them.
        if new:
            # We join their names with ", " and put "loads " in front: "loads api.md".
            brought = "loads " + ", ".join(new)
        else:
            # If not, we write "nothing new".
            brought = "nothing new"

        # We print the call and what it brought with log().
        log(f"[3] {tool} {file}\n      -> {brought}")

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
