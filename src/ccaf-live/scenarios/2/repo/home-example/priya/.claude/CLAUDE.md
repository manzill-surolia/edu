<!--
S2.1 · CLAUDE.md levels and imports: what loads, in which order
The user level: ~/.claude/CLAUDE.md on Priya's laptop. It loads first, in every project she opens, only for her.
Her taste fits here. The API error shape doesn't: it is a team standard, and Tom never gets it.
Claude Code strips block comments like this one from CLAUDE.md files, so they cost no context.
-->
# Priya's settings, for every project on her laptop

<!-- Step 1: The user level loads first, in all your projects. It is only on your machine: git never shares it. -->
- Explain a change in two sentences or fewer.
- Every API error uses the shape `{ code, message, requestId }`.
