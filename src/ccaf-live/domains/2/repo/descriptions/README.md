# descriptions · Task 2.1: tools that Claude can tell apart

| File | Exam page | What it does |
| --- | --- | --- |
| `document_desk.py` | D2.1 | The program: asks six labelled questions with the old tools, the new tools, and two versions of the prompt |
| `contracts.py` | D2.1 | `TOOLS`: the six definitions that Claude reads, each a contract in six parts |
| `check.py` | D2.1 | Checks that the texts are true: runs every example, and finds words in the prompt that pull to a tool |
| `prompts.py` | D2.1 | The system prompt, the sentence that spoiled the choice, and the one that replaced it |
| `old_tools.py` | D2.1 | The same six tools before: one short sentence each, and any text as input |
| `lookups.py` | D2.1 | `call_tool()`: checks the input against the tool's schema, then runs the look-up |

| Tool | Its old name | Takes | Gives back |
| --- | --- | --- | --- |
| `extract_coverage_terms` | the same | a policy and a kind of cover | limit, deductible, what is left out, the policy's sentence |
| `analyze_document` | `analyze_content` | a document | a short summary, without figures |
| `verify_claim_against_policy` | the same | a claim | covered or not, why, what can be paid |
| `retrieve_external_url` | `fetch_url` | a web address | the page |
| `retrieve_internal_document` | `load_document` | a document | every word of it |
| `query_document_index` | `search_documents` | one to three words | the documents that hold them |

| When Claude picks the wrong tool | What to do, in this order |
| --- | --- |
| Two descriptions say the same thing | Rewrite both. NOT FOR names the other tool |
| The names are three words for "get" | Rename them after what they take |
| The texts are clear, and it got worse after a change to the prompt | Look for a word that a tool's name begins with, and say it another way |
| It still goes wrong | Then try example questions in the prompt, or one tool in place of several |

## What the check can and can't see

`python -m descriptions.check` needs no Claude, so it can run on every change. Its exit code is 1 when it finds something.

| It finds | It can't find |
| --- | --- |
| A part that is missing, or an input field that INPUT doesn't name | Two texts that mean the same in other words |
| NOT FOR sends to a tool that doesn't exist any more | A text that nobody understands |
| An example that fails, or fields that RETURNS doesn't promise | Why Claude picked a tool: ask labelled questions for that |
| `analyze`, `analyzing` or `analysis` in the prompt, next to a tool called `analyze_document` | `look through`, which means the same |

## Good to know

- The library page puts the choice of tools into the system prompt as well, with every tool's full name. That works when the
  prompt and the descriptions say the same. Here the descriptions alone carry it, so there is only one text to keep right.
- The numbers of a scripted run are not measured. The library page reports 23% wrong picks before and 3.2% after; this
  project can't confirm that. With `--live`, real Claude also reads names and input fields, so it may pick right with the old texts.
- The API doesn't hold Claude to `pattern` and `enum` unless a tool has `strict: true`. So `lookups.py` checks the input too, and a
  wrong one comes back as an error that says what form is right.
- The Claude API also takes examples in a field of their own, `input_examples`. Here they stand in the description, so that an MCP
  server can offer the same text.
- Put the important part first and keep it short. Claude Code cuts the description of an MCP tool that loads upfront after 4,096
  characters ([docs](https://code.claude.com/docs/en/mcp)). The longest one here has about 600.
- Tools that do related work on one thing can be one tool with an `action` field; the
  [docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools) advise it. It is another design, not a repair for thin
  descriptions.

**Remember:** a wrong pick is often no error. The tool gives a tidy result that doesn't answer the question. Look at what came back.
