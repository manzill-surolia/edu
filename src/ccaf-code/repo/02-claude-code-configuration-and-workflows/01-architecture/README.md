# 01-architecture · Topic 2.1

`execution_model.md` explains how Claude Code works inside: the agent loop
(gather context, act, verify), the built-in tool system, and the order in which a
tool call passes the permission layers (hooks, deny, ask, permission mode, allow, prompt).

It is a reference file, not code. Read it first: topics 2.3 to 2.12 all plug into one
of the stages it describes.
