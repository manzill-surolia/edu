"""
The team's MCP servers: one shared file, no secret in it, one catalog.

Who has which server, from the team's file and each person's own.
  - A secret stays out of git: the file names a variable instead.
  - GitHub's own server replaces the one the team had built.

Run:
  python -m servers.server_desk          scripted replies, no key
  python -m servers.server_desk --live   real Claude (key in .env)
  python -m servers.try_server           starts the real servers
"""

from __future__ import annotations

import json
import re
import textwrap

from agent.loop import Run, run_agent
from descriptions.lookups import read_result
from servers.claims_server import BEYOND_GREP, CATALOG
from servers.old_setup import OLD_HOMES
from servers.scopes import PROJECT, documented, load, secret_findings, servers_for, variables_in
from servers.session import Session

SYSTEM = """You help the people at Larkway Travel Insurance with questions about policies, claims and our own software.

Take every figure from a tool's result or from a resource in the message. When a resource in the message holds the answer \
already, answer from it. If nothing here can answer the question, say so."""


def ask(client, session: Session, question: str, *resources: tuple[str, str]) -> Run:
    """One question in a conversation of its own.

    A resource is content: this program reads it and puts it before
    the question.
    In Claude Code a person writes @claims:policy://catalog,
    or Claude reads it with ReadMcpResourceTool.
    """
    attached = "".join(f'<resource server="{server}" uri="{uri}">\n{session.read(server, uri)}\n</resource>\n\n'
                       for server, uri in resources)
    return run_agent(client, attached + question, system=SYSTEM, tools=session.tools(), call_tool=session.call_tool)


def in_claude_code(client, session: Session, question: str) -> Run:
    """The question in a Claude Code session in the portal's folder.

    Claude Code's own Grep, Glob and Read come first on the list,
    then the tools of every server.
    """
    from builtin.toolbox import Toolbox
    from builtin.working_copy import WorkingCopy

    box = Toolbox(WorkingCopy(), ("Grep", "Glob", "Read"))

    def call_tool(name: str, args: dict) -> dict:
        return box.call_tool(name, args) if name in box.tools else session.call_tool(name, args)
    return run_agent(client, question, system=SYSTEM, tools=[*box.tools.values(), *session.tools()], call_tool=call_tool)


def came_back(run: Run) -> str:
    """Everything the tools have returned. Errors are left out."""
    return " ".join(part["text"] for call in run.calls if not call.result["isError"] for part in call.result["content"])


def outcome(run: Run, needs: list[str]) -> str:
    """Judged by the calls and the results, not by the words of the answer."""
    called = ", ".join(dict.fromkeys(call.name.rpartition("__")[2] for call in run.calls))
    if not called:
        return "no tool for it"
    return f"{called}: {'answered' if all(word in came_back(run) for word in needs) else 'no answer in it'}"


def verdicts(answer: str) -> dict[str, str]:
    """{"TC-131": "over the limit", ...} from the lines of an answer."""
    return {claim: said.lower() for claim, said in
            re.findall(r"(TC-\d+)\W+(within the limit|over the limit|no such cover)", answer, re.I)}


