"""
C2.2 · A /review for the whole team, and a skill that runs in a fork
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A command is a Markdown file. In ~/.claude/commands/ it is yours
    alone; in the project's .claude/commands/ git gives it to everybody.
  - A skill is a folder with a SKILL.md, in .claude/skills/ for the team
    or in ~/.claude/skills/ for you.
  - context: fork runs a skill in a subagent. Its searches stay there,
    and only its answer comes back to your conversation.
  - argument-hint shows what to type after the name. allowed-tools is
    the exam's answer for limiting a skill's tools.

KEY IDEAS
  - Your command works and a teammate doesn't have it: look where the
    file is. The place is the whole registration.
  - Good to know: allowed-tools only saves a question today;
    disallowed-tools blocks. Commands and skills are one feature now.
  - Distractor: "name the command in CLAUDE.md or in settings.json so
    the team gets it". Wrong: neither file can add a command.
  - Distractor: "ask everybody to restart Claude Code". Wrong: a restart
    finds no file that isn't on that laptop.
  - Distractor: "tell the skill to answer in five lines". Wrong: that
    shortens the answer. All it read still fills your conversation.
  - Distractor: "run /compact after the skill". Wrong: it cleans up
    afterwards and loses details. A fork keeps the reading out.

RUN
  python -m checks.team_commands          scripted replies, no key
  python -m checks.team_commands --live   real Claude does the analysis
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace

from checks.discovery import Laptop, menu, runs, who_starts
from checks.forked_skill import Run, ask, check_summary, findings_of, read_summary, run_skill, size
from checks.typed_text import files_added, prompt_for


def who_runs_what(laptops: list[Laptop], name: str) -> dict[str, list[str]]:
    """{what runs when they type /name: the people who get it}"""
    answers: dict[str, list[str]] = {}
    for laptop in laptops:
        answers.setdefault(runs(laptop, name), []).append(laptop.person)
    return answers


def show_who_has_it(step: int, laptops: list[Laptop], review: str, say) -> None:
    answers = who_runs_what(laptops, "review")
    say(f"[{step}] what /review runs, person by person:")
    for what, people in answers.items():
        print(f"      {', '.join(people)}: {what}")
    print(f"      the review reaches {len(answers.get(review, []))} of {len(laptops)}")


def show_typed(laptop: Laptop, name: str, typed: str) -> None:
    """What was typed, the line of the command's text that it changed, and the files that come along."""
    command = menu(laptop)[name]
    prompt, before = prompt_for(command, typed), command.text.splitlines()
    print(f"      /{name} {typed}")
    print(f"      | {next((line for line in prompt.splitlines() if line and line not in before), '')}")
    if files := files_added(prompt):
        print(f"      + {', '.join(file.rpartition('/')[2] for file in files)}")


def tools_used(run: Run) -> str:
    return ", ".join(f"{count} {tool}" for tool, count in Counter(run.calls).items()) or "no tool"


def show_summary(answer: str | None) -> None:
    summary = read_summary(answer)
    if summary is None:
        print(f"      {'the answer is not the JSON that SKILL.md asks for' if answer else 'the subagent ended without an answer'}")
        return
    for finding in findings_of(summary):
        print(f"      {finding.get('severity')}: {finding.get('finding')}")
    print(f"      compared with src/: {'; '.join(check_summary(summary)) or 'file names and count are right'}")


def main() -> None:
    from claude_env import LIVE, get_client
    from demo import loans_session as demo
    from explain import explained
    from laptops.team import after, before

    say = explained({
        1: "~/.claude/ is one person's own folder. It is outside the repository, so git never sends it.",
        2: "The file's place gives the name; a sub-folder adds a prefix. Nothing is registered.",
        3: "After a git pull everybody has .claude/. Look again, with the same code as before.",
        4: "One name in two places: the personal file runs. So move a file, don't copy it.",
        5: "The words after the name go into the text. A line with @ adds a file.",
        6: "Without a fork the skill reads in your conversation, and every file stays there.",
        7: "context: fork starts a second conversation. It gets the skill's text, not your messages.",
        8: "Only the last answer comes back. You don't see what was read, so check the answer.",
    })
    print("PART 1: /review\n\nBEFORE: Dana saved review.md in her home folder")
    show_who_has_it(1, before(), "~/.claude/commands/review.md", say)

    print("\nAFTER: review.md is in the repository")
    team = {laptop.person: laptop for laptop in after()}
    commands = menu(team["ben"])
    say("[2] in .claude/, for everybody who pulls:")
    for name, one in commands.items():
        print(f"      /{name:<17} {one.path.removeprefix('.claude/')}")
    by_hand = [f"/{name}" for name, one in commands.items() if who_starts(one) == "only you"]
    print(f"      only a person can start: {', '.join(by_hand)}")
    show_who_has_it(3, list(team.values()), ".claude/commands/review.md", say)
    dana = after(dana_keeps_her_copy=True)[0]
    say(f"[4] if Dana copies the file and keeps the old one:\n      she still runs {runs(dana, 'review')}")
    say("[5] what somebody types, and what Claude gets:")
    for name, typed in demo.TYPED:
        show_typed(team["ben"], name, typed)
    show_typed(team["ivy"], *demo.IVY_TYPES)

    print(f"\nPART 2: Dana types /analyze-codebase {demo.AREA}")
    skill = commands["analyze-codebase"]
    if not LIVE:
        print("\nBEFORE: the same skill without context: fork")
        client, chat = get_client(demo.SCRIPT), list(demo.EARLIER)
        run = run_skill(client, replace(skill, fields={**skill.fields, "context": ""}), demo.AREA, chat)
        say(f"[6] in Dana's conversation: {tools_used(run)}")
        sent, _ = ask(client, chat, demo.QUESTION)
        print(f"      her next message sends {sent:,} characters")
        print("\nAFTER: SKILL.md says context: fork")

    client, chat = get_client(demo.SCRIPT), list(demo.EARLIER)
    run = run_skill(client, skill, demo.AREA, chat)
    seen = sum(message in run.conversation for message in demo.EARLIER)
    say(f"[7] in the subagent ({skill.fields.get('agent')}): {tools_used(run)}")
    print(f"      Dana's {len(demo.EARLIER)} earlier messages: {seen} of them in there")
    say(f"[8] back in Dana's conversation: {size(chat[-1:]):,} characters")
    show_summary(run.answer)
    sent, answer = ask(client, chat, demo.QUESTION)
    print(f"      her next message sends {sent:,} characters")
    print(f"\nDana: {demo.QUESTION}\nClaude: {answer or '[no answer]'}")


if __name__ == "__main__":
    main()
