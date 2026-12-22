# 11-agent-sdk · Topic 2.11

`sdk_session.py` drives Claude Code from Python with the **Claude Agent SDK**
(`pip install claude-agent-sdk`), the library form of Claude Code: same agent loop,
built-in tools, permissions, hooks and sessions.

| Function | What it shows |
| --- | --- |
| `one_shot()` | `query()`: one prompt, streamed messages, a `ResultMessage` with session id and cost |
| `multi_turn()` | `ClaudeSDKClient`: several prompts in one session, context carried over |
| `resume_later()` | `ClaudeAgentOptions(resume=session_id)`: continue a saved session from a new process |

Don't confuse it with the **Tool Runner** in the `anthropic` SDK
(`client.beta.messages.tool_runner`): that loops over tools *you* define and has no
built-in tools, files or permissions.

Run `python sdk_session.py --offline` to print the walkthrough without the SDK; run it
without the flag (after `pip install claude-agent-sdk` and a Claude Code login) for real.
