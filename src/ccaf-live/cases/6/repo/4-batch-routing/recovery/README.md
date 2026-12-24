# recovery · A request gave no record. What now?

| File | Exam page | What it does |
| --- | --- | --- |
| `next_step.py` | C6.4 | Reads one result: a record, or the cause. The cause decides what is sent instead |
| `parts.py` | C6.4 | Cuts a long document between paragraphs, and joins the records of its parts |

| What came back | What it means | What is sent instead |
| --- | --- | --- |
| `errored`, `invalid_request_error`, long document | Most likely too long for one request | One request for each part |
| `errored`, `invalid_request_error`, short document or scan | The request itself is wrong | Nothing. A person looks into it |
| `errored` with a server error, or `expired` | Nothing was wrong with it | The same request |
| `succeeded`, but only text | Claude answered without a record | The request with a firmer instruction |
| `succeeded`, `max_tokens` | The answer was cut off | The request with more room, once |
| `succeeded`, `refusal` | Claude declined | Nothing. A person takes the claim |
| `canceled` | Somebody stopped the batch | Nothing. A person decides |

The API has no error type of its own for "prompt is too long", and the words of a message can change. So `next_step.py` asks a
question that code can answer: is this document long enough to be cut?

```
CLM-4103, 6,482 characters
   |-- CLM-4103-part1   policy number, date and type of loss --+
   |-- CLM-4103-part2   none of the four values ---------------+--> one record for CLM-4103
   |-- CLM-4103-part3   the amount ----------------------------+
```

If one part gives no record, or two parts disagree, a person gets the whole claim.

**Remember:** first ask why it failed. Only then decide whether the same request, another request or a person can help.
