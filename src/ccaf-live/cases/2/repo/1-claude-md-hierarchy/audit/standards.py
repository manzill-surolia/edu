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


def who_gets(standards: dict[str, list[str]], machines: list[Machine]) -> list[Reach]:
    reached = [Reach(topic, [], []) for topic in standards]
    for machine in machines:
        start = bullets(at_launch(machine))
        code = [name for name in machine.repo.files("src") if not name.endswith(".md")]
        opened = {name: start | bullets(on_open(machine, name)) for name in code}
        for one in reached:
            # Step 2: Diagnose configuration hierarchy issues: count who has each standard in front of Claude.
            #
            #   Junior developers saw that some follow the standards, others don't; the reason is not Claude's mood but that a line which never loads on a laptop can't be followed there.
            #
            #   Good practice: when Claude follows a rule for some people and not others, check which memory files load on each machine (/memory lists them) before you reword the rule.
            #   Bad practice: blaming the model and repeating the rule louder: a line that never loads on that laptop can't be followed, however it is worded.
            #
            #   So the audit counts, per topic, the people whose Claude gets every line of it: who_gets(standards, machines) checks each machine in turn.
            # want holds the topic's lines; files lists the files of src/ whose opening brings all of them in, through on_open(machine, name).
            want = set(standards[one.topic])
            files = [name for name, lines in opened.items() if want <= lines]
            # A person counts when the lines are there at the start, from at_launch(machine), or once Claude opens one of those files.
            if want <= start or files:
                one.people.append(machine.name)

            # Step 7: Verify team members receive the config, and see which files bring in a standard that waits for one.
            #
            #   After the move all eight people get the test standards, but only once Claude opens a test file such as UserCard.test.tsx, so the report also shows which files those are.
            #
            #   Good practice: remember that a rule with paths reaches Claude only once it reads a matching file; check which files bring each rule in before you count on it.
            #   Bad practice: assuming a path rule is always loaded: until Claude reads a matching file it is not, so a request that opens no test file gets no test standards.
            #
            #   A person can then check that a rule's paths, or a folder's CLAUDE.md, reach the files that were meant: who_gets(standards, machines) keeps them in Reach.brought_by.
            # Only a topic that waits for a file gets the list; one that loads from the start, such as the React standards, needs none.
            if files and not want <= start:
                one.brought_by = files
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
