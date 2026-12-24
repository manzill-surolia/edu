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


def place(at: dict) -> Place:
    return at["file"], at["line"]


def places(issue: dict) -> list[Place]:
    """One place for an issue of pass 1, two for an issue of pass 2."""
    return [place(issue["from"]), place(issue["to"])] if "from" in issue else [place(issue)]


#   Good practice: Compare the model's findings with each other: identical code flagged in one file and passed in another means one verdict is wrong; let a person pick which.

#   Bad practice: Trusting each finding on its own misses that the same line was flagged in receiving.py and passed in returns.py, so a wrong verdict reaches the comment.

# We define disagreements(): it finds code reported in one file and passed in another, as pairs (the issue, the other place) (-> list[tuple[dict, Place]]).
def disagreements(review: dict, files: dict[str, list[Row]]) -> list[tuple[dict, Place]]:
    # Step 2:

    # reported is the set of every (file, line) that an issue of either pass names; places() gives one place or two (the braces are a short for loop that makes a set).
    reported = {at for issue in review["local"] + review["integration"] for at in places(issue)}

    # found starts as an empty list of the disagreements.
    found = []

    # We go through the issues of pass 1, one file each.
    for issue in review["local"]:
        # code_at(rows, line) gives the text of the reported line in the new version of its file; get() gives [] for a file not in the diff.
        code = code_at(files.get(issue["file"], []), issue["line"])

        # A short line such as "return total" (under 20 characters) is the same everywhere and says nothing, so we skip it with continue.
        if len(code) < 20:
            continue

        # We look at every changed file and its rows.
        for path, rows in files.items():
            # We go through each row: its line number, its mark (not needed, so _) and its text.
            for line, _, text in rows:
                # The same text on a line of the new version (line is 0 for a deleted one) that no issue names is identical code that was passed, so we append it with the issue.
                if line and text.strip() == code and (path, line) not in reported:
                    found.append((issue, (path, line)))

    # We return every disagreement found, for a person to settle.
    return found


#   Good practice: Merge the lists of separate review passes in code: tag each finding with its pass and drop exact repeats, because the passes never see each other.

#   Bad practice: Posting both lists as they come names the same issue twice; dropping repeats by line alone loses a second, different bug on that line.

# We define merge(): it makes one review of the two passes' lists, as a dict with "local", "integration" and "dropped" (-> dict).
def merge(local: list[dict], across: list[dict], files: dict[str, list[Row]]) -> dict:
    # Step 6:

    # review starts with three empty lists: the issues of pass 1, those of pass 2, and the repeats we drop.
    review = {"local": [], "integration": [], "dropped": []}

    # known holds every key and place seen so far, so a later issue can be checked against it.
    known: set = set()

    # sorted() puts the issues of pass 1 in order from CRITICAL down (SEVERITY.index gives 0, 1, 2), so of two equal issues the worse one is kept.
    for issue in sorted(local, key=lambda one: SEVERITY.index(one["severity"])):
        # A repeat needs the same place, category and text (one_line() evens out the spaces): two different bugs can sit on one line.
        key = (*places(issue), issue["category"], one_line(issue["explanation"]))

        # A key seen before goes to "dropped", a new one to "local"; dict(issue) appends a copy, so the caller's issue is not changed.
        review["dropped" if key in known else "local"].append(dict(issue))

        # We add the key and the issue's place to known (`|=` merges a set into it; `*` lays the places out).
        known |= {key, *places(issue)}

    # The issues of pass 2 come next, again from CRITICAL down.
    for issue in sorted(across, key=lambda one: SEVERITY.index(one["severity"])):
        # An issue of pass 2 has two places, from and to; frozenset() makes their order not matter.
        key = (frozenset(places(issue)), issue["category"], one_line(issue["explanation"]))

        # code_at(rows, line) reads the code on both lines; the set keeps one text when both lines are the same.
        codes = {code_at(files.get(path, []), line) for path, line in places(issue)}

        # same_code is True when pass 2 calls two identical lines (one text, not empty) an inconsistent_pattern.
        same_code = issue["category"] == "inconsistent_pattern" and len(codes) == 1 and "" not in codes

        # It is a repeat when its key is known, or when it is same_code and pass 1 reported both lines (issuperset()); a broken contract never repeats, as only pass 2 sees it.
        repeat = key in known or (same_code and known.issuperset(places(issue)))

        # A repeat goes to "dropped", the rest to "integration", as a copy (dict(issue)).
        review["dropped" if repeat else "integration"].append(dict(issue))

        # We add the key to known.
        known.add(key)

    # We number the kept issues per pass: tag "L" for pass 1, "X" for pass 2.
    for tag, issues in (("L", review["local"]), ("X", review["integration"])):
        # enumerate(issues, 1) counts from 1, so the ids are L1, L2 ... and X1, X2 ...
        for number, issue in enumerate(issues, 1):
            issue["id"] = f"{tag}{number}"

    # We go through the issues of pass 2 again.
    for issue in review["integration"]:
        # two is the set of the files the issue names.
        two = {path for path, _ in places(issue)}

        # one_file is True when fewer than two of them are files of this pull request (`&` keeps what is in both sets): not what pass 2 was asked for, so the comment says it.
        issue["one_file"] = len(two & set(files)) < 2

        # same_files lists the ids of the pass 1 issues in the same files, so a reader can look at them together.
        issue["same_files"] = [one["id"] for one in review["local"] if one["file"] in two]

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
