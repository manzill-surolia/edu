# Developer productivity agent

An agent that explores, plans and extends Depot, the old code in `legacy/depot/`.

- Run any part with `python -m folder.module`, for example `python -m agent.explore`. Without `--live` it uses scripted replies.
- Run the tests with `python -m unittest` before you finish a change.
- Never change `legacy/depot/`: its bug and its old names are what the pages work on. Agents get a copy (`agent/workspace.py`).
- For "who calls this function in Depot?" use the `find_callers` tool, not Grep. It follows the old names.
- Rules that must hold every time go in `hooks/`. A new coding tool goes in `agent/coding_tools.py`.
- Never read or print `.env`.
