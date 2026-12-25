"""
Two lists become one comment: tagged by pass, without repeats.

  merge(local, across, files)
      one review from both passes:
      {"local": [...], "integration": [...], "dropped": [...]}
  disagreements(review, files)
      the same line of code, reported in one file and not in another
  comment(review, open_ends, failed)
      the text for the pull request

The passes don't see each other's lists.
  - So code puts them together afterwards. It needs no Claude for that.
"""

from __future__ import annotations

import re

from review.diff import Row, code_at

SEVERITY = ["CRITICAL", "HIGH", "MEDIUM"]
Place = tuple[str, int]  # a file, and a line of its new version

# The rows of one file in the diff, as review/diff.py cuts them.
Rows = list[Row]

# Every changed file of the pull request: its path -> its rows.
ChangedFiles = dict[str, Rows]

# A disagreement: the reported issue, and the other place with the same code.
OpenEnd = tuple[dict, Place]


def place(at: dict) -> Place:
    return at["file"], at["line"]


def places(issue: dict) -> list[Place]:
    """One place for an issue of pass 1, two for an issue of pass 2."""
    return [place(issue["from"]), place(issue["to"])] if "from" in issue else [place(issue)]


#   Good practice: Compare the model's findings with each other: identical code flagged in one file and passed in another means one verdict is wrong; let a person pick which.

#   Bad practice: Trusting each finding on its own misses that the same line was flagged in receiving.py and passed in returns.py, so a wrong verdict reaches the comment.

# disagreements(): finds code reported in one file and passed in another, as pairs of the issue and the other place.
#   def disagreements(...)  makes a function with this name; main() in
#                           review/multi_pass.py runs it on a review
#   review: dict            input: a review from merge(), with "local"
#                           and "integration" lists of issues
#   files: ChangedFiles     input: every changed file and its rows:
#                           "stock/receiving.py" -> [(10, "+", ...)]
#   -> list[OpenEnd]        returns the pairs: an issue in
#                           stock/receiving.py:10, and the same code
#                           in ("stock/returns.py", 10)
def disagreements(review: dict, files: ChangedFiles) -> list[OpenEnd]:
    # Step 2:

    # We take the issues of both passes, pass 1 first (+ joins the two lists into a new one).
    all_issues = review["local"] + review["integration"]

    # reported starts as an empty set; it will hold every (file, line) that an issue names.
    reported = set()

    # We go through all the issues, one at a time.
    for issue in all_issues:
        # places() gives one place for an issue of pass 1 and two for one of pass 2; update() adds each of them to the set.
        reported.update(places(issue))

    # found starts as an empty list of the disagreements.
    found = []

    # We go through the issues of pass 1, one file each.
    for issue in review["local"]:
        # code_at(rows, line) gives the text of the reported line in the new version of its file; get() gives [] for a file not in the diff.
        #   files.get(issue["file"], [])  the rows of the issue's file
        #   issue["line"]                 the reported line: 10
        code = code_at(files.get(issue["file"], []), issue["line"])

        # A short line such as "return total" (under 20 characters) is the same everywhere and says nothing, so we skip it with continue.
        if len(code) < 20:
            continue

        # We look at every changed file and its rows.
        for path, rows in files.items():
            # We go through each row: its line number, its mark (not needed, so _) and its text.
            for line, _, text in rows:
                # The same text on a line of the new version that no issue names is identical code that was passed, so we append it with the issue.
                #   line                     0 for a deleted line, so False
                #   text.strip() == code     the same code as reported
                #   (path, line) not in ...  no issue names this place
                if line and text.strip() == code and (path, line) not in reported:
                    found.append((issue, (path, line)))

    # We return every disagreement found, for a person to settle.
    return found


#   Good practice: Merge the lists of separate review passes in code: tag each finding with its pass and drop exact repeats, because the passes never see each other.

#   Bad practice: Posting both lists as they come names the same issue twice; dropping repeats by line alone loses a second, different bug on that line.

