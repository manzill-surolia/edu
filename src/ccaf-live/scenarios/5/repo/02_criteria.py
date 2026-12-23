"""
S5.2 · Explicit criteria, with false positives measured
Scenario 5 · Claude Code for Continuous Integration

WHAT THE EXAM TESTS
  - "Be conservative" or "only report what you are sure of" does not cut false positives. Naming what to
    report and what to skip does.
  - One noisy category makes developers ignore the accurate ones too. Switch it off for now, fix its
    prompt, then bring it back.

EXAM TRAP
  Asking Claude to filter by its own confidence. "High confidence" doesn't tell it where your team draws
  the line. "Flag a comment only when it contradicts the code" does.

RUN
  python 02_criteria.py          saved replies, no key needed
  python 02_criteria.py --live   two real `claude -p` runs over the labelled set
"""

from __future__ import annotations

from collections import defaultdict

from claude_cli import LIVE, SOURCE, ask

# Findings from past reviews, each labelled by a developer. real = it led to a fix, noise = it was dismissed.
# id, category, the code, what the review said, label
HISTORY = [
    ("F01", "bug", "for i in range(len(rows) - 1): total += rows[i].amount", "the last row is never added", "real"),
    ("F02", "bug", "expires = now_ms + 3600  # one hour", "the token lives 3.6 seconds, not an hour", "real"),
    ("F03", "bug", "label = f'{cents / 100:.2f}'  # shown on the receipt", "float used for money", "noise"),
    ("F04", "security", "db.execute(f\"SELECT * FROM users WHERE email = '{email}'\")", "SQL injection", "real"),
    ("F05", "security", "db.execute('SELECT * FROM users WHERE id = ?', (user_id,))", "possible SQL injection", "noise"),
    ("F06", "security", "log.info('login %s %s', email, password)", "password written to the log", "real"),
    ("F07", "comments", "# returns None if missing\ndef find(key): return TABLE[key]", "it raises KeyError instead", "real"),
    ("F08", "comments", "# bump the counter\ncounter += 1", "the comment is not precise", "noise"),
    ("F09", "comments", '"""Load the config."""\ndef load_config(path): ...', "path is not documented", "noise"),
    ("F10", "comments", "# TODO: add a cache here", "unfinished work", "noise"),
    ("F11", "style", "for i in items: send(i)", "rename i to item", "noise"),
    ("F12", "style", "options = dict(retries=3)", "use a literal", "noise"),
]
LABEL = {fid: label for fid, _, _, _, label in HISTORY}

VAGUE = "Review these code snippets. Be conservative and only report high-confidence findings."

# Step 4: Say what to report and what to skip, with the line drawn in words a reviewer could check. The
# comments rule keeps the useful case (a comment that is wrong) and drops the rest.
EXPLICIT = """Review these code snippets. Report a snippet only if one of these is true:
- bug: you can name an input that gives a wrong result or a crash.
- security: untrusted input reaches a query or a command as text, or a secret is written somewhere readable.
- comments: the comment claims something that the code contradicts.
Skip style, naming, missing or imprecise comments, TODO notes, and values formatted only for display."""

SCHEMA = {
    "type": "object",
    "properties": {"reported": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string"}, "why": {"type": "string"}},
        "required": ["id", "why"], "additionalProperties": False}}},
    "required": ["reported"], "additionalProperties": False,
}


def noise_by_category() -> dict[str, float]:
    labels = defaultdict(list)
    for _, category, _, _, label in HISTORY:
        labels[category].append(label)
    return {category: group.count("noise") / len(group) for category, group in labels.items()}


def main() -> None:
    # Step 1: Start from findings people have already judged. Without labels, "fewer comments" could just
    # as well mean fewer real bugs found.
    real = {fid for fid in LABEL if LABEL[fid] == "real"}
    print(f"[1] {len(HISTORY)} past findings: {len(real)} real, {len(HISTORY) - len(real)} noise")

    # Step 2: Measure per category. One overall number would hide which part of the prompt is weak.
    rates = noise_by_category()
    for category, rate in rates.items():
        print(f"[2]   {category:9} {rate:4.0%} noise")

    # Step 3: Switch the noisy categories off today, so people trust the rest again. It is temporary,
    # because it also hides the real findings in those categories.
    off = [category for category, rate in rates.items() if rate >= 0.75]
    lost = [fid for fid, category, _, _, label in HISTORY if category in off and label == "real"]
    print(f"[3] off for now: {', '.join(off)} (also hides {', '.join(lost) or 'nothing'})")
    print("[4] new prompt: 3 things to report, 5 to skip")

    # Step 5: Run both prompts over the same snippets and compare with the labels. Claude sees the code but
    # not the label. The new skip list was written from these same 12, so this shows only that it fits them.
    # Before you trust the gain, score it on labelled findings it was not written from.
    # (ask() runs outside pr/, so the criteria in pr/CLAUDE.md can't reach the vague run.)
    snippets = "\n\n".join(f"[{fid}]\n{code}" for fid, _, code, _, _ in HISTORY)
    print(f"[5] both prompts on the same snippets ({SOURCE}):")
    for name, prompt in (("vague", VAGUE), ("explicit", EXPLICIT)):
        reply = ask(prompt + "\nReturn the ids you report.", SCHEMA, f"s2_{name}", stdin=snippets)
        reported = {item["id"] for item in reply["structured_output"]["reported"]} & set(LABEL)
        noise = sorted(reported - real)
        print(f"      {name:8} {len(reported)} reported, {len(noise)} noise, {len(real - reported)} real missed")
        print(f"               noise: {', '.join(noise) or 'none'}")
    if not LIVE:
        print("\nThese replies were written for this page. Use --live\n"
              "for a real run, and labelled findings the prompt was\nnot written from for a fair one.")


if __name__ == "__main__":
    main()
