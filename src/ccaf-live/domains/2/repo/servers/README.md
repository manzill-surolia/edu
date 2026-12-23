# servers · Task 2.4: MCP servers in Claude Code and in an agent

| File | Exam page | What it does |
| --- | --- | --- |
| `server_desk.py` | D2.4 | The program: three developers and their servers, before and after; then the catalog, and GitHub's server |
| `scopes.py` | D2.4 | Who gets which server, how `${VAR}` is filled in, and a search for secrets in the files |
| `session.py` | D2.4 | `Session`: connects to every server and puts all their tools on one list |
| `claims_server.py` | D2.4 | Our own MCP server: the six tools of `descriptions/`, and `policy://catalog` with all policies |
| `old_setup.py` | D2.4 | The set-up as it was: three home folders with their own lists, and an issue search that we had built |
| `try_server.py` | D2.4 | Starts the real servers and asks them for their tools: `python -m servers.try_server`, no key |
| `variables.example` | D2.4 | Names the variables that `.mcp.json` needs, and says where each value comes from |
| `home-example/` | D2.4 | Stands for the home folder of Priya, a developer. It has a server that only she uses |

The team's list itself is `.mcp.json`, in the project's top folder.

```
.mcp.json (in git: everyone)            ~/.claude.json (at home: only you)
   claims, github                          data-model
        |                                       |
        +------ ${VAR} from your environment ---+
                          |
                          v
             one session connects to all of them
                          |
      mcp__claims__...   mcp__github__...   mcp__data-model__...
```

## Where a server is written down

| Scope | Place | Who gets it | Here |
| --- | --- | --- | --- |
| project | `.mcp.json` in the project's top folder, in git | Everyone who clones the project | `claims`, `github` |
| user | `~/.claude.json`, top level | You, in all your projects | `data-model` |
| local | `~/.claude.json`, under the project's path | You, in this project only | a trial version of `github`, in the tests |

- All of them are added together. When two have the same name, local wins over project, and project over user. The whole entry of
  the winner is used, nothing is mixed in ([docs](https://code.claude.com/docs/en/mcp#scope-hierarchy-and-precedence)).
- `claude mcp add` writes to local. For the team's file add `--scope project`.
- Claude Code asks you once before it uses the servers of a `.mcp.json`. `claude -p` and the Agent SDK don't ask.
- "Only senior developers may use it" is not a rule for `CLAUDE.md`, because the server would still be loaded for everybody. Leave
  it out of `.mcp.json`.

## What .mcp.json says

JSON can't hold comments, so here is what each part does:

| Part | What it does |
| --- | --- |
| `claims`, `"type": "stdio"` | Claude Code starts a program on your computer and talks to it over stdin and stdout |
| `"command": "${LARKWAY_PYTHON:-python}"` | Your `LARKWAY_PYTHON` when it is set, else `python`. The default is fine here: it is no secret |
| `"args": ["-m", "servers.claims_server"]` | The program. Start `claude` in the project's folder, or Python won't find it |
| `github`, `"type": "http"` | A server on the internet, run by GitHub. Nothing to install |
| `/x/issues/readonly` in its address | Only the tools for issues, and only those that read ([GitHub's docs](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md)) |
| `"Authorization": "Bearer ${GITHUB_PAT}"` | Your own token, from your environment. The file has its name only |

An entry has no field for a description. Claude learns what a server is for from the server: its `instructions`, and the names and
descriptions of its tools. The library page starts GitHub's server with Docker, which works as well.

## When a variable is missing

Claude Code warns in `claude mcp list` and in `/mcp`, then sends the text `${GITHUB_PAT}` as it stands. GitHub answers with an error,
and the tools of that server are missing. The other servers work.

- Keep the warning. With `${GITHUB_PAT:-}` it is gone, and the error stays.
- Claude Code doesn't read `.env`. Set the variable in your system, or under `env` in `~/.claude/settings.json`.
- Don't use a name that Claude Code guards, such as `ANTHROPIC_API_KEY` or `NPM_TOKEN`. In the address or a header of a server on the
  internet it always [reads as empty](https://code.claude.com/docs/en/mcp#credential-variables-that-read-as-empty), without a warning.
- `variables.example` names every variable. A test fails when `.mcp.json` names one that isn't in it.
- `secret_findings()` looks for tokens in `env`, `headers`, `args` and `url`. It knows them by names such as `TOKEN` and by the usual
  beginnings of tokens, so a password in a field called `NOTE` gets past it.

## A resource or a tool

| | `policy://catalog`, a resource | `extract_coverage_terms`, a tool |
| --- | --- | --- |
| Who asks for it | A person with `@claims:policy://catalog`, a program, or Claude with `ReadMcpResourceTool` | Claude, when a question needs it |
| Good for | A short list that seldom changes: all policies, a database's tables, a table of contents | One policy out of many, a value that must be right now |
| What it costs | One read, and its text stays in the conversation | One call per question |
| When the policy changes | The copy is old. Read it again | The next call has the new limit |
| Can it change something | No, it is only read | Yes, if it is a tool for that, such as `send_payout` |

- With three policies the catalog is short. With 100,000 it would fill the context, and then a look-up is the better way.
- The library page counts 150 tokens and 200 ms per look-up. This project measures neither: it counts calls and characters.
- A resource doesn't reach Claude by itself. `ask()` in `server_desk.py` reads it and puts it in front of the question. The
  [MCP connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector) of the Messages API passes on tools only.

## Take a server, or build one

| We need | Server | Why |
| --- | --- | --- |
| The issues of our repository | GitHub's own | Many teams need the same, and GitHub keeps it up to date |
| Is this claim covered by our policy? | our `claims` server | Nobody else has our policies and rules |

The old `find_issue` reads the first page of the list, 30 of 41 entries, and takes pull requests for issues. Both are
[how GitHub's list works](https://docs.github.com/en/rest/issues/issues#list-repository-issues), and easy to miss. Connect only to servers
that you trust: what they return goes to Claude.

## In the Agent SDK

| Here | There |
| --- | --- |
| `.mcp.json` | Is read too, as long as `setting_sources` isn't set or holds `"project"`. Or in code: `ClaudeAgentOptions(mcp_servers={...})` |
| `mcp__claims__verify_claim_against_policy` | The same name. `allowed_tools=["mcp__claims__*"]` lets Claude use this server without asking |
| All tools on one list | For a subagent write down the few that it needs: `AgentDefinition(tools=[...])`. Task 2.3 is about that |

The scripted run starts no program and opens no address. The tools, their texts and the catalog are the real ones of
`claims_server.py`; GitHub's server is a stand-in, with `--live` too, because the repository `larkway/claims-portal` is made up.

**Remember:** `.mcp.json` is for everybody and names the secrets; your home folder is for you and has them.
