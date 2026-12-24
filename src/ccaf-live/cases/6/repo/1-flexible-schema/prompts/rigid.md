<!--
C6.1 · The prompt before the change, only here to compare with
It asks for null, but the rigid schema refuses null. So the two contradict each other, and nothing says what to do
with a date in another format. extraction/extract.py sends it as the system prompt of the first run.
-->
You are extracting insurance claims. Return valid JSON matching the schema.
If a field is missing, mark it null.
Focus on accuracy.
