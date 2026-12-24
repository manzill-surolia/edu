# sessions · Task 1.7: resume a session, start fresh, or fork it

| File | What it does |
| --- | --- |
| `long_claim.py` | The program. `LongClaim` works on one claim over several days: `up_to_date()`, `ask()` and `compare()` |
| `way_on.py` | `way_on()` compares the documents' versions and picks one of four ways to go on |
| `saved_sessions.py` | `Session`, what is saved of a conversation, and `SavedSessions` with `save()`, `load()` and `fork()` |
| `summary.py` | The first message of a fresh session: what still holds, what is open, the new texts |
| `old_desk.py` | The desk as it was: three versions with one mistake each |
| `sdk_sessions.py` | The same with the Claude Agent SDK, which saves, resumes and forks for you |

A storm soaked the printing press of a small print shop, CL-313. Dana Cole wants to know what it costs to repair the press and
what it costs to replace it. That takes four days, and the documents change in that time.

```
Before the first message: which documents were replaced?
   |
   |-- none
   |     |-- one line of work ------> resume: the question joins the end
   |     |-- ways to compare -------> fork: a copy for each way
   |
   |-- some, less than half of the findings rest on them
   |     --> resume, and name them: only those are read again
   |
   |-- half of the findings or more rest on them
         --> start fresh: a summary, and the replaced documents as they are now
```

| When | What was replaced | The way on | What the scripted run shows |
| --- | --- | --- | --- |
| Monday | | a new session, `cl-313` | 5 documents, 6 findings, saved with the version of each document |
| Monday afternoon | nothing | resume | A question about the orders is answered from the conversation. No document is read again |
| Wednesday | the report, the quote and the offer: 4 of 6 findings rest on them | start fresh, `cl-313-fresh` | The repair costs $9,800 and takes 30 days, no longer $4,200 and 10 |
| Thursday | the statement: 2 of 6 findings | resume, and name it | The press is 3 years old, not 4, so replacing it pays $14,000 and not $12,000 |
| Thursday afternoon | nothing | two forks | Repair $12,800, replace $14,500. Dana chooses |

"Half" is this desk's own rule. The docs give no number. The idea behind it: a few old texts are easy to correct with one
message. When most of them are old, the conversation holds two versions of nearly everything, and whatever Claude concluded
on Monday stands there too.

| The old desk's mistake | What it does | What the desk does now |
| --- | --- | --- |
| Monday's session is resumed on Wednesday, and nobody says that something has changed | A settlement of $5,200, from a quote that no longer exists | Code compares the versions before the first message |
| "If a document has changed, read it again" stands in the message | The same $5,200: nothing in the conversation shows that one has changed | Code finds out which, and the message names them |
| Two settlements one after the other in the same session | Replacing is worked out with the 30 days of the repair: $17,000, not $14,500 | A fork for each way. Neither one has the other in its history |

## What is saved

| Part of a `Session` | Why |
| --- | --- |
| `messages` | The API keeps nothing. This list, sent again, is the whole memory of the conversation |
| `versions` | Which version of each document it knows. A fresh session takes over the versions it builds on |
| `findings` | Six short results, each with the documents it rests on. The summary is made from them, not from a retold conversation |
| `parent` | The session it was forked from |

When a session reads a new version of a document, the findings that rest on the old one are dropped and have to be made
again. So an old number can't stay in the summary only because nobody thought of it.

Every session gets the same system prompt and the same tools, and saved messages go back as they were. Newer models check this:
a request with their earlier thinking and a changed prompt, tool or message can come back as a 400 error
([prefix checks](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks)). A fork with the same
start passes that check. A new rule for a resumed session therefore goes into the next message, not into the system prompt.

## The same in Claude Code and in the Agent SDK

| The way on | Claude Code | `ClaudeAgentOptions` |
| --- | --- | --- |
| A new session with a name | `claude -n cl-313` | Nothing. `ResultMessage.session_id` has its id |
| Resume | `claude --resume cl-313` | `resume=session_id` |
| Resume, and name what was replaced | `claude --resume cl-313 "Replaced: ... Read the new version."` | The same, with that text as the prompt |
| Start fresh | `claude -n cl-313-fresh`, and the summary as the first message | Nothing, and the summary as the prompt |
| Fork | `claude --resume cl-313 --fork-session`, or `/branch <name>` inside the session | `resume=session_id, fork_session=True` |

- Named session resumption: use `claude --resume cl-313` to continue a specific prior conversation by the name that `claude -n cl-313` gave it.
- Claude Code keeps each session in a file, `~/.claude/projects/<project>/<session-id>.jsonl`, for 30 days unless you change `cleanupPeriodDays`. `claude --continue` opens the latest one of this folder, without a name.
- Don't count on a resumed session to notice that a file has changed since then. Find out yourself, and name it: in a git repository, `git diff --name-only <last commit of the session>` lists what has changed.
- **A fork copies the conversation, not your files.** Two forks that edit code in one folder overwrite each other's work. Give each its own git worktree. Here nothing is edited: a fork only files a settlement.
- A session that is resumed in two terminals at once is one file with two writers. Add `--fork-session` instead.
- When a session gets too long, that is another problem: `/compact`, and exact values in a notes file.

## On the library page

| On the library page | Here |
| --- | --- |
| The analysis of a payment module | The investigation of CL-313 |
| 8 changed files, which most of the reads were about | 3 replaced documents, on which 4 of 6 findings rest |
| `SessionSummary.to_prompt()`: classes, graph, risks | `fresh_from()`: the findings that hold, what is open |
| The current code of the changed files in the first message | The replaced documents as they are now |
| Session 3 is resumed for one more question | Monday's session is resumed for the question about the orders |
| `refactor-baseline` and its two forks | `cl-313-fresh`, `-repair` and `-replace` |

The page's decision tree starts fresh after every change. Its first question adds the finer rule that this desk follows: when
most of the context still holds, resuming and naming the changed files is the right call.

## When something goes wrong

| What happens | What the desk does |
| --- | --- |
| A run is cut off or refused | It is not saved. The session stays as it was before that message, and a person gets the claim |
| Claude says that it has read the new version, but it hasn't | The versions show it. The desk stops, and nothing is worked out |
| A document is replaced while a fork is at work | `propose_settlement` is refused until the new version is read |
| A finding names a document that the session doesn't know | Nothing of that call is saved, and Claude gets the reason |
| A session goes on twice, for example two times on Wednesday | The second one gets a name of its own, `cl-313-fresh-2`. No session is replaced by another |

One gap stays: code believes Claude's list of the documents a finding rests on. When Claude leaves one out, a change in it
doesn't touch that finding.

The old versions run with scripted replies only. The scripted Claude takes over the days of an earlier settlement on purpose;
how often a real model does that is not measured here. A `--live` run works through the four days with real Claude, about 14 calls.

**Remember:** first ask what has changed. Nothing: resume. A little: resume and name it. Most of it: start fresh from a summary. Two ways to compare: fork.
