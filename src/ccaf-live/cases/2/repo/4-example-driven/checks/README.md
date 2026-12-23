# checks · Is this version right?

| File | Exam page | What it does |
| --- | --- | --- |
| `run_code.py` | C2.4 | Runs a version on every case and says exactly what differs. Also a command for any file: `python -m checks.run_code FILE` |
| `requirements.py` | C2.4 | The soft look for the run without examples: dates, spaces and addresses, one by one |

| A result that looks right | What `run_code.py` does |
| --- | --- |
| The function knows the three examples and not the rule | Case 4 was held back, so it fails there |
| `1` for `True`, a tuple for a list, an object that equals everything | Types are compared too |
| Errors of the last form come along with the next one | All cases run one after the other in the same function |
| The function changes its input | It gets a copy |
| The code doesn't load, or has another name for the function | Every case fails, and the reason goes back to Claude |

## Running code that a model wrote

The scripted versions are this project's own files. With `--live` the code is new, so the program prints it and asks
you before it runs. Code that imports something other than five harmless modules is refused before that. This is **not a
sandbox**: it stops accidents, not somebody who wants to get out, and an endless loop runs until you press Ctrl+C. To
run code that nobody has read, use a container.

**Remember:** "it looks right" is an opinion. A case has one answer.
