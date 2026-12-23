"""
Writes an approved plan as a Markdown file, with the guide for the person or session that carries it out

  python -m session.plan_file     prints demo/plan-2.json as Markdown: the text of plans/express-to-fastify.md

A new session starts with an empty memory. With the plan in a file it can begin at phase 2 without looking at all
47 files again.
"""

from __future__ import annotations

import json

from checks.contract import read_routes
from choose.survey import PROJECT, load_shop


def as_markdown(plan: dict, shop: dict[str, str]) -> str:
    def paths(names: list[str]) -> str:
        return ", ".join(f"`{name}`" for name in names)

    lines = ["# Plan: from Express to Fastify", "", f"**Approach: {plan['approach']}.** {plan['why']}", "", "## Decisions", ""]
    lines += [f"{n}. {text}" for n, text in enumerate(plan["decisions"], 1)]
    lines += ["", "## Phases", "", "After each phase: `npm test`. All tests pass, not only the ones named here. Then commit, then the next phase."]
    for n, phase in enumerate(plan["phases"], 1):
        lines += ["", f"### Phase {n}: {phase['name']}", "", f"- Change: {paths(phase['files'])}", f"- Must pass: {paths(phase['tests'])}"]
    lines += ["", "## How a route moves", "", "Before (Express):", "", "```js", plan["before"], "```", "",
              "After (Fastify):", "", "```js", plan["after"], "```", "",
              "What a route throws goes to the shared error handler, so a route has no `try` and no `next` any more.", "",
              "## What must stay the same", "", "| Route | Who may call it | File |", "| --- | --- | --- |"]
    lines += [f"| `{r.name}` | {r.who} | `{r.file}` |" for r in read_routes(shop).values()]
    lines += ["", "On an error every route answers `{ success: false, error: { code, message } }`, on Express and on Fastify."]
    return "\n".join(lines) + "\n"


def main() -> None:
    plan = json.loads((PROJECT / "demo" / "plan-2.json").read_text(encoding="utf-8"))
    print(as_markdown(plan, load_shop()), end="")


if __name__ == "__main__":
    main()
