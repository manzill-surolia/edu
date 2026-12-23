<!--
C3.1 · The request for one topic: go through every angle, then map, then start
What it is for: the coordinator's first message. Its system prompt says how it works; this file
says what to do now.
Who loads it: coordinator/research.py. It fills in {topic}, and {angles} from ANGLES in
coordinator/topic_map.py.
Parts: the topic, the angles to go through, what the map needs, what each subagent's prompt needs.
This comment is cut off before the text is sent.
-->
Research topic: {topic}

Write a report that covers this whole topic. Start with the map: go through every angle and name
each major domain you find there.

{angles}

One angle can hold several domains. No list of categories is complete, so ask at every angle
what else belongs to this topic. If an angle has nothing for this topic, say so and say why.

For each domain, list the subjects in its scope. No subject may be in two domains. When the map
is accepted, start one subagent per domain, all in one reply. Each prompt names the topic, the
domain, its scope, what to send back, and the kind of source that fits: studies, industry
reports or regulators.
