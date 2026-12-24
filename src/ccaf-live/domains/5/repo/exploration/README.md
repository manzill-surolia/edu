# exploration · Task 5.4: a code base, explored with notes on disk

| File | What it does |
| --- | --- |
| `find_cause.py` | The program. `Exploration` is the coordinator: it sends explorers, one question each, and checks the answer against the notes |
| `explorer.py` | A subagent for one question. It reads in a conversation of its own, saves each finding at once, and hands over a short answer |
| `manifest.py` | What is known, on disk: `manifest.json` for the program, `findings.md` for Claude and for people |
| `old_session.py` | The exploration as it was: one long session that reads everything itself |

The tools are in `tools/code_tools.py`. The code base is `backend/core2/`, and `backend/core2_copy.py` copies it into a temporary folder.

Complaint K-118 says that the rent was paid twice, because CORE2 took SO-15 although SO-14 is the same order. The developers want to
know why. The cause is spread over three files, and two of them are migrations that nobody would open first.

```
the case --> coordinator (Claude) -- explore: one question --> explorer (Claude)
               ^        ^                                         |
               |        |                                         | search, read:
               |        +-- a short answer and its findings ------+ this stays
               |                                                  | with it
               |                                                  |
               |                                                  | save_finding
               |                                                  v
       findings.md, in front <---- Manifest <---- is this line in the file?
       of every request               |
                                      +--> manifest.json: answers, findings,
                                           the version of every file read
```

| What happens | One long session | With notes on disk |
| --- | --- | --- |
| The conversation gets long | The lines that count stand in the middle. The answer names no file | Every question starts with the notes. The files stay with the explorers |
| The process ends | Everything that was found is gone | A new process loads the manifest and asks only what has no answer |
| The code changes at night | The session goes on with the old text | Code compares the versions and takes out what rests on a changed file |
| Claude guesses | Nobody notices | A finding needs a line of the file. An answer needs files with findings |

## What the manifest keeps

| Part | Why |
| --- | --- |
| `questions` | Each question with its answer. Without an answer it is asked again. The files that its explorer opened stand there too |
| `findings` | File, function, the line that proves it, and one sentence. An explorer that breaks off leaves its findings here |
| The version of each file | A fingerprint of its text. It shows the next day whether a finding still holds |
| `changed`, `files_there` | What has to be read again, and which files are new since then |

It is written after every change, not at the end: nobody knows when a process will end. A file that was opened before a crash, but has no
finding, is named in the notes and read again. Maybe Claude never saw it.

## In code, and only in the prompt

| In code | Only in the system prompt |
| --- | --- |
| The line of a finding stands in the file, and the explorer has read that file | That the sentence beside it is right. The line proves only that the line is there |
| What rests on a changed file is taken out | That the explorer reads the changed file again |
| Every file that the answer names has a finding | That the answer draws the right conclusion from them |
| An answer goes up in at most 400 characters | That each question is narrow |

So the run ends with a check that needs no Claude: `replay()` runs CORE2 itself with both orders. It accepts SO-15 on the first day and
refuses it after the change.

One gap stays. An explorer can use a note about a file that it hasn't opened. When that file changes, the note is taken out, but this
explorer's answer stays.

The scripted Claude makes one slip on purpose: its first finding is a guess with a made-up line. It skims the middle of long requests,
see `demo/README.md`. CORE2 has 21 files here, so the numbers are small. A `--live` run has only the part after the fix, without a crash,
about 30 calls. If it breaks off, start it again: it goes on from the notes in `exploration-work/`.

## The same in Claude Code

| Here | In Claude Code |
| --- | --- |
| An explorer | The built-in subagent **Explore**: "Use the Explore subagent to find out which match_key older orders got." Or a skill with `context: fork` and `agent: Explore`. It runs in the background, `background: false` waits for it |
| `findings.md` in front of every request | A line `@exploration-state/findings.md` in the project's `CLAUDE.md` loads it when a session starts. Explore skips `CLAUDE.md`, so name the file in its task |
| Finding out what has changed | `git diff --name-only <commit>`, with the last commit of the earlier session |
| A new conversation from the notes | A new session. `claude --resume` is right when nearly all that was read still holds, and then name the changed files |
| No counterpart here | `/compact keep the file and function of every finding` makes room once, to reduce context usage when it fills with verbose discovery output. Write the notes first: a summary can drop a name |

With the Claude API, the [memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool) also keeps notes in files. There
Claude decides what it writes. Here a finding is checked before it gets in.

## Where this differs from the library page

- On the page Claude keeps the notes, because `CLAUDE.md` asks it to, and it exports the manifest every 3 turns. Here code writes both after every
  finding, so a crash costs at most the file that was open.
- The page has a scratchpad, a class index and a manifest. Here they are one state in two forms, so they can't contradict each other.
- The page's summary says which files are changed and which are not. Here code finds that out from the versions.
- `allowed-tools` in the page's skills saves you the question for permission. It takes no tool away: that is `disallowed-tools`. Explore has no Edit and no
  Write anyway.

**Try it:** the log says that SO-15 paid on April 3 and not on April 1. Which file explains that? Find it as an explorer would: search first, then read
one file.

**Remember:** a conversation is a place to work, not a place to keep things. What was found goes to a file at once, with the line that proves it.