def main() -> None:
    from backend import documents, issue_tracker, store
    from claude_env import LIVE, get_client
    from demo.server_sessions import (ENV, GREP_QUESTION, ISSUE_QUESTION, LENAS_TOKEN, MORNING, MORNING_REQUEST, PRIYAS_HOME,
                                      QUESTION, scripted_claude, start, start_with_first_texts)
    from explain import explained

    say = explained({
        1: "Each developer has a list of servers at home. Nobody sees what the others have.",
        2: "This file is in git. Whoever clones the project has the same servers.",
        3: "The file names a variable. Each person's own environment has the value.",
        4: "What isn't ready for the team stays in the home folder. Git never sees it.",
        5: "A session connects to all servers and puts their tools on one list.",
        6: "A resource is read once and then stands in the message. A tool is asked each time.",
        7: "GitHub looks after a server for its issues. Our own copy of that is work and has gaps.",
        8: "Grep only sees files. The search tool's text says what it has that Grep can't, so Claude can choose it.",
    })
    client = get_client([scripted_claude] * 60)  # the scripted stand-in answers whatever the code sends
    who = "Claude" if LIVE else "scripted"
    store.reset()

    print("BEFORE, a list of servers in every home folder")
    say(f'[1] three sessions, one question:\n    "{QUESTION["ask"]}"')
    old = {name: Session(servers_for({}, home, ENV[name]), start) for name, home in OLD_HOMES.items()}
    for name, session in old.items():
        run = ask(client, session, QUESTION["ask"])
        print(f"  {name + ':':<7}{', '.join(session.servers) or 'no server':<16}{outcome(run, QUESTION['needs'])}")
    for name, home in OLD_HOMES.items():
        for finding in secret_findings(home["mcpServers"]):
            print(f"  {name}'s file: {finding}")
    print("  Tomas has a copy from March, with the old texts of Task 2.1.")

    print("\nAFTER, one file for the team")
    team = load(PROJECT / ".mcp.json")
    say("[2] .mcp.json:")
    for name, settings in team["mcpServers"].items():
        print(f"  {name:<8}{settings.get('url') or ' '.join([settings['command'], *settings['args']])}")
    print(f"  secrets in it: {'; '.join(secret_findings(team['mcpServers'])) or 'none'}")

    notes = documented((PROJECT / "servers" / "variables.example").read_text(encoding="utf-8"))
    say("[3] Lena's first day:")
    first_day = servers_for(team, {}, ENV["Lena"])
    for name, entry in first_day.items():
        for variable in entry.missing:
            print(f"  {name}: {variable} is not set\n    signing in: {Session(first_day, start).failed.get(name, 'worked')}")
            print(f"    variables.example says: {notes[variable].partition(',')[0]}")
    everyone = {name: ENV[name] | (LENAS_TOKEN if name == "Lena" else {}) for name in ENV}
    print(f"  she sets it: {', '.join(Session(servers_for(team, {}, everyone['Lena']), start).servers)} connected")

    homes = {name: {} for name in ENV} | {"Priya": load(PRIYAS_HOME / ".claude.json")}
    entries = {name: servers_for(team, homes[name], everyone[name]) for name in ENV}
    say("[4] who has which server now:")
    for name, own in entries.items():
        print(f"  {name + ':':<7}{', '.join(f'{server} ({entry.scope})' for server, entry in own.items())}")

    sessions = {name: Session(own, start) for name, own in entries.items()}
    priya = sessions["Priya"]
    say(f"[5] Priya's session: {len(priya.tools())} tools of {len(priya.servers)} servers, such as")
    for server in priya.servers:
        print(f"  {next(full for full, (owner, _) in priya.owner.items() if owner == server)}")
    print("  the question from above again:")
    for name, session in sessions.items():
        print(f"  {name + ':':<7}{outcome(ask(client, session, QUESTION['ask']), QUESTION['needs'])}")

    print(f"\nBEFORE, one look-up per claim: {len(MORNING)} new claims, is each within its limit?")
    right = {claim: label for claim, *_, label in MORNING}

    def costs(run: Run, sent: str) -> str:
        good = sum(verdicts(run.answer).get(claim) == label for claim, label in right.items())
        requests = sum(message["role"] == "assistant" for message in run.messages)
        return (f"{len(run.calls)} calls, {requests} request{'s' * (requests != 1)} to Claude\n"
                f"    {len(sent):,} characters of policies, {good} of {len(right)} right ({who})")

    lena = sessions["Lena"]
    run = ask(client, lena, MORNING_REQUEST)
    say(f"[6] with the tool: {costs(run, ''.join(part['text'] for call in run.calls for part in call.result['content']))}")
    print("\nAFTER, the catalog is read once")
    run = ask(client, lena, MORNING_REQUEST, ("claims", CATALOG))
    copy = lena.read("claims", CATALOG)
    say(f"[6] with {CATALOG}: {costs(run, copy)}")
    documents.amend("LT-211", "delay: up to $200", "delay: up to $300")
    limit = next(p for p in json.loads(copy)["policies"] if p["policy_id"] == "LT-211")["covers"]["delay"]["limit"]
    now = read_result(lena.call_tool("mcp__claims__extract_coverage_terms", {"policy_id": "LT-211", "cover": "delay"}))["limit"]
    print(f"  then LT-211 is changed: the copy says ${limit}, the tool ${now}\n  so before a payout the tool decides, not the copy")

    print(f'\nOne more question: "{ISSUE_QUESTION["ask"]}"')
    for label, session in (("BEFORE, the issues server that we built", old["Priya"]), ("AFTER, GitHub's own server", priya)):
        run = ask(client, session, ISSUE_QUESTION["ask"])
        say(f"[7] {label}\n    {outcome(run, ISSUE_QUESTION['needs'])}")
    print(f"  #7 is on page 2 of the list. Our server reads page 1: {len(issue_tracker.page())} of {len(issue_tracker.ENTRIES)} entries.")

    print(f'\nIn Claude Code, with Grep on the list: "{GREP_QUESTION["ask"]}"')
    for label, session in (("BEFORE, the search tool's text of Task 2.1", Session(entries["Lena"], start_with_first_texts)),
                           ("AFTER, the text says what Grep can't see", lena)):
        run = in_claude_code(client, session, GREP_QUESTION["ask"])
        say(f"[8] {label}\n    {outcome(run, GREP_QUESTION['needs'])}\n    {who}: {run.answer}")
    for part, sentence in zip(("PURPOSE", "USE WHEN", "RETURNS"), BEYOND_GREP["query_document_index"]):
        print(f"  the sentence added to its {part}:")
        for line in textwrap.wrap(sentence, 72):
            print(f"    {line}")
    if not LIVE:
        print("\nClaude's part is scripted. Add --live to see what Claude does with these servers.")


if __name__ == "__main__":
    main()
