"""
The risk coordinator: judge the claim, then choose the subagents.

The coordinator decides which subagents a claim needs; only those run.
  - Every finding comes back through the coordinator.

Run:
  python -m coordinator.risk_desk          scripted replies, no key
  python -m coordinator.risk_desk --live   real Claude (key in .env)
"""

from __future__ import annotations

import json
from functools import partial

from backend import risk_files, store
from coordinator.brief import Case, claims_in, made_from, write_brief
from coordinator.team import TEAM, run_subagent
from loop.agent_loop import quiet, run_agent
from tools import claim_tools, risk_tools
from tools.claim_tools import fail, ok, text_in

SYSTEM = """You coordinate the risk desk of Brightwater Insurance, a small insurer for homes and shops. Each message names \
one new claim. Your job is a risk report for it, or a person when the desk can't write one.

You don't search, read policies or write reports yourself. Judge the claim first. Then start the subagents that this \
claim needs, read what each one sends back, and decide what to do next. The descriptions of your tools say when each \
one fits.

When the report is filed or a person has the claim, say so in one sentence."""


class RiskDesk:
    """The coordinator. Its history goes on from claim to claim; what it knows about one claim is a Case of its own."""

    # We define __init__(): it sets up a new RiskDesk with its client, its log and an empty history.
    def __init__(self, client, log=quiet):
        # We keep the API client and the log function on the desk (self), to use in every method.
        self.client, self.log = client, log

        # We start the coordinator's conversation as an empty list: it will hold all the claims of the day.
        self.history: list[dict] = []

        # We start an empty list of the claims that history holds.
        self.remembers: list[str] = []

        #   Good practice: give the coordinator only the tools to delegate and decide, no search or read tools, so the work and every result must pass through its subagents.

        #   Bad practice: giving the coordinator the subagents' search and policy tools too: it can do the research itself, skip its team, and nothing is routed through the hub any more.

        # Step 1:

        # We give the coordinator its tools with risk_tools.coordinator_tools(TEAM): judge_claim, start_subagent and hand_to_person, and nothing that searches or reads.
        self.tools = risk_tools.coordinator_tools(TEAM)

        # We log the names of those tools, joined with ", ".
        log(f"[1] its tools: {', '.join(t['name'] for t in self.tools)}")

    def assess(self, claim_id: str) -> Case:
        """One claim from start to end. A claim that ends with neither a report nor a person goes to a person."""
        case = Case(risk_files.claim_file(claim_id))
        run = run_agent(self.client, f"New claim {claim_id}. Assess its risk.\n{json.dumps(case.claim)}", system=SYSTEM,
                        tools=self.tools, call_tool=partial(self.call_tool, case), history=self.history)
        if run.finished:
            self.history = run.messages
            self.remembers.append(claim_id)
        if store.outcome(claim_id) == "not decided":
            store.hand_over(claim_id, f"no risk report: {run.stopped_by}")
        return case

    def call_tool(self, case: Case, name: str, args: dict) -> dict:
        """The coordinator's three tools. The claim comes from the case, so a call can't reach another claim."""
        try:
            if name == "judge_claim":
                return self.judge(case, text_in(args, "kind"), text_in(args, "reason"))
            if name == "start_subagent":
                return self.start(case, text_in(args, "subagent"), text_in(args, "question"))
            if name == "hand_to_person":
                return claim_tools.call_tool(name, {**args, "claim_id": case.claim_id})
            return fail(f"no tool called {name}")
        except KeyError as missing:
            return fail(f"the input has no {missing}, or it names no such subagent")
        except ValueError as problem:
            return fail(str(problem))

    #   Good practice: have the coordinator classify each request before it delegates, and refuse in code any subagent start until that judgement is recorded.

    #   Bad practice: running every subagent on every request: slow searches that add nothing to a simple case, and more for the synthesis to sort through.

    # We define judge(): it records how much work a claim needs (routine or unusual) in its Case, and returns a tool result (-> dict).
    def judge(self, case: Case, kind: str, reason: str) -> dict:
        # Step 2:

        # If kind is not one of risk_tools.KINDS ("routine", "unusual"), we raise a ValueError that names the allowed kinds.
        if kind not in risk_tools.KINDS:
            raise ValueError(f"a claim is {' or '.join(risk_tools.KINDS)}, not {kind}")

        # We keep the kind and the reason in the Case; start(case, subagent, question) checks case.kind before any subagent runs.
        case.kind, case.why = kind, reason

        # We log the claim and how it was judged, with the reason.
        self.log(f"[2] {case.claim_id} is {kind}: {reason}")

        # We return ok({"judged": kind}): it tells the coordinator that the judgement is recorded, so now it chooses the subagents.
        return ok({"judged": kind})

    # We define start(): it runs one subagent on this claim and returns, as a tool result (-> dict), what it found or how it failed.
    def start(self, case: Case, subagent: str, question: str) -> dict:
        # If the claim has no kind yet (judge() was never called), we return fail() with a message that says to use judge_claim first.
        if not case.kind:
            return fail("No subagent starts before the claim is judged. Use judge_claim first.")

        # We look up the subagent in TEAM, and build its brief with write_brief(case, subagent, question).
        who, brief = TEAM[subagent], write_brief(case, subagent, question)

        # We append the subagent's name to case.started, the list of subagents in the order they started.
        case.started.append(subagent)

        # We keep the claims of the day (self.remembers) that the brief doesn't name, found with claims_in(): the ones kept out (the brackets are a short for loop).
        kept_out = [c for c in self.remembers if c not in claims_in(brief)]

        # We log which claims the subagent gets and, with `if ... else`, which ones it doesn't.
        self.log(f"[3] {subagent} gets {', '.join(claims_in(brief))}" + (f" (not {', '.join(kept_out)})" if kept_out else ""))

        # We clear case.report, so a report found after this run can only be one filed in this run.
        case.report = None

        # We run the subagent with run_subagent(); partial() fixes case as the first argument of self.subagent_tool. We get back its result and the tools it used.
        result, used = run_subagent(self.client, who, brief, partial(self.subagent_tool, case))

        # If synthesis filed a report or didn't fail, self.filed(case) gives the result: the filed report, or an "unfinished" error when none was filed, whatever synthesis said.
        if subagent == "synthesis" and (case.report or not result["isError"]):
            result = self.filed(case)

        # We read the JSON object inside the result's content with claim_tools.read_result().
        data = claim_tools.read_result(result["content"])

        # We name what comes back with two `if ... else` in a row: an error, the report, or one message.
        back = "an error" if result["isError"] else "the report" if "report" in data else "one message"

        # We count how often each tool was used, with used.count(name), in a dict (the braces are a short for loop).
        times = {name: used.count(name) for name in used}

        # We join the tool names with ", " and add "(n times)" to a tool used more than once.
        tools = ", ".join(name + (f" ({n} times)" if n > 1 else "") for name, n in times.items())

        # We log the tools used (or 'no tool') and what comes back.
        self.log(f"[4]   used {tools or 'no tool'}; {back} comes back")

        # If the subagent failed, we keep its error and log it, then return the result to the coordinator.
        if result["isError"]:
            # We keep the error in case.failures under the subagent's name.
            case.failures[subagent] = data

            # We log the error's kind (errorCategory) and its description.
            self.log(f"[6]   {data['errorCategory']}: {data['description']}")

            # We log the query it tried, the number of tries and how many partial results it had, using get() with a default when a key is missing.
            self.log(f"[6]   query: {data.get('attempted_query', 'none')}; tries: {data.get('attempts', 1)}; "
                     f"partial: {len(data['partial_results']) or 'none'}")

            # We return the error result as it is, so the coordinator decides.
            return result

        # The subagent worked, so we remove any earlier failure of it from case.failures (pop with None doesn't fail when it isn't there).
        case.failures.pop(subagent, None)

        # If the data has findings, we append them to the subagent's list in case.findings (setdefault starts an empty list the first time).
        if "findings" in data:
            case.findings.setdefault(subagent, []).append(data["findings"])

        #   Good practice: have the coordinator read each report's gaps, send one targeted question to the subagent that can fill each, then run synthesis again.

        #   Bad practice: accepting the first report as complete, or restarting the whole team for one missing fact, which repeats every search.

        # Step 5:

        # For each gap the report names (get() gives an empty dict or list when there is no report or no gaps), we log it.
        for gap in data.get("report", {}).get("gaps", []):
            self.log(f"[5] gap in the report: {gap}")

        # We return the result to the coordinator whole, gaps included, so it decides whom to ask and what.
        return result

    @staticmethod
    def filed(case: Case) -> dict:
        """The report that synthesis filed in this run. Without one the run has failed, whatever it said."""
        if case.report:
            return ok({"report": case.report})
        return risk_tools.failure("unfinished", "synthesis ended without filing a report", retryable=True, subagent="synthesis",
                                  partial_results=[], recovery_suggestion=TEAM["synthesis"].if_it_fails)

    def subagent_tool(self, case: Case, name: str, args: dict) -> dict:
        """The subagents' tools. A report is filed under this claim, with a note of what it was made from."""
        if name != "write_report":
            return risk_tools.call_tool(name, args)
        try:
            case.report = store.file_report(case.claim_id, args["rating"], args["reasons"], args["gaps"], made_from(case))
            return ok(case.report)
        except (KeyError, ValueError) as problem:
            return fail(f"the report was not filed: {problem}")


