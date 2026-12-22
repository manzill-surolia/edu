# managed-policy

`CLAUDE.md` here stands for the organisation-wide file that IT deploys with MDM or
configuration management:

- Linux / WSL: `/etc/claude-code/CLAUDE.md`
- macOS: `/Library/Application Support/ClaudeCode/CLAUDE.md`
- Windows: `C:\Program Files\ClaudeCode\CLAUDE.md`

It loads in every session on the machine and users cannot exclude it. Keep it to rules
that are true in every repository. Pair anything that must never happen with a managed
permission rule (`managed-settings.json`), because CLAUDE.md is guidance only.
