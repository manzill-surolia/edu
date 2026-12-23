# builtin · Task 2.5: the tools that Claude Code brings along

| File | Exam page | What it does |
| --- | --- | --- |
| `portal_desk.py` | D2.5 | The program: a question, an issue and a small wish about the claims portal, first with the old rules, then with the new ones |
| `rules.py` | D2.5 | The prompt: how to look, how to change something, how to find out that it works |
| `old_rules.py` | D2.5 | The two sentences before: "open every file", and "search once, then change it" |
| `toolbox.py` | D2.5 | Small versions of Grep, Glob, Read, Edit, Write and Bash, with the reasons why each one says no |
| `working_copy.py` | D2.5 | The portal as a copy in memory: what was changed, and what the portal's tests say |
| `story.py` | D2.5 | Prints the calls of a run in short |
| `claims-portal/` | | The code to work on: a small part of the website on which the claims team pays claims. 24 files |

| What you know, or want | Tool | Here |
| --- | --- | --- |
| A word that is in the code | Grep | `def pay_claim` is in one file |
| What a file is called, or which files there are | Glob | `**/*.py`: the program is in `portal/`, the tests in `tests/` |
| The file, and you need what it says | Read | The six files of a payout, and not the other 18 |
| One place that has to change | Edit | One line less in the payout letter |
| A new file, or a place that nothing near it makes unique | Write, after Read | The third of three equal slips |
| Does it work? | Bash | `python -m unittest` |

## From a question to a change

```
What does pay_claim do?
  Grep "def pay_claim"  -->  Read payouts.py
  Grep the functions that it calls  -->  Read their files

Who uses amount_lines?
  Grep "amount_lines"  -->  wording.py hands it on
  Read wording.py: money_block, money_text  -->  Grep both names

Change one place
  Edit  -->  refused: the text is there twice
    |--> Edit with the line above it  -->  Bash runs the tests
    +--> no text near it is there only once
           -->  Read, then Write the whole file
```

What is in the portal on purpose:

| Where | What it shows |
| --- | --- |
| `portal/letters.py` | `payout_letter()` adds the deductible, and `amount_lines()` has it already: issue #7 |
| `portal/wording.py` | Two more names for `amount_lines()`. The yearly statement and the reminder use only those |
| `portal/archive.py` | A comment with the name in it: a match, and nobody who uses it |
| `portal/letters.py`, the refusal letter | The same line as in the payout letter, and there it is right |
| `tests/test_letters.py` | The test for issue #7. It fails until the letter is right |
| `forms/claim_slip.txt` | Three equal slips on one page |

The quick change takes the deductible out of `amount_lines()`. The payout letter is right then, so the issue looks solved. The
statement and the reminder have lost their deductible, and only the tests say so.

## When Edit finds its text more than once

| What to do | When |
| --- | --- |
| Take a line or two around it along | Nearly always the first try. Only this piece is sent, and the rest of the file can't change |
| `replace_all: true` | Every place should change, for example after a new name. Here it would spoil the refusal letter |
| Read the file, then Write all of it | No text near the place is there only once. The exam calls this the way that works when Edit fails |

On the page with the slips a text with the last line in it has to be 11 of the 15 lines long before it is there only once. Then
the whole file is as good. Write keeps nothing of the old file, so a line that gets lost on the way is gone. `changes()` in
`working_copy.py` compares the two.

## Ours and the real ones

In Claude Code and in the Agent SDK you don't write these tools ([what they do](https://code.claude.com/docs/en/tools-reference)). The
Messages API has no Grep or Read of its own, so this desk brings small ones.

| | Here | In Claude Code |
| --- | --- | --- |
| Grep, Glob | Always there | On Windows by default. On macOS, Linux and WSL they are left out, and Claude searches with `grep` and `find` through Bash. `claude --tools "Grep,Glob,Read,Edit,Write,Bash"` brings them back |
| Grep's fields | `pattern`, `path`, `glob`, `output_mode` | More, such as `type` for a language and `multiline` |
| Read | The whole file | A long file comes in parts, with `offset` and `limit` |
| Edit | The file doesn't have to be read before | Newer models may do the same with a file that they can read without asking you. Opus 4.6, Haiku 4.5 and older ones have to read it first |
| Write over a file | Only after a Read, always | The same rule as for Edit |
| Bash | One command, the tests | Any command that you allow |

- In the Agent SDK `ClaudeAgentOptions(tools=["Grep", "Glob", "Read"])` gives an agent only the three that look. The question here gets
  the same three, because nobody needs Edit to answer it (Task 2.3).
- An open question about a big codebase, such as "how is this built?", can go to a subagent (in Claude Code: Explore). What it reads
  stays with it, and only its answer comes back. For one known name a Grep is enough.
- The library page counts tokens, 45,000 against 3,500. This project counts files and characters of its own small portal: every
  file first is three times as much text for the same answer. The bigger the project, the bigger the difference.
- With `--live` real Claude does the same five jobs, about 30 calls. It can go another way than the script, also with the old rules.
  The portal's tests then run in a process of their own, because Claude has written the code, and that process doesn't get your key.
- To try the real tools on this code: open a terminal in `builtin/claims-portal`, start `claude --tools "Grep,Glob,Read"` and ask who
  uses `amount_lines`, under whatever name.

**Remember:** search, then read what the search has led to, then change one place, and let the tests say if it works.
