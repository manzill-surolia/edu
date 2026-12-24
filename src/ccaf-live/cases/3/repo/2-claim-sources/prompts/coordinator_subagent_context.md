<!--
What the coordinator passes to each subagent.
  - A subagent starts with an empty conversation: it knows only its
    definition and this prompt.
  - So the topic, the domains and a finding's fields are written in.
  - Loaded by: coordinator/pipeline.py takes the part under a
    subagent's name, fills in the {words in braces} and sends it.
  - In Claude Code, the session follows it (CLAUDE.md says so).
  - Parts: one per subagent. This comment and the headings are not sent.
-->

## web-search

Topic: {topic}
Domains: {domains}

Search the web for evidence on each domain, for and against.
Hand over findings and nothing else: JSON, no prose. Each finding needs these fields: {fields}.

## document-analysis

Topic: {topic}
Domains: {domains}
Documents: {documents}

Read each document. Put the page in front of each excerpt, for example "p. 42: ...".
Hand over findings and nothing else: JSON, no prose. Each finding needs these fields: {fields}.

## clinical-research

Topic: {topic}
Domains: {domains}

Search the medical studies and the regulators' texts for evidence on each domain, for and against.
Hand over findings and nothing else: JSON, no prose. Each finding needs these fields: {fields}.

## synthesis

Topic: {topic}

These are all the findings, each with its id and its source:

<findings>
{findings}
</findings>

Merge them by claim. Name the findings behind each claim by their ids. Leave the sources and the
dates out of your words: code adds them from the ids, unchanged.
