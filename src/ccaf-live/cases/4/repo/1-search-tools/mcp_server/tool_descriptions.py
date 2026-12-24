"""
The three tool definitions Claude reads: BEFORE and AFTER.

BEFORE has one line per tool; AFTER describes each in full.
  - Same names, same inputs, same code behind them.
  - Only the descriptions differ.
  - mcp_server/server.py offers AFTER to Claude Code.
  - agent/explore.py compares the two.
"""

from __future__ import annotations

DEFINED, TEXT, USED = "search_codebase", "grep_files", "find_references"
FIELD = {DEFINED: "query", TEXT: "pattern", USED: "symbol"}  # the one input of each tool


def definitions(words: dict[str, str]) -> list[dict]:
    """The list for the `tools` parameter: one definition per tool, with these descriptions."""
    return [{"name": name, "description": text,
             "input_schema": {"type": "object", "properties": {FIELD[name]: {"type": "string"}},
                              "required": [FIELD[name]], "additionalProperties": False}}
            for name, text in words.items()]


# Step 1: Start from the minimal tool descriptions, one line per tool, as production had them.
#
#   Claude chooses a tool by reading its description, the way you choose a drawer by its label. Here each label is one short line, so when an engineer asks "Find all places where the UserService class is used", all three sound right: UserService is a symbol, each use of it is a reference, and its letters are a text pattern. No line says what comes back, or when another tool is the better one, so Claude may well reach for grep_files.
#
#   Good practice: Write each tool description so it alone tells Claude when to pick that tool, because Claude chooses a tool by reading its name and description.
#   Bad practice: One-line descriptions like these (BEFORE) let all three tools fit one question, so Claude may pick a text search for a question about uses.
#
#   We keep these three lines exactly as they were, so the run can show the problem before the fix: definitions(words) turns them into the tool definitions called BEFORE.
BEFORE = definitions({
    # search_codebase: "Searches for symbols" also seems to fit a question about uses, since UserService is a symbol.
    DEFINED: "Searches for symbols in the codebase",
    # grep_files: nothing warns that a text search also returns comments, quoted text and longer names.
    TEXT: "Greps for text patterns in files",
    # find_references: the right tool for uses, but its line never says it is the one to pick for them.
    USED: "Finds references to a symbol",
})

# Step 3: Write detailed tool descriptions that clearly differentiate each tool's purpose, expected inputs and outputs.
#
#   A good description is a full label: what the tool is for, what to put in, what comes back, a few example questions, and its limits. Above all it says when not to use it and which of the other two tools is right instead, so a question about where UserService is used fits one tool only: find_references.
#
#   Good practice: Give each tool its purpose, input, output, examples and limits, and say when to use another tool instead, so only one tool fits each question.
#   Bad practice: Descriptions that never say when another tool is better leave the tools overlapping, and Claude has to guess between them.
#
#   The names, the inputs and the code behind the tools stay the same, and only the words change: definitions(words) builds AFTER from the three new descriptions, each with PURPOSE, INPUT, OUTPUT, EXAMPLES, BOUNDARIES and "DO NOT use it for".
AFTER = definitions({
    # search_codebase is for where a name is DEFINED; its "DO NOT use it for" sends uses to find_references.
    DEFINED: """Use it to find where a name is DEFINED.
PURPOSE: locate the class, function, method, constant or module that has this name.
INPUT: query, the exact name, for example "PaymentClient" or "MAX_RETRIES". Upper and lower case count.
OUTPUT: file, line and kind of each definition. Usually one, however often the name is used.
EXAMPLES:
- "Where is the PaymentClient class?" -> search_codebase(query="PaymentClient")
- "Which file has the function parse_date?" -> search_codebase(query="parse_date")
BOUNDARIES: definitions only. It does not list the places that import or call the name.
DO NOT use it for:
- who imports, calls or uses a name (use find_references)
- words in comments, messages or settings files (use grep_files)""",
    # grep_files is for TEXT anywhere; its BOUNDARIES warn that it knows letters, not code, so it matches comments too.
    TEXT: """Use it to find TEXT in any file.
PURPOSE: find a piece of text wherever it stands: comments, messages, settings files, code.
INPUT: pattern, a Python regular expression, for example "FIXME" or "retries\\s*=". Write \\. for a real dot. Upper
and lower case count, unless the pattern starts with (?i).
OUTPUT: file, line number and the line itself for every matching line, 50 at most, and the total.
EXAMPLES:
- "Which file prints 'card declined'?" -> grep_files(pattern="card declined")
- "What did people mark FIXME?" -> grep_files(pattern="FIXME")
BOUNDARIES: it knows letters, not code. "Client" also matches PaymentClient, and every comment or
message with that word in it.
DO NOT use it for:
- who uses a class, function, constant or module (use find_references)
- where one is defined (use search_codebase)""",
    # find_references is for where a name is USED in Python code, and it promises real uses only, never comments.
    USED: """Use it to find where a name is USED in Python code.
PURPOSE: list every place that imports, calls, extends or otherwise uses a class, function, constant or module.
INPUT: symbol, the exact name, for example "PaymentClient". Upper and lower case count.
OUTPUT: file, line, how it is used (import, call, base class, type hint, other use) and the line itself.
EXAMPLES:
- "Who uses PaymentClient?" -> find_references(symbol="PaymentClient")
- "Which files import the dates module?" -> find_references(symbol="dates")
- "What breaks if I rename parse_date?" -> find_references(symbol="parse_date")
BOUNDARIES: real uses only, never comments or names in quotes. It follows imports, also "import X as Y". It does
not know which class an object has, so it can't list the calls of a method.
DO NOT use it for:
- where the name is defined (use search_codebase)
- comments, messages, settings files, calls of a method (use grep_files)""",
})
