# project/api

`CLAUDE.md` in this folder is a subdirectory memory file. It is not loaded at start-up.
Claude Code loads it the first time it reads a file under `api/`, so API conventions
cost no context in a session that only touches the web client.
