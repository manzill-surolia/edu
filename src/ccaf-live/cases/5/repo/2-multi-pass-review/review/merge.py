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


def disagreements(review: dict, files: dict[str, list[Row]]) -> list[tuple[dict, Place]]:
    # Step 2: Look for each reported line in the other files.
    #   Why: the same code reported in one file and not another was judged
    #   two ways.
    #   - Code can find that; a person has to settle it.
    reported = {at for issue in review["local"] + review["integration"] for at in places(issue)}
    found = []
    for issue in review["local"]:
        code = code_at(files.get(issue["file"], []), issue["line"])
        if len(code) < 20:  # "return total" is the same everywhere and says nothing
            continue
        found += [(issue, (path, line)) for path, rows in files.items() for line, _, text in rows
                  if line and text.strip() == code and (path, line) not in reported]
    return found


def merge(local: list[dict], across: list[dict], files: dict[str, list[Row]]) -> dict:
    # Step 6: Tag every issue with its pass, and drop what is there twice.
    #   Why: the pull request gets one comment, without repeats.
    #   - Two bugs can sit on one line: a repeat needs the same place,
    #     category and text.
    #   - Pass 2 on the same code in two files repeats only when both lines
    #     are reported already.
    #   - A broken contract never repeats: only pass 2 can see it.
    review = {"local": [], "integration": [], "dropped": []}
    known: set = set()
    for issue in sorted(local, key=lambda one: SEVERITY.index(one["severity"])):  # of two equal ones, keep the worse
        key = (*places(issue), issue["category"], one_line(issue["explanation"]))
        review["dropped" if key in known else "local"].append(dict(issue))
        known |= {key, *places(issue)}
    for issue in sorted(across, key=lambda one: SEVERITY.index(one["severity"])):
        key = (frozenset(places(issue)), issue["category"], one_line(issue["explanation"]))
        codes = {code_at(files.get(path, []), line) for path, line in places(issue)}
        same_code = issue["category"] == "inconsistent_pattern" and len(codes) == 1 and "" not in codes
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
