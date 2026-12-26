# How the MCQs are written

The rules for every multiple-choice question in the workbooks. They are modelled on the 12 sample questions in section 9 of the official *Claude Certified Architect – Foundations Exam Guide* (v1.1, November 2026). "Sample Qn" below means question n there. The Associate exam's questions (`associate/`, see "The Associate exam") follow the same rules. No script reads this file; `build_site.py` checks the measurable parts (see "What the build checks").

## Why

A question can teach the right answer and still not train for the exam: the same letter keeps winning, the correct option is the longest, and the wrong options are easy to rule out ("discard", "hide", "wait 30 minutes", "add temperature for randomness"). In the official samples, every option is something a competent engineer might propose, and each wrong option fails for one specific reason. Candidates fail on those options, so the questions here must contain them.

## The question

- **Ground it in the scenario.** Give numbers, tool names and what the logs show (sample Q1: "in 12% of cases…"; Q9: "85% of these verifications are simple…").
- **Name the criterion that picks the answer.** Use "most effective", "most effective first step", "most likely root cause", "most maintainable", "best enables", or a constraint from the scenario. When several options would help, that criterion is what makes exactly one of them right (sample Q2: a valid redesign loses to the cheaper *first step*).
- **Don't hint the mechanism.** "Which approach *guarantees* the order?" points straight at a hook. Ask "What change would most effectively fix this?" instead.

## The options

- **One form and voice for all four.** If the correct option is "Root cause; fix", every option is "Root cause; fix".
- **Length.** The correct option is at most 1.35× the average wrong option; aim for 1.0–1.15. The official samples range from 0.86× to 1.35×. The correct option is not the longest by default.
- **The correct option states the action, not why it works.** The justification goes in its reason.
- **No giveaway words in wrong options:** discard, hide, ignore, skip, hope, just, simply, randomly, manually. No absolutes (always, never, entirely, all) unless the correct option uses them too. No absurd fixes. Every wrong option has to sound like it could work.
- **Answer letters are spread evenly over A–D.** Never three questions in a row on a page with the same letter.

## Wrong-option patterns

Each question uses at least two different patterns.

1. **Probabilistic where deterministic is needed.** A system-prompt rule or few-shot examples, where a hook, prerequisite gate or schema has to guarantee the behaviour (sample Q1 B and C). The right call when the stakes are low and some failure is acceptable.
2. **Adjacent mechanism, wrong dimension.** Acts on something real, but not on the failure: tool availability instead of tool order (Q1 D), sentiment instead of case complexity (Q3 D), a bigger context window instead of attention quality (Q12 C).
3. **Heavier than the first step.** A routing layer, trained classifier or fallback system before the proportionate fix has been tried (Q2 C, Q3 C, Q11 D). Also a valid redesign that is more than the question asks for (Q2 D, consolidating tools).
4. **Known-unreliable signal.** The model's self-reported confidence (Q3 B), or majority voting across runs, which suppresses intermittent real findings (Q12 D).
5. **Wrong scope or location.** Personal config where project config is needed (Q4 B); a file used for something it isn't for (Q4 C); on-demand skills where automatic path rules are needed (Q6 C); directory-bound CLAUDE.md for files spread across the tree (Q6 D).
6. **Root cause blamed on a working component.** For "most likely root cause" questions: blame the agents that did their assigned job correctly (Q7 A, C, D).
7. **The error-handling spectrum.** The context hidden behind a generic status (Q8 B), an error suppressed as an empty success (Q8 C), or the whole workflow ended over one failure (Q8 D).
8. **Over-privilege, blocking batch, speculation.** An agent given every tool instead of a scoped one (Q9 C); batching work that has sequential dependencies (Q9 B); caching in anticipation (Q9 D). Also a misconception about a feature's limits, such as "batch results can't be matched to requests" when `custom_id` exists (Q11 C).
9. **Burden or timing shifted.** The work pushed onto developers (Q12 B), or the right mode chosen too late (Q5 D: plan mode only if trouble appears).
10. **A feature that sounds real but doesn't exist.** A made-up flag, environment variable or config file (Q4 D, Q10 B and D). Use it only in recall questions, and only when the page or the docs confirm the real mechanism.

