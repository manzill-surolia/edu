# Case study 1: CLAUDE.md Configuration Hierarchy Issue

A team of eight uses Claude Code. The lead wrote the coding standards in `~/.claude/CLAUDE.md`, a file on one laptop that nobody else has. This project is the team's repository after the fix: the standards are in `.claude/CLAUDE.md`, in path rules and in a folder's own `CLAUDE.md`, so git gives them to everybody. An audit in Python works out which of these files Claude Code loads on each of the eight machines, before and after.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies2/1-claude-md-hierarchy` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. Optional: `pip install -r requirements.txt` installs `anthropic` (the Claude API). Only `claude_env.py` can use it, a file that every project of this library has. The audit and the tests need no package.
5. Run the audit (no key, no cost, the same output every time): `python -m audit.who_gets_it`. It reads this project's own files. Your own home folder is never opened.
6. Run the tests: `python -m unittest` (offline, no key).
7. This project never calls Claude, so it has no `--live` run and needs no key. In the projects that do, the key goes into `.env`, a copy of `.env.example`.
8. Optional, to see the same in Claude Code itself: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then follow "Check it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
1-claude-md-hierarchy/
├── .claude/                          the team's Claude Code files, shared by git
│   ├── rules/
│   │   ├── testing.md                test standards, for test files in any folder
│   │   └── api-conventions.md        API standards, for the files in src/api/
│   ├── CLAUDE.md                     the project level: loads in every session
│   └── settings.json                 tests and the audit don't ask; no Read of .env
├── audit/                            what loads on which machine; never calls Claude
│   ├── who_gets_it.py                the program: audit, move, audit again
│   ├── memory_loader.py              what loads at the start, and with a file
│   ├── standards.py                  who gets each standard; is one lost?
│   └── README.md
├── demo/
│   ├── ticket.py                     one ticket and the four files Claude opens
│   ├── shortcut.md                   an import of ~/.claude/CLAUDE.md: no fix
│   └── README.md
├── machines/                         pretend home folders (~) of the team
│   ├── lead-before/
│   │   └── .claude/
│   │       └── CLAUDE.md             the mistake: 14 team standards in here
│   ├── lead-after/
│   │   └── .claude/
│   │       └── CLAUDE.md             after the fix: only the lead's own taste
│   ├── ana/
│   │   └── .claude/
│   │       └── CLAUDE.md             Ana's own settings; they stay hers
│   ├── team.py                       the eight machines, before and after the fix
│   └── README.md
├── src/                              a small part of the team's app; nothing here runs
│   ├── api/
│   │   ├── users.js                  GET /api/users/:userId
│   │   └── users.spec.js             its tests
│   ├── components/
│   │   ├── UserCard.tsx              a member's card
│   │   └── UserCard.test.tsx         its tests
│   ├── reports/
│   │   ├── CLAUDE.md                 the folder level: for work in src/reports/
│   │   ├── monthly.ts                one line about the month's payments
│   │   └── monthly.test.ts           its tests
│   └── README.md
├── tests/
│   ├── test_who_gets_it.py           nineteen tests: python -m unittest
│   └── README.md
├── .env.example                      where a key goes in other projects
├── .gitignore                        keeps .env and personal notes out of git
├── claude_env.py                     the switch to real Claude; not used here
├── explain.py                        prints the # lines above each step
├── READING_PYTHON.md                 how to read the Python here
├── requirements.txt                  one package, for claude_env.py only
└── README.md                         this file
```

## How it works