# merge(): makes one review of the two passes' lists, each issue tagged with its pass, and exact repeats dropped.
#   def merge(...)       makes a function with this name; main() in
#                        review/multi_pass.py runs it after the passes
#   local: list[dict]    input: the issues of pass 1, one file each:
#                        {"file": "stock/alerts.py", "line": 10, ...}
#   across: list[dict]   input: the issues of pass 2, each with a "from"
#                        and a "to" place
#   files: ChangedFiles  input: every changed file and its rows
#   -> dict              returns {"local": [...], "integration": [...],
#                        "dropped": [...]}
def merge(local: list[dict], across: list[dict], files: ChangedFiles) -> dict:
    # Step 6:

    # review starts with three empty lists: the issues of pass 1, those of pass 2, and the repeats we drop.
    review = {"local": [], "integration": [], "dropped": []}

    # known holds every key and place seen so far, so a later issue can be checked against it.
    known: set = set()

    # sorted() puts the issues of pass 1 in order from CRITICAL down, so of two equal issues the worse one is kept.
    #   key=lambda one: ...  sorts by what this short function gives
    #   SEVERITY.index(...)  0 for CRITICAL, 1 for HIGH, 2 for MEDIUM
    for issue in sorted(local, key=lambda one: SEVERITY.index(one["severity"])):
        # A repeat needs the same place, category and text (one_line() evens out the spaces): two different bugs can sit on one line.
        #   (*places(issue), ...)  a tuple: the place, then the rest
        key = (*places(issue), issue["category"], one_line(issue["explanation"]))

        # If the key was seen before, the issue is a repeat (the whole key counts, not the line alone), so we append a copy, dict(issue), to "dropped".
        if key in known:
            review["dropped"].append(dict(issue))
        else:
            # If the key is new, the copy goes to "local", and the caller's issue is not changed.
            review["local"].append(dict(issue))

        # We add the key and the issue's place to known (`|=` merges a set into it; `*` lays the places out).
        known |= {key, *places(issue)}

    # The issues of pass 2 come next, again from CRITICAL down.
    for issue in sorted(across, key=lambda one: SEVERITY.index(one["severity"])):
        # An issue of pass 2 has two places, from and to; frozenset() makes their order not matter.
        key = (frozenset(places(issue)), issue["category"], one_line(issue["explanation"]))

        # code_at(rows, line) reads the code on both lines; the set keeps one text when both lines are the same.
        #   {... for path, line in ...}  a short for loop that makes a set
        #   files.get(path, [])          the rows of that file, [] if none
        codes = {code_at(files.get(path, []), line) for path, line in places(issue)}

        # same_code is True when pass 2 calls two identical lines (one text, not empty) an inconsistent_pattern.
        same_code = issue["category"] == "inconsistent_pattern" and len(codes) == 1 and "" not in codes

        # It is a repeat when its key is known, or when it is same_code and pass 1 reported both lines (issuperset()); a broken contract never repeats, as only pass 2 sees it.
        repeat = key in known or (same_code and known.issuperset(places(issue)))

        # A repeat goes to "dropped" as a copy (dict(issue)).
        if repeat:
            review["dropped"].append(dict(issue))
        else:
            # If it is no repeat, the copy goes to "integration".
            review["integration"].append(dict(issue))

        # We add the key to known.
        known.add(key)

    # We number the kept issues per pass: tag "L" for pass 1, "X" for pass 2.
    for tag, issues in (("L", review["local"]), ("X", review["integration"])):
        # enumerate(issues, 1) counts from 1, so the ids are L1, L2 ... and X1, X2 ...
        for number, issue in enumerate(issues, 1):
            # The f-string puts the tag and the number together: "L1".
            issue["id"] = f"{tag}{number}"

    # We go through the issues of pass 2 again.
    for issue in review["integration"]:
        # two is the set of the files the issue names (the braces are a short for loop that makes a set).
        two = {path for path, _ in places(issue)}

        # one_file is True when fewer than two of them are files of this pull request: not what pass 2 was asked for, so the comment says it.
        #   set(files)    the paths of the changed files
        #   two & ...     the files that are in both sets
        #   len(...) < 2  True when fewer than two are left
        issue["one_file"] = len(two & set(files)) < 2

        # same_files starts as an empty list of the ids of pass 1 issues in the same files, so a reader can look at them together.
        same_files = []

        # We go through the kept issues of pass 1.
        for one in review["local"]:
            # If that issue's file is one of the two files, we append its id: "L4".
            if one["file"] in two:
                same_files.append(one["id"])

        # We keep the list in the issue, under "same_files".
        issue["same_files"] = same_files

    # We return the merged review.
    return review


def one_line(text: object) -> str:
    """The text comes from Claude, and Claude has read somebody's code. Keep it on its line, and let it call nobody."""
    return re.sub(r"\s+", " ", str(text)).strip().rstrip(".").replace("<", "&lt;").replace("@", "@\u200b")


def comment(review: dict, open_ends: list[tuple[dict, Place]], failed: dict[str, str]) -> str:
    """The comment on the pull request, as Markdown."""
    def where(at: dict) -> str:
        return one_line(f"{at['file']}:{at['line']}")

    lines = [f"**Review: {len(review['local'])} local, {len(review['integration'])} cross-file**"]
    if failed:  # at the top: nobody may take a file that wasn't read for a clean one
        lines += ["", "**Not reviewed. Run all jobs again:**", ""]
        lines += [f"- {one_line(what)}: {one_line(why)}" for what, why in failed.items()]
    nothing = ["- nothing found" + (" in what was reviewed" if failed else "")]
    lines += ["", "**Pass 1: inside one file**", ""]
    lines += [f"- {i['id']} [{i['severity']}] {where(i)} {one_line(i['explanation'])}. Fix: {one_line(i['suggested_fix'])}"
              for i in review["local"]] or nothing
    lines += ["", "**Pass 2: between files**", ""]
    lines += [f"- {i['id']} [{i['severity']}] {where(i['from'])} -> {where(i['to'])}"
              + (f" (same files: {', '.join(i['same_files'])})" if i["same_files"] else "")
              + (" (not two files of this pull request: check it by hand)" if i["one_file"] else "")
              + f"\n  {one_line(i['explanation'])}" for i in review["integration"]] or nothing
    if open_ends:
        lines += ["", "**The same line, not reported there. Settle both together:**", ""]
        lines += [f"- {issue['id']} is about {where(issue)}, and {where({'file': path, 'line': line})} has the same code"
                  for issue, (path, line) in open_ends]
    return "\n".join(lines) + "\n"
