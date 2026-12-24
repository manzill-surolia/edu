# review · Who looks at which claim

| File | Exam page | What it does |
| --- | --- | --- |
| `routing.py` | C6.3 | Sends a claim on alone, to a routine review, or to a detailed one, and says why |

| Way | When |
| --- | --- |
| detailed review | A field is null, the weakest field is under 0.80, or the claim type is unknown |
| routine review | The weakest field is under the threshold of this claim type, the type has no threshold, or Claude set a flag |
| automatic | None of these |

The reason names the field, for example `vehicleModel 0.93, needs 0.94`. So the reviewer knows where to look first.

**Remember:** "automatic" is what is left when there is no doubt. It is never the default.