def main() -> None:
    from claude_env import LIVE, get_client
    from coordinator import old_desk
    from demo.risk_queue import QUEUE, SCRIPT
    from explain import explained

    say = explained({
        1: "The coordinator only judges, delegates and decides. Every finding and every error comes back to it.",
        2: "The claim is judged before anybody starts. The subagents are chosen from that, not from a fixed list.",
        3: "The brief is built from this claim's own findings. The coordinator's long history is never sent.",
        4: "A subagent runs its own loop with its own tools. What it reads stays there; its last message comes back.",
        5: "The coordinator reads the report for gaps and asks one subagent for the missing fact, not all of them.",
        6: "A failure comes back with its kind, the query and what was found, so the coordinator can decide.",
        7: "Code notes in the report what it was made from. A missing search can't look like \"no incidents\".",
    })
    client = get_client(SCRIPT)
    print("The queue:")
    for claim_id in QUEUE:
        claim = risk_files.claim_file(claim_id)
        print(f"  {claim_id} {claim['what']}, ${claim['amount']:,.2f}, {claim['area']}")

    if not LIVE:  # the problem first: the same queue at the old desk, on scripted replies
        store.reset()
        print("\nBEFORE: all three subagents for every claim, one long history")
        history: list[str] = []
        for claim_id in QUEUE:
            print(f"  {claim_id}: {old_desk.assess(client, claim_id, history)}\n    result: {store.outcome(claim_id)}")

    store.reset()
    print("\nAFTER: the coordinator judges each claim first")
    desk = RiskDesk(client, log=say)
    for claim_id in QUEUE:
        print()
        case = desk.assess(claim_id)
        if case.failures:
            say(f"[7] {claim_id}: {store.outcome(claim_id)}")
        else:
            print(f"    result: {store.outcome(claim_id)}")


if __name__ == "__main__":
    main()
