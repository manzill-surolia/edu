# client/ · the host side

`multi_server_client.py` (4.7) plays the part Claude Code plays for you: it opens one `mcp.Client` per
server, lists each server's tools, renames them `mcp__<server>__<tool>` so names can't collide, hands the
merged list to Claude, and routes each `tool_use` back to the session that owns the tool.

```bash
python multi_server_client.py --offline    # two fake servers with a clashing "search" tool
python multi_server_client.py --discover   # the two real servers in ../server over stdio, no model
python multi_server_client.py              # the same, plus one Claude turn
```
