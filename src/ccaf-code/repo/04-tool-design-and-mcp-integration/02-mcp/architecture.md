<!--
Topic 4.4 · MCP architecture — servers, clients, and the three primitives
Domain 4 · Tool Design & MCP Integration (18%)

WHAT THE EXAM TESTS
  - The three roles: host (the app the user runs: Claude Code, Claude Desktop, your agent), client (one
    per server connection, inside the host), server (exposes capabilities).
  - The three server primitives and WHO controls each:
      tools      model-controlled        Claude decides to call them
      resources  application-controlled  the host decides what data to attach
      prompts    user-controlled         the user picks them (e.g. as slash commands)
  - The client-side features a server can ask for: sampling, roots, elicitation.
  - MCP is JSON-RPC 2.0 with a capability negotiation at initialize; transports are stdio and
    Streamable HTTP (SSE-only transport is deprecated).

KEY IDEAS
  - MCP standardises the integration, not the intelligence: an MCP tool reaches the model as the same
    name + description + input schema as a hand-written tool. Topic 4.1 still applies in full.
  - Build once, use in every host: that's the reason to choose MCP over in-process tool definitions.
  - Distractor: "a resource is a tool that reads data". No: the model can't call a resource; the
    application attaches it. If the MODEL must decide when to fetch data, make it a tool.
  - Distractor: "one client talks to many servers". No: a host holds one client per server connection.

RUN
  reference file, not executable. Code for each part is in server/, client/, transports/, advanced/,
  security/.
-->

# MCP architecture in one page

```
 ┌──────────────────────────── HOST (Claude Code, Claude Desktop, your agent) ───────────────────────────┐
 │                                                                                                       │
 │   LLM (Claude)  <── tool list, resource text, prompt text ──  host logic                              │
 │                                                                │                                      │
 │                                                ┌───────────────┼────────────────┐                     │
 │                                           MCP client A    MCP client B     MCP client C               │
 └────────────────────────────────────────────────┼───────────────┼────────────────┼─────────────────────┘
                                         stdio     │   Streamable  │ HTTP           │ stdio
                                                   ▼               ▼                ▼
                                          orders server      docs server      filesystem server
                                          tools:             resources:       tools + roots
                                            lookup_order       docs://{slug}
                                            refund_order     prompts:
                                                               summarize_doc
```

## The lifecycle of one connection

1. **initialize**: the client sends its protocol version and *client capabilities* (sampling, roots,
   elicitation). The server answers with *server capabilities* (tools, resources, prompts, logging) and
   its name/version. Nothing else may happen before this.
2. **initialized** notification from the client. The session is now live.
3. **Discovery**: `tools/list`, `resources/list`, `resources/templates/list`, `prompts/list`.
4. **Use**: `tools/call`, `resources/read`, `prompts/get`, any number of times.
5. **Change**: the server may send `notifications/tools/list_changed` (and the same for resources and
   prompts); the client lists again. Long calls can send `notifications/progress`.
6. **Shutdown**: the transport closes (stdio: the host ends the process; HTTP: the session is deleted).

## The three primitives, side by side

| | Tools | Resources | Prompts |
| --- | --- | --- | --- |
| Controlled by | the model | the application | the user |
| Typical use | actions and live lookups | files, records, schemas to read | reusable task templates |
| Identified by | name | URI (`docs://guides/setup`), or URI template | name + arguments |
| Side effects | allowed (mark them) | none: read-only | none: returns messages |
| Example here | `server/tools_server.py` | `server/resources_and_prompts.py` | `server/resources_and_prompts.py` |

## Client features a server can use

| Feature | What the server gets | File |
| --- | --- | --- |
| Sampling | asks the host's model for a completion, under the host's control and approval | `advanced/` |
| Roots | the folders/URIs the host allows it to work in | `advanced/` |
| Elicitation | asks the user for structured input mid-call | mentioned in `advanced/` |

The 2026-07-28 protocol revision marks sampling, roots and logging as deprecated (SEP-2577). They still work
and the exam syllabus still covers them; new designs should expect hosts to support them less over time.

## Where each idea is configured in Claude Code

- Project-shared servers: `.mcp.json` at the repository root (see `transports/.mcp.json`).
- Personal servers: `claude mcp add <name> -- <command>` (scope `local` by default, or `--scope user`).
- Tools appear to Claude as `mcp__<server>__<tool>`, and permission rules can allow or deny them by that
  name, e.g. `"deny": ["mcp__orders__refund_order"]`.
- Prompts appear as slash commands: `/mcp__docs__summarize_doc`.
- Resources are attached with an `@` mention: `@docs:docs://guides/setup`.
