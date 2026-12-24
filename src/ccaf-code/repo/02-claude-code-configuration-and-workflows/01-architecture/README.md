# 01-architecture

`execution_model.md` explains how Claude Code works inside: the agent loop
(gather context, act, verify), the built-in tool system, and the order in which a
tool call passes the permission layers (hooks, deny, ask, permission mode, allow, prompt).

It is a reference file, not code. Read it first: the other folders here all plug into one
of the stages it describes.