A good wrong option is often a correct technique from another task statement: few-shot examples, `tool_choice`, a validation agent, a scratchpad file, the Batches API. The candidate has to know which problem it solves.

## The reasons

- **Under every option.** The reason for the correct option comes first, as plain lines right after the explanation label, so the card puts it under the correct option. Then one line per wrong option, in letter order, each starting with that option's label in the question's existing format (`Option A fails because …`, `Why A fails: …`, `A (Incorrect): …`). A line that names two options stays in the Why panel, so each reason names only its own option.
- **One or two sentences each, in exam vocabulary:** probabilistic vs deterministic, symptom vs root cause, proportionate first step, least privilege, wrong scope, doesn't exist.
- **Say when it would be right.** For patterns 1, 3 and 8, also say when the option would be the right call ("…a reasonable second step once descriptions are clear").
- **Key Principle / Production Impact lines stay** where they are, in the Why panel.
- **Markup.** In ordinary questions, reasons are plain text: `**` and backticks would show literally. In questions inside a code listing, the card keeps `` `code` `` spans and drops `**`.

## Correctness

- **Exactly one answer is defensible.** If a wrong option could be argued correct, change the option or name the deciding criterion in the question.
- **No new technical claims.** Stay within the page's own material, the matching task statement in section 6 of the guide, and the Anthropic docs.
- **Keep the answer's substance.** A rewrite changes the wrong options, the letters and the wording of the correct option, never which approach is correct. A change of answer is a correction to the workbook itself.
- **The question states every fact the answer depends on.** If the correct option relies on something (a manifest that was exported, a labeled set, sessions that resumed each other), the scenario or question says so. Don't leave the reader to assume it.
- **Never make a wrong option of what the exam guide teaches as right.** Where the current docs have moved on from the guide (the guide still has `allowed-tools` restricting a skill's tools; the docs say it only pre-approves them), keep the guide's mechanism out of the wrong options and note the difference in the correct option's reason.
- **Test each batch for answerability.** A reader who sees only the scenario, question and options must land on the key. Fix every card they miss or call ambiguous.

## Multiple-response items

The exam also has items that ask for more than one answer, and each one says how many to select (section 3 of the guide). The workbooks have six: one per domain on task-1-5, task-2-2, task-3-1, task-4-5 and task-5-2, plus case study 5 on scenario-3. Every rule above still applies, with "exactly one answer is defensible" read as exactly N. These are the additions:

- **Say how many.** The question ends with `(Select 2.)`, and the answer marker names every letter: `Correct Answers: B, D` (or `ANSWERS: C, D ✓` where the page uses that form). The build warns when the two disagree.
- **Select 2 of 5.** With five options, A–E, there are three wrong options, so every correct option still has to beat real competition. Never pick fewer than N + 2 options.
- **Each correct option stands on its own.** It fixes one part of the problem or meets the criterion by itself. Don't split one answer into two halves that are each wrong alone. When the scenario has two failures, say so ("Which two changes together fix both failures?"), and make sure no single option fixes both.
- **The criterion rules out the near-misses.** A wrong option that would also work under a looser reading needs a criterion in the question that excludes it. On task-3-1, "with no setup on their side" is what rules out personal copies.
- **Length.** Compare the average correct option with the average wrong one (aim 1.0–1.15). No correct option may be over 1.35× the average wrong one, and the correct options must not be the N longest.
- **Spread the correct letters.** Across the multiple-response cards, every letter A–E should be correct about equally often.
- **A reason under every option, each naming its own.** Put one line per option in the page's format (`Why B is correct: …`, `Option D is correct because …`, `C - Correct: …`, `A is correct: …`), correct options first, then the wrong ones in letter order. A general line before the reasons goes to the Why panel, not under an option, so it can't stand in for a correct option's reason.
- **On the site**, the reader picks N options, then presses Check. Only the exact set counts as right, and the result line says how many of the picks were correct.

## Practice assessments

The six practice exams in `content/assessments/` reuse every site card and official sample once, and add 200 questions of their own: 140 in forms 1 to 5, and all 60 of form 6. Those 200 follow every rule above, plus these:

- **Every form covers the whole syllabus.** All 30 task statements (1–3 questions each) and all six scenarios (8–13 each), at the exam's domain weights. An id such as `a1-s6-04` is only a name: it doesn't say which form or scenario the question is in now.
- **Replacing a question:** keep its id, scenario, domain and task, or the form loses that topic. A new slot (`todo`) names all three.
- **Mix them.** No two neighbours share a task statement or a scenario. Keep questions with nearly the same situation or answer in different forms (seven questions, for example, are about splitting one large code review; no form has more than two).
- **The scenario tag must be true.** Readers see it on every question as the hint to where it belongs, so tag what the question is about.
- **Stand alone.** Nothing in a question may rely on the one before it or name another by number ("see Question 2"): the order is mixed. `ASSESS_REWORD` in `ccaf_content.py` rewords the few site cards that do.
- **Frame it in the scenario.** The setup puts the question inside its scenario (a support agent, a research coordinator, an extraction pipeline…) with numbers from its logs, as the exam does.
- **No near-duplicates.** Before writing, read the cards on the same task, wherever they sit, and the official sample for it. A new question must test a different situation, not the same one with new names. A different skill of the same task statement is the safest choice. Check by task and scenario: a skill already tested in this scenario, by a card or another form, needs a different scenario or a different skill.
- **Balance across the form, not just the question.** Each form has 56 single-answer questions: 14 of each letter, the correct option longest in at most 22 (aim for about a quarter of the new ones), median ratio 1.15 or less. The official samples are mostly A, so the new questions carry more B–D. No three answers in a row with the same letter across the whole form; reorder questions to fix a run.
- **Multiple response:** 4 per form, each "Select 2 of 5", with the correct letters spread over A–E across the forms.
- **Reasons** start with the option's own label: `Why B is correct: …` under each correct option, `Why A fails: …` under each wrong one. The Why panel holds one `Key principle:` line.
- **Check the form.** Run the build: the form's line must show the quotas, 4 multiple response, 14 of each letter and no `assessment warning:` lines. Then read each new question with only its scenario, question and options in view, and make sure the key is the one defensible answer.

## What the build checks

`build_site.py` prints `mcq balance:` with:

- the answer-letter counts;
- how many correct options are strictly the longest;
- the median correct ÷ average-wrong length ratio;
- giveaway words found in wrong options.

It also prints an `mcq warning:` line for:

- any question over 1.35×;
- a giveaway word in a wrong option;
- three questions in a row on a page with the same letter.

Targets: each letter 20–30%, correct option longest in 40% of questions or fewer (chance is 25%), median ratio 1.15 or less, no giveaway words. Whether a wrong option is plausible can't be measured, so review it by eye.

Multiple-response cards are counted apart, on the `mcq balance, multiple response:` line. It gives how many cards ask for each count, how often each letter is correct, how many cards have every correct option longer than every wrong one (target 0; chance for 2 of 5 is 10%), and the median ratio of average correct to average wrong (target 1.15 or less). Their `mcq warning:` lines cover a question that doesn't say how many to select, a count that differs from the answer, fewer than N + 2 options, and a correct option with no reason of its own.

## The Associate exam

`associate/assessment-<N>.json` are for *Claude Certified Associate - Foundations* (CCAO-F), a different exam. The rules above hold, with these differences:

- **Who is asked:** a business user of claude.ai (HR, marketing, operations, teaching, public offices), never a developer. No code, API or MCP building, and no recall of prices, context sizes or rate limits, which its guide rules out.
- **What is asked:** one of the guide's 21 skills (`blueprint.json`), as a decision in a concrete situation. Each question has its own situation; there are no shared scenarios.
- **Product facts** (Projects, memory, incognito, Skills, connectors, artifacts) must match the current Anthropic help center.
- **Typical wrong options:** asking Claude to confirm its own output, a stronger model for a problem of context or data, more rules where a source is out of date, removing the review instead of targeting it, an incognito chat as if it were permission to share data.
