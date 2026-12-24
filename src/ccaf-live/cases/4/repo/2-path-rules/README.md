# Case study 2: Path-Specific Rules for Inconsistent Convention Enforcement

An old web app has three kinds of code, React components, Express routes and Sequelize models, with their tests in eight folders. One `CLAUDE.md` held the test conventions of all three, so Claude had to work out which part was for the file it had open. This project moves each set into a rule in `.claude/rules/` that loads for the test files of its own area only. A program in Python works out what is in Claude's context for every test file, before and after.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies4/2-path-rules` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. Optional: `pip install -r requirements.txt` installs `anthropic` (the Claude API). Only `claude_env.py` can use it, a file that every project of this library has. The program and the tests need no package.
5. Run the program (no key, no cost, the same output every time): `python -m checks.which_rules`. It reads this project's own files.
6. Run the tests: `python -m unittest` (offline, no key).
7. This project never calls Claude, so it has no `--live` run and needs no key. In the projects that do, the key goes into `.env`, a copy of `.env.example`.
8. Optional, to see the same in Claude Code itself: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then follow "Check it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
2-path-rules/
├── .claude/                          the team's Claude Code files, shared by git
│   ├── commands/
│   │   └── generate-test.md          /generate-test src/components/Button.tsx
│   ├── rules/
│   │   ├── testing-api.md            for tests in src/api, src/routes, src/middleware
│   │   ├── testing-database.md       for tests in src/models and src/db
│   │   └── testing-frontend.md       for tests in src/components, src/pages, src/hooks
│   └── settings.json                 tests and the program don't ask; no Read of .env
├── before/                           the old set-up
│   ├── CLAUDE.md                     the conventions of all three areas in one file
│   └── README.md
├── checks/                           what loads for which file; never calls Claude
│   ├── which_rules.py                the program: before and after, for every test file
│   ├── rule_loader.py                what loads at the start, and with a file
│   ├── coverage.py                   one rule per test file, and the right one?
│   └── README.md
├── demo/
│   ├── work.py                       the files that Claude works on in the run
│   └── README.md
├── src/                              part of the gym's app; nothing here runs
│   ├── api/
│   │   ├── routes/
│   │   │   ├── users.js              GET /users
│   │   │   └── users.test.js         its tests, with a mock in place of the model
│   │   └── README.md
│   ├── components/
│   │   ├── Button.tsx                a button that can be busy
│   │   └── Button.test.tsx           its tests
│   ├── db/
│   │   ├── addUsers.js               adds a list of people, all or nobody
│   │   ├── addUsers.test.js          its tests, on a database in memory
│   │   └── connection.js             the database connection
│   ├── hooks/
│   │   ├── useUser.ts                loads one user
│   │   └── useUser.test.ts           its tests
│   ├── middleware/
│   │   ├── requireUser.js            stops a request without a sign-in
│   │   └── requireUser.test.js       its tests
│   ├── models/
│   │   ├── User.js                   the user model: validations and a hook
│   │   └── User.test.js              its tests, on a database in memory
│   ├── pages/
│   │   ├── Profile.tsx               greets a user
│   │   └── Profile.test.tsx          its tests
│   ├── routes/
│   │   ├── health.js                 GET /health
│   │   └── health.test.js            its tests
│   └── README.md
├── tests/
│   ├── test_which_rules.py           fourteen tests: the project's rules, and the check
│   ├── test_rule_loader.py           nine tests: patterns, paths, when a rule arrives
│   └── README.md
├── .env.example                      where a key goes in other projects
├── .gitignore                        keeps .env and personal notes out of git
├── CLAUDE.md                         the new, short CLAUDE.md: no test conventions
├── claude_env.py                     the switch to real Claude; not used here
├── explain.py                        prints the # lines above each step
├── READING_PYTHON.md                 how to read the Python here
├── requirements.txt                  one package, for claude_env.py only
└── README.md                         this file
```

## How it works

```
BEFORE   CLAUDE.md                            every session: 3 sets of conventions
         Claude opens src/models/User.test.js
           -> "Mock the models." and "Never mock a model." are both there

