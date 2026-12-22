"""
Topic 4.6 · Resources and prompt templates in MCP
Domain 4 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - Resources are application-controlled, read-only data identified by URI. Static ones are listed by
    resources/list; parameterised ones are URI templates (docs://guides/{slug}) listed by
    resources/templates/list. The model cannot call them: the host or user attaches them.
  - Prompts are user-controlled templates with arguments. prompts/get returns ready-made messages; in
    Claude Code they show up as slash commands (/mcp__docs__review_doc).
  - Choosing the primitive: the model decides when -> tool; the app/user decides what to attach ->
    resource; the user picks a reusable workflow -> prompt.

KEY IDEAS
  - Resources carry a MIME type; text and binary (blob) contents are both allowed.
  - Servers can announce changes: notifications/resources/list_changed, or per-resource
    notifications/resources/updated after a client subscribes.
  - A prompt can embed a resource, so "review this doc" arrives with the doc's text already attached.
  - Distractor: "expose the docs as a tool called read_doc so Claude can browse them". Fine if the MODEL
    must choose, but it costs a tool call per read and widens what the model can reach.

RUN
  python resources_and_prompts.py --offline   call the functions directly
  python resources_and_prompts.py --demo      list and read them through the SDK's in-process Client
  python resources_and_prompts.py             serve over stdio (pip install mcp)
"""
import json
import sys

DOCS = {
    "setup": "# Setup\n1. Install the CLI.\n2. Run `acme login`.\n3. Run `acme init` in your project.",
    "api-keys": "# API keys\nKeys live in Settings > Keys. Rotate them every 90 days.\nOld keys stop working after 24 hours.",
}
STYLE_GUIDE = "Use second person. Short sentences. One idea per paragraph. No marketing words."


# ---------------------------------------------------------------------------
# Static resource: one fixed URI. Good for things every session may want
# attached: a style guide, a schema, a config file.
# ---------------------------------------------------------------------------
def style_guide() -> str:
    """The documentation style guide all docs follow."""
    return STYLE_GUIDE


# ---------------------------------------------------------------------------
# Resource template: the {slug} part of the URI becomes the argument. The host
# can offer completions for it and read docs://guides/api-keys on demand.
# ---------------------------------------------------------------------------
def guide(slug: str) -> str:
    """One product guide, as Markdown."""
    if slug not in DOCS:
        raise ValueError(f"No guide '{slug}'. Known: {', '.join(sorted(DOCS))}")
    return DOCS[slug]


def guide_index() -> str:
    """JSON list of every guide slug and title (application/json)."""
    return json.dumps([{"slug": s, "title": t.splitlines()[0].lstrip("# ")} for s, t in DOCS.items()])


# ---------------------------------------------------------------------------
# Prompt template: the user picks it, fills the arguments, and the server
# returns the messages to start the conversation with. Here the doc text and
# the style guide are pasted in, so the model needs no tool call to fetch them.
# ---------------------------------------------------------------------------
def review_doc(slug: str, audience: str = "new users") -> list[dict]:
    """Review one guide against the style guide for a given audience."""
    return [
        {"role": "user", "content": (
            f"<style_guide>\n{STYLE_GUIDE}\n</style_guide>\n"
            f"<document slug='{slug}'>\n{guide(slug)}\n</document>\n"
            f"Review the document for {audience}. List each style-guide violation with the line "
            f"it is on, then give a corrected version."
        )},
    ]


def build_server():
    # MCPServer (mcp 2.x). Registration is where URIs and MIME types are declared.
    # A URI with {slug} becomes a resource TEMPLATE (resources/templates/list), not a listed resource.
    from mcp.server import MCPServer

    server = MCPServer("docs", log_level="WARNING")
    server.resource("docs://style-guide", mime_type="text/markdown")(style_guide)
    server.resource("docs://guides/index", mime_type="application/json")(guide_index)
    server.resource("docs://guides/{slug}", mime_type="text/markdown")(guide)
    server.prompt()(review_doc)
    return server


# ---------------------------------------------------------------------------
# --demo: what a host sees, through the SDK's in-process Client. Note the
# three different list calls, and that reading a template needs a concrete URI.
# ---------------------------------------------------------------------------
async def demo() -> None:
    from mcp import Client

    async with Client(build_server()) as client:
        print("resources:", [str(r.uri) for r in (await client.list_resources()).resources])
        print("templates:", [t.uri_template for t in (await client.list_resource_templates()).resource_templates])
        print("prompts:  ", [(p.name, [a.name for a in p.arguments or []]) for p in (await client.list_prompts()).prompts])
        doc = await client.read_resource("docs://guides/api-keys")
        print("read docs://guides/api-keys ->", doc.contents[0].mime_type, repr(doc.contents[0].text[:40]))
        prompt = await client.get_prompt("review_doc", {"slug": "setup", "audience": "admins"})
        print("get_prompt review_doc ->", prompt.messages[0].role, repr(prompt.messages[0].content.text[:60]))


if __name__ == "__main__":
    if "--offline" in sys.argv:
        print("resource docs://guides/index ->", guide_index())
        print("resource docs://guides/api-keys ->\n" + guide("api-keys"))
        print("\nprompt review_doc(slug='setup') ->")
        for m in review_doc("setup"):
            print(f"[{m['role']}]\n{m['content']}")
    elif "--demo" in sys.argv:
        import asyncio

        asyncio.run(demo())
    else:
        build_server().run(transport="stdio")
