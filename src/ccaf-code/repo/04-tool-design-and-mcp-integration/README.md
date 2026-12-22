# Domain 4 · Tool Design & MCP Integration (18%)

How Claude chooses and calls tools, and how the Model Context Protocol (MCP) packages tools, data and
prompts so any MCP host (Claude Code, Claude Desktop, your own agent) can use them.

| Topic | File | Runs offline |
| --- | --- | --- |
| 4.1 Tool descriptions as routing mechanisms | `01-tools/descriptions_as_routing.py` | yes |
| 4.2 Tool input schema design | `01-tools/input_schema_design.py` | yes |
| 4.3 Tool error handling, idempotency, partial success | `01-tools/errors_and_idempotency.py` | yes |
| 4.4 MCP architecture | `02-mcp/architecture.md` | reference |
| 4.5 Building MCP servers | `02-mcp/server/tools_server.py` | yes (`--offline`); `--demo` on the SDK |
| 4.6 Resources and prompt templates | `02-mcp/server/resources_and_prompts.py` | yes (`--offline`); `--demo` on the SDK |
| 4.7 MCP clients and multi-server routing | `02-mcp/client/multi_server_client.py` | yes (`--offline`) |
| 4.8 Transports: stdio vs. Streamable HTTP | `02-mcp/transports/stdio_vs_http.py` | yes |
| 4.9 Sampling, notifications, roots | `02-mcp/advanced/sampling_notifications_roots.py` | yes |
| 4.10 MCP security | `02-mcp/security/hardening.py` | yes |

## The one idea that runs through the domain

Claude never sees your code. It sees a tool's **name, description and input schema**. Those three things
decide whether the right tool is chosen, whether the arguments are right, and whether a failure can be
recovered from. MCP does not change that: an MCP tool reaches the model as the same name + description +
schema, it just arrives over a protocol instead of being hard-coded in your request.

## Install for the live parts

```bash
pip install anthropic "mcp>=2.4"
ant auth login   # or set ANTHROPIC_API_KEY
```

Every file also has an offline mode that needs neither package nor a key.