AFTER    CLAUDE.md                            every session: no test conventions
         .claude/rules/testing-frontend.md    with a test in components, pages, hooks
         .claude/rules/testing-api.md         with a test in api, routes, middleware
         .claude/rules/testing-database.md    with a test in models, db
         Claude opens src/models/User.test.js
           -> testing-database.md arrives, and no other
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| Before: one `CLAUDE.md` with all test conventions | `before/CLAUDE.md`, loaded by `Session` in `checks/rule_loader.py` and opened in `checks/which_rules.py` | 1, 2 |
| After: path-specific rules with glob patterns | `.claude/rules/testing-frontend.md`, `testing-api.md` and `testing-database.md` beside it | 3 |
| Result: one rule loads for each test file | `Session` in `checks/rule_loader.py`; the check in `checks/coverage.py` | 4, 6 |
| File structure: `CLAUDE.md` without test conventions | `CLAUDE.md` | 7 |
| File structure: `/generate-test` uses the loaded rules | `.claude/commands/generate-test.md`; step 5 in `checks/which_rules.py` | 5 |

**Remember:** don't ask Claude to choose between three sets of conventions. Let the path of the file choose, and load one.

## When a rule arrives

| What happens | Does the rule load? |
| --- | --- |
| Claude reads, writes or edits a matching file | Yes, once per session, with the tool's result |
| Claude shows one matching file with `cat` or `head` | Yes (left out of `checks/rule_loader.py`) |
| Claude changes a matching file with a shell command such as `sed -i` | No |
| Claude opens `Button.tsx`, the file under test | No, the patterns name test files only |
| Claude writes a new test file in one go | Yes, but after the text was written |

The last line matters for generated tests. Claude may read another test of the area first, and then the rule is there. To
be sure, `/generate-test` creates the test file with one comment line first, and writes the tests after that.

A rule stays in the conversation once it is there. A session that goes from a component to a model has two sets, as step 4
shows. For work in another area, start a new conversation with `/clear`. After `/compact`, `CLAUDE.md` is read again at
once, and a rule with `paths` comes back with the next matching file.

## How a rule can go wrong without an error

| What goes wrong | What happens | How you notice it here |
| --- | --- | --- |
| Tests in a new folder, such as `src/jobs/` | No rule matches, so no conventions load | `python -m unittest` fails and names the file |
| A folder gets a new name | The old pattern matches nothing | The same check names the pattern |
| Two rules match one file | Both sets load | The same check names both rules |
| The field is called `globs`, not `paths` | Claude Code ignores the field, and the rule loads in every session | The same check says "no paths" |
| `- **/*.test.js` in a list, without quotes | The frontmatter can't be read, and the rule loads in every session | The program stops and says "put quotes around" |

## Where this project differs from the case study

- The case study speaks of "globs" for the patterns. The field that holds them is called `paths`, as in its rule files, and it is the only one Claude Code reads from a rule ([memory docs](https://code.claude.com/docs/en/memory#path-specific-rules)).
- The case study's pattern for hooks ends in `.test.ts`. A hook test that needs JSX ends in `.test.tsx` and would get no rule, so the pattern here is `*.test.{ts,tsx}`.
- The case study's frontend rule asks for `userEvent`, while its example uses `fireEvent`. Here rule and example agree.
- The rules are shorter, and the old `CLAUDE.md` holds the same lines word for word. So the two sizes in step 7 can be compared.
- "No inference needed" is true for the choice of the conventions. Claude still reads them as text, and can miss a line. What must never happen goes into a hook or a deny rule.
- The case study keeps `/generate-test` in `.claude/commands/`. That works. For new work the docs prefer a skill, `.claude/skills/generate-test/SKILL.md`; you call it the same way.

## Check it in Claude Code

1. Start `claude` in this folder and type `/context all`. Under **Memory files** you see `CLAUDE.md`, but none of the three rules.
2. Ask: "Read src/models/User.test.js and tell me which test conventions you have." The answer should come from `testing-database.md` only.
3. Delete `src/components/Button.test.tsx` and type `/generate-test src/components/Button.tsx`. Then type `/clear`, delete `src/api/routes/users.test.js` and type `/generate-test src/api/routes/users.js`. Each new test should follow the rule of its own area.
4. To write down every file that loads, and why, use the [InstructionsLoaded hook](https://code.claude.com/docs/en/hooks#instructionsloaded).

`.claude/settings.json` lets Claude Code run the tests and the program without asking, and denies reading `.env`.

## What the program proves

- It proves which conventions Claude has in front of it. It doesn't measure how often Claude picks the wrong section of a long file, or how well it follows a rule.
- `checks/rule_loader.py` follows the memory docs. Its answers for the eight test files, and for a new file that Claude writes, were compared with what Claude Code 2.1.357 sent to the API. They agreed.
- The gain in size is small here, because the sample conventions are short. The gain that counts is that no other area's conventions are there.
