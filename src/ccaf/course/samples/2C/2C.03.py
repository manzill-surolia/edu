"""2C.03 · Letting Servers Make LLM Calls Through the Client

Problem: A support server needs an LLM to summarize customer complaints. If it
holds its own API key, every such server carries credentials, picks its own
model and token budget, and can send anything to the model, such as a
complaint that contains a customer's card number, with no audit trail.

Solution: Sampling: an MCP server that needs an LLM asks the client for a
completion instead of holding its own API key. The client's sampling callback is
the policy point. It picks the model, caps the token budget, refuses requests
that break policy, writes an audit line, and only then calls Claude with the
client's own credentials.

Flow:
  Server: tool call needs a summary -> server sends a Sample request
  Client: pick model, cap tokens -> check the policy -> write an audit line -> call Claude or refuse
  Tool:   gets the summary -> replies with who answered

Run: pip install mcp anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: asyncio runs the client, re spots card numbers, time stamps the
# audit line, and Annotated attaches Resolve(...) to a tool parameter.
import asyncio
import re
import time  # timestamps for the audit line
from typing import Annotated

# The Anthropic SDK (client side only), and the MCP client with its error and types.
import anthropic
from mcp import Client, MCPError, types
from mcp.client.session import ClientRequestContext  # what the callback is told
# The server, plus Sample (a request for an LLM call) and Resolve (get it answered).
from mcp.server import MCPServer
from mcp.server.mcpserver import Resolve, Sample

# The model the client chooses, whatever the server hints.
MODEL = "claude-opus-5-5"
claude = anthropic.AsyncAnthropic()  # async: the callback runs in the MCP event loop

# Complaints on file. A-1002 contains a card number, so the policy refuses it.
COMPLAINTS = {
    "A-1001": "I ordered 2 of SKU-7 three weeks ago. It is still backordered, nobody "
              "answers my emails, and I need them for a birthday on Saturday.",  # allowed
    "A-1002": "Refund me now. Put it back on my card 4111 1111 1111 1111.",
}

# ---- Server side: no API key and no model choice. ----
server = MCPServer("shop-support", log_level="WARNING")


# The sampling request that Resolve(...) sends on the tool's behalf (step 2).
def summary_request(order_id: str) -> Sample:
    """SAMPLING REQUEST: the server says what it wants; the client decides how."""
    # Step 2: build the request: the complaint to summarize, wrapped in a prompt.
    text = COMPLAINTS.get(order_id, "(no complaint on file)")
    prompt = f"Summarize this complaint in one sentence:\n{text}"
    # Shaped like a Messages call, but with no model choice and no API key.
    return Sample(
        [types.SamplingMessage(role="user",  # one user message: the prompt above
                               content=types.TextContent(type="text", text=prompt))],
        system_prompt="You summarize customer complaints for a support queue.",
        max_tokens=64_000,  # the server asks for a lot; the client caps it
        # MODEL HINTS are preferences, not orders. This client ignores them.
        model_preferences=types.ModelPreferences(
            hints=[types.ModelHint(name="haiku")], speed_priority=0.8),
    )


# Step 1: a tool that needs an LLM. The `summary` parameter isn't in the input
# schema: Resolve fills it by having the client answer summary_request.
@server.tool()
async def summarize_complaint(
    order_id: str,
    summary: Annotated[types.CreateMessageResult, Resolve(summary_request)],  # Step 2
) -> str:
    """Summarize the customer's complaint on an order, e.g. A-1001."""
    # Resolve(...) gets the Sample answered before this body runs. On 2026-07-28 the
    # request rides back in the tool-call result and the client retries with the
    # answer; on 2025 versions it is a sampling/createMessage request mid-call.
    # (2026-07-28 marks sampling as deprecated, SEP-2577, but it still works.)
    text = summary.content.text if summary.content.type == "text" else ""  # Step 7
    return f"{order_id}: {text} [answered by {summary.model}]"  # Step 8


