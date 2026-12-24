# planning · Task 3.4: plan mode or direct execution

| File | Exam page | What it does |
| --- | --- | --- |
| `start_a_ticket.py` | D3.4 | The program. Four tickets: a look at the code decides how each one starts, and then Claude works on it |
| `look.py` | D3.4 | Counts in the code: which files a ticket touches, which values they share, which functions have no test |
| `plan_mode.py` | D3.4 | A conversation in plan mode: edits are refused until a yes, and the Explore subagent can do the reading |
| `moment-to-date-fns.md` | D3.4 | An approved plan in git. Each of its three steps is one later session |

The tickets are in `backend/store.py`. What Tomas types, and the scripted Claude, are in `demo/monday.py`.

```
a ticket -> look.py counts -> a sign? -- no  -> edit now -> the test
                                      -- yes -> plan mode: look, show a plan <-+
                                                compare it with the code ------+ "No, keep planning"
                                                "Yes" -> edit now, and the plan is the measure
```

## Which signs?

One sign is enough. The number of files alone would be a bad judge: QB-252 needs its plan because of what six small files share.

| Sign | Ticket | Start |
| --- | --- | --- |
| The files depend on each other, it went wrong before, there are three ways | QB-252, the checks of the payment | plan mode |
| Many files, and several kinds of use | QB-253, from moment to date-fns. The exam's story has 45 files and more, this shop has 6 | plan mode |
| Nobody knows what is in there, and there is a lot to read | QB-254, tests for the old sign-in | plan mode, with the Explore subagent |
| No sign: one function, and the error names it | QB-251, the delivery day | edit now |

A plan is work too: somebody has to read it. For QB-251 it would be longer than the change.

## What a quick edit breaks

`card.ts` is fine when you read it alone. But two files next to it still read values that it no longer writes. The shop's own tests (`npm test`) ran
once with each version while this page was written:

| Version of the shop | Type check | Tests |
| --- | --- | --- |
| As it is in `src/` | no error | 19 of 19 pass |
| QB-252, only `card.ts` changed | no error | 17 of 19 pass. A customer with a good card can't pay |
| QB-252 after the plan | no error | 26 of 26 pass, seven of them new |
| QB-251 | no error | 20 of 20 pass, one of them new |
| QB-253 after step 1, and after all three steps | no error | 19 of 19 pass |
| QB-253, step 1 with moment's letters `D MMMM YYYY` | no error | 16 of 19 pass. The pages crash |

That was with Node.js 22.24, moment 2.31, date-fns 4.4 and `@date-fns/tz` 1.5. For the time zone, `date-fns-tz` 3.2 worked too.

## Do it in the real Claude Code

| Ticket | You type |
| --- | --- |
| QB-251 | `claude --permission-mode acceptEdits "QB-251: ..."` |
| QB-252 | `claude --permission-mode plan "QB-252: ..."` |
| QB-253, a step | `claude --permission-mode acceptEdits "Do step 1 of @planning/moment-to-date-fns.md"` |
| QB-254 | `claude --permission-mode plan "QB-254: ... Let the Explore subagent do the reading."` |

- In a running session, `Shift+Tab` goes through the modes, and the status bar says `plan mode on`. There is an exception: in fullscreen and
  a wide terminal, `/plan` can open a sidebar. Then `Shift+Tab` skips plan mode, and Claude may edit while it plans. Start with
  `--permission-mode plan`, as in the table, and you get plan mode in every terminal.
- When the plan is ready, Claude Code asks you. A yes ends plan mode, and Claude starts to edit in the same conversation.
  **No, keep planning** takes your correction. `Ctrl+G` opens the plan in your editor.
- Claude Code writes plans to `~/.claude/plans`. The setting `plansDirectory` names another folder. A plan that the team needs later
  belongs in git, as here.
- More: [plan mode](https://code.claude.com/docs/en/permission-modes#analyze-before-you-edit-with-plan-mode).

## Three limits

- Plan mode refuses the tools Edit and Write. It is no sandbox: a shell command that your settings allow runs, and can change a file. What must
  never happen needs a `deny` rule.
- Plan mode doesn't make a big search smaller. What Claude reads itself stays in the conversation.
- The code here sees whether a plan names every file. Whether the way is a good one, a person decides.

**Remember:** ask what a wrong start costs. If it is more than one file to redo, or if somebody still has to choose, plan first.
