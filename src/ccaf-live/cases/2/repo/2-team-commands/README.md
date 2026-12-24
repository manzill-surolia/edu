# Case study 2: Custom Slash Commands & Skills Configuration

A team of four builds the loan desk app of a town library. Dana wrote a good `/review` command, but saved it in her own home folder, so nobody else has it. Another command, a skill that maps the codebase, fills the conversation with everything it reads. This project is the team's repository after both fixes: three commands and one forked skill in `.claude/`, which git gives to everybody. A check in Python shows who can type which command, what Claude gets for it, and what a fork keeps out of the conversation.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies2/2-team-commands` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API). The scripted run doesn't need it.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m checks.team_commands`. It reads this project's own files. Your own home folder is never opened.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m checks.team_commands --live`. Claude then does the analysis of `src/` itself. Each round of searching is one call, at most 15 rounds. `CLAUDE_MODEL` in `.env` picks the model.
8. To use the commands themselves: install Claude Code with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then follow "Try it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
2-team-commands/
├── .claude/                          the team's Claude Code files, shared by git
│   ├── commands/                     one file, one command: the place gives the name
│   │   ├── review.md                 /review [files]: the team's code review
│   │   ├── commit-message.md         /commit-message [ticket]: you start it
│   │   └── test/
│   │       └── missing.md            /test:missing [file] [function]
│   ├── rules/
│   │   ├── api-conventions.md        API standards; /review brings them along
│   │   └── testing.md                test standards; /review brings them along
│   ├── skills/
│   │   └── analyze-codebase/
│   │       └── SKILL.md              /analyze-codebase [area]: runs in a subagent
│   └── settings.json                 tests and the check don't ask; no Read of .env
├── checks/                           who can type what, and what a fork keeps out
│   ├── team_commands.py              the program: before and after, both problems
│   ├── discovery.py                  which file runs when somebody types /review
│   ├── typed_text.py                 what the words after the name become
│   ├── forked_skill.py               runs the skill with and without context: fork
│   ├── read_tools.py                 Glob, Grep and Read, for src/ only
│   ├── config_files.py               reads the --- part of a command, and .gitignore
│   └── README.md
├── demo/
│   ├── loans_session.py              the words people type, scripted Claude replies
│   └── README.md
├── laptops/                          pretend home folders (~) of the team
│   ├── dana/
│   │   └── .claude/
│   │       └── commands/
│   │           └── review.md         the mistake: a team command in a home folder
│   ├── ivy/
│   │   └── .claude/
│   │       └── commands/
│   │           └── plain-words.md    Ivy's own command: here a home folder is right
│   ├── team.py                       the four laptops, before and after the fix
│   └── README.md
├── src/                              the loan desk app, for the commands to work on
│   ├── api/
│   │   ├── loans.ts                  a member borrows an item
│   │   ├── reservations.ts           a member asks for an item that is out
│   │   └── reminders.ts              what a member has to bring back soon
│   ├── components/
│   │   └── LoanForm.tsx              the form at the desk
│   ├── lib/
│   │   ├── db.ts                     the connection to the database
│   │   ├── due-date.ts               the day an item has to be back
│   │   └── due-date.test.ts          its only test
│   ├── index.tsx                     starts the page
│   ├── server.ts                     starts the API
│   └── README.md
├── tests/
│   ├── test_commands.py              18 tests: who has a command, what Claude gets
│   ├── test_forked_skill.py          10 tests: what stays in the fork, what comes back
│   └── README.md
├── .env.example                      copy to .env and paste your key (only for --live)
├── .gitignore                        keeps .env and personal settings out of git
├── CLAUDE.md                         for whoever adds a command: where it goes
├── claude_env.py                     scripted replies or real Claude (--live)
├── explain.py                        prints the # lines above each step
├── READING_PYTHON.md                 how to read the Python here
├── requirements.txt                  the one package for --live
└── README.md                         this file
```

## How it works

```
BEFORE  ~/.claude/commands/review.md   on Dana's laptop only, outside the repository
AFTER   .claude/commands/review.md     in git -> git pull -> on all four laptops

type /review src/api/loans.ts
   -> the text of review.md, with src/api/loans.ts in place of $ARGUMENTS
   -> plus the two files that its @ lines name

type /analyze-codebase loans
   context: fork -> a subagent searches and reads src/ in a conversation of its own
                 -> one JSON summary comes back to yours
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. Create the project's commands folder and `review.md` | `.claude/commands/review.md` | 5 |
| 2. Verify that the command can be found | `commands_on()` and `menu()` in `checks/discovery.py`, for four laptops | 1, 2, 3, 4 |
| Create the forked skill | `.claude/skills/analyze-codebase/SKILL.md` | 7 |
| What happens inside the subagent | `run_skill()` in `checks/forked_skill.py` | 6 |
| Verification: a short summary, no logs | `size()` and `check_summary()` in `checks/forked_skill.py` | 8 |