# ---- Client side: the policy point. ----
MAX_TOKENS = 16000  # cap; thinking counts toward it, so never go below 4000
MAX_PROMPT_CHARS = 4000  # longer prompts are refused
CARD_NUMBER = re.compile(r"\b(?:\d[ -]?){13,16}\b")  # 13-16 digits, spaces or dashes allowed


# Joins the text of one message's content, whether it is one block or a list.
def text_of(content: object) -> str:
    blocks = content if isinstance(content, list) else [content]
    return "".join(b.text for b in blocks if b.type == "text")


# The client's policy, in one place: the callback calls it before any LLM call.
def policy_problem(params: types.CreateMessageRequestParams) -> str | None:
    """Return why this request breaks policy, or None if it may go to Claude."""
    # Check everything the model would see: the system prompt and every message.
    prompt = (params.system_prompt or "") + "".join(
        text_of(m.content) for m in params.messages)
    # This client grants plain completions only: no tools, no other servers' data.
    if params.tools or params.include_context not in (None, "none"):
        return "asks for tools or for other servers' context"
    if len(prompt) > MAX_PROMPT_CHARS:  # keeps cost and abuse bounded
        return "prompt is too long"
    if CARD_NUMBER.search(prompt):  # payment data must not leave the client
        return "prompt contains a card number"
    return None


# The sampling callback: every LLM request a server makes passes through here.
async def sampling_callback(
    context: ClientRequestContext, params: types.CreateMessageRequestParams
) -> types.CreateMessageResult | types.ErrorData:
    # Who is asking, and which models it hinted at (shown in the audit line only).
    server_info = context.session.server_info
    prefs = params.model_preferences
    hints = [h.name for h in (prefs.hints or [])] if prefs else []
    # Step 3: the client's model (MODEL) and a budget between 4000 and MAX_TOKENS.
    budget = max(4000, min(params.max_tokens, MAX_TOKENS))
    problem = policy_problem(params)  # Step 4: check the request against policy
    # Step 5, AUDIT: one line for every request, allowed or not.
    print(f"  audit {time.strftime('%H:%M:%S')} "
          f"server={server_info.name if server_info else '?'} hints={hints} "
          f"-> model={MODEL} max_tokens={budget} "  # the client's choices
          f"{'DENY: ' + problem if problem else 'allow'}")
    # Step 6: refuse, and the error goes back to the server instead of a completion.
    if problem:
        return types.ErrorData(code=-1, message=f"refused by client policy: {problem}")

    # Step 6: allowed, so call Claude with the client's credentials and the client's
    # choice of model, whatever was hinted.
    try:
        response = await claude.messages.create(
            model=MODEL, max_tokens=budget,
            system=params.system_prompt or anthropic.omit,  # omit: send no system prompt
            # MCP sampling messages -> Claude messages, text only.
            messages=[{"role": m.role, "content": text_of(m.content)}
                      for m in params.messages],
        )
    except anthropic.APIError as e:  # an API failure becomes an MCP error, not a crash
        return types.ErrorData(code=-32603, message=f"LLM call failed: {e}")
    # A refusal from Claude is passed on as an error too.
    if response.stop_reason == "refusal":
        return types.ErrorData(code=-1, message="Claude declined this request")
    # Package Claude's reply in MCP's result shape for the server.
    text = "".join(b.text for b in response.content if b.type == "text")
    return types.CreateMessageResult(
        role="assistant", content=types.TextContent(type="text", text=text),
        model=response.model,  # tell the server which model really answered
        stop_reason="maxTokens" if response.stop_reason == "max_tokens" else "endTurn",
    )


# Connect with the sampling callback registered, then ask for two summaries.
async def main() -> None:
    async with Client(server, sampling_callback=sampling_callback) as client:
        for order_id in ("A-1001", "A-1002"):  # A-1002 breaks the card-number rule
            try:
                result = await client.call_tool(  # Step 1: the call that needs an LLM
                    "summarize_complaint", {"order_id": order_id})
                print(" ", result.content[0].text)
            except MCPError as e:  # a refused sampling request fails the tool call
                print(f"  {order_id}: tool call failed: {e.error.message}")


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
