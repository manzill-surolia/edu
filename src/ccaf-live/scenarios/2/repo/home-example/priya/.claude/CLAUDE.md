<!--
The user level: ~/.claude/CLAUDE.md on Priya's laptop.
  - Loaded by: Claude Code first, in every project she opens, only for her.
  - Her taste fits here. The API error shape doesn't: it is a team
    standard, and Tom never gets it.
  - Claude Code strips block comments like this one from CLAUDE.md
    files, so they cost no context.
-->
# Priya's settings, for every project on her laptop

<!-- Good practice: keep only your personal preferences in ~/.claude/CLAUDE.md, because Claude Code on a teammate's machine never loads your user file. -->
<!-- Bad practice: putting a team standard, such as the API error shape, in your user file: your teammates' Claude Code never sees it, and nothing warns anyone. -->
<!-- Step 1: -->
<!-- Her own taste: it fits here, because it is only about how Priya likes to work. -->
- Explain a change in two sentences or fewer.
<!-- A team standard in the wrong file: never_reach(teammate, me) in checks/what_loads.py lists it, because Tom never gets it. -->
- Every API error uses the shape `{ code, message, requestId }`.
