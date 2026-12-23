---
# S2.3 · Slash commands and forked skills
# /standup: Priya's own command, in ~/.claude/commands/standup.md on her laptop (here: home-example/priya/).
# A personal command is in every project she opens and in nobody else's: git never sees it, Tom doesn't have it.
# She types /standup before the daily meeting. Words after it go at the end as ARGUMENTS: ..., because the text
# has no placeholder. description is what Claude matches when she asks for her stand-up in her own words.
# If a project had its own /standup, hers would win for her: a personal command beats a project one.
description: Write my stand-up from my commits since yesterday
---
Write my stand-up for today from my commits since yesterday (git log --since=yesterday --author=Priya).
Three lines: Yesterday, Today, Blockers. Plain words, no commit hashes.
