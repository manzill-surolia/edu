# subagents · One subagent at work

| File | Exam page | What it does |
| --- | --- | --- |
| `search.py` | C3.3 | The search tool: it names each failure, keeps what has arrived, and builds the structured error |
| `runner.py` | C3.3 | Runs one subagent in a conversation of its own, and writes the error into its hand-over |

| What happened | `error_type` | `is_retryable` |
| --- | --- | --- |
| No complete answer in 30 seconds, twice | `timeout` | true: fewer years may get through |
| The source refused the key | `access_denied` | false |
| The source has no such file | `not_found` | false |
| The connection failed in another way, or Claude refused to answer | `service_unavailable` | true |
| The subagent reached its token limit or its round limit | `resource_exhausted` | true |
| The call was wrong, or there was no search at all | `invalid_input` | false for the same call. true for a new subagent |
| The source answered, and there is no document | no error: `isError` is false | |

```
sources.py -> search.py --failed----> error: type, query, what arrived, what is missing, what else to try
                  |                                      |
                  +------answered---> documents or []    |
                                          |              |
                                          v              v
                        Claude writes findings  +  code adds the error  =  the hand-over
```

The search makes a second try itself before it reports a timeout, and goes on from the year where the first one stopped. Most
short failures end there, and the coordinator never hears of them.

What Claude writes counts only when documents are behind it. A subagent that failed and says "there are no rules" hands over
the error, without that sentence.

**Remember:** the error is built where the failure happens, by code. Claude can't forget it and can't hide it.
