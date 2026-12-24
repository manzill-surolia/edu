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


#   Good practice: Compare Claude's findings with each other: identical code flagged in one file and passed in another means one verdict is wrong; let a person pick which.

#   Bad practice: Trusting each finding on its own misses that the same line was flagged in receiving.py and passed in returns.py, so a wrong verdict reaches the comment.

def disagreements(review: dict, files: dict[str, list[Row]]) -> list[tuple[dict, Place]]:
    # Step 2:

    reported = {at for issue in review["local"] + review["integration"] for at in places(issue)}
    found = []
    for issue in review["local"]:
        # code_at(rows, line) gives the text of the reported line in the new version of its file.
        code = code_at(files.get(issue["file"], []), issue["line"])
        # A short line such as "return total" is the same everywhere and says nothing, so it is skipped.
        if len(code) < 20:
            continue
        # The same text on a line of any changed file that no issue names is the identical code that was approved.
        for path, rows in files.items():
            for line, _, text in rows:
                if line and text.strip() == code and (path, line) not in reported:
                    found.append((issue, (path, line)))
    return found


#   Good practice: Merge the lists of separate Claude passes in code: tag each finding with its pass and drop exact repeats, because the passes never see each other.

#   Bad practice: Posting both lists as they come names the same issue twice; dropping repeats by line alone loses a second, different bug on that line.

def merge(local: list[dict], across: list[dict], files: dict[str, list[Row]]) -> dict:
    # Step 6:

    review = {"local": [], "integration": [], "dropped": []}
    # known holds every key and place seen so far, so a later issue can be checked against it.
    known: set = set()
    # Sorted from CRITICAL down, so of two equal issues the worse one is kept.
    for issue in sorted(local, key=lambda one: SEVERITY.index(one["severity"])):
        # A repeat needs the same place, category and text: two different bugs can sit on one line.
        key = (*places(issue), issue["category"], one_line(issue["explanation"]))
        review["dropped" if key in known else "local"].append(dict(issue))
        known |= {key, *places(issue)}
    for issue in sorted(across, key=lambda one: SEVERITY.index(one["severity"])):
        # An issue of pass 2 has two places, from and to; frozenset() makes their order not matter.
        key = (frozenset(places(issue)), issue["category"], one_line(issue["explanation"]))
        # code_at(rows, line) reads both lines: same_code means pass 2 calls two identical lines an inconsistent_pattern.
        codes = {code_at(files.get(path, []), line) for path, line in places(issue)}
        same_code = issue["category"] == "inconsistent_pattern" and len(codes) == 1 and "" not in codes
        # That repeats pass 1 only when both lines are reported already; a broken contract never repeats, as only pass 2 sees it.
        repeat = key in known or (same_code and known.issuperset(places(issue)))
        review["dropped" if repeat else "integration"].append(dict(issue))
        known.add(key)

    for tag, issues in (("L", review["local"]), ("X", review["integration"])):
        for number, issue in enumerate(issues, 1):
            issue["id"] = f"{tag}{number}"
    for issue in review["integration"]:
        two = {path for path, _ in places(issue)}
        issue["one_file"] = len(two & set(files)) < 2  # not what pass 2 was asked for, so say it in the comment
        issue["same_files"] = [one["id"] for one in review["local"] if one["file"] in two]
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
