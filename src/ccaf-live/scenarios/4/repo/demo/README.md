# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `fix_bug_replies.py` | `agent/fix_bug.py` |
| `explore_replies.py` | `agent/explore.py` |
| `developers.py` | `mcp_server/which_servers.py` |
| `description_replies.py` | `mcp_server/tool_descriptions.py` |
| `session_replies.py` | `agent/legacy_session.py` |
| `boilerplate_replies.py` | `agent/boilerplate.py` |

Each file has a sample task and the replies a scripted Claude gives, in the shape of the SDK's response objects. The tools really run on a copy of `legacy/depot/`; only the choice of the next call is scripted. With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does. They say nothing about how well Claude does.
