<!--
  Scope: project (./CLAUDE.md). Committed to git, so every teammate and every CI run
  gets it. Reviewed in pull requests like code.
  The @docs/testing.md line below is an IMPORT: Claude Code replaces it with that file's
  contents when it loads this one. Paths are relative to this file.
-->

# Shop service

Node 22 + TypeScript monorepo. `api/` is the REST service, `web/` the React client.

## Commands
- Install: `npm ci`
- Test one package: `npm test -w api` (all: `npm test`)
- Lint and type-check: `npm run check`. It must pass before any commit.

## Conventions
- TypeScript strict mode; no `any` without a `// reason:` comment.
- Money is stored as integer cents (`amountCents`), never floats.
- Every change that alters behaviour comes with a test.

## Testing guide
@docs/testing.md
