<!--
D3.1 · The project level: standards that hold for every file and every developer
Claude Code reads this file at the start of every session, after the CLAUDE.md in the project's folder. It is in git, so
a new developer has it after the clone. Its parts: the standards for all files, then two imports, one page per topic.
The path of an import starts from the folder of this file, .claude/. Standards for one kind of file are in
.claude/rules/, those for one folder in that folder's own CLAUDE.md.
Claude Code takes comments like this one out of a CLAUDE.md, so they cost no context.
-->
# Standards for every file

<!-- Step 5: What holds everywhere goes here, and an import (@path) loads together with this file: tidier, not cheaper. -->
- Write a test for every public function and component.
- Never swallow an error: handle it or raise it.
- What an error of the shop says: @../docs/error-contract.md
- What a commit looks like: @../docs/commits.md