```
BEFORE   lead       ~/.claude/CLAUDE.md    14 standards
         ana        ~/.claude/CLAUDE.md    0: only her own taste
         6 others   no memory file         0
         -> 1 of 8 has the standards

AFTER    from git, so the same on all eight machines:
         .claude/CLAUDE.md                 in every session
         .claude/rules/testing.md          when Claude opens a test file
         .claude/rules/api-conventions.md  when Claude opens a file in src/api/
         src/reports/CLAUDE.md             when Claude works in src/reports/
         -> 8 of 8 have the standards
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. Find out where the standards are now | `at_launch()` in `audit/memory_loader.py`; `who_gets()` in `audit/standards.py` counts who has them | 1, 2 |
| 2. Move them to the project level | `.claude/CLAUDE.md`; `check_move()` in `audit/standards.py` checks that none was lost | 3, 4 |
| 3. Check that every teammate gets them | `audit/who_gets_it.py` runs the same audit again, on eight machines with the new clone | 5, 7 |
| Path rules for tests and API files | `.claude/rules/testing.md` and `.claude/rules/api-conventions.md`; `on_open()` in `audit/memory_loader.py` | 6 |

**Remember:** `~/.claude/` is for your own taste. What the team needs goes into git, or only you have it.

## Where to put a standard

| The standard is for | Put it in | It loads |
| --- | --- | --- |
| You, in all your projects | `~/.claude/CLAUDE.md` | In every session, on your machine only |
| Everybody, whatever they work on | `.claude/CLAUDE.md` or `CLAUDE.md` in the project's folder | In every session |
| One kind of file, in many folders | A rule in `.claude/rules/` with `paths` | When Claude reads or edits a file that matches |
| One folder | A `CLAUDE.md` in that folder | When Claude reads or edits another file in it |
| You, in this project only | `CLAUDE.local.md`, listed in `.gitignore` | In every session, on your machine only |

All of these add up. None replaces another, so two files that disagree leave Claude to pick one.

## How a standard still gets lost

| What goes wrong | What happens | The test for it |
| --- | --- | --- |
| `.gitignore` lists `.claude/` | The author has the files, no teammate does | `test_a_rule_that_git_ignores_reaches_nobody` |
| `paths` has a typing mistake | The rule matches no file and never loads | `test_a_rule_whose_paths_match_no_file_reaches_nobody` |
| The field is called `globs` | Claude Code ignores the field, so the rule loads in every session | `test_a_wrong_field_name_makes_the_rule_load_in_every_session` |
| A pattern like `**/*.tsx` has no quotes in a list | Claude Code doesn't use it as a pattern; the audit stops and says so | `test_the_ways_to_write_paths` |
| Somebody keeps a copy in `~/.claude/` | The copy gets old, and that person has both | `test_the_move_check_finds_lost_doubled_and_left_behind_lines` |

## Check it in Claude Code

1. Start `claude` in this folder and type `/context all`. Under **Memory files** you see `.claude/CLAUDE.md`, and your own `~/.claude/CLAUDE.md` if you have one.
2. The two rules and `src/reports/CLAUDE.md` are not in that list yet. Ask Claude to read `src/reports/monthly.ts`: a `Loaded` line names the folder's file.
3. To write down every file that loads, and why, use the [InstructionsLoaded hook](https://code.claude.com/docs/en/hooks#instructionsloaded).

`.claude/settings.json` lets Claude Code run the tests and the audit without asking, and denies reading `.env`.

## Where this project differs from the case study

- The case study first puts all the standards into `.claude/CLAUDE.md` and then adds rules for tests and API files. Here each standard is in one file only, so there is one place to change it.
- The case study checks with `/memory`. `/memory` opens and edits memory files and also lists places where you have no file yet, so `/context all` is the better check ([memory docs](https://code.claude.com/docs/en/memory)).
- The case study expects to see only the test rules for a test file. In fact a rule joins what is already there: `.claude/CLAUDE.md` stays. It joins when Claude reads or edits the file, not when you open it in your editor.
- The case study's rule for API files also names a `server/` folder. This app has none.
- The Reports standards are an addition, to show the folder level. The lead's file is shorter here: 14 lines in place of the case study's 200 and more.

## What the audit proves

- It proves who has the text of a standard. It can't say how well Claude follows it: `CLAUDE.md` is a request, and Claude can miss a line. What must never happen goes into a deny rule or a hook.
- Somebody without the standards can still get code that follows a few of them by chance. That is why the team saw mixed results, not only bad ones.
- `audit/memory_loader.py` follows the memory docs. Its answers were compared with Claude Code 2.1.357, and they agreed: for the project's own files, and for a home folder with an import and two rules.
