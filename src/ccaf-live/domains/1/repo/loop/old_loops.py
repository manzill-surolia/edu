"""
The desk's earlier loops, each with one mistake.

Kept to compare with loop/agent_loop.py on the same claim.
  - The tests hold what each one does wrong.
  - No real claim runs through them.
They show the mistakes to avoid:
  - reads_the_words: parsing natural language signals to
    determine loop termination, or checking for assistant text
    content as a completion indicator.
  - stops_at_five: setting arbitrary iteration caps as the
    primary stopping mechanism.
  - forgets_results and fixed_order: results kept out of the
    history, and one order of tools for every claim.
Each returns a line saying what it did; where the claim ended up
is in the backend.
"""

from __future__ import annotations

from claude_env import MODEL
from loop.agent_loop import process_claim, request_for, run_tools, words
from loop.prompts import SYSTEM
from tools.claim_tools import TOOLS, call_tool, read_result


def ask(client, messages: list[dict]):
    return client.messages.create(model=MODEL, max_tokens=16000, system=SYSTEM, tools=TOOLS, messages=messages)


# reads_the_words(): an old loop that waits for the word "completed" and never looks at stop_reason. The model says "sent to payment", so the loop sends the finished claim back in.
#   def reads_the_words(...)  makes a function with this name; main() in
#                             loop/agent_loop.py and the tests run it
#   client                    the connection to the model
#   claim_id: str             input: the claim's number, "CL-301"
#   -> str                    returns a line that says what it did
def reads_the_words(client, claim_id: str) -> str:
    # The history starts with one message: the request, from the user.
    #   [{...}]                a list with one dict in it
    #   request_for(claim_id)  "New claim CL-301. Decide where it goes."
    messages = [{"role": "user", "content": request_for(claim_id)}]

    # We go round at most 8 times: range(1, 9) counts from 1 to 8.
    for round_no in range(1, 9):
        # ask() sends the whole history to the model and gives back its reply.
        response = ask(client, messages)

        # We append the reply unchanged, as an assistant message.
        messages.append({"role": "assistant", "content": response.content})

        # The mistake: to end, the loop looks for the word "completed" in the reply's text. Today's run_agent() in loop/agent_loop.py ends on stop_reason "end_turn" instead.
        #   words(response)     the text of the reply
        #   .lower()            the same text in small letters
        #   "completed" in ...  True when the word is somewhere in it
        #   break               leaves the for loop
        if "completed" in words(response).lower():  # WRONG: the text decides, and nobody looks at stop_reason
            break

        # We run the tools that the reply asks for; a reply that asks for none gives an empty list.
        results = run_tools(response, call_tool)

        # We append a user message: the results, or a push to go on. The push is what sends a finished claim back in.
        #   results or f"..."  results when it has any, else the text
        #   {claim_id}         filled with the claim's number: "CL-301"
        messages.append({"role": "user", "content": results or f"Not completed yet. Go on with {claim_id}."})

    # We return a line with the number of the last round: "8 rounds, and the word never came".
    return f"{round_no} rounds, and the word never came"


def forgets_results(client, claim_id: str) -> str:
    """The tools run, but their results are thrown away. Claude never learns that the claim was read."""
    messages = [{"role": "user", "content": request_for(claim_id)}]
    calls = []
    for _ in range(5):
        response = ask(client, messages)  # WRONG: messages never grows, so every round is the first one again
        if response.stop_reason != "tool_use":
            break
        run_tools(response, call_tool)
        calls += [b.name for b in response.content if b.type == "tool_use"]
    return f"{len(calls)} rounds: {', '.join(calls)}"


# fixed_order(): an old loop without the model: read, check, pay, in code.
#   def fixed_order(...)  makes a function with this name; main() in
#                         loop/agent_loop.py and the tests run it
#   client                the connection to the model; no line uses it,
#                         so the model isn't asked
#   claim_id: str         input: the claim's number, "CL-302"
#   -> str                returns a line that says what it did
def fixed_order(client, claim_id: str) -> str:
    # First call, for every claim: we run the tool read_claim ourselves with call_tool(), and read_result() takes the claim out of its result.
    #   call_tool("read_claim", {...})  runs the tool; nobody asked for it
    #   {"claim_id": claim_id}          the tool's input: the claim's number
    #   [...]["content"]                the content of the tool's result
    #   read_result(...)                the dict inside it: the claim
    claim = read_result(call_tool("read_claim", {"claim_id": claim_id})["content"])

    # Second call, for every claim: we run check_policy with three values of the claim, and keep what it found in policy.
    #   {k: claim[k] for k in (...)}    a new dict: three keys of the claim
    #   call_tool("check_policy", ...)  runs the tool with that dict
    #   read_result(...)                the dict inside it: the answer
    policy = read_result(call_tool("check_policy", {k: claim[k] for k in ("policy_id", "damage", "amount")})["content"])

    # WRONG: third call, for every claim. Whatever the check has found, this line sends the claim to payment: no line reads policy first.
    #   call_tool("route_for_payment", {...})  runs the payment tool
    #   "tier": "standard"                     the usual kind of payment
    #   "approved_by": None                    no approver's name
    call_tool("route_for_payment", {"claim_id": claim_id, "amount": claim["amount"], "tier": "standard", "approved_by": None})

    # We return a line that says what was done. Only here is policy read, for the words "policy on file: no".
    #   f"..."                  a text with a value in each { }
    #   'yes' if ... else 'no'  'yes' when the policy is on file
    return f"read, check (policy on file: {'yes' if policy['on_file'] else 'no'}), pay"


def stops_at_five(client, claim_id: str) -> str:
    """The right loop with a low limit. WRONG: a number ends the run, not Claude's end_turn."""
    run = process_claim(client, claim_id, max_rounds=5)
    return f"cut off after round {run.rounds}: {', '.join(run.calls)}"
