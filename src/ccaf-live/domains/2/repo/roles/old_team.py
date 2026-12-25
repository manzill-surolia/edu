"""
The writer as it was: every company tool, nothing between draft and folder.

Kept to compare with roles/event_desk.py on the same findings.
  - Nothing else uses it.
  - The job, the findings and the code behind the tools are the same.
  - Only the list differs, and there is no narrow tool for a small check.
"""

from __future__ import annotations

from descriptions import lookups
from errors import payout_tools
from errors.recovery import Recovery
from roles.team import TOOLBOX, fitted
from roles.team_tools import Work, file_report

#   Good practice: Give one agent only the handful of tools its job needs, because every extra tool is one more choice the model has to weigh on every call.

#   Bad practice: Handing one agent every tool, as ALL_TOOLS does: the writer does the research again and writes $2,000 and $200, figures no colleague had found.

# Step 1:

# NAMES: the name of every tool there is, in one list of ten.
#   *lookups.HANDLERS      lays out the names of the six look-ups
#   *payout_tools.SCHEMAS  lays out the names of the payout desk's three
#   "file_report"          the tenth name
#   [..., ..., ...]        one new list with all of them
NAMES = [*lookups.HANDLERS, *payout_tools.SCHEMAS, "file_report"]

# ALL_TOOLS: the ten tools themselves, as the old writer gets them: every tool there is, in one list.
#   TOOLBOX[name] for name in ...  finds each look-up's tool by its name
#   *(...)                         lays those six out in the inner list
#   *payout_tools.TOOLS            lays out the payout desk's three tools
#   TOOLBOX["file_report"]         the tenth tool
#   [... for tool in [...]]        a short for loop: goes through the ten
#                                  tools and makes a new list
#   fitted(tool, NAMES)            what goes into the new list: the tool,
#                                  with each NOT FOR that points at a tool
#                                  in NAMES; one that names a tool the
#                                  writer doesn't have is left out
ALL_TOOLS = [fitted(tool, NAMES) for tool in [*(TOOLBOX[name] for name in lookups.HANDLERS), *payout_tools.TOOLS, TOOLBOX["file_report"]]]


def old_call_tool(name: str, args: dict) -> dict:
    if name in payout_tools.SCHEMAS:
        return Recovery("nobody").call_tool(name, args)  # no customer is signed in here, so nothing is shown or paid
    if name != "file_report":
        return lookups.call_tool(name, args)
    if problem := lookups.input_problem(TOOLBOX[name]["input_schema"], args):
        return lookups.fail(problem)
    return lookups.ok(file_report(Work("none"), args["text"]))  # WRONG on purpose: whatever is in it
