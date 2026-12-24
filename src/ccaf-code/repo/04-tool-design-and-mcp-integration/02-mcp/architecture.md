<!--
How an MCP host, its clients and servers fit together, on one page.

  - One client per server inside the host.
  - Three primitives: tools, resources and prompts, and who controls each.

Run:
  Reference file, not executable. Code for each part is in server/,
  client/, transports/, advanced/ and security/.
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

The 2026-07-28 protocol revision marks sampling, roots and logging as deprecated (SEP-2577). They still work;
new designs should expect hosts to support them less over time.

## Where each idea is configured in Claude Code

- Project-shared servers: `.mcp.json` at the repository root (see `transports/.mcp.json`).
- Personal servers: `claude mcp add <name> -- <command>` (scope `local` by default, or `--scope user`).
- Tools appear to Claude as `mcp__<server>__<tool>`, and permission rules can allow or deny them by that
  name, e.g. `"deny": ["mcp__orders__refund_order"]`.
- Prompts appear as slash commands: `/mcp__docs__summarize_doc`.
- Resources are attached with an `@` mention: `@docs:docs://guides/setup`.
