"""
Topic 4.9 · Advanced MCP features — sampling, notifications, and roots
Domain 4 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Sampling: a SERVER asks the CLIENT's model for a completion (sampling/createMessage). The server needs
    no API key or model of its own, and the host stays in control: it picks the model, can show or edit
    the request, and the user can refuse it (human in the loop).
  - Roots: the CLIENT tells the server which folders/URIs it may work in (roots/list), and sends
    notifications/roots/list_changed when they change. Roots are guidance the server should honour;
    real enforcement is still the server's own path checks (see security/).
  - Notifications: one-way JSON-RPC messages with no id and no reply. Examples: progress during a long
    tool call, logging messages, and */list_changed when tools, resources or prompts change.
  - Elicitation: a server asks the user for structured input mid-call (e.g. "confirm the amount").

KEY IDEAS
  - Each feature is negotiated at initialize: a server may only use sampling/roots/elicitation if the
    client declared those capabilities; a client may only expect list_changed if the server declared it.
  - Distractor: "give the MCP server its own Anthropic API key so it can summarise". Sampling exists so it
    doesn't need one, and so cost and model choice stay with the host.

RUN
  python sampling_notifications_roots.py         offline: a scripted exchange, every JSON-RPC message printed
  python sampling_notifications_roots.py --sdk   the same tool on the real SDK with an in-process Client (pip install mcp)
"""
import asyncio
import json
import sys
from pathlib import Path


# ---------------------------------------------------------------------------
# A tiny in-memory "client" playing the host's side. It declares its
# capabilities, owns the model (here a stub), approves sampling requests and
# answers roots/list. Every message it handles is printed as JSON-RPC.
# ---------------------------------------------------------------------------
class FakeHost:
    capabilities = {"sampling": {}, "roots": {"listChanged": True}, "elicitation": {}}

    def __init__(self, roots: list[str]):
        self.roots = roots
        self.log: list[str] = []

    def show(self, direction: str, msg: dict) -> None:
        self.log.append(f"{direction} {json.dumps(msg)}")

    async def handle(self, msg: dict) -> dict | None:
        self.show("server->client", msg)
        if "id" not in msg:  # a notification: no reply allowed
            return None
        if msg["method"] == "roots/list":
            result = {"roots": [{"uri": Path(r).resolve().as_uri(), "name": Path(r).name} for r in self.roots]}
        elif msg["method"] == "sampling/createMessage":
            # The host's policy point: it may show the user the prompt, change the model, or refuse.
            prompt = msg["params"]["messages"][0]["content"]["text"]
            approved = len(prompt) < 4000
            if not approved:
                return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -1, "message": "User rejected sampling"}}
            summary = f"(stub) one-sentence summary of {prompt.count(chr(10)) + 1} lines; the host model writes the real one."
            result = {"role": "assistant", "model": "host-chosen-model",
                      "content": {"type": "text", "text": summary}, "stopReason": "endTurn"}
        else:
            return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "Method not found"}}
        reply = {"jsonrpc": "2.0", "id": msg["id"], "result": result}
        self.show("client->server", reply)
        return reply


# ---------------------------------------------------------------------------
# The server's tool: "summarise the notes in my project". It uses all three
# features in order: ask for roots, stay inside them, report progress with
# notifications, and borrow the host's model through sampling.
# ---------------------------------------------------------------------------
async def summarize_notes_tool(host: FakeHost, progress_token: str) -> str:
    next_id = iter(range(100, 200))

    roots = (await host.handle({"jsonrpc": "2.0", "id": next(next_id), "method": "roots/list"}))["result"]["roots"]
    allowed = [Path(r["uri"].removeprefix("file://")) for r in roots]

    notes = [p for root in allowed for p in sorted(root.glob("*.md"))][:3]
    for i, _note in enumerate(notes, 1):
        await host.handle({"jsonrpc": "2.0", "method": "notifications/progress",
                           "params": {"progressToken": progress_token, "progress": i, "total": len(notes),
                                      "message": f"read {i}/{len(notes)}"}})

    text = "\n".join(p.read_text(encoding="utf-8")[:160] for p in notes) or "(no notes found)"
    reply = await host.handle({
        "jsonrpc": "2.0", "id": next(next_id), "method": "sampling/createMessage",
        "params": {
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
            "systemPrompt": "Summarise these notes in one sentence.",
            "modelPreferences": {"hints": [{"name": "claude-haiku"}], "speedPriority": 0.8},
            "maxTokens": 200,
        },
    })
    if "error" in reply:
        return f"Could not summarise: {reply['error']['message']}"
    return reply["result"]["content"]["text"]


