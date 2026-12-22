# 12-ci-cd · Topic 2.12

```
.github/workflows/claude-review.yml   topic file: claude -p in a GitHub Actions job
ci_gate.sh                            turns Claude's JSON verdict into a pass/fail exit code
```

The pattern: run Claude Code **non-interactively** with `-p` (print mode), give it
exactly the tools it needs (`--allowedTools`), cap it (`--max-turns`), ask for
machine-readable output (`--output-format json`), and let a small, deterministic script
decide whether the build passes. Never let free text decide a build.

Useful flags in CI:

| Flag | Why |
| --- | --- |
| `-p "<prompt>"` | Non-interactive: run once, print the result, exit |
| `--output-format json` / `stream-json` | Parseable result with `result`, `session_id`, `total_cost_usd`, `is_error` |
| `--allowedTools "Read,Grep,Glob,Bash(git diff:*)"` | Pre-approve tools; anything else is denied (nobody can click "allow") |
| `--max-turns 8` | Stop a runaway loop |
| `--permission-mode plan` | Read-only analysis |
| `--append-system-prompt "..."` | Add CI-specific instructions |

Alternative: the official `anthropics/claude-code-action` GitHub Action wraps the same
headless mode and adds PR comments and `@claude` mentions.

Try the gate offline: `bash ci_gate.sh --demo`
