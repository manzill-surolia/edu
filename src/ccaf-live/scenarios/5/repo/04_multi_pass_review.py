"""
S5.4 · A pass per file, a pass across files, then an independent reviewer
Scenario 5 · Claude Code for Continuous Integration

WHAT THE EXAM TESTS
  - Many files in one prompt means uneven attention: detailed notes on some, bugs missed in others, and
    contradictions. Review each file alone, then review how they fit together.
  - The session that wrote the code, or the review, is a poor judge of it. It still holds the reasoning
    that led there. A fresh session has only the code.
  - Asking for a confidence next to each verdict lets you send the doubtful ones to a person.

EXAM TRAP
  Moving to a model with a larger context window, or adding "now check your own work" to the same session.
  Attention and independence are the problems here, not space.

RUN
  python 04_multi_pass_review.py          saved replies, no key needed
  python 04_multi_pass_review.py --live   five real `claude -p` runs
"""

from __future__ import annotations

import json

from claude_cli import LIVE, PR, SOURCE, ask, load_schema, note

FILES = ["shop/cart.py", "shop/discounts.py", "shop/payments.py"]
FINDINGS = load_schema("findings")
VERDICTS = {
    "type": "object",
    "properties": {"verdicts": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string"},
                       "verdict": {"type": "string", "enum": ["confirmed", "rejected"]},
                       "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                       "why": {"type": "string"}},
        "required": ["id", "verdict", "confidence", "why"], "additionalProperties": False}}},
    "required": ["verdicts"], "additionalProperties": False,
}


def numbered(file: str) -> str:
    """The file with line numbers, so that findings can point at a line."""
    lines = (PR / file).read_text(encoding="utf-8").splitlines()
    return f"=== {file}\n" + "\n".join(f"{n}: {line}" for n, line in enumerate(lines, 1))


def show(finding: dict) -> None:
    note(f"{finding['id']} {finding['file']}:{finding['line']} {finding['issue']}")


def main() -> None:
    findings: list[dict] = []
    sessions: list[str] = []

    def review(prompt: str, replay: str, code: str) -> None:
        # cwd=PR loads pr/CLAUDE.md, so every pass works from the same criteria.
        envelope = ask(prompt, FINDINGS, replay, stdin=code, cwd=PR)
        sessions.append(envelope["session_id"])
        for finding in envelope["structured_output"]["findings"]:
            findings.append({"id": f"R{len(findings) + 1}", **finding})
            show(findings[-1])

    for file in FILES:
        # Step 1: One run per changed file, and it sees only that file. Every file gets full attention, and
        # the prompt keeps this pass away from guesses about files it can't see.
        print(f"[1] {file} alone ({SOURCE})")
        review("Review this one file. Report only problems you can see inside it.",
               f"s4_{file.split('/')[1].removesuffix('.py')}", numbered(file))

    # Step 2: Then one run about the joins: units, return values and errors that cross from file to file.
    # It gets the local findings so it doesn't repeat them.
    print("[2] all files together, only how they connect")
    everything = "\n\n".join(numbered(file) for file in FILES)
    known = json.dumps([{k: f[k] for k in ("file", "line", "issue")} for f in findings])
    review("Follow the data between these files. Report only problems that need two files to see. "
           f"Already reported, don't repeat: {known}", "s4_across", everything)

    # Step 3: A new session checks each finding against the code. Every plain `claude -p` starts fresh; only
    # --continue or --resume would carry the first reviewer's reasoning over.
    claims = json.dumps([{k: f[k] for k in ("id", "file", "line", "issue")} for f in findings])
    checked = ask("Another reviewer made these claims. Try to disprove each one from the code and CLAUDE.md. "
                  f"Give a verdict and your confidence for every id. Claims: {claims}",
                  VERDICTS, "s4_verify", stdin=everything, cwd=PR)
    sessions.append(checked["session_id"])
    print(f"[3] independent check: {len(sessions)} runs, {len(set(sessions))} different sessions")

    # Step 4: Confirmed with high confidence is posted, rejected is dropped, and everything in between goes to
    # a person. A finding with no verdict counts as doubtful, never as rejected.
    verdicts = {v["id"]: v for v in checked["structured_output"]["verdicts"]}
    for finding in findings:
        v = verdicts.get(finding["id"], {"verdict": "missing", "confidence": "low", "why": "no verdict returned"})
        route = "drop" if v["verdict"] == "rejected" and v["confidence"] == "high" else \
                "post" if v["verdict"] == "confirmed" and v["confidence"] == "high" else "ask a person"
        print(f"[4] {finding['id']} {v['verdict']}, {v['confidence']} -> {route}")
        note(v["why"])
    if not LIVE:
        print("\nThe replies were written for this page, but the bugs\nin pr/ are real. Use --live to see which ones Claude finds.")


if __name__ == "__main__":
    main()
