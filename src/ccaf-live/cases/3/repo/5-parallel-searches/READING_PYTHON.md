# How to read the Python here

The code of these projects is real Python, and each line has a comment above it that says what it does. Some lines
use Python's shortcuts. This page explains each one once, with a real line from these projects and what it says in
plain words. Read it before the code, or come back when a comment names a shortcut in brackets.

## How to read a comment with a breakdown

```python
# across(): one call that compares the documents with each other.
#   def across(...)      makes a function with this name
#   self                 the FileReview object it works on
#   linked: LinkedFacts  input: each subject -> the facts about it
#   -> None              returns nothing: it adds to self.points
def across(self, linked: LinkedFacts) -> None:
```

Above a function, or a line that uses a shortcut, the comment takes the code apart. Its first line says what the code does.
Each line under it has a piece of the code on the left and what that piece is on the right. `...` stands for something
left out.

## Functions, parameters and return

```python
def claims_in(text: str) -> list[str]:
```

We define a function called `claims_in`. `text` is its parameter: the name the value has inside the function. When
the program calls `claims_in("CL-301 and CL-302")`, the text in brackets is the argument: the value that goes in.
`return` hands a value back to whoever called the function, and the function stops there.

## Type hints: `: str` and `-> list[str]`

In the line above, `text: str` says the parameter should be a text (a string), and `-> list[str]` says the function
gives back a list of texts. Python doesn't check them when it runs; they tell the reader, and tools, what to expect.

## Names for types: `LinkedFacts = dict[str, Facts]`

```python
Fact = dict
Facts = list[Fact]
LinkedFacts = dict[str, Facts]
```

A type can hold another type: `dict[str, list[dict]]` is a dict that leads from a text to a list of dicts. To make that
easy to read, we name it in small steps at the top of the file. A `Fact` is a dict, `Facts` is a list of them, and
`LinkedFacts` leads from a subject to its facts. The program does exactly the same with or without the names.

## List, dict and set

```python
results = []                                  # a list: items in order, [1, 2, 3]
reports = {"QB-261": {"seen": "...", "rule": "..."}}   # a dict: a key leads to a value
tools = {"read_claim", "lookup_policy"}       # a set: each item once, no order
```

`results.append(x)` adds `x` at the end of a list. `reports["QB-261"]` reads the value of a key, and
`reports.get("QB-999", {})` does the same but gives `{}` when the key isn't there, instead of stopping with an error.

## `for`

```python
for message in messages:
    work.send(message)
```

We go through `messages` one item at a time; each time, `message` is the next item, and the indented lines run for it.

## Comprehensions: a short for loop in brackets

```python
wrong = [result for result in results if not result.right]
```

This is a `for` loop written inside the brackets. Read it as: go through every `result` in `results`, keep it if it is
not right, and put what is kept in a new list. The long way says the same:

```python
wrong = []
for result in results:
    if not result.right:
        wrong.append(result)
```

With `{ }` instead of `[ ]` it makes a set, or a dict when it has `key: value`:
`{bug: rule for bug, rule in rules.items()}`.

## f-strings and `!r`

```python
raise ValueError(f"the query {query!r} has no words")
```

A text that starts with `f` fills in what is between `{ }`: here the value of `query`. `!r` writes the value the way
Python would write it in code, so a text keeps its quote marks: `the query 'lamp' has no words`.

## `"\n".join(...)`

```python
text = "\n".join(lines)
```

`join` puts the items of a list together into one text, with the text before the dot between them. `"\n"` is a line
break, so each item gets its own line; `", ".join(names)` makes `a, b, c`.

## `*` and `**`

```python
return "\n".join([f"{len(wrong)} of {len(results)} cases fail:", *blocks, "Repair the rule behind them."])
```

`*blocks` lays the items of the list `blocks` out one by one inside the new list, so the result is one flat list, not a
list inside a list. `**` does the same for a dict when calling a function: `build_options(desk, session, **how)` passes
each key of `how` as a named argument (`model="..."`, `max_turns=5`). In a `def`, `**how` collects such named arguments
into a dict.

## `a | b` on dicts and sets

```python
failed[call] = data | {"attempts": failed.get(call, {}).get("attempts", 0) + 1}
```

`|` merges two dicts into a new one; where both have the same key, the right one wins. On two sets, `|` keeps every
item of both.

## `if … else` in one line

```python
why = f"\nThey belong together: {', '.join(shared)}." if len(bugs) > 1 else ""
```

The value before `if` is used when the condition is true, the value after `else` when it is false.

## `'s' * (n > 1)`

```python
return f"{name}: {found} place{'s' * (found > 1)} changed"
```

`found > 1` is `True` or `False`, and Python counts those as 1 and 0. A text times 1 is the text, times 0 is empty,
so the `s` is added only when there is more than one: `1 place changed`, `2 places changed`.

## `with`

```python
with ThreadPoolExecutor(max_workers=len(calls)) as pool:
```

`with` opens something that has to be closed again (a file, a pool of workers, a lock) and closes it by itself when
the indented lines are done, even when one of them fails.

## `async` and `await`

```python
async def ask(desk: LongClaim, session: Session, message: str, **how) -> tuple[str, str]:
    ...
first, _ = await ask(desk, monday, START)
```

An `async def` function can wait for something slow, such as an answer over the network, without stopping the whole
program. `await` is where it waits: the line goes on once the answer is there. `first, _ = ...` takes the two values
that come back; `_` is a name for a value we don't need.

## Classes and `self`

```python
class Exploration:
    def __init__(self, client, code: CodeFolder, folder: Path, log=quiet):
        self.client, self.log = client, log
```

A class is a plan for objects that keep their own data together with the functions that work on it (its methods).
`__init__` runs when an object is made, `Exploration(client, code, folder)`. `log=quiet` gives the parameter a
value to use when the caller leaves it out. Inside a method, `self` is the object itself, so
`self.client` is that object's client. `@dataclass` above a class writes `__init__` for you from the fields listed.

## `try` and `except`

```python
try:
    tree = ast.parse(code)
except SyntaxError as problem:
    return f"it is not Python: {problem}"
```

We try the indented lines; if one of them raises the error named after `except`, Python jumps there instead of
stopping the program, and `problem` holds the error.
