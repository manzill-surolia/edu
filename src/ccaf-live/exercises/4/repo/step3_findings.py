"""
E4.3 · Findings that keep their source
Exercise 4 · Design and Debug a Multi-Agent Research Pipeline

WHAT THE EXAM TESTS
  - Subagents return structured findings, with the content (claim, evidence) apart from the metadata (source, date).
  - The synthesis subagent gets that structure whole, and must say which findings each statement rests on.
  - Attribution is lost in the summarising steps, so that is where you check for it.

EXAM TRAP
  Passing prose between agents and asking for sources at the end. By then no one can say which source a sentence
  came from, and a model asked to add one can invent it.

RUN
  python step3_findings.py          scripted replies, no key needed
  python step3_findings.py --live   real Claude extracts and combines the findings
"""

from __future__ import annotations

import json
import re

import sources
from claude_env import get_client, reply, text, tool_use
from step1_coordinator import check, json_format, run_subagent


def obj(**props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def listing(items: dict) -> dict:
    return {"type": "array", "items": items}


STRING = {"type": "string"}

# Step 1: What a research subagent must return. Content and metadata are separate objects, so a later agent can
# reword a claim without touching its source. The date may be null: better "unknown" than a guess.
FINDINGS_SCHEMA = obj(findings=listing(obj(
    content=obj(claim={"type": "string", "description": "One claim, in your own words"},
                evidence={"type": "string", "description": "The passage that supports it, copied word for word"}),
    metadata=obj(source={"type": "string", "description": "The address or file name, exactly as the tool gave it"},
                 published={"type": ["string", "null"], "description": "Publication date YYYY-MM-DD, null if not stated"}))))

STATEMENTS_SCHEMA = obj(statements=listing(obj(
    text={"type": "string", "description": "One or two sentences. Leave sources out: the ids carry them"},
    finding_ids={"type": "array", "items": STRING, "description": "Every finding this statement rests on"})))

INSTRUCTIONS = ("Combine these findings into two to four statements that answer the question. Merge findings that say the same "
                "thing. Use every finding, and list the ids of the findings each statement rests on.")
QUESTION = "Does working from home change how often staff resign, and how well new starters are mentored?"
BRIEFS = [
    ("web-search", "Find studies on whether working from home changes how often staff resign. Return one finding per study."),
    ("document-analyst", "Read council-staff-survey.pdf and mentoring-review.pdf. Return what they say about resignations and "
                         "about the mentoring of new starters, one finding per claim."),
]


def not_in_source(finding: dict) -> str:
    """Why this finding can't be trusted, or an empty string."""
    meta, evidence = finding["metadata"], finding["content"]["evidence"]
    page = sources.BY_SOURCE.get(meta["source"])
    if not page:
        return "no such source"
    excerpt = " ".join(evidence.split()).strip(" .\"")
    if not excerpt or excerpt not in page["text"]:
        return "the excerpt is not in the source"
    return "" if meta["published"] in (page["published"], None) else "wrong publication date"


def research(client, briefs: list[tuple[str, str]]) -> tuple[dict[str, dict], list[tuple[dict, str]]]:
    """Run the research subagents. Returns the checked findings by id, and the rejected ones with the reason."""
    good, rejected = [], []
    for name, brief in briefs:
        output = run_subagent(client, name, brief, output_config=json_format(FINDINGS_SCHEMA))
        for finding in json.loads(output)["findings"]:
            # Step 2: Compare each finding with the source it names. The schema guarantees that an excerpt is
            # there, not that it is real, and a plain text comparison costs nothing.
            reason = not_in_source(finding)
            rejected.append((finding, reason)) if reason else good.append(finding)

    # Step 3: The code gives each finding an id. From here on agents pass a short id, which is easy to check;
    # the address and date stay in this dictionary, where no agent can change them.
    return {f"F{i}": finding for i, finding in enumerate(good, 1)}, rejected


def synthesise(client, question: str, findings: dict, instructions: str, schema: dict, find_problems) -> list[tuple[list, list]]:
    """Ask for statements and check them. One retry, with the problems spelled out. Returns every draft with its problems."""
    # Step 4: The findings go into the brief as data, whole: claims, excerpts, sources and dates.
    # The subagent has a fresh context and no tools, so this is all it can use.
    brief = f"Question: {question}\n{instructions}\n<findings>\n{json.dumps(findings, indent=1)}\n</findings>"
    drafts, prompt = [], brief
    for _ in range(2):
        output = run_subagent(client, "synthesis", prompt, output_config=json_format(schema))
        statements = json.loads(output)["statements"]
        drafts.append((statements, find_problems(statements, findings)))
        if not drafts[-1][1]:
            break
        prompt = f"{brief}\nYour last draft:\n{output}\nFix these problems:\n- " + "\n- ".join(drafts[-1][1])
    return drafts


def percentages(value: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?%", value))


def citation_problems(statements: list[dict], findings: dict) -> list[str]:
    # Step 5: Code checks the links: every statement rests on findings that exist, and every finding is used.
    # A figure must also be in an excerpt the statement cites. That catches figures filed under the wrong
    # source, and averages nobody published. Wrong links without a figure still need a reader.
    cited = {i for s in statements for i in s["finding_ids"]}
    problems = [f"no finding given for: {s['text']}" for s in statements if not s["finding_ids"]]
    problems += [f"{i} does not exist" for i in sorted(cited - set(findings))]
    for s in statements:
        excerpts = " ".join(findings[i]["content"]["evidence"] for i in s["finding_ids"] if i in findings)
        if s["finding_ids"] and (stray := percentages(s["text"]) - percentages(excerpts)):
            problems.append(f"{', '.join(sorted(stray))} is not in the cited findings: {s['text']}")
    return problems + [f"{i} is not used in any statement" for i in findings if i not in cited]


def cite(finding: dict) -> str:
    # Step 6: The citation comes from the stored metadata, not from the model's text. Claude chose the id;
    # it never had to retype the address or the date.
    return f"{finding['metadata']['source']}, {finding['metadata']['published'] or 'no date'}"


# ---- Scripted Claude ----
def finding(claim: str, evidence: str, source: str, published: str | None) -> dict:
    return {"content": {"claim": claim, "evidence": evidence}, "metadata": {"source": source, "published": published}}


def as_json(**data):
    return reply("end_turn", text(json.dumps(data)))


TRIAL = finding("Two days a week at home cut resignations by 28%.",
                "those working two days a week at home resigned 28% less often",
                "https://example.org/studies/hybrid-trial", "2025-03-10")
SURVEY = finding("Staff at home two or more days a week resigned less often.",
                 "Staff who worked at home at least two days a week resigned 25% less often than office staff",
                 "council-staff-survey.pdf", "2025-01-20")
MENTORING = finding("New starters in fully remote teams get less written feedback.",
                    "New starters in fully remote teams received 20% less written feedback in their first six months",
                    "mentoring-review.pdf", "2024-09-05")
MADE_UP = finding("Mentors prefer to meet in person.", "Most mentors said they would rather meet in person",
                  "mentoring-review.pdf", "2024-09-05")
RESIGN = {"text": "Staff who work at home about two days a week resign less often: 28% less in a trial, 25% less in a staff survey.",
          "finding_ids": ["F1", "F2"]}
FEEDBACK = "New starters in fully remote teams received 20% less written feedback in their first six months."
READ_BOTH = reply("tool_use", tool_use("d1", "read_document", {"name": "council-staff-survey.pdf"}),
                  tool_use("d2", "read_document", {"name": "mentoring-review.pdf"}))
SCRIPT = [
    reply("tool_use", tool_use("w1", "search_web", {"query": "hybrid trial staff resigned"})),
    as_json(findings=[TRIAL]),
    READ_BOTH,
    as_json(findings=[SURVEY, MENTORING, MADE_UP]),
    as_json(statements=[RESIGN, {"text": FEEDBACK, "finding_ids": []}]),  # the draft that loses a source
    as_json(statements=[RESIGN, {"text": FEEDBACK, "finding_ids": ["F3"]}]),
]


def main() -> None:
    client = get_client(SCRIPT)
    print("[1] each finding: content {claim, evidence}\n                  metadata {source, published}")
    findings, rejected = research(client, BRIEFS)
    for bad, reason in rejected:
        print(f"[2] rejected: \"{bad['content']['claim']}\"\n      {bad['metadata']['source']}: {reason}")
    print(f"[2] {len(findings)} finding(s) match their source, {len(rejected)} rejected")
    for fid, f in findings.items():
        print(f"[3] {fid} {f['content']['claim']}")

    drafts = synthesise(client, QUESTION, findings, INSTRUCTIONS, STATEMENTS_SCHEMA, citation_problems)
    for n, (statements, problems) in enumerate(drafts, 1):
        print(f"[4] draft {n}: {len(statements)} statements from {len(findings)} findings")
        print("[5]   " + ("\n      ".join(problems) or "all findings used, all figures match their source"))

    statements, problems = drafts[-1]
    print("[6] report")
    for s in statements:
        print(f"      {s['text']}")
        for i in s["finding_ids"]:
            print(f"        [{i}] {cite(findings[i]) if i in findings else 'unknown'}")

    check("every finding has a claim, excerpt, source and date field", bool(findings) and all(
        f["content"]["claim"] and f["content"]["evidence"] and f["metadata"]["source"] and "published" in f["metadata"]
        for f in findings.values()))
    check("a made-up excerpt is caught, a real one is accepted", bool(not_in_source(MADE_UP)) and not not_in_source(MENTORING))
    check("every statement in the report has a source", bool(statements) and all(s["finding_ids"] for s in statements))
    check("every finding is used, every figure is in a finding cited for it", not problems)


if __name__ == "__main__":
    main()
