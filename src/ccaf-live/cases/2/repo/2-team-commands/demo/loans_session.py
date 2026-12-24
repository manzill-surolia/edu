"""For checks/team_commands.py: what the team types, Dana's conversation, and the replies of a scripted Claude.

The scripted subagent really searches and reads src/ through the tools. Its summary is put together from what the tools
returned, so it changes when the code changes. Which files to read, and the wording, are scripted."""

import json

from claude_env import reply, text, tool_use

# (the command, what somebody types after it)
TYPED = [("review", "src/api/loans.ts"), ("test:missing", "src/lib/due-date.ts dueDate"), ("commit-message", "LIB-42")]
IVY_TYPES = ("plain-words", "due dates")

AREA = "loans"
# Dana's conversation before she types /analyze-codebase loans, and what she asks after it.
EARLIER = [
    {"role": "user", "content": "From Monday on, a member with unpaid fines can't borrow. One check, in one place."},
    {"role": "assistant", "content": "Understood. First I need to know where the code looks up a member."},
]
QUESTION = "Which files do I change for the fines rule?"

READ = ["src/server.ts", "src/index.tsx", "src/api/loans.ts", "src/api/reservations.ts", "src/api/reminders.ts",
        "src/components/LoanForm.tsx", "src/lib/due-date.ts"]


def summary(messages: list, **_):
    """The subagent's last reply, made from the results of its Glob (g1) and its second Grep (g3)."""
    result = {}
    # Map each tool_use_id to its tool result's content, from the user messages whose content is a list of parts.
    for m in messages:
        if m["role"] == "user" and isinstance(m["content"], list):
            for part in m["content"]:
                result[part["tool_use_id"]] = part["content"]
    files = result["g1"].splitlines()
    copies = sorted({hit.split(":")[0] for hit in result["g3"].splitlines()})
    return reply("end_turn", text(json.dumps({
        "entry_points": ["src/index.tsx", "src/server.ts"],
        "total_files": len(files),
        "directories": {"src/api/": "one file per route", "src/components/": "the loan form", "src/lib/": "database, due dates"},
        "key_findings": [
            {"finding": "The loan form hangs without a network.", "files": ["src/components/LoanForm.tsx"],
             "action": "Catch the error in handleSubmit and show it.", "severity": "HIGH"},
            {"finding": f"The member look-up is written {len(copies)} times.", "files": copies,
             "action": "Move it to one findMember() in src/lib/.", "severity": "MEDIUM"},
        ]}, indent=1)))


SKILL = [
    reply("tool_use", tool_use("g1", "Glob", {"pattern": "src/**/*.{ts,tsx}"})),
    reply("tool_use", tool_use("g2", "Grep", {"pattern": "^import "}), tool_use("g3", "Grep", {"pattern": "FROM members"})),
    reply("tool_use", *[tool_use(f"r{n}", "Read", {"file_path": name}) for n, name in enumerate(READ)]),
    summary,
]
ANSWER = reply("end_turn", text("A new findMember() in src/lib/ for all three routes, and the fines check in loans.ts, "
                                "where members borrow."))
SCRIPT = [*SKILL, ANSWER]  # the skill, then the answer to QUESTION; the same replies with and without the fork
