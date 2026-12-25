"""
The calls of a run as lines to print: what was asked, what came back.

  told()        every call with its line; files read one after the
                other share a line
  tests_say()   the end of a test run: how many failed, and which

What Claude gets back is longer: the whole text of a tool's result.
Nothing is decided here.
"""

from __future__ import annotations

import re
import textwrap

from agent.loop import Call, Run

WIDTH = 96

# Names for the types below, from the inside out.
# One call with the line to print for it: (call, "Read portal/payouts.py").
CallLine = tuple[Call, str]

# The calls of a run with their lines, in order.
CallLines = list[CallLine]


def text_of(call: Call) -> str:
    return call.result["content"][0]["text"]


def tests_say(passed: bool, printed: str) -> str:
    failed = re.findall(r"^(?:FAIL|ERROR): (\w+)", printed, re.M)
    ran = re.search(r"Ran (\d+) test", printed)
    if passed:
        return f"all {ran[1]} pass"
    return f"{len(failed)} of {ran[1]} failed:\n    {', '.join(failed)}" if ran else f"not run: {printed[-200:]}"


def count(number: int, thing: str) -> str:
    return f"{number} {thing}{'s' * (number != 1)}"


class Story:
    def __init__(self):
        self.printed: set[str] = set()  # lines that came back before are counted, and not printed again

    def told(self, run: Run, most: int = 5) -> CallLines:
        """Every call with its line, and up to `most` lines of what a search has found."""
        lines: CallLines = []
        for call in run.calls:
            also = lines and call.name == "Read" == lines[-1][0].name and not (call.result["isError"] or lines[-1][0].result["isError"])
            if also:
                lines[-1] = (call, f"{lines[-1][1]}, {call.input['file_path'].rpartition('/')[2]}")
            else:
                lines.append((call, self.line(call, most)))
        return lines

    def line(self, call: Call, most: int) -> str:
        given, text = call.input, text_of(call)
        head = f"{call.name} " + " in ".join(str(given[field]) for field in ("pattern", "path", "command", "file_path") if given.get(field))
        if call.name == "Bash":
            return f"{head}: {tests_say(not call.result['isError'], text)}"
        if call.name == "Edit":
            head += f", looking for {count(len(str(given.get('old_string')).splitlines()), 'line')}"
        if call.result["isError"]:
            return f"{head}: refused{self.new(text.splitlines(), most)}"
        if call.name in ("Read", "Edit", "Write"):
            return head + {"Read": "", "Edit": f": {text.partition(': ')[2]}", "Write": ": done"}[call.name]

        found = [] if text.startswith("No ") else text.splitlines()
        if call.name == "Glob" or given.get("output_mode") != "content":
            return f"{head}: {count(len(found), 'file')}"
        found = [re.sub(r":(\d+):\s*", r":\1: ", line) for line in found]
        if len(found) == 1:
            return f"{head}: {found[0].split(': ')[0]}"
        above = sum(line in self.printed for line in found)
        return f"{head}: {count(len(found), 'line')}" + (f", {'all' if above == len(found) else above} of them above" if above else "") + self.new(found, most)

    def new(self, lines: list[str], most: int) -> str:
        """The lines that were not printed before, each under the one before it."""
        lines = [line for line in lines if line not in self.printed] if most else []
        if len(lines) > most:
            lines = [*lines[:most - 1], f"and {len(lines) - most + 1} more"]
        self.printed.update(lines)
        return "".join(f"\n    {textwrap.shorten(line, WIDTH, placeholder=' ...')}" for line in lines)
