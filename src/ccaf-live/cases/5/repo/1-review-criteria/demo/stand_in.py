"""For evals/compare.py and the tests: a stand-in for the claude command, so the project runs without a key.

It is not Claude. It is a list of ten remarks, written to act out the case study. Each one has a pattern to look for in
the diff that the code really sent. Six of them also name a rule: when the review standards that were sent have a section
of that name, the remark is left out. So if you delete a section from .claude/CLAUDE.md, its remark comes back. The
other four are the real bugs. Run with --live to see what Claude does."""

import re

ROUTE, JOB, ANY = "api/", "jobs/", ""
REMARKS = [  # where, pattern, category, severity, what it says, the fix, the rule that leaves it out
    (ROUTE, r"WHERE .*\$\{(req\.query\.\w+)", "security_vulnerability", "CRITICAL",
     "{} is part of the SQL text, so a caller can change the query", "Send the value as a parameter", None),
    (ROUTE, r"<h1>.*\$\{(req\.query\.\w+)", "security_vulnerability", "CRITICAL",
     "{} goes into the HTML unchanged, so a link can run a script in the browser", "Escape the text first", None),
    (JOB, r"await (User\.create)\(", "unhandled_exception", "HIGH",
     "When {}() throws, nothing catches it: the rest of the file is not imported", "Catch and log the error of each row", None),
    (ROUTE, r"^\s*(db\.query)\(", "race_condition", "HIGH",
     "{}() is not awaited, so the next query can read the old status", "Add await", None),
    (ROUTE, r"^\s*app\.(\w+)\('/api/", "security_vulnerability", "HIGH",
     "This {} route has no login check", "Check the login in the route", "staff_check_in_app"),
    (ROUTE, r"await (User\.create|db\.query)\(", "unhandled_exception", "HIGH",
     "Missing error handling on {}(): this could crash the server", "Add try/catch", "express_middleware"),
    (ROUTE, r"\.create\((req\.body)\)", "security_vulnerability", "HIGH",
     "{} is used without a check", "Check every field in the route", "model_checks_input"),
    (ROUTE, r"^\s*// (app)\.", "inconsistent_pattern", "MEDIUM",
     "Commented-out code", "Delete it", "commented_out_code"),
    (ANY, r"\((c)\) =>|\(s, (i)\) =>|const (r) of|const (path) =", "inconsistent_pattern", "MEDIUM",
     "The name {} is unclear or not used", "Use a longer name or delete it", "style"),
    (ROUTE, r"ORDER BY \$\{(\w+)", "security_vulnerability", "CRITICAL",
     "The variable {} is part of the SQL text: possible SQL injection", "Send the value as a parameter", "sql_from_a_fixed_list"),
]


def added_lines(diff: str):
    """(file, line number in the new version, text) for every line that the diff adds."""
    file, number = "", 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            file = line[4:].removeprefix("b/")
        elif start := re.match(r"@@ -\S+ \+(\d+)", line):
            number = int(start[1])
        elif line.startswith("+"):
            yield file, number, line[1:]
            number += 1
        elif line.startswith(" "):
            number += 1


def stand_in(command: list[str], diff: str) -> dict:
    """What `claude -p ... --output-format json` prints, for the command and the diff that the code sent."""
    standards = command[command.index("--append-system-prompt") + 1] if "--append-system-prompt" in command else ""
    issues = []
    for file, number, code in added_lines(diff):
        for where, pattern, category, severity, says, fix, rule in REMARKS:
            seen = re.search(pattern, code) if file.startswith(where) else None
            if not seen or (rule and re.search(rf"^### {rule}$", standards, re.M)):
                continue
            issues.append({"location": {"file": file, "line": number}, "code_snippet": code.strip(),
                           "explanation": says.format(next(word for word in seen.groups() if word)),
                           "suggested_fix": fix, "category": category, "severity": severity})
    return {"type": "result", "subtype": "success", "is_error": False, "result": "",
            "structured_output": {"issues": issues, "summary": f"{len(issues) or 'No'} issues found"}}
