# Case study 4: Iterative Refinement with Test-Driven Iteration

A swim club wants one Python function that cleans its sign-up forms: dates, spaces, email addresses. Asked in one sentence, Claude gets something right and something wrong, and "please fix it" moves the mistake to another place. This project shows that run, and then the same request with three examples of input and output. After that, every version runs against the cases, and a failing case goes back to Claude as it is: input, expected result, actual result.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies2/4-example-driven` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API). The scripted run doesn't need it.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m refine.loop`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m refine.loop --live`. **This run executes code that Claude wrote a moment ago, on your computer.** So the program prints each version and asks you first: read it, then type `y`. There are at most 6 versions. The function that passes is saved as `out/transform_user_data.py`. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to work in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then follow "Do it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
4-example-driven/
├── .claude/
│   └── settings.json            Claude Code: checks run without a question
├── checks/                      is this version right?
│   ├── run_code.py              runs a version on every case, says what differs
│   ├── requirements.py          a soft look, for the run without examples
│   └── README.md
├── demo/                        scripted Claude, and what it writes
│   ├── versions/                4 files: the four versions of the function
│   ├── signup_session.py        the replies of both runs
│   └── README.md
├── examples/
│   ├── cases.json               4 cases: 3 go into the request, 1 is held back
│   └── README.md
├── refine/                      the conversation with Claude
│   ├── loop.py                  the program: ask, run, send back
│   ├── messages.py              the examples, the failing case
│   └── README.md
├── signup/                      the club's import, where the function is used
│   ├── import_forms.py          runs it on the club's forms
│   ├── forms.json               8 sign-up forms as people typed them
│   └── README.md
├── tests/
│   ├── test_run_code.py         13 tests: exact results, tricks
│   ├── test_loop.py             9 tests: what goes back, and the end
│   ├── test_import_forms.py     5 tests: a form that the cases miss
│   └── README.md
├── .env.example                 copy to .env, paste your key (for --live)
├── .gitignore                   keeps .env and out/ out of git
├── CLAUDE.md                    the cases decide, and Claude doesn't change them
├── claude_env.py                scripted replies or real Claude (--live)
├── explain.py                   prints the # lines above each step
├── READING_PYTHON.md            how to read the Python here
├── requirements.txt             the one package for --live
└── README.md                    this file
```

## How it works

```
before:  the sentence -> version 1: spaces wrong -> "please fix it" -> version 2: addresses wrong

after:   the sentence + 3 examples --> Claude writes a version <---------------+
                                           |                                   |
                                           v                                   |
                              checks/run_code.py: all 4 cases                  |
                                 |-- one fails --> input, expected, actual, mismatch
                                 |-- all pass  --> signup/import_forms.py: the club's 8 forms
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| The problem: a sentence, then "please fix it" | `without_examples()` in `refine/loop.py` | 1 |
| 1. Define the expected behaviour with examples | `examples/cases.json`, sent by `with_examples()` in `refine/messages.py` | 2 |
| 2. Claude writes the function from the examples | `with_cases()` in `refine/loop.py`; what comes back is `demo/versions/examples_1.py` | 3 |
| 3. Test against the examples and share the failures | `run_cases()` in `checks/run_code.py`, then `failing_cases()` in `refine/messages.py` | 4, 5 |
| The fourth test case, which fails | Case 4 in `examples/cases.json`. The repair is `demo/versions/examples_2.py` | 6 |
| Keep a case for later runs | Every case in `examples/cases.json` runs for every version | 7 |

**Remember:** show what should come out, then let the cases decide. When one fails, send the case and not your opinion of it.

## What an example settles

The sentence says "validate email addresses". It doesn't say what happens to a bad one, so each version picks its own way:

| Version | `invalid.email@` becomes |
| --- | --- |
| `demo/versions/sentence_1.py` | an exception, so this form gives no record |
| `demo/versions/sentence_2.py` | a good address: `email_valid` is `True` |
| Example 2 in the request | no email, and `errors` says "Invalid email format" |

The club's import reads the field `errors`. No wording of "validate" says that. One example does.

## Which message, and when

| Situation | What to send |
| --- | --- |
| A description can be read in more than one way | Two or three examples, each one settling something else |
| One case fails | Its input, the expected result, the actual result, and where they differ |
| Several mistakes in one function | All failing cases in one message, because one repair can break another |
| Mistakes that have nothing to do with each other | One after the other is fine |
| Two corrections didn't help | A new conversation (`/clear` in Claude Code) with a better first message ([best practices](https://code.claude.com/docs/en/best-practices)) |

## Do it in Claude Code

In Claude Code the loop needs no program of yours. Claude writes the file, runs the check and reads the result itself.
Start `claude` in this folder and type:

```text
Write transform_user_data(data) in signup/transform.py. The results it must give are in
@examples/cases.json. After every change run python -m checks.run_code signup/transform.py
and keep going until all cases pass. Show me the last output.
```

1. Claude sees all four cases in the file, so none is held back. Keep one for yourself, for example `31/02/2023`, and try it afterwards.
2. If it comes out wrong, send the case: "For 31/02/2023 I expect dateOfBirth null and the error Invalid date: 31/02/2023. I get 2023-02-31." Then add it to `examples/cases.json` yourself.
3. `CLAUDE.md` says that the cases decide. `.claude/settings.json` lets Claude run the checks without asking and denies its file tools an edit of `examples/cases.json`, so it can't get a pass by changing the test. A shell command could still change the file: look at your diff.

## Where this project differs from the case study

- The case study's function is JavaScript. This one is Python, so that the page can run it. The case study's own function has the same fault: run in Node.js, it passes the three examples and turns `31/13/2023` into `2023-13-31`. There the reason is JavaScript's `Date`, which moves month 13 into the next year. The Python version looks at the day only.
- The case study writes the fourth case as `["Invalid date..."]`. A check needs the whole text, so it is `Invalid date: 31/13/2023` here, as in the third example.
- The case study's function says nothing about a date that is written another way: with `1979-08-30` the field is just gone. Here that is an error like any other, and `signup/import_forms.py` looks for values that disappear.
- The last step, the club's 8 forms, isn't in the case study. All four cases can pass while `31/02/2010` still becomes `2010-02-31`; a test shows it.

## What the run proves

- It proves what the code does: what is in each message, which case fails, and that the loop stops on the cases and not on a sentence.
- The four versions are written by hand, after the case study's story. With `--live`, Claude may get everything right from the sentence alone, or from the examples at once. What an address check or an error looks like without examples is still its own choice.
- Four cases and eight forms are not a proof that the function is right. They are what you know so far.
