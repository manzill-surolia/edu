"""For review/multi_pass.py and the tests: a stand-in for the claude command, so the project runs without a key.

It is not Claude. It is a list of findings, written to act out the case study. It reports a finding only when every line
that the finding needs is in the text the code really sent. So take a file out of a request, and its findings are gone.

A request with many files and every question gets the uneven review of the case study: real findings for the first two
files, a shallow remark for files 6, 7, 9 and 10, and a bug that is reported in file 8 and not in file 12. We wrote it
that way. It measures nothing. Run with --live to see what Claude does."""

import re

INSIDE = [  # file, code on the line, what it says, the fix, category, severity
    ("adjustments", "difference = levels.on_hand(sku) - counted", "Wrong sign: counting 8 gives 12",
     "counted - on_hand", "logic_error", "HIGH"),
    ("alerts", "levels.on_hand(sku) < minimum", "Misses products at the minimum", "list it at the minimum too", "logic_error", "MEDIUM"),
    ("receiving", 'line.get("quantity") or 1', "A quantity of 0 counts as 1", 'line.get("quantity", 1)', "logic_error", "HIGH"),
    ("reservations", "if free(sku) > units", "The last free units can't be reserved", "free(sku) >= units", "logic_error", "HIGH"),
    ("returns", 'line.get("quantity") or 1', "A quantity of 0 counts as 1", 'line.get("quantity", 1)', "logic_error", "HIGH"),
    ("suppliers", "if signature and not", "A message without a signature is accepted", "refuse it when signature is None",
     "security_vulnerability", "CRITICAL"),
]
BETWEEN = [  # from (file, code), to (file, code), what it says, category, severity
    (("reservations", "return False"), ("orders", "except levels.OutOfStock"),
     "reserve() returns False now, but place() waits for OutOfStock: the order is confirmed without stock", "api_contract_break", "CRITICAL"),
    (("suppliers", 'line["cases"]'), ("receiving", 'levels.add(line["sku"], quantity)'),
     "The quantity leaves in cases and arrives as units: a case of 12 adds 1", "data_flow_error", "HIGH"),
    (("receiving", 'line.get("quantity") or 1'), ("returns", 'line.get("quantity") or 1'),
     "Both files have the same line with the same bug", "inconsistent_pattern", "MEDIUM"),
]
SHALLOW = {6: "Consider stricter types here", 7: "Consider more error handling", 9: "The report could be split up",
           10: "A data class might be clearer"}


def read(text: str) -> dict[str, list[tuple[int, str]]]:
    """{file: [(line, code)]}, as the request shows them."""
    by_file = {}
    # re.split() cuts the text at each "=== " line; a part's first line is its path, re.findall() gives its numbered lines.
    for part in re.split(r"^=== ", text, flags=re.M)[1:]:
        rows = [(int(n), code) for n, code in re.findall(r"^ *(\d+) [+ ] (.*)$", part, re.M)]
        by_file[part.split("\n", 1)[0]] = rows
    return by_file


def stand_in(command: list[str], text: str) -> dict:
    """What `claude -p ... --output-format json` prints, for the command and the text that the code sent."""
    files = read(text)

    def at(file: str, code: str) -> dict | None:
        # The first line of stock/<file>.py that holds the code, or None when no line does.
        for path, lines in files.items():
            if path == f"stock/{file}.py":
                for n, line in lines:
                    if code in line:
                        return {"file": path, "line": n}
        return None

    if '"from"' in command[-1]:  # the schema of pass 2
        issues = [{"from": at(*start), "to": at(*end), "explanation": says, "category": category, "severity": severity}
                  for start, end, says, category, severity in BETWEEN if at(*start) and at(*end)]
    else:
        issues = [{**at(file, code), "explanation": says, "suggested_fix": fix, "category": category, "severity": severity}
                  for file, code, says, fix, category, severity in INSIDE if at(file, code)]
        if len(files) > 5:  # too much for one answer: the uneven review
            number = {path: n for n, path in enumerate(files, 1)}
            issues = [issue for issue in issues if number[issue["file"]] in (1, 2, 8)]
            issues += [{"file": path, "line": 1, "explanation": SHALLOW[n], "suggested_fix": "none", "category": "logic_error",
                        "severity": "MEDIUM"} for path, n in number.items() if n in SHALLOW]
            issues.sort(key=lambda issue: number[issue["file"]])
    return {"type": "result", "subtype": "success", "is_error": False, "result": "", "structured_output": {"issues": issues}}
