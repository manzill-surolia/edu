# claims · One morning's inbox

| File | What it holds |
| --- | --- |
| `inbox.json` | The nine claims in the order they came in: the id, the group and the document |
| `inbox/` | The documents: eight texts and one scan. All of them are invented |
| `labels.json` | The record a person made of each claim |
| `reader.py` | Reads the inbox and the labels |

| Claim | Group | What is special about it |
| --- | --- | --- |
| `CLM-4201` to `CLM-4203` | same-day | A reviewer waits: a leaking roof, medicine that is needed today, a car that can't be used |
| `CLM-4101`, `CLM-4102` | backlog | Nothing |
| `CLM-4103` | backlog | A long file. The date is on its first page, the amount on its last |
| `CLM-4104` | backlog | A scan in TIFF. Claude reads JPEG, PNG, GIF and WebP |
| `CLM-4105` | backlog | Its request expires in the scripted run |
| `CLM-4106` | backlog | In the scripted run its first answer is only text |

`inbox/CLM-4104.tiff.b64` is the image as base64 text, the form in which the API takes an image. The fix for it is outside this
project: set the scanner to PNG, or convert the file.

**Remember:** `group` says who waits for a claim. It comes from the office, not from Claude.
