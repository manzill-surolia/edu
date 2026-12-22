# security/ · hardening an MCP server

`hardening.py` (4.10) runs eight kinds of request through four guards and prints each decision:

| Guard | Stops |
| --- | --- |
| token check | bad signature, expired token, token issued for another service, missing scope |
| rate limit | a client looping on a tool |
| path check | `../` traversal out of the allowed root, reading `.env` or key files |
| output wrapper | tool output carrying instructions (prompt injection) passed on as if trusted |

On the host side, pair it with Claude Code permission rules, e.g. in `.claude/settings.json`:
`"permissions": {"deny": ["mcp__files__write_file"], "ask": ["mcp__orders__refund_order"]}`.
