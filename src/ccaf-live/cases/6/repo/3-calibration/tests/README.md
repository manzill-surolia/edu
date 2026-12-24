# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_calibration.py` | C6.3 | Fourteen tests of the measuring: every type is in the sample, null is right only when there is no value, a claim is as sure as its weakest field, and too few labelled claims give no threshold |
| `test_extraction.py` | C6.3 | Ten tests of the prompt, the call and the ways: no labelled claim is an example, all labelled claims are sent again, and a null, a flag or a broken confidence always leads to a person |

```bash
python -m unittest
```

**Remember:** the replies in these tests are scripted, so the tests hold the code, not Claude.
