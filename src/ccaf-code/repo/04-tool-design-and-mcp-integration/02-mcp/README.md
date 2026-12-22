# 02-mcp · the Model Context Protocol

Start with `architecture.md` (4.4): the roles, the three primitives and the lifecycle, on one page.
Then the code, one folder per topic:

| Folder | Topic | What it shows |
| --- | --- | --- |
| `server/` | 4.5, 4.6 | an `orders` server with tools, and a `docs` server with resources and prompts |
| `client/` | 4.7 | a host connecting to both servers, namespacing and routing their tools for Claude |
| `transports/` | 4.8 | the same request framed for stdio and for Streamable HTTP, plus a `.mcp.json` |
| `advanced/` | 4.9 | sampling, progress notifications and roots in one scripted exchange |
| `security/` | 4.10 | token, scope, path, rate-limit and output guards |

Every Python file runs offline (`--offline`, or by default where noted) without the `mcp` package.
The SDK modes (`--demo`, `--discover`, `--sdk`, `--serve-http`/`--http-client`) need `pip install "mcp>=2.4"`;
the modes that call Claude also need `pip install anthropic`.

The code targets the MCP Python SDK 2.x:

| You want | 2.x name | v1 name (older tutorials) |
| --- | --- | --- |
| a server | `from mcp.server import MCPServer` | `FastMCP` (`mcp.server.fastmcp`) |
| a client | `from mcp import Client` (takes a server object, `StdioServerParameters` or a transport) | `stdio_client` + `ClientSession` by hand |
| an HTTP client transport | `mcp.client.streamable_http.streamable_http_client` | `streamablehttp_client` |
| an error the model should read | raise `ToolError` (`mcp.server.mcpserver.exceptions`) | any exception |
| roots / sampling inside a tool | a parameter marked `Resolve(ListRoots())` / `Resolve(Sample(...))` | `ctx.session.list_roots()` / `create_message()` |

Each file keeps its tools as plain functions and registers them in `build_server()`, so you can read and test
the logic without starting a server.