**Remember:** the place of the file decides who has the command. `context: fork` decides who has to read what it read.

## Five commands, five ways to write one

| Type this | What it does | What its file shows |
| --- | --- | --- |
| `/review src/api/loans.ts` | Reviews files against the team's standards. With no file: the change you are working on | `$ARGUMENTS` is everything you typed. `@` lines bring files along. `disallowed-tools` blocks editing |
| `/commit-message LIB-42` | Writes the message for the staged change and prints it | A `!` line puts the output of `git diff --cached` into the text. `arguments` gives a word a name. `disable-model-invocation`: Claude never starts it |
| `/test:missing src/lib/due-date.ts dueDate` | Lists the tests that one function still needs | The sub-folder `test/` becomes a prefix. `$0` is the first word, `$1` the second |
| `/analyze-codebase loans` | Maps the code and reports at most five findings | A skill with `context: fork` and `agent: Explore` |
| `/plain-words due dates` | Explains something in plain words, for Ivy only | A personal command. No placeholder, so Claude Code adds the words at the end as `ARGUMENTS: due dates` |

All fields and placeholders are in the [skills docs](https://code.claude.com/docs/en/skills). Commands and skills are one feature today. Command files still work; a skill can also bring files of its own and set its `name`.

## How a command still gets lost

| What goes wrong | What happens | The test for it |
| --- | --- | --- |
| Dana copies the file and keeps the old one at home | Her old file still runs, on her laptop only | `test_an_old_copy_at_home_hides_the_teams_file_for_its_owner_only` |
| `.gitignore` lists `.claude/` | The author has the command, no teammate does | `test_a_folder_that_git_ignores_reaches_nobody` |
| A skill and a command have the same name | The skill runs | `test_a_skill_runs_before_a_command_file_and_personal_before_project` |
| A `README.md` lies in `.claude/commands/` | It becomes the command `/README` | `test_a_sub_folder_is_a_prefix_and_a_readme_becomes_a_command` |
| The first `---` is not in the first line | No field counts, and Claude gets all of it as text | `test_fields_count_only_from_the_first_line_on` |

To try a version of your own, save it in `~/.claude/commands/` under another name, such as `my-review.md`.

## Try it in Claude Code

`/review` and `/commit-message` use git, and the download isn't a git repository. Make it one first:

```bash
git init -b main
git add .
git commit -m "start"
claude
```

1. Type `/review` and wait. The menu shows the team's command with `(project)` behind its description. A command from your home folder has `(user)` there.
2. Send `/review src/components/LoanForm.tsx`, then `/test:missing src/lib/due-date.ts dueDate`. `src/` has a few faults on purpose; `src/README.md` lists them.
3. Send `/analyze-codebase loans`. In a terminal the subagent works in the background, and its answer arrives when it is done. The field `background: false` makes Claude wait for it.
4. Change a line in `src/`, type `git add src` in another terminal, then send `/commit-message`.
5. A new command file doesn't show up in a session that is already open? Type `/reload-skills`.

## Where this project differs from the case study

- The case study's file starts with `name: /review`. In a command file Claude Code doesn't read `name`: the file's name is the command. In a `SKILL.md` it does read it, and there a slash in the name would be one too many.
- Today Claude Code has a `/review` of its own, another name for `/code-review`. A teammate without your file doesn't see an error: Claude Code runs its own review. Your file with that name comes first.
- With no file named, the case study reviews "the current file". A terminal has no current file, so this command reviews the change you are working on.
- The case study calls its skill `analyze_codebase`. Here it has a hyphen, because the open standard for skills allows only small letters, digits and hyphens in a name.
- The case study lists `allowed-tools: ["Read", "Grep", "Glob", "Bash"]`. That doesn't limit the skill: it only approves tools ahead of time, and `Bash` there would approve every shell command. So this skill has no such list: `agent: Explore` has no tool to edit files, and reading in the project never asks.
- The case study's summary counts 247 files. This one is about the 9 TypeScript files in `src/`, and the program compares it with them.

## What the check proves

- **Part 1** works out from the files who has a command and what Claude gets for it. The answers were compared with Claude Code 2.1.357: which file runs when two have the same name, and the text that all five commands send. They agreed.
- **Part 2** is a small model of a fork on the Claude API, so that both conversations can be counted. The files, searches and character counts are real; in the scripted run, the choice of files and the wording of the answers are not Claude's.
- Real Claude Code gives Explore a prompt and tools of its own. On Mac and Linux it searches with `find` and `grep` in Bash instead of the tools Glob and Grep.
- A summary can be wrong, and you never saw what it is based on. That is why `SKILL.md` asks for file names and a count, and the program checks both.
