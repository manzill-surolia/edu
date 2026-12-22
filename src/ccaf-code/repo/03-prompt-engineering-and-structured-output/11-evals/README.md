# 11-evals · Topic 3.11 Prompt evaluation

<!--
  A complete, small eval harness for one prompt: classify support tickets.

    dataset.jsonl   the test set: input, expected label, and a tag saying
                    which slice the case belongs to (typical, edge, adversarial)
    graders.py      two graders: an exact-match code grader and a rubric
                    grader that asks a model to judge free text
    run_eval.py     the topic file: runs the prompt over the dataset, grades
                    every case, compares against baseline.json and fails
                    (exit code 1) on a regression
    baseline.json   the scores of the last accepted prompt version

  Why it looks like this
    - Code graders first: they are cheap, fast and deterministic. Use a model
      grader only for what code cannot check (tone, completeness).
    - Slices matter: an overall score can rise while the adversarial slice
      falls. The regression check is per slice.
    - The eval runs in CI on every prompt change, like unit tests.

  Run
    python 11-evals/run_eval.py --offline     # scripted model replies
    python 11-evals/run_eval.py               # real calls
    python 11-evals/run_eval.py --update-baseline
-->
