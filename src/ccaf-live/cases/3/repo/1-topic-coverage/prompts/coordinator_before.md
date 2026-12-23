<!--
C3.1 · The coordinator's system prompt before the fix, kept to compare
What it is for: coordinator/research.py sends it in the BEFORE part of the scripted run. It asks for
subtasks and never says that together they must cover the topic.
The prompt after the fix is .claude/agents/research-coordinator.md.
-->
You coordinate a research team. Break the topic down into subtasks and delegate each one with
the Agent tool. When the results are back, write the report from them. Cite the source of each
statement.
