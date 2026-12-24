"""
D4.6 · The pass desk: one question at a time, so that nothing hides
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Many files in one pass get uneven attention: some a close look,
    some a quick one, and the same line two verdicts. Review each file
    alone, then in a pass of its own how the files work together.
  - The session that wrote the code still has its reasons in view, so it
    seldom questions them. An independent instance gets only the code.
  - The pass across the files gets no findings of the first pass. Code
    joins the lists afterwards.
  - A check gives a verdict and a confidence for each finding. Labelled
    work shows from which confidence on it can be trusted.
  - One accuracy for everything hides a weak kind of document or field.
    Measure each one, and go on reading samples of the sure ones.

KEY IDEAS
  - Confidence is not severity. The level decides where a finding goes,
    the confidence only if a person looks first.
  - Distractor: "use a larger context window". Wrong: the files fit
    already. The attention is what gets thin.
  - Distractor: "tell the same session to be critical, or let it think
    longer". Wrong: its earlier reasons stay in the conversation.
  - Distractor: "let the pass across the files run the tests". Wrong:
    they need a bank and a database, which a review doesn't have.
  - Distractor: "errors jumped, so raise the limit". Wrong: these were
    the sure ones. First find out what has changed.

RUN
  python -m review.pass_desk          scripted replies, no key needed
  python -m review.pass_desk --live   real Claude: 13 requests
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass, field

from backend import store
from backend.changes import files_of, lines_of
from backend.read_again import MONTHS, SAMPLES, VALUES, VERDICTS
from criteria.request import NotReviewed
from criteria.score import score
from review.instances import across_request, ask, check_request, file_request
from review.measure import alarms, limit, limits, share, stopped, to_check, unread
from review.routing import CLOSES, COMMENT, DROPPED, PERSON, TWO, by_id, join, route, takes

CHANGE = "PR-68"
VERDICT_TARGET, VERDICTS_ENOUGH = 0.95, 20  # a wrong verdict costs a developer some minutes
VALUE_TARGET = 0.98  # a wrong value costs money
A_MAIL = {"supplier": 0.93, "number": 0.97, "date": 0.88, "total": 0.75}  # how sure Claude was about one record


@dataclass
class Review:
    """What the passes brought for one pull request."""
    per_file: list[dict] = field(default_factory=list)
    across: list[dict] = field(default_factory=list)
    missing: dict[str, str] = field(default_factory=dict)  # a pass without an answer -> why
    findings: list[dict] = field(default_factory=list)  # of both, each with an id
    verdicts: dict[str, dict] = field(default_factory=dict)  # id -> what the check said
    ends: dict[str, tuple[str, str]] = field(default_factory=dict)  # id -> (where it goes, why)

    def going(self, *ends: str) -> list[dict]:
        """The findings that go to one of these places."""
        return [f for f in self.findings if self.ends[f["id"]][0] in ends]

    @property
    def closed(self) -> bool:
        """Nobody can merge: something serious is true or still open, or a part was never reviewed."""
        return bool(self.missing or self.going(CLOSES) or [f for f in self.going(PERSON) if f["level"] == "high"])


def review(client, pr: str) -> Review:
    """All passes over one pull request, each by a new instance, and then the desk: comments, or a person."""
    done = Review()

    def one(what: str, request: dict) -> list[dict]:
        try:
            return ask(client, request)
        except NotReviewed as why:  # a pass that broke off has found nothing, and that must not look like a clean file
            done.missing[what] = str(why)
            return []

    for file in files_of(pr):
        done.per_file += [finding | {"file": file} for finding in one(file, file_request(pr, file))]  # it saw no other file
    done.across = one("how the files work together", across_request(pr))
    done.findings = [f | {"id": f"F{n}", "level": f["level"].casefold()} for n, f in enumerate(done.per_file + done.across, 1)]
    if done.findings:
        done.verdicts = by_id(one("the check of the findings", check_request(pr, done.findings)), done.findings)
    sure_enough = {kind: limit(rows, VERDICT_TARGET, VERDICTS_ENOUGH) for kind, rows in VERDICTS.items()}
    done.ends = {f["id"]: route(f, done.verdicts.get(f["id"]), sure_enough) for f in done.findings}
    file_review(pr, done)
    return done


def file_review(pr: str, done: Review) -> None:
    """Comments on the pull request, and work for a person. An empty list says "nothing to say": not while a pass
    is missing or a person still has to look at a finding."""
    comments = done.going(CLOSES, COMMENT)
    if comments or not (done.missing or done.going(PERSON)):
        store.post(pr, join(comments))
    for what, why in done.missing.items():
        store.hand_over(pr, f"no answer for {what}: {why}")
    for f in done.going(PERSON):
        store.hand_over(pr, f"{short(f)}, {done.ends[f['id']][1]}")


def problems(pr: str, found: list[dict]) -> tuple[list[str], list[str]]:
    """(problems found, problems missed), by the decisions of the team. A problem between two files counts at either place."""
    turned = [f | {"file": f["other_file"], "line": f["other_line"]} for f in found if f.get("other_file")]
    counted = score({pr: found + turned})
    return list(counted.found), counted.missed


def same_line(pr: str, found: list[dict]) -> list[tuple[str, str]]:
    """[(a reported place, the same line in another file that nobody reported)]: one line, judged in two ways."""
    reported = {(f["file"], f["line"]) for f in found} | {(f.get("other_file"), f.get("other_line")) for f in found}
    code = {(file, number): text.strip() for file, number, _, text in lines_of(pr)}
    return [(at(*here), at(*there)) for here in code if here in reported and len(code[here]) > 15 for there in code
            if there not in reported and there[0] != here[0] and code[there] == code[here]]


def at(file: str, line: int | None) -> str:
    return file.split("/")[-1] + (f":{line}" if line else "")


def short(finding: dict) -> str:
    return at(finding["file"], finding["line"])


def wrapped(words: str, indent: int = 4) -> None:
    print(textwrap.fill(words, 57, initial_indent=" " * indent, subsequent_indent=" " * (indent + 2), break_on_hyphens=False))


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.pass_day import SCRIPT
    from explain import explained
    from review import old_desk

    say = explained({
        1: "Nothing is cut off, all files fit in. But one answer has to go into every file and every pair.",
        2: "The same request, but its own reasons stand above it. It seldom questions what it has explained.",
        3: "Each file gets a new instance and the same rules. No file has to share the attention.",
        4: "One question for all files. It isn't told what the first pass found, or it would look there.",
        5: "The level says where a finding goes. The confidence only says if a person looks first.",
        6: "One average hides a kind that comes in seldom. So count for each kind and each field.",
        7: "Nobody checks the sure ones any more. So a person goes on reading some of every kind.",
    })
    client = get_client(SCRIPT)
    store.reset()
    files, every = files_of(CHANGE), len(problems(CHANGE, [])[1])

    print(f"{CHANGE} changes {len(files)} files of paydesk: every amount is a whole\nnumber of cents now. The team knows of {every} problems in it.\n")
    print("BEFORE, all files and all questions in one request:")
    first, broke_off = attempt(old_desk.one_pass, client)
    found, missed = problems(CHANGE, first)
    say(f"[1] one pass: {broke_off or f'{len(found)} of {every} problems found'}")
    if not broke_off:
        wrapped(f"not found: {', '.join(missed) or 'nothing'}")
    for reported, not_reported in same_line(CHANGE, first)[:1]:
        print(f"    {reported} is reported,\n    the same line in {not_reported} is not")
    author, broke_off = attempt(old_desk.by_author, client)
    kept = problems(CHANGE, author)[0]
    say(f"[2] the session that wrote it: {broke_off or f'{len(kept)} of {every} found'}")
    lost = [f for f in first if (known := problems(CHANGE, [f])[0]) and known[0] not in kept]
    if lost and not broke_off:
        print(f"    no longer found: {', '.join(map(short, lost))}")
        print(f"    its own words about {lost[0]['file'].split('/')[-1]}:")
        wrapped(f'"{old_desk.own_words(CHANGE, lost[0]["file"])}"', 6)
    print("What is wrong: too much is asked at once, and the author\nhas already told itself that its choices are right.")

    print("\nAFTER, a new instance for every question:")
    done = review(client, CHANGE)
    inside, all_found = problems(CHANGE, done.per_file)[0], problems(CHANGE, done.per_file + done.across)[0]
    say(f"[3] {len(files)} requests, one file in each: {len(inside)} problems")
    print(f"    the same line, judged in two ways: {len(same_line(CHANGE, done.per_file))}")
    say(f"[4] 1 request across the files: {len(all_found) - len(inside)} more")
    for f in done.across:
        if takes(f) == TWO and set(problems(CHANGE, [f])[0]) - set(inside):
            print(f"    {short(f)} with {at(f['other_file'], f['other_line'])}:")
            wrapped(f["goes_wrong"], 6)
    print_ends(say, done)
    print(f"    problems found: one pass {len(found)}, its author {len(kept)}, the passes {len(all_found)}")

    print_samples(say, print_limits(say))
    if not LIVE:
        print("\nScripted replies (demo/pass_day.py), made-up counts: they\nshow what the code does, not how good Claude is.")


def attempt(reviewer, client) -> tuple[list[dict], str]:
    """(the findings of an old review, why there is none)"""
    try:
        return reviewer(client, CHANGE), ""
    except NotReviewed as why:
        return [], f"no answer, {why}"


def shown(sure: float | None) -> str:
    return "none" if sure is None else f"{sure:.2f}"


def print_ends(say, done: Review) -> None:
    say(f"[5] {'1 request, the check':<22}{'level':<8}{'sure':<6}goes to")
    for f in done.findings:
        judged, (end, why) = done.verdicts.get(f["id"]), done.ends[f["id"]]
        print(f"    {short(f):<22}{f['level']:<8}{shown(judged['confidence']) if judged else '-':<6}{end}")
        if end == DROPPED:
            wrapped(why, 6)
    hidden = [f for f in done.findings if (v := done.verdicts.get(f["id"])) and v["confidence"] < 0.85 and f["level"] == "high"]
    print(f"    \"post from 0.85 on\" would hide {len(hidden)} of level high")
    print(f"    {len(done.going(CLOSES, COMMENT))} go out as {len(store.COMMENTS.get(CHANGE, []))} comments, one for each line")
    print(f"    the merge is {'closed' if done.closed else 'open'}")
    for what, why in done.missing.items():
        wrapped(f"no answer for {what}: {why}. A person takes it")


def print_limits(say) -> dict:
    values = [row for fields in VALUES.values() for rows in fields.values() for row in rows]
    print(f"\nThe same with invoices: \"{share(values):.0%} are right, so nobody\nhas to check them any more\"?")
    rule = limits(VALUES, VALUE_TARGET)
    say(f"[6] {sum(row.read for row in values):,} values, read again by people: {share(values):.0%} right")
    names = list(next(iter(VALUES.values())))
    print(f"    {'':<6}" + "".join(f"{name:<10}" for name in names).rstrip())
    for kind, fields in VALUES.items():
        print(f"    {kind:<6}" + "".join(f"{f'{share(fields[f]):.0%} {shown(rule[kind, f])}':<10}" for f in names).rstrip())
    print(f"    and the limit: from there on {VALUE_TARGET:.0%} are right")
    print(f"    {'nobody checks':<26}{'values':<9}wrong")
    rules = {"all of them": dict.fromkeys(rule, 0.0), "from 0.80 on, all kinds": dict.fromkeys(rule, 0.8), "from the limits above": rule}
    for name, each in rules.items():
        count, wrong = unread(VALUES, each)
        print(f"    {name:<26}{count:<9,}{wrong}")
    return rule


def print_samples(say, rule: dict) -> None:
    found = alarms(SAMPLES)
    say(f"[7] {'wrong in 100 sure values':<26}" + "".join(f"{month:<7}" for month in MONTHS).rstrip())
    for segment, wrong in SAMPLES.items():
        if segment in found:
            print(f"    {', '.join(segment):<26}" + "".join(f"{n:<7}" for n in wrong).rstrip() + " stop")
    others = [max(wrong) for segment, wrong in SAMPLES.items() if segment not in found]
    print(f"    the other {len(others)} fields were never above {max(others, default=0)}")
    for kind, name in found:
        store.hand_over(f"every {name} in a {kind}", "many more wrong ones in the sample. Find out what has changed")
        print(f"    to a person: every {name} in a {kind}")
    now = stopped(rule, found)
    print(f"    checked in one mail: {', '.join(to_check('mail', A_MAIL, rule))}. Now: {', '.join(to_check('mail', A_MAIL, now))}")


if __name__ == "__main__":
    main()
