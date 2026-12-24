# extraction · One paper in, one record out

| File | What it does |
| --- | --- |
| `extract.py` | Builds the request, reads the record from the tool call |
| `verify.py` | Gaps must be null, and every value must be in the text. `validation/rules.py` uses it too |
| `few_shot.py` | Puts two worked examples in the prompt, and compares with and without them. The batch (`batch/`) sends this prompt |
| `scoring.py` | Compares a record with its label, field by field (`review/accuracy.py` uses it too) |

```
document -> request (tool_choice auto, strict) -> read stop_reason
              "tool_use"     -> the tool's arguments are the record
              anything else  -> no record, never a half one
```

**Remember:** test few-shot examples on papers that are not in the prompt, and compare with a run without them.
