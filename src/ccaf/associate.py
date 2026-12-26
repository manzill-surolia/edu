"""The practice assessments for the other exam: Claude Certified Associate - Foundations (CCAO-F).

content/associate/ holds them, apart from the Architect's content/assessments/:

- blueprint.json: the exam's domains, weights and skills (its Exam Guide, section 5), and how many of a form's
  questions each domain gets;
- guide-samples.json: the guide's sample questions, word for word;
- assessment-<N>.json: a form, {"title", "items": [...]} in exam order. An item is {"guide": n}, or a question
  written for the form: {"id", "domain", "skill", "title", "setup", "stem", "select"?, "options", "answers", "why"},
  shaped like the Architect's (ccaf_content._synthetic) with a `skill` ("2.3") in place of a task and a scenario.

build_site.py turns each form into a page at /CCAF/associate/assessment<N>.
"""
from __future__ import annotations

import json
import statistics
from collections import Counter

from ccaf_content import CONTENT, mcq_balance, shape_warnings, synthetic

BRAND = "CCAF-Associate"
GROUP = f"Practice Assessments · {BRAND}"
TITLE = "Associate practice exam"
EXAM_PAGE = "https://anthropic-partners.skilljar.com/claude-certified-associate-foundations-certification"
DIR = CONTENT / "associate"
LONGEST_SHARE = 0.4  # the most questions, of a form's single-answer ones, whose correct option may be the longest


def slug(n: int) -> str:
    """The page's slug, which is also its address inside /CCAF/ (sitekit publishes it as it is)."""
    return f"associate/assessment{n}"


def _read(name: str) -> dict:
    return json.loads((DIR / name).read_text(encoding="utf-8"))


def load() -> tuple[dict, list[dict], list[str]]:
    """(blueprint, forms, warnings). A form is {"n", "slug", "sheet", "items"}; an item is {"k", "kind" (guide / new),
    "ref", "domain", "skill", "m", "blocks"}, and "guide" for an official sample."""
    blueprint = _read("blueprint.json")
    samples = {q["n"]: q for q in _read("guide-samples.json")["questions"]}
    skills = {s for d in blueprint["domains"].values() for s in d["skills"]}
    forms, warnings, seen = [], [], Counter()
    for n, path in enumerate(sorted(DIR.glob("assessment-*.json")), 1):
        items = []
        for k, raw in enumerate(_read(path.name)["items"], 1):
            is_sample = "guide" in raw
            q = samples[raw["guide"]] if is_sample else raw
            ref = f'guide{q["n"]}' if is_sample else q["id"]
            seen[ref] += 1
            m, blocks = synthetic(q)
            items.append({"k": k, "kind": "guide" if is_sample else "new", "ref": ref, "domain": q["domain"],
                          "skill": q["skill"], "m": m, "blocks": blocks, **({"guide": q["n"]} if is_sample else {})})
            if q["skill"] not in skills or not q["skill"].startswith(f'{q["domain"]}.'):
                warnings.append(f'{path.stem} {ref}: domain {q["domain"]} / skill {q["skill"]} is not in the blueprint')
            if not is_sample:
                warnings += shape_warnings(f"{path.stem} {ref}", q, m)
        forms.append({"n": n, "slug": slug(n), "sheet": path.name, "items": items})
        warnings += _form_warnings(path.stem, items, blueprint, skills)
    warnings += [f"{ref} is used {times} times" for ref, times in seen.items() if times > 1]
    warnings += [f"official sample {n} is in no form" for n in samples if f"guide{n}" not in seen]
    return blueprint, forms, warnings


def _form_warnings(form: str, items: list[dict], blueprint: dict, skills: set[str]) -> list[str]:
    """The blueprint's domain counts, every skill, and no two neighbours from one domain."""
    per_domain = Counter(it["domain"] for it in items)
    out = [f'{form}: domain {d} has {per_domain[int(d)]} items, the blueprint wants {info["items"]}'
           for d, info in blueprint["domains"].items() if per_domain[int(d)] != info["items"]]
    missing = sorted(skills - {it["skill"] for it in items})
    if missing:
        out.append(f"{form}: no question on skill {', '.join(missing)}")
    out += [f'{form}: questions {a["k"]} and {b["k"]} are both from domain {a["domain"]}; mix them'
            for a, b in zip(items, items[1:]) if a["domain"] == b["domain"]]
    return out


def report(forms: list[dict], warnings: list[str]) -> list[str]:
    """One line for all the forms, one per form, then the warnings. Printed by build_site.main()."""
    kinds = Counter(it["kind"] for f in forms for it in f["items"])
    lines = [f'associate assessments: {len(forms)} forms, {sum(kinds.values())} items '
             f'({kinds["guide"]} guide, {kinds["new"]} new)']
    for f in forms:
        items, balance = f["items"], {}
        samples = {it["k"] for it in items if it["kind"] == "guide"}
        warnings = warnings + mcq_balance(f["slug"], [it["m"] for it in items], balance, samples)
        ratios, longest = balance["ratios"], balance.get("longest", 0)
        if longest > LONGEST_SHARE * len(ratios):
            warnings = warnings + [f'{f["slug"]}: the correct option is the longest in {longest} of {len(ratios)}']
        per_domain = Counter(it["domain"] for it in items)
        lines.append(
            f'  {f["slug"]}: {len(items)} items; {len({it["skill"] for it in items})} skills; '
            + " ".join(f"D{d} {n}" for d, n in sorted(per_domain.items()))
            + f'; {balance["multi"]["cards"]} multiple response; answers '
            + " / ".join(f"{k} {v}" for k, v in sorted(balance["letters"].items()))
            + f"; longest {longest}/{len(ratios)}; median ratio {statistics.median(ratios):.2f}"
            + f'; giveaways {balance.get("giveaways", 0)}'
        )
    return lines + [f"  associate warning: {w}" for w in warnings]
