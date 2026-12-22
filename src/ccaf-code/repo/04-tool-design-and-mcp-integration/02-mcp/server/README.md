# server/ · two small MCP servers

- `tools_server.py` (4.5): the `orders` server (`MCPServer`). Two tools built from typed Python functions: the
  docstring becomes the description and the type hints become the input schema. A lifespan opens shared
  state once; logs go to stderr; tool annotations mark which tool is read-only and which is destructive;
  failures are raised as `ToolError` so the model gets the message (other exceptions are masked).
- `resources_and_prompts.py` (4.6): the `docs` server. A static resource (`docs://style-guide`), a resource
  template (`docs://guides/{slug}`), and a prompt template (`review_doc`) that embeds the document.

Try them:

```bash
python tools_server.py --offline          # plain functions, no SDK
python tools_server.py --demo             # through the SDK's in-process Client
python resources_and_prompts.py --offline
python resources_and_prompts.py --demo
claude mcp add orders -- python tools_server.py     # use it in Claude Code
```
