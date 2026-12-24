# commands · Task 3.2: slash commands and skills

| File | Exam page | What it does |
| --- | --- | --- |
| `run_a_command.py` | D3.2 | The program. It does what Claude Code does with a line such as `/codebase-scan src/api`, first with the old set-up, then with the one of today |
| `old_setup.py` | D3.2 | The set-up before: the same commands, each with one mistake |

The files are real ones. Start `claude` in the project's folder and type `/`: the first six are in the list. The last two are in a
home folder. To try one, copy it to the same place under your own `~/.claude/`.

| You type | File | What it shows |
| --- | --- | --- |
| `/summarize-pr` | `.claude/commands/summarize-pr.md` | A team command, with an example in its text. `allowed-tools` names one git command |
| `/new-migration add the publisher to books` | `.claude/commands/new-migration.md` | `$ARGUMENTS`, and `disable-model-invocation`: only a person can start it |
| `/codebase-scan src/api` | `.claude/skills/codebase-scan/SKILL.md` | `context: fork`: what it reads stays out of your conversation |
| `/refactor-imports old.module new.module` | `.claude/skills/refactor-imports/SKILL.md` | Two named words, and `disallowed-tools`: no Bash, no Write |
| `/review-pr` | `.claude/commands/review-pr.md` | Made for a pipeline: `claude -p "/review-pr" < request.txt`. See `ci/README.md` |
| `/missing-tests` | `.claude/commands/missing-tests.md` | The same, for new tests. The text from stdin takes the place of `$ARGUMENTS` |
| `/my-analysis gift cards` | `home-example/nadia/.claude/commands/my-analysis.md` | Nadia's own command: nobody else has it |
| `/scan-and-draw src/api` | `home-example/ines/.claude/skills/scan-and-draw/SKILL.md` | Ines's own version of a team skill, with a name of its own |

`/summarize-pr` compares your branch with `main`, so it needs a git repository. The download isn't one yet: `git init -b main`,
`git add -A`, `git commit -m start`, then `git switch -c my-branch`, change a file and type the command. `/new-migration` and the two skills work at once.

Today a command file and a skill are one feature: both make a slash command, with the same frontmatter except `name` and `paths`. The
exam names both, so both are here. For something new, the docs advise a skill, because its folder can hold more files. If a command and a
skill have the same name, the skill is used. If a personal and a team one of the same kind have the same name, the personal one is used.

## Where does it belong?

| What it is | Where | Who gets it | What a session carries |
| --- | --- | --- | --- |
| A job that the team does the same way | `.claude/commands/` or `.claude/skills/` | Every clone | One line, and the text when somebody uses it |
| Your own job, or your version of a team job | `~/.claude/commands/` or `~/.claude/skills/` | You | The same |
| A standard for every file | `CLAUDE.md` | Every clone | All of it, always |
| A standard for one kind of file | `.claude/rules/` with `paths` | Every clone | All of it, once a file matches |

A standard doesn't belong in a skill. A skill loads when somebody starts it, or when Claude finds that its description fits. That can be
too late, or never. A rule with `paths` loads as soon as Claude opens such a file.

## With and without `context: fork`

```
without   you: /codebase-scan src/api  -> your conversation: the text, every file it reads, the answer
with      you: /codebase-scan src/api  -> a subagent:        the text, every file it reads, the answer
                                          your conversation: your line, the answer
```

The subagent doesn't see your conversation, so the text of the skill has to say everything. In a terminal it works in the background, and
the answer comes when it is ready; `background: false` makes your turn wait for it.

## Which tools?

| Field | The exam says | What Claude Code does today |
| --- | --- | --- |
| `allowed-tools` | It limits the tools of a skill | It saves the question for the tools it names. All others are still there and go by your permission mode |
| `disallowed-tools` | Its answer to the same question is `allowed-tools` | It denies the tools it names until the turn ends |

- In the mode "accept edits", `rm`, `mv` and `cp` run without a question for files of the project. That is how the only copy of
  `ErrorReply` gets lost in the first part of the run.
- The lock ends with the turn. The skill's text stays in the conversation, but your next message has all tools again. So
  `/refactor-imports` doesn't ask for a missing name and wait. It says that you have to type the command again.
- On Windows, Claude Code can have a tool `PowerShell` beside `Bash`. A lock on `Bash` alone would leave it open.
- What no command may ever do goes into `permissions.deny` in `.claude/settings.json`. That holds in every turn. `Edit(./refine/cases.py)`
  there also stops Write, `cp` and `rm` for that file. It doesn't stop a script that Claude starts and that opens the file itself.

**Remember:** the folder decides who has a command, `context: fork` where it works, `disallowed-tools` what it can't do.
