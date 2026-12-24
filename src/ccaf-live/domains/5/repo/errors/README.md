# errors · Task 5.3: errors that go up with the results

| File | Exam page | What it does |
| --- | --- | --- |
| `market_report.py` | D5.3 | The program. `MarketReport` is the coordinator: it starts subagents, reads what comes back, and starts them again where that helps |
| `error_form.py` | D5.3 | The one form of every error, a reader for each source, and `CATEGORIES`: what each category means |
| `subagents.py` | D5.3 | The three subagents. `Sources` repeats a call when that can help, and writes everything down |
| `coverage.py` | D5.3 | `Area`: what one area of the question rests on, and what is missing. `write_report()` puts the gaps into the report |
| `old_report.py` | D5.3 | The report as it was: "search failed" for every error, then an empty list |

The tools are in `tools/market_tools.py`, the sources in `backend/market.py`.

```
coordinator (Claude) ---- start_subagent ----> subagent (Claude)
     ^                                             |    ^
     |                                      a call |    | data, or an error
     |                                             v    |
     |                                           Sources <----> a source
     |                                             |
     |                      after_tool(): one form for every error
     |                      transient: the same call again, 3x at most
     |                                             |
     |                                             v
     +---- findings, answers, errors, repairs --- Area
                                                   |
                                                   v
                        write_report(): Claude's text, and code adds every gap
```

## An answer, or no answer

The status comes from the calls. What a subagent writes about them doesn't change it.

| Status | What it means | In this run |
| --- | --- | --- |
| `answered` | Every call has an answer, and at least one found something | Savings |
| `nothing found` | Every call has an answer, and there is nothing. This is a result | A bonus for new customers |
| `partial` | Some calls have an answer, and at least one doesn't | Loans, without chapter 4 |
| `failed` | No call has an answer, or nobody made one | Credit unions |

The old report has only "there are no such offers" for the last three. For the bonus this is even true, but only by chance.

## What an error says, and what happens next

| Field | Why the coordinator needs it |
| --- | --- |
| `category`, `is_retryable` | What kind of trouble it is, and whether the very same call can work later |
| `attempted`, `attempts` | Which source was asked for what, and how often. A plan B needs both |
| `raw_error` | The source's own words, for details and for the person who gets the note |
| `partial_results` | The calls that did get an answer. Their content is in `findings` |
| `alternatives` | What can be done instead. For a long study it lists the chapters |

| Category | Example here | Who solves it |
| --- | --- | --- |
| `transient` | HTTP 503, or no answer within 30 seconds | Code: the same call after 1 and 2 seconds, or as long as the source says. After three tries it is a gap. The sources here are pretend, so a run doesn't really wait |
| `validation` | An operator that the portal doesn't know | The subagent: it corrects the input |
| `context_exceeded` | A study of 245,000 tokens, with room for 200,000 | The coordinator: it picks the chapters |
| `permission` | Our key may not read this table | A person. Code writes the note at once |
| `unknown` | A page about maintenance instead of data | A person. It never counts as "nothing found" |
| `broken_off` | A subagent whose answer was cut off | The coordinator: it starts a new one |

An error that was solved on the way is not a gap, but it stays in `repaired`. If the portal needs a second try every day,
somebody should know.

## In code, and only in the prompt

| In code | Only in the system prompt |
| --- | --- |
| Which errors are repeated, how often, and that nobody asks again after that | That the subagent corrects its input in a sensible way |
| The note for a person | That the coordinator picks the chapters that the question needs |
| The status and the gaps in the report, for every area of the question | That the text above a gap says what it rests on |
| Text from Claude only where a source has found something | That the text says nothing that isn't in the findings |

Code can't know whether a corrected query still asks the same thing. So the report shows the query that was answered. Which claim
comes from which source is Task 5.6.

The scripted Claude does what the prompts ask for, apart from one wrong query. How often a real model does is not
measured here. A `--live` run has only the part after the fix, about 15 calls. The sources and their trouble stay pretend, and
nothing really waits: with real sources, pass `wait=time.sleep`. The subagents run one after the other here.

## Where this differs from the library page

- The page finds the category by words in the error's text, such as "invalid" or "403". A text can change, and "auth" is also in
  "author". Here each source has its own reader, which looks at the code of the error.
- The page's coordinator is a function with an `if` for each category. Here Claude coordinates, with the same list in its prompt. Code
  does only what leaves nothing to decide: the second try, the note, the limits.
- 200,000 tokens is the page's limit. Most Claude models now hold 1 million tokens. A longer text meets the limit of every model:
  the API answers with an error 400, "prompt is too long". So look at the size first. Everything that a subagent has read so far
  counts too.
- In the Claude Agent SDK `after_tool()` is a `PostToolUse` hook that returns `updatedToolOutput`. This event comes after a call that
  worked, and for the SDK a source that sends its error as normal data has worked. When the tool itself fails, or an MCP tool
  returns `isError: true`, the event is `PostToolUseFailure`. That hook can only add a text to the error (`additionalContext`). If
  you write the tool yourself, let it return the form.
- The page writes the policy into `.claude/rules/` and registers the servers in `.mcp.json`. Rules guide Claude Code, they don't change
  a tool's result. This team calls the Messages API, which reads neither file, so the policy is `CATEGORIES`.

**Remember:** "no answer" and "nothing there" are two different facts. Keep them apart from the first call to the last line of the report.
