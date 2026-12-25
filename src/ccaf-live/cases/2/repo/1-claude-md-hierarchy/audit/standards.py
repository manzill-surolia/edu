"""
Who gets each team standard, and did moving them out of ~ lose any?

  who_gets(standards, machines)    per topic: who gets it, and which files
  check_move(standards, machines)  lost, doubled, left at home, git-ignored

A standard is one bullet line.
  - It counts only when it is there word for word.
  - This compares text; it never asks Claude whether it follows the line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from audit.memory_loader import Loaded, Machine, Repo, at_launch, on_open, rules, split_rule, visible

PERSONAL = "Only for me"  # the heading people use for their own taste; everything else is for the team

# The team's standards: each topic (a heading) -> its bullet lines.
Standards = dict[str, list[str]]


def by_topic(text: str) -> dict[str, list[str]]:
    """{heading: its bullet lines}. A bullet that goes on over an indented line is joined to one line."""
    topics: dict[str, list[str]] = {"no heading": []}
    lines = topics["no heading"]
    for line in re.sub(r"^```.*?^```", "", text, flags=re.S | re.M).splitlines():  # an example in code is no standard
        if line.startswith("#"):
            lines = topics.setdefault(line.lstrip("# ").strip(), [])
        elif bullet := re.match(r"[-*+] +(.+)", line):
            lines.append(bullet[1].strip())
        elif line.startswith("  ") and lines:
            lines[-1] += " " + line.strip()
    return {topic: found for topic, found in topics.items() if found}


def team_standards(memory_file: Path) -> dict[str, list[str]]:
    """The team's standards in one person's CLAUDE.md, by topic: every heading but PERSONAL."""
    found = {topic: lines for topic, lines in by_topic(visible(memory_file)).items() if topic != PERSONAL}
    if not found:  # an audit of nothing would say that all is well
        raise ValueError(f"no standards in {memory_file.name}: write each one as a line that starts with '- '")
    return found


def bullets(files: list[Loaded]) -> set[str]:
    return {line for one in files for lines in by_topic(one.text).values() for line in lines}


@dataclass
class Reach:
    topic: str
    people: list[str]  # who gets every standard of this topic
    brought_by: list[str]  # the files of src/ that bring it in; empty when everybody has it from the start


# who_gets(): for each topic of the team's standards, who gets every line of it, and which files of src/ bring it in.
#   def who_gets(...)        makes a function with this name; main() in
#                            audit/who_gets_it.py runs it
#   standards: Standards     input: the lead's standards by topic,
#                            "Tests" -> its lines
#   machines: list[Machine]  input: the team's eight laptops, "lead" first
#   -> list[Reach]           returns one Reach per topic
def who_gets(standards: Standards, machines: list[Machine]) -> list[Reach]:
    # We make one empty Reach per topic (the brackets are a short for loop): no people and no files yet.
    reached = [Reach(topic, [], []) for topic in standards]

    # We go through every person's machine, one by one.
    for machine in machines:
        # bullets(at_launch(machine)) gives the set of standard lines this person has at the start of a session.
        #   at_launch(machine)  the files that load at the start
        #   bullets(...)        the set of bullet lines in those files
        start = bullets(at_launch(machine))

        # We start an empty list for the code files in this person's copy of src/.
        code = []

        # We go through every file in this person's copy of src/, from machine.repo.files("src").
        for name in machine.repo.files("src"):
            # If the file is not a Markdown file (its name doesn't end in ".md"), we keep it as a code file.
            if not name.endswith(".md"):
                code.append(name)

        # We start an empty dict: each code file -> the lines this person has once it is opened.
        opened = {}

        # We go through the code files, one by one.
        for name in code:
            # We keep the start lines plus the lines on_open() adds when this file is opened (`|` joins two sets).
            #   on_open(machine, name)  the files that join on opening it
            #   bullets(...)            the set of bullet lines in them
            #   start | ...             the start lines and those, one set
            opened[name] = start | bullets(on_open(machine, name))

        # We go through every topic's Reach.
        for one in reached:
            #   Good practice: when the model follows a rule for some people and not others, check which memory files load on each machine (/memory lists them) before you reword the rule.

            #   Bad practice: blaming the model and repeating the rule louder: a line that never loads on that laptop can't be followed, however it is worded.

            # Step 2:

            # We keep the topic's lines as a set in want, so we can test whether all of them are present.
            want = set(standards[one.topic])

            # We start an empty list for the code files whose opening brings in every line of the topic.
            files = []

            # We go through each code file with its lines, from opened.items().
            for name, lines in opened.items():
                # If all of want is in the file's lines (`want <= lines`), we keep the file.
                if want <= lines:
                    files.append(name)

            # A person counts when the lines are there at the start, from at_launch(machine), or once the model opens one of those files; we append their name to one.people.
            #   want <= start  True when all the topic is there at start
            #   or files       or when some file brings all of it in
            if want <= start or files:
                one.people.append(machine.name)

            #   Good practice: remember that a rule with paths reaches the model only once it reads a matching file; check which files bring each rule in before you count on it.

            #   Bad practice: assuming a path rule is always loaded: until the model reads a matching file it is not, so a request that opens no test file gets no test standards.

            # Step 7:

            # If the lines come only when a file is opened (some files, but not all of want at the start), we keep those files in one.brought_by.
            if files and not want <= start:
                one.brought_by = files

    # We return one Reach per topic.
    return reached


@dataclass
class Move:
    now_in: dict[str, list[str]]  # topic -> the files of the repository that hold its lines
    lost: list[str]  # standards that are in no file of the repository
    twice: list[str]  # in two files: sooner or later only one of them gets changed
    at_home: list[str]  # people who still have a team standard in ~/.claude/
    not_in_git: list[str]  # memory files that .gitignore hides, so no teammate gets them


def check_move(standards: dict[str, list[str]], machines: list[Machine]) -> Move:
    """Compares the lead's old list with what the repository and the home folders hold now."""
    clone = machines[0].repo
    disk = Repo(clone.root)  # everything on this disk, also what git leaves out
    names = [n for n in ["CLAUDE.md", *disk.files(".claude"), *disk.files("src")]
             if disk.has(n) and (n.endswith("CLAUDE.md") or n.startswith(".claude/rules/"))]
    holds = {}
    for name in names:
        text = visible(clone.root / name)
        holds[name] = bullets([Loaded(name, split_rule(text)[1] if "/rules/" in name else text)])
    places = {line: [name for name in names if line in holds[name]] for lines in standards.values() for line in lines}
    home = {}
    # For each person's machine, keep the memory files and rules it loads from the home folder (names that start with ~/).
    for m in machines:
        launched = at_launch(m) + [rule for _, rule in rules(m)]
        home[m.name] = bullets([one for one in launched if one.name.startswith("~/")])
    now_in = {}
    # For each topic, gather every file that holds one of its lines (places[line]), as one sorted list without repeats.
    for topic, lines in standards.items():
        holding = set()
        for line in lines:
            holding.update(places[line])
        now_in[topic] = sorted(holding)
    return Move(now_in=now_in,
                lost=[line for line, found in places.items() if not found],
                twice=[line for line, found in places.items() if len(found) > 1],
                at_home=[person for person, lines in home.items() if lines & set(places)],
                not_in_git=[name for name in names if not clone.has(name)])
