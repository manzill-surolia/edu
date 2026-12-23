"""
E4.3 · Asks the synthesis subagent for a draft, checks it, and asks once more

What counts as wrong is up to the caller: findings/attribution.py checks the links
to the sources, synthesis/conflicts.py adds its rules about disagreement.
"""

from __future__ import annotations

import json

from coordinator.loop import json_format, read_json
from subagents.runner import run_subagent


def synthesise(client, question: str, findings: dict, instructions: str, schema: dict,
               find_problems) -> list[tuple[list, list]]:
    """Returns every draft with its problems: one draft, or two when the first one had any."""
    # Step 4: The findings go into the brief as data, whole: claims, excerpts, sources and dates.
    # The subagent has a fresh context and no tools, so this is all it can use.
    brief = f"Question: {question}\n{instructions}\n<findings>\n{json.dumps(findings, indent=1)}\n</findings>"
    drafts, prompt = [], brief
    for _ in range(2):
        output = run_subagent(client, "synthesis", prompt, output_config=json_format(schema))
        statements = read_json(output)["statements"]
        drafts.append((statements, find_problems(statements, findings)))
        if not drafts[-1][1]:
            break
        # A new call is a new context: it needs the findings again, its last draft, and what is wrong with it.
        prompt = f"{brief}\nYour last draft:\n{output}\nFix these problems:\n- " + "\n- ".join(drafts[-1][1])
    return drafts
