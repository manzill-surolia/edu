<!--
The user level: ~/.claude/CLAUDE.md on Priya's laptop.
  - Loaded by: Claude Code first, in every project she opens, only for her.
  - Her taste fits here. The API error shape doesn't: it is a team
    standard, and Tom never gets it.
  - Claude Code strips block comments like this one from CLAUDE.md
    files, so they cost no context.
-->
# Priya's settings, for every project on her laptop

<!-- Step 1: Keep your own taste in user-level (~/.claude/CLAUDE.md): it is not shared with teammates via version control.

Priya likes short answers, so "Explain a change in two sentences or fewer" sits in ~/.claude/CLAUDE.md on her laptop, where Claude Code loads it first, in every project she opens, and only for her. That is right for her taste, but she also put the team's API error shape here, and Tom, who clones the same repository, never gets that line.

Good practice: keep only your personal preferences in ~/.claude/CLAUDE.md, because Claude on a teammate's machine never loads your user file.
Bad practice: putting a team standard, such as the API error shape, in your user file: your teammates' Claude never sees it, and nothing warns anyone.

So only her own taste belongs in this file, and a team standard goes in the project's CLAUDE.md; checks/what_loads.py reads this file first, in load_at_launch(home, fresh_clone, say).
-->
<!-- Her own taste: it fits here, because it is only about how Priya likes to work. -->
- Explain a change in two sentences or fewer.
<!-- A team standard in the wrong file: never_reach(teammate, me) in checks/what_loads.py lists it, because Tom never gets it. -->
- Every API error uses the shape `{ code, message, requestId }`.
