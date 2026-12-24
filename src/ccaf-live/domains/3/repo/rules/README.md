# rules · Task 3.3: standards that load for one kind of file

| File | Exam page | What it does |
| --- | --- | --- |
| `move_to_rules.py` | D3.3 | The program. It moves the parts of one long CLAUDE.md into rules, one at a time, and opens every file after each move |
| `old_setup.py` | D3.3 | The set-up before: everything in one CLAUDE.md, three quick repairs that change nothing, and a copy that hides a mistake |
| `log-loaded-rules.json` | D3.3 | Settings for the real Claude Code: write down every rule that loads, with the pattern and the file |

The rules themselves are in `.claude/rules/`, because Claude Code looks there. `memory/` shows **who** gets a standard. This folder shows
**when**: with the old set-up every developer had all the standards, and every session carried them all.

```
start claude                             CLAUDE.md, .claude/CLAUDE.md    what holds for every file
open src/components/BuyButton.test.tsx   + react-components.md, react-testing.md
open infra/database/main.tf              + terraform.md
```

A rule that has loaded stays for the rest of the session. Someone who works on a page and then on the servers has both in context.
At the end of the run, `main.tf` still has one standard too many. What an error of the shop says is about `src/`, and it loads in every
session, because most sessions need it.

## Which pattern?

A pattern starts from the project's folder.

| Pattern | Fits | Doesn't fit | Good for |
| --- | --- | --- | --- |
| `**/*.test.tsx` | `src/checkout/AddressForm.test.tsx` | `src/checkout/AddressForm.tsx` | one kind of file, in every folder |
| `*.test.tsx` | `src/checkout/AddressForm.test.tsx` | `src/checkout/AddressForm.tsx` | the same: without a slash, the folder doesn't matter |
| `/*.test.tsx` | `Shop.test.tsx` | `src/checkout/AddressForm.test.tsx` | the project's own folder only |
| `src/components/*.tsx` | `src/components/BuyButton.tsx` | `src/checkout/AddressForm.tsx` | exactly one folder |
| `src/{components,checkout}/*.tsx` | `src/checkout/AddressForm.tsx` | `src/gift-cards/GiftCard.tsx` | exactly these folders, not the next one |
| `src/api/*.py` | `src/api/app.py` | `src/api/handlers/create_order.py` | files that are directly in `src/api/` |
| `src/api/**/*.py` | `src/api/handlers/create_order.py` | `src/database/orders.py` | everything in Python below `src/api/` |
| `src/api/*` | `src/api/handlers/create_order.py` | `src/database/orders.py` | all of `src/api/`, because `*` fits the folder `handlers/` too |
| `src/**/*.py` | `src/database/orders.py` | `src/components/BuyButton.tsx` | too wide for the API's standards |
| `infra/**/*.{tf,tfvars}` | `infra/database/main.tf` | `infra/README.md` | two endings in one pattern |

Put quotes around a pattern. A `*` at the start means something else in YAML, and when Claude Code can't read the frontmatter, it loads the
rule in every session.

## A rule, a folder's CLAUDE.md or a skill?

| The text is about | It belongs in | Example |
| --- | --- | --- |
| Every file | `CLAUDE.md` | Never swallow an error |
| One kind of file, in many folders | `.claude/rules/` with `paths` | Tests of web pages |
| One folder | That folder's CLAUDE.md | `src/database/CLAUDE.md`: transactions, migrations |
| A job that somebody starts | A command or a skill | `/new-migration` |

## Two rules for one file

Both load. That is fine for `react-components.md` and `react-testing.md`: one says how to build a component, the other how to test it. It goes
wrong when two rules answer the same question in two ways. The narrower pattern doesn't win, and Claude may follow either. So write an
exception into the rule that it is an exception to. The run lists the rules that meet.

## See it in the real Claude Code

```
claude --settings rules/log-loaded-rules.json
```

Ask Claude to read a file, then look into `rules/loaded.jsonl`: one line per rule, with `file_path`, `globs` and `trigger_file_path`. The file
is in `.gitignore`. The command in the settings is written for Bash. On Windows that works when
[Git for Windows](https://git-scm.com/downloads/win) is installed.

The exam's answer is `/memory`. It shows the files that you can open and edit. The hook also says when a rule loaded, and for which file.

## Three limits

- Reading, writing or editing a file loads its rules. So does `cat` or `head` on one file in Bash. Changing a file with a shell command such as
  `sed -i` doesn't. If a rule has to hold for that too, leave out its `paths`.
- After `/compact`, a rule with `paths` is gone until Claude opens a matching file again.
- A rule is text that Claude usually follows. What must never happen needs a `deny` rule or a hook.

**Remember:** `paths` says when a rule loads. Check it with a file that it has to reach, and with one that it must not reach.
