# Domain 3 · Prompt Engineering & Structured Output (20%)

<!--
  This folder holds one runnable example per syllabus topic, 3.1 to 3.11.
  Every file opens with a header block: the topic, what the exam tests,
  the key ideas and the common wrong answers. Then the code, explained by
  multi-line comments before each step.

  How to run
    pip install -r ../requirements.txt
    ant auth login            # or set ANTHROPIC_API_KEY
    python 03-prompt-engineering-and-structured-output/04_few_shot.py

  Every file also runs WITHOUT a key: pass --offline (or simply have no key
  set) and it prints the exact request it would send and runs its local logic
  (parsers, validators, graders) on scripted replies.

  Three facts about today's API that this domain leans on:
    1. Prefill (ending the request with a partial assistant turn) returns a
       400 on current models. Steer the format with the system prompt or,
       better, structured outputs (output_config.format / messages.parse).
    2. temperature, top_p and top_k return a 400 on current models. The exam
       still tests what they do; today the levers are the prompt and effort.
    3. Thinking is adaptive (thinking={"type": "adaptive"}); depth is set with
       output_config={"effort": ...}. budget_tokens is legacy.
-->

| Topic | File | Offline demo |
|---|---|---|
| 3.1 Clarity, specificity, and instruction design | `01_clarity_and_specificity.py` | yes |
| 3.2 System prompts | `02_system_prompts.py` | yes |
| 3.3 XML tags and document structure | `03_xml_structure.py` | yes |
| 3.4 Few-shot prompting | `04_few_shot.py` | yes |
| 3.5 Chain-of-thought and extended thinking | `05_thinking.py` | yes |
| 3.6 Prefilling, output steering, format anchoring | `06_output_steering.py` | yes |
| 3.7 Temperature, top_p, top_k | `07_generation_parameters.py` | yes |
| 3.8 Multi-turn conversation design | `08_multi_turn.py` | yes |
| 3.9 JSON mode and schema-constrained output | `09_structured_outputs.py` | yes |
| 3.10 Tool use for extraction and validation loops | `10_extraction_with_tools.py` | yes |
| 3.11 Prompt evaluation | `11-evals/run_eval.py` | yes |
