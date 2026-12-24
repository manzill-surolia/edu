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

    def __init__(self, client, log=quiet):
        self.client, self.log = client, log
        self.history: list[dict] = []  # the coordinator's conversation, all claims of the day
        self.remembers: list[str] = []  # the claims in that history
        # Step 1: Build a hub-and-spoke architecture: give the coordinator only the tools of a hub.
        #
        #   In a hub-and-spoke architecture the coordinator is the hub and the subagents are the spokes. The spokes never talk to each other: all inter-subagent communication, error handling and information routing passes through the hub. The incidents that incident-search finds for CL-303 don't go to synthesis directly; they come back to the coordinator, which decides what goes on. That only holds if the hub can't do the spokes' work itself.
        #
        #   Good practice: give the coordinator only the tools to delegate and decide, no search or read tools, so the work and every result must pass through its subagents.
        #   Bad practice: giving the coordinator the subagents' search and policy tools too: it can do the research itself, skip its team, and nothing is routed through the hub any more.
        #
        #   So the coordinator gets three tools, judge_claim, start_subagent and hand_to_person, and no search or policy tool: risk_tools.coordinator_tools(team) builds them when RiskDesk(client, log) is made.
        # coordinator_tools(TEAM) lists every subagent's description in start_subagent, so the coordinator knows whom it can start.
        self.tools = risk_tools.coordinator_tools(TEAM)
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

    def judge(self, case: Case, kind: str, reason: str) -> dict:
        # Step 2: Analyze query requirements first: judge the claim, then dynamically select which subagents to invoke.
        #
        #   A burst pipe in a kitchen and a storm-damaged shop roof need different work. Always routing through the full pipeline would start incident-search for CL-301 too: a slow search that tells nothing new about a burst pipe. A coordinator that looks at the claim first can choose: a routine claim gets policy-analysis and synthesis, an unusual one incident-search as well.
        #
        #   Good practice: have the coordinator classify each request before it delegates, and refuse in code any subagent start until that judgement is recorded.
        #   Bad practice: running every subagent on every request: slow searches that add nothing to a simple case, and more for the synthesis to sort through.
        #
        #   So the coordinator's first call is judge_claim, routine or unusual with a reason, and start() refuses every subagent until it has been made: judge(case, kind, reason) records the judgement.
        # Only a kind in risk_tools.KINDS, routine or unusual, is taken; any other goes back to Claude as an error.
        if kind not in risk_tools.KINDS:
            raise ValueError(f"a claim is {' or '.join(risk_tools.KINDS)}, not {kind}")
        # The Case keeps the kind and the reason; start(case, subagent, question) checks case.kind before anyone runs.
        case.kind, case.why = kind, reason
        self.log(f"[2] {case.claim_id} is {kind}: {reason}")
        # ok({"judged": kind}) tells the coordinator that the judgement is recorded, so now it chooses the subagents.
        return ok({"judged": kind})

    def start(self, case: Case, subagent: str, question: str) -> dict:
        """Run one subagent on this claim, and send back what it found or how it failed."""
        if not case.kind:
            return fail("No subagent starts before the claim is judged. Use judge_claim first.")
        who, brief = TEAM[subagent], write_brief(case, subagent, question)
        case.started.append(subagent)
        kept_out = [c for c in self.remembers if c not in claims_in(brief)]
        self.log(f"[3] {subagent} gets {', '.join(claims_in(brief))}" + (f" (not {', '.join(kept_out)})" if kept_out else ""))

        case.report = None
        result, used = run_subagent(self.client, who, brief, partial(self.subagent_tool, case))
        if subagent == "synthesis" and (case.report or not result["isError"]):
            result = self.filed(case)  # the report itself, whatever synthesis says about it, or when it says nothing
        data = claim_tools.read_result(result["content"])
        back = "an error" if result["isError"] else "the report" if "report" in data else "one message"
        times = {name: used.count(name) for name in used}
        tools = ", ".join(name + (f" ({n} times)" if n > 1 else "") for name, n in times.items())
        self.log(f"[4]   used {tools or 'no tool'}; {back} comes back")

        if result["isError"]:
            case.failures[subagent] = data
            self.log(f"[6]   {data['errorCategory']}: {data['description']}")
            self.log(f"[6]   query: {data.get('attempted_query', 'none')}; tries: {data.get('attempts', 1)}; "
                     f"partial: {len(data['partial_results']) or 'none'}")
            return result
        case.failures.pop(subagent, None)
        if "findings" in data:
            case.findings.setdefault(subagent, []).append(data["findings"])

        # Step 5: Run iterative refinement loops: the coordinator evaluates synthesis output for gaps, then asks again.
        #
        #   A first report is often not quite complete. For CL-303 synthesis writes "how old is the roof? Clause 4.2 needs it", a fact that no finding gave. Starting the whole team again would repeat every search. One targeted question to policy-analysis, which can read the building file, closes the gap, and then the coordinator re-invokes synthesis with the new finding.
        #
        #   Good practice: have the coordinator read each report's gaps, send one targeted question to the subagent that can fill each, then run synthesis again.
        #   Bad practice: accepting the first report as complete, or restarting the whole team for one missing fact, which repeats every search.
        #
        #   So the report goes back to the coordinator with its gaps, and synthesis's description tells it what to do with one: ask the right subagent that one question, then start synthesis once more. start(case, subagent, question) returns it here.
        # Each gap that synthesis wrote into its report is shown in the log; the coordinator reads the same gaps in the result.
        for gap in data.get("report", {}).get("gaps", []):
            self.log(f"[5] gap in the report: {gap}")
        # The result goes back to the coordinator whole, gaps included, so it decides whom to ask and what.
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
