# signup · The club's import, where the function is used

| File | Exam page | What it does |
| --- | --- | --- |
| `import_forms.py` | C2.4 | Runs the function over the forms and sorts them: clean, ask again, wrong |
| `forms.json` | | 8 sign-up forms as people typed them. All names are made up |

Nobody has written down a result for these 8 forms. So the check asks what must be true of any result:

| Must be true | Found in the run without examples |
| --- | --- |
| There is a record | 4 forms with a date that doesn't exist or is written another way stop the function |
| An address looks like an address | `lena.fischer@example` is saved as a good one |
| The date is a real day, made of the numbers that were typed | nothing here; a test shows `31/02/2010` becoming `2010-02-31` |
| A name is the name that was typed | nothing here; a test shows it |
| A value that is gone has an error of its own | nothing here; a test shows it |

It can't find everything. A function that refuses a good date gives an error too, and the form lands in "ask again". And
an address that looks right may not exist: only a mail with a link proves that.

**Remember:** cases hold what somebody thought of. A surprise in real input becomes the next case.
