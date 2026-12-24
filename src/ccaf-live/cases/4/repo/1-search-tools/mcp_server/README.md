# mcp_server · The three search tools

| File | Exam page | What it does |
| --- | --- | --- |
| `tool_descriptions.py` | C4.1 | The definitions Claude reads: `BEFORE` (one line) and `AFTER` (in full), with the same names and inputs |
| `search_tools.py` | C4.1 | Runs a call (`call_tool`) and returns matches or an error in MCP's shape |
| `code_index.py` | C4.1 | Reads the parsed code: where a name is defined and who uses it |
| `server.py` | C4.1 | The MCP server that `.mcp.json` registers. It offers `AFTER` |

| Tool | Input | Returns |
| --- | --- | --- |
| `search_codebase` | `query`: an exact name | Each definition: file, line, kind |
| `grep_files` | `pattern`: a regular expression | Each matching line, 50 at most, and the total |
| `find_references` | `symbol`: an exact name | Each use: file, line, how it is used |

| Part of every description in `AFTER` | What it is good for |
| --- | --- |
| The first line and `PURPOSE` | Which kind of question the tool is for |
| `INPUT` and `OUTPUT` | A name or a pattern goes in; how much comes back |
| `EXAMPLES` | Two or three questions with the call that answers them |
| `BOUNDARIES` | What the tool can't do, so Claude doesn't trust it too far |
| `DO NOT use it for` | The kinds of question that belong to the other two |

| `find_references` answers with an error when | Because |
| --- | --- |
| No class, function, constant or module has the name | An empty list would say "nobody uses it" |
| Two of them have the name | It must not guess. The error gives both full names |
| The name is a method | The code does not say which class an object has |

It does not see a name that is only in quotes, a function inside another function, or a second name given with `=`
(`Users = UserService`): that line is listed as a use, and the next search can be for `Users`. A file with a syntax error
stops `search_codebase` and `find_references`, and the error names the file.

**Remember:** a description is a promise. The tests hold the code to it.
