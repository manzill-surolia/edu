# project

Stands for the root of a team repository.

- `CLAUDE.md`: the team's instructions, committed and reviewed like code. It imports
  `docs/testing.md` with `@docs/testing.md`, so the testing guide is maintained in one place.
- `CLAUDE.local.md`: personal notes about your own setup for this project. Add it to
  `.gitignore` (Claude Code's `/init` and `/memory` treat it as personal).
- `api/CLAUDE.md`: conventions for the API folder, loaded only when Claude works there.
- `docs/testing.md`: an ordinary Markdown file that CLAUDE.md imports.
