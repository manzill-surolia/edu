# 02-project-setup · Topic 2.2

`session_continuity.sh` walks through the commands that set up a project for Claude Code
and keep work going across sessions: `/init`, `claude --continue`, `claude --resume`,
`/compact`, `/clear`, `/context` and `/cost`.

By default the script only prints each command with its explanation, so it is safe to run
anywhere: `bash session_continuity.sh`. Pass `--run` to execute the non-interactive ones.
