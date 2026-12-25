# Sample code

The sample files of the course guide's lectures. The CCAF build copies the samples of each lecture that
`src/ccaf/content/course-map.json` uses into its domain project's `course/` folder.

## Adding a sample

Put the file in the folder for its module. Start the file name with the lecture ref:

```
samples/<module>/<ref>.<ext>
samples/<module>/<ref>-<name>.<ext>
```

| Lecture | Example files |
|---|---|
| 0.01 (Intro) | `samples/Intro/0.01.py` |
| 1A.01 | `samples/1A/1A.01.py` |
| 2B.03 | `samples/2B/2B.03-server.py`, `samples/2B/2B.03-client.ts` |
| PX.01 | `samples/PX/PX.01.md` |

Then rebuild from the repo root:

```bash
python build.py --strict
```

- **Matching:** the build matches files by name only, so the folder just keeps things tidy. Refs are case-insensitive (`1a.01.py` works).
- **More than one file:** a lecture can have several files. The plain `<ref>.<ext>` file comes first, then the `<ref>-<name>` files in name order.
- **Skipped:** a file that doesn't start with a lecture ref is not used.

## Header: problem, solution and flow

The lecture's first file (`<ref>.<ext>` or `<ref>-1-…`) opens with a header comment that says what problem the lecture solves and how the code solves it.

```python
"""1A.01 · Agents, Workflows, and Chatbots — What's Actually Different

Problem: A customer asks where order A-1001 is and when it will ship. A chatbot
makes one call with no tools, so it can't see the order and can only guess.

Solution: Handle the same question three ways. A workflow runs steps that code
fixed in advance. An agent picks tools in a loop until the goal is met.

Flow:
  Chatbot:  question -> one model call -> guessed reply
  Workflow: parse order id -> look up order -> check stock -> model writes reply
  Agent:    read goal + results -> pick a tool -> code runs it ↺

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""
```

- **Labels:** `Problem:`, `Solution:`, `Flow:` and `Run:` start a line. Each one is a single paragraph: it ends at a blank line or at the next label.
- **Flow:** one lane per line, with steps joined by `->`. An optional `Label:` prefix (up to 24 characters) names the lane, so don't put a colon in a lane's first step. A trailing `↺` loops the last step back to the lane's first. Use at most 4 lanes and 6 steps per lane, with short steps.
- **Step comments:** steps are numbered 1…N across lanes in reading order. Mark where each step happens in the code with `# Step n: …` (`<!-- Step n: … -->` in Markdown).
- **Explanatory comments:** comment every section and block, and never leave more than 3 lines of code in a row without a comment.
  - Imports, constants and data blocks each get a line saying what they are for.
  - Each function gets a line above it saying what it does and why.
  - Inside a long dict, schema or API call, short trailing comments explain the key fields.
  - Comments explain what the code does and why; they don't repeat the code.
  - Adding comments must never change the code: `ast.dump()` of the file should be identical before and after.
- **Where the header goes:**
  - Python: the module docstring.
  - Markdown: the leading `<!-- … -->` comment, or `# ` comment lines inside the frontmatter when the file must start with `---`.
  - YAML: the leading `#` lines.
  - JSON has no comments, so put the header in another file of the lecture.
