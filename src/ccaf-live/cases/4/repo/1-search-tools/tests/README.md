# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_descriptions.py` | C4.1 | Only the descriptions differ; each new one has every part and names the other two; before: 17 matches, 6 of 8 uses; after: the 8 uses and nothing else; no labelled question is in a description; the MCP server sends the new words unchanged |
| `test_search_tools.py` | C4.1 | The labelled tool finds the places listed by hand; imports are followed under another name; a variable with the same name isn't counted; an unknown name, a method, a name with two meanings and an empty input are errors that say what to do |

```bash
python -m unittest
```

The picks in these tests are scripted, so the tests hold the code, not Claude. The test of the MCP server needs the `mcp`
package and is skipped without it.

**Remember:** a description that promises too much is worse than a short one. Test what it says.
