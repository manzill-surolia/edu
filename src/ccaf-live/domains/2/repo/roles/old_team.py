"""
D2.3 · The writer as it was: every tool of the company on its list, and nothing between a draft and the folder

Kept to compare with roles/event_desk.py on the same findings; nothing else uses it. The writer's job, the findings and the
code behind the tools are the same. Only the list is different, and that there is no narrow tool for a small check.
"""

from __future__ import annotations

from descriptions import lookups
from errors import payout_tools
from errors.recovery import Recovery
from roles.team import TOOLBOX, fitted
from roles.team_tools import Work, file_report

# Step 1: Look at what the writer could choose from. Its job needs one of these tools. The others belong to its
# colleagues, or to the payout desk. Nothing here checks a single figure, so for that it has to do their work again.
NAMES = [*lookups.HANDLERS, *payout_tools.SCHEMAS, "file_report"]
ALL_TOOLS = [fitted(tool, NAMES) for tool in [*(TOOLBOX[name] for name in lookups.HANDLERS), *payout_tools.TOOLS, TOOLBOX["file_report"]]]


def old_call_tool(name: str, args: dict) -> dict:
    if name in payout_tools.SCHEMAS:
        return Recovery("nobody").call_tool(name, args)  # no customer is signed in here, so nothing is shown or paid
    if name != "file_report":
        return lookups.call_tool(name, args)
    if problem := lookups.input_problem(TOOLBOX[name]["input_schema"], args):
        return lookups.fail(problem)
    return lookups.ok(file_report(Work("none"), args["text"]))  # WRONG on purpose: whatever is in it