# ---------------------------------------------------------------------------
# The same tool on the real SDK (mcp 2.x), run with --sdk.
# Server side: a tool declares what it needs from the client as parameters
# marked Resolve(...): ListRoots() asks for roots, Sample(...) asks for a
# completion. Those parameters are NOT in the tool's input schema; the SDK gets
# them answered before the tool body runs. Progress is ctx.report_progress.
# Client side: the host registers callbacks: list_roots_callback answers
# roots/list, sampling_callback is the policy point that calls (or refuses to
# call) its own model, and progress_callback receives the notifications.
# (The 2026-07-28 spec marks sampling and roots deprecated, SEP-2577, but both
# still work; the warning is silenced to keep the output readable.)
# ---------------------------------------------------------------------------
def build_server(notes_dir: Path):
    from typing import Annotated

    from mcp import types
    from mcp.server import MCPServer
    from mcp.server.mcpserver import Context, ListRoots, Resolve, Sample

    server = MCPServer("notes", log_level="WARNING")

    def ask_summary(topic: str) -> Sample:
        text = "\n".join(p.read_text(encoding="utf-8")[:160] for p in sorted(notes_dir.glob("*.md"))[:3])
        return Sample(
            [types.SamplingMessage(role="user", content=types.TextContent(type="text", text=f"{topic}:\n{text}"))],
            max_tokens=200,
            system_prompt="Summarise these notes in one sentence.",
            model_preferences=types.ModelPreferences(hints=[types.ModelHint(name="haiku")], speed_priority=0.8),
        )

    @server.tool()
    async def summarize_notes(
        topic: str,
        roots: Annotated[types.ListRootsResult, Resolve(lambda: ListRoots())],
        summary: Annotated[types.CreateMessageResult, Resolve(ask_summary)],
        ctx: Context,
    ) -> str:
        """Summarise the Markdown notes in the user's allowed project folder."""
        allowed = [str(r.uri) for r in roots.roots]
        await ctx.report_progress(1, 2, f"roots: {allowed}")
        text = summary.content.text if summary.content.type == "text" else ""
        await ctx.report_progress(2, 2, "summary received")
        return f"{text} [model: {summary.model}]"

    return server


async def sdk_demo(notes_dir: Path) -> None:
    import warnings

    from mcp import Client, MCPDeprecationWarning, types

    warnings.filterwarnings("ignore", category=MCPDeprecationWarning)

    async def list_roots(_context) -> types.ListRootsResult:
        return types.ListRootsResult(roots=[types.Root(uri=notes_dir.as_uri(), name=notes_dir.name)])

    async def sampling(_context, params: types.CreateMessageRequestParams) -> types.CreateMessageResult:
        # The host's policy point. A real host calls its own model here (Claude, with ITS key and model
        # choice); this stub answers locally so the demo needs no API key.
        prompt = "".join(m.content.text for m in params.messages if m.content.type == "text")
        print(f"  host: sampling request, {len(prompt)} chars, hints={[h.name for h in params.model_preferences.hints]}")
        return types.CreateMessageResult(role="assistant", model="host-stub",
                                         content=types.TextContent(type="text", text=f"(stub) summary of {prompt.count(chr(10)) + 1} lines."),
                                         stop_reason="endTurn")

    async def on_progress(done: float, total: float | None, message: str | None) -> None:
        print(f"  progress {done:.0f}/{total or 0:.0f}: {message}")

    async with Client(build_server(notes_dir), list_roots_callback=list_roots, sampling_callback=sampling) as client:
        tool = (await client.list_tools()).tools[0]
        print("input schema (no roots/summary in it):", tool.input_schema["properties"])
        res = await client.call_tool("summarize_notes", {"topic": "MCP notes"}, progress_callback=on_progress)
        print("tool result:", res.content[0].text)


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    if "--sdk" in sys.argv:
        asyncio.run(sdk_demo(here.parent))
        raise SystemExit
    host = FakeHost(roots=[str(here.parent)])  # the host allows only the 02-mcp folder
    print("client capabilities:", host.capabilities)
    answer = asyncio.run(summarize_notes_tool(host, progress_token="tok-1"))
    print("\n".join(host.log))
    print("\ntool result:", answer)
