"""2B.06 · MCP Prompt Templates — Design and Use Cases

Problem: Support staff keep typing the same requests to the model, such as
"draft a formal refund reply for order A-1001", worded a little differently
each time. Some tasks also need the order data attached before the model starts,
and since arguments travel as plain strings, the host can't tell which order
ids or tones are valid while the user types.

Solution: Prompts are reusable templates with named arguments that the user
picks, usually as slash commands in the host. A prompt can return several
messages, including an assistant turn and an embedded resource. The server can
suggest argument values while the user types, which is how the host learns the
allowed values.

Flow:
  Menu:   list the prompts -> show their arguments
  Typing: user types a partial value -> server suggests matches
  Use:    user picks the arguments -> server fills the template -> host gets the messages

Run: pip install mcp, then python 2B.06.py
"""

# Standard library: asyncio runs the client, json formats the embedded order,
# and Annotated / Literal describe the prompt arguments.
import asyncio
import json
from typing import Annotated, Literal

# pydantic's Field adds a description to each prompt argument.
from pydantic import Field

# The MCP SDK: the client, the server, and the message types a prompt can return.
from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver import AssistantMessage, Message, UserMessage
# Protocol types for completions and for embedding a resource in a message.
from mcp.types import (Completion, CompletionArgument, CompletionContext,
                       ContentBlock, EmbeddedResource, PromptReference,
                       ResourceTemplateReference, TextResourceContents)

# Sample orders, and the tones the refund reply accepts. Both feed the completions.
ORDERS = {"A-1001": {"sku": "SKU-7", "qty": 2, "status": "backordered"},
          "A-1002": {"sku": "SKU-3", "qty": 1, "status": "delivered"},
          "A-2040": {"sku": "SKU-9", "qty": 5, "status": "placed"}}  # not an A-10.. id
TONES = ["friendly", "formal", "apologetic"]

# One server that offers prompts and completions.
server = MCPServer("shop-prompts")

# USER-CONTROLLED: the host lists these as slash commands, for example
# "/draft_refund_reply A-1001 formal". The model never calls a prompt itself.


# A single-message prompt. The title is what the host's menu shows.
@server.prompt(title="Draft a refund reply")
def draft_refund_reply(
    # Each argument's description is what the host shows next to it in the menu.
    order_id: Annotated[str, Field(description="The order the customer wrote about.")],
    tone: Annotated[Literal["friendly", "formal", "apologetic"],
                    Field(description="friendly, formal or apologetic.")] = "friendly",
) -> str:  # a default makes tone optional; order_id is required
    """Draft a reply to a customer asking for a refund on one order."""
    # One template, many uses: the wording is fixed, the arguments vary.
    return (f"Draft a {tone} reply to a customer who wants a refund on order "
            f"{order_id}. Say whether it qualifies under the 30-day returns "
            "policy and what happens next. Keep it under 120 words.")


# A multi-message prompt: it returns a whole opening conversation, not one string.
@server.prompt(title="Review an order")
def review_order(order_id: Annotated[str, Field(description="Order to review.")]
                 ) -> list[Message]:
    """Start a review of one order, with the order data attached."""
    # MULTI-MESSAGE: embed the order as a resource and seed an assistant turn.
    data = json.dumps({"order_id": order_id, **ORDERS.get(order_id, {})})
    order = EmbeddedResource(type="resource", resource=TextResourceContents(
        uri=f"orders://{order_id}", mime_type="application/json", text=data))
    # User turn with the data, an assistant turn that acknowledges it, then the task.
    return [
        UserMessage(order),  # the order as an embedded resource, not pasted text
        AssistantMessage("I have the order. What should I check?"),  # seeded reply
        UserMessage("Check its status, flag anything unusual, list next steps."),
    ]


# COMPLETION: arguments travel as plain strings and the prompt listing carries
# no types, so suggestions are how the host offers valid values as the user types.
@server.completion()
async def complete(ref: PromptReference | ResourceTemplateReference,
                   argument: CompletionArgument,  # its name and the text typed so far
                   context: CompletionContext | None) -> Completion | None:
    # Step 4: the allowed values for the argument being typed, if this server knows any.
    options = {"order_id": list(ORDERS), "tone": TONES}.get(argument.name)
    if not isinstance(ref, PromptReference) or options is None:
        return None  # not a prompt argument we can help with: no suggestions
    # Keep the values that start with what the user has typed so far.
    values = [v for v in options if v.startswith(argument.value)]
    return Completion(values=values, total=len(values), has_more=False)


# Turns one message's content into a printable line: text, or an embedded resource.
def show(content: ContentBlock) -> str:
    if content.type == "resource":  # embedded order data: show its URI and text
        return f"[resource {content.resource.uri}] {content.resource.text}"
    return content.text if content.type == "text" else f"[{content.type}]"


# Plays the host: show the menu, complete arguments, then fetch filled prompts.
async def main() -> None:
    async with Client(server) as client:
        # Step 1: what the host shows in its slash-command menu.
        for p in (await client.list_prompts()).prompts:
            print(f"/{p.name}  {p.title}: {p.description}")
            # Step 2: each argument, with whether the user must fill it.
            for a in p.arguments or []:
                need = "required" if a.required else "optional"
                print(f"    {a.name} ({need}) {a.description}")

        # Step 3: the user has typed "/draft_refund_reply A-10", then starts on the tone.
        print()
        ref = PromptReference(type="ref/prompt", name="draft_refund_reply")  # which prompt
        for argument in ({"name": "order_id", "value": "A-10"},
                         {"name": "tone", "value": ""}):
            result = await client.complete(ref, argument)  # asks the server (step 4)
            print(f"complete {argument} -> {result.completion.values}")

        # Step 5: the user picks the arguments. Step 6: the server fills the template.
        # Step 7: the host gets the messages and would send them to the model as the
        # start of the conversation.
        picks = [("draft_refund_reply", {"order_id": "A-1001", "tone": "formal"}),
                 ("review_order", {"order_id": "A-1001"})]
        for name, args in picks:
            prompt = await client.get_prompt(name, args)  # steps 5-7 for one prompt
            print(f"\n/{name} {args}")
            for message in prompt.messages:  # one line per message, with its role
                print(f"  {message.role}: {show(message.content)}")


# Start the async demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
