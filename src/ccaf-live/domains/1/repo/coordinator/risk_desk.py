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

    # __init__(): sets up a new desk; it runs when RiskDesk(client) is called.
    #   def __init__(...)  makes the function that sets up a new object
    #   self               the new RiskDesk object
    #   client             the connection to the model
    #   log=quiet          where the log goes; quiet writes it nowhere
    def __init__(self, client, log=quiet):
        # We keep the connection to the model on the desk itself, as self.client, to use in every method.
        self.client = client

        # We keep the log function on the desk too, as self.log: judge() and start() write their log lines with it.
        self.log = log

        # We start the coordinator's conversation as an empty list: it will hold all the claims of the day.
        self.history: list[dict] = []

        # We start an empty list of the claims that history holds.
        self.remembers: list[str] = []

        #   Good practice: give the coordinator only the tools to delegate and decide, no search or read tools, so the work and every result must pass through its subagents.

        #   Bad practice: giving the coordinator the subagents' search and policy tools too: it can do the research itself, skip its team, and nothing is routed through the hub any more.

        # Step 1:

        # We give the coordinator its tools with risk_tools.coordinator_tools(TEAM): judge_claim, start_subagent and hand_to_person, and nothing that searches or reads.
        self.tools = risk_tools.coordinator_tools(TEAM)

        # We log the names of those tools: "judge_claim, start_subagent, hand_to_person".
        #   for t in self.tools  goes through the three tool definitions
        #   t['name']            reads the name of each one
        #   ', '.join(...)       puts ", " between the names
        #   f"[1] ..."           a text; { } is filled with the joined names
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

    # judge(): records how much work a claim needs, before anybody starts.
    #   def judge(...)  makes a function with this name
    #   self            the RiskDesk object it works on
    #   case: Case      input: what the desk knows about this one claim
    #   kind: str       input: the judgement, "routine" or "unusual"
    #   reason: str     input: the reason for it, "storm damage"
    #   -> dict         returns a tool result with {"judged": "unusual"}
    def judge(self, case: Case, kind: str, reason: str) -> dict:
        # Step 2:

        # If kind is not one of risk_tools.KINDS ("routine", "unusual"), we raise a ValueError that names the allowed kinds.
        #   kind not in ...KINDS   true for any word but those two
        #   raise ValueError(...)  stops here with an error
        #   ' or '.join(...)       the two kinds: "routine or unusual"
        if kind not in risk_tools.KINDS:
            raise ValueError(f"a claim is {' or '.join(risk_tools.KINDS)}, not {kind}")

        # We keep the kind in the Case, "routine" or "unusual": start(case, subagent, question) checks case.kind before any subagent runs.
        case.kind = kind

        # We keep the reason in case.why, for the desk only: it could mention another claim, so no brief quotes it.
        case.why = reason

        # We log the claim and how it was judged, with the reason.
        self.log(f"[2] {case.claim_id} is {kind}: {reason}")

        # We return ok({"judged": kind}): it tells the coordinator that the judgement is recorded, so now it chooses the subagents.
        return ok({"judged": kind})

    # start(): runs one subagent on this claim and brings its result back.
    #   def start(...)  makes a function with this name
    #   self            the RiskDesk object it works on
    #   case: Case      input: what the desk knows about this one claim
    #   subagent: str   input: whom to start, "incident-search"
    #   question: str   input: what it should find out
    #   -> dict         returns a tool result: its findings, or its error
    def start(self, case: Case, subagent: str, question: str) -> dict:
        # If the claim has no kind yet (judge() was never called), we return fail() with a message that says to use judge_claim first.
        if not case.kind:
            return fail("No subagent starts before the claim is judged. Use judge_claim first.")

        # We look up the subagent in TEAM by its name; a name that isn't there raises a KeyError.
        who = TEAM[subagent]

        # We build its brief with write_brief(case, subagent, question): the one message it will start with.
        brief = write_brief(case, subagent, question)

        # We append the subagent's name to case.started, the list of subagents in the order they started.
        case.started.append(subagent)

        # We start an empty list for the earlier claims of the day that the brief doesn't name: the ones kept out.
        kept_out = []

        # We go through the claims that the coordinator's history holds, in order.
        for claim in self.remembers:
            # If claims_in(brief), the claims the brief names, doesn't have this one, we append it to kept_out.
            if claim not in claims_in(brief):
                kept_out.append(claim)

        # We put ", " between the claims that the brief names: "CL-301".
        given = ", ".join(claims_in(brief))

        # If kept_out has any claim, we name them in not_given for the log line: " (not CL-303)".
        #   ', '.join(kept_out)  the claims kept out, as one text
        if kept_out:
            not_given = f" (not {', '.join(kept_out)})"
        else:
            # If not, we set not_given to "", so the log line adds nothing.
            not_given = ""

        # We log which claims the subagent gets, then not_given, the ones it doesn't.
        #   f"..." + not_given  adds the second text behind the first
        self.log(f"[3] {subagent} gets {given}" + not_given)

        # We clear case.report, so a report found after this run can only be one filed in this run.
        case.report = None

        # We run the subagent with run_subagent(), and get back its result and the tools it used.
        #   result, used = ...       takes the two values that come back
        #   self.client, who, brief  the connection, the subagent, its brief
        #   self.subagent_tool       our function for a subagent's tools
        #   partial(..., case)       the same function with case filled in,
        #                            so a report is filed under this claim
        result, used = run_subagent(self.client, who, brief, partial(self.subagent_tool, case))

        # If synthesis filed a report or didn't fail, self.filed(case) gives the result: the filed report, or an "unfinished" error when none was filed, whatever synthesis said.
        #   ... and (...)             both sides must be true
        #   case.report               true when this run filed a report
        #   or not result["isError"]  or when the run didn't fail
        if subagent == "synthesis" and (case.report or not result["isError"]):
            result = self.filed(case)

        # We read the JSON object inside the result's content with claim_tools.read_result().
        data = claim_tools.read_result(result["content"])

        # We name what comes back, for the log: "an error" when the subagent failed.
        if result["isError"]:
            back = "an error"
        elif "report" in data:
            # If the data has a report, we name it "the report".
            back = "the report"
        else:
            # In every other case, we name it "one message".
            back = "one message"

        # We count how often each tool was used: {"search_incidents": 2}.
        #   {name: ... for ...}  makes a dict: a tool's name -> a number
        #   for name in used     goes through the tools in the order of use
        #   used.count(name)     how many times the name is in the list
        times = {name: used.count(name) for name in used}

        # We start an empty list for the tools, each written as a text for the log.
        tool_texts = []

        # We go through times.items(): each pair is a tool's name and how many times it was used.
        #   for name, uses in ...  takes each pair apart into two names
        for name, uses in times.items():
            # If the tool was used more than once, we append its name with how often: "search_incidents (2 times)".
            if uses > 1:
                tool_texts.append(name + f" ({uses} times)")
            else:
                # If not, we append the tool's name alone.
                tool_texts.append(name)

        # We make the tools one text for the log, with ", ".join() putting ", " between them.
        tools = ", ".join(tool_texts)

        # We log the tools used and what comes back.
        #   tools or 'no tool'  'no tool' when tools is empty
        #   {back}              "an error", "the report" or "one message"
        self.log(f"[4]   used {tools or 'no tool'}; {back} comes back")

        # If the subagent failed, we keep its error and log it, then return the result to the coordinator.
        if result["isError"]:
            # We keep the error in case.failures under the subagent's name.
            case.failures[subagent] = data

            # We log the error's kind (errorCategory) and its description.
            self.log(f"[6]   {data['errorCategory']}: {data['description']}")

            # We log the query it tried, the number of tries and how many partial results it had.
            #   data.get(..., 'none')    the query; 'none' without one
            #   data.get('attempts', 1)  the tries; 1 when not counted
            #   len(...)                 how many partial results it had
            #   ... or 'none'            'none' when that number is 0
            #   f"..." f"..."            two texts in a row make one
            self.log(f"[6]   query: {data.get('attempted_query', 'none')}; tries: {data.get('attempts', 1)}; "
                     f"partial: {len(data['partial_results']) or 'none'}")

            # We return the error result as it is, so the coordinator decides.
            return result

        # The subagent worked, so we remove any earlier failure of it from case.failures (pop with None doesn't fail when it isn't there).
        case.failures.pop(subagent, None)

        # If the data has findings, we add them to the subagent's list in case.findings.
        #   "findings" in data        true when its message came back
        #   setdefault(subagent, [])  the subagent's list; a new empty one
        #                             the first time
        #   .append(...)              adds the findings at its end
        if "findings" in data:
            case.findings.setdefault(subagent, []).append(data["findings"])

        #   Good practice: have the coordinator read each report's gaps, send one targeted question to the subagent that can fill each, then run synthesis again.

        #   Bad practice: accepting the first report as complete, or restarting the whole team for one missing fact, which repeats every search.

        # Step 5:

        # We take the report from the data with data.get(); an empty dict when no report came back.
        report = data.get("report", {})

        # We log each gap that the report names: "how old is the roof? Clause 4.2 needs it".
        #   report.get("gaps", [])  its gaps; an empty list without any
        #   for gap in ...          goes through the gaps, one at a time
        for gap in report.get("gaps", []):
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
