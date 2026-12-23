# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Tooling that converts two Excel workbooks of Claude Certified Architect — Foundations (CCAF) study material (`CCAF Cases.xlsx`, `CCAF Tasks.xlsx`) into (a) a static HTML site under `site/` and (b) PDFs. The workbooks are the only source of the study text. Hand-written teaching layers live beside them in `content/` (see below). Every other artifact is derived from those two. Source is in the private repo `manzill-surolia/CCAF`, and the site is published publicly at https://manzill-surolia.github.io/CCAF/ (see Deployment). No tests or linter. Dependencies are pinned in `requirements.txt`.

## Commands

Windows / PowerShell, Python 3.14 venv at `.venv` (openpyxl, reportlab, fonttools, Pillow). Python 3.12 is the minimum, because `build_site.py` puts a backslash inside an f-string expression. Scripts resolve paths from their own location, so the working directory doesn't matter.

```powershell
py -3.14 -m venv .venv                                         # one-time setup; .venv is not in the repo
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe build_site.py   # regenerate site/index.html, site/<section>/*.html, site/data
.\.venv\Scripts\python.exe xlsx_to_pdf.py  # regenerate (and overwrite) the committed "CCAF Cases.pdf", "CCAF Tasks.pdf" and "CCAF Practice Assessments.pdf"
```

- In edu the links have no `.html` (`/CCAF/agentic-architecture-and-orchestration/agentic-loop-implementation/task1a`), so preview with `python serve.py` from the repo root (after `python build.py`), not by opening `site/index.html` from disk.
- `xlsx_to_pdf.py` is the closest thing to a test. It inverts each fragment's rendered markup (`unmarkup()`), compares it with the parsed block text, prints the mismatches, and exits 1 if there are any. It catches rendering losses: escaping, nbsp, symbol-font fallback, and emoji images. It **does not** catch segmentation changes (prose ↔ code ↔ heading, section splits), because each block is compared against its own text. Content that goes missing shows up only as a gap between the printed "audited fragments" and "populated source cells" counts.
- To see what a change to `ccaf_parse.py` actually does, diff the JSON. The build deletes `site/data`, so copy it aside first:

  ```powershell
  Copy-Item site\data "$env:TEMP\ccaf-data-before" -Recurse -Force
  .\.venv\Scripts\python.exe build_site.py
  git diff --no-index --stat "$env:TEMP\ccaf-data-before" site\data
  ```
- `xlsx_to_pdf.py` needs Windows fonts (Consolas, Segoe UI or Arial, Segoe UI Symbol) from `C:\Windows\Fonts`. On Linux it falls back to DejaVu (`/usr/share/fonts/truetype/dejavu/`) so the audit can run there, but commit only PDFs built with the Windows fonts (a Linux run reports `✅`/`❌` as unrenderable). It exits if a role has no font at all.
- `build_site.py` prints explanation coverage (`N/428 code blocks annotated, … missing, … stale, … uncovered lines`) and explainer counts (`N/M flow steps linked to code`), plus any explainer shape warnings and out-of-range `Step n:` markers. It also prints `mcq cards: 148 (standard 141, inside code 4, verdict 3; 6 multiple response)` with counts of option reasons, Why items and replaced labels, plus any `mcq warning:` lines. Then `mcq balance:` prints four tells for the 142 single-answer cards: the answer letters, how many correct options are the longest, the median correct ÷ wrong length ratio, and giveaway words in wrong options (`mcq_balance`, targets in `content/mcq-style.md`). `mcq balance, multiple response:` prints the same for the multiple-response cards: how many ask for each count, how often each letter is correct, how many have every correct option longer than every wrong one, and the median ratio. After a workbook or parser change, check the total is still 148, there are no warnings, and both balance lines are on target: each letter 20–30%, longest ≤ 40%, median ≤ 1.15, 0 giveaway words; for multiple response, correct options all longest in 0 cards and median ≤ 1.15. After any workbook or parser change, check that `stale` and `missing` are still 0 (see `content/annotations` below). 10 of the 364 flow steps are unlinked on purpose: a person or the model does them, not code.
- The build also reports the practice assessments (see "Practice assessments" below):
  - `pages: 36 + N practice assessments + 5 workflows`. The blocks and explainer lines count the 36 content pages only.
  - `assessments: 5 forms, N items written (148 site, 12 guide, N new), N still to write; repeats 0`. Once every form is written it adds `unused N`, the site cards and official samples no form uses. All five are written: the line reads `300 items written (148 site, 12 guide, 140 new), 0 still to write; repeats 0; unused 0`.
  - One line per form, e.g. `assessment-1: 60 items; scenarios 1x15/2x15/3x15/6x15; D1 16 D2 11 D3 12 D4 12 D5 9; 4 multiple response; answers A 14 / B 14 / C 14 / D 14; longest 16/56; median ratio 1.04; giveaways 0`, or `pending, N questions to write`.
  - `assessment warning:` lines: a broken ref, a card whose `check` no longer matches, a repeat, a task that doesn't match its card, an official sample under the wrong scenario, shape problems in a new question, a missed domain quota, and the `mcq_balance` warnings over each form's 60 in order.
  - Targets for a written form: the quotas above, 4 × 15, 4 multiple response, 14 of each letter, longest ≤ 22/56, median ≤ 1.15, giveaways 0, no warnings. Adding or removing an MCQ in a workbook shifts the card numbers in `ref`s on that page; the `check` warning catches it.
- The build reports the site-wide workflows (see "Site-wide workflows" below): `workflows: 5 pages, 69 steps (69 linked to pages), N decisions; content pages covered 36/36`, then any `workflow warning:` lines, then `decisions: N/N trees, N checks, N code examples`. Targets: every step linked, 36/36 covered, every decision a tree, no warnings. A renamed page slug or a new task statement shows up here.
- Then the exam layer (see `content/concepts.json` below): `concepts: 30 tasks, 248/248 guide items covered (k N, s N); anti-patterns N; exact names N`, any `concept warning:` lines, and `mindmap: 5 domains, 30 tasks, 6 scenarios, 364 steps (354 linked to code)`. Targets: 248/248, no warnings. The pages line ends `+ 5 workflows + 5 cheat sheets + mindmap`.
- No script produces the `.docx` files. Don't assume they can be regenerated. They no longer match the workbooks after the 2026-11-29 corrections.
- `.claude/launch.json` serves `site/` on port 8765 for the browser preview.

## Architecture

**`ccaf_parse.py`: shared parser used by both outputs.** Each sheet is a markdown-like document pasted one line per row. No cell contains a newline.

1. Each row is classified by how many cells are filled: `blank` (0), `single` (1), or `table` (2 or more). `fmt_value` reproduces what Excel displays (number formats, dates, booleans), not the Python value.
2. Two or more consecutive blank rows end a section. A single blank row stays inside the section.
3. Within a section, consecutive `table` rows form one table block. In the remaining text, lines before the first line where `is_code()` is true become `heading` or `prose` blocks (`is_heading()`).
   - Rows with no blank row between them join one multi-line `prose` block. Answer options (`OPTION`, `A) …`) separated by a single blank row also join.
   - **Everything from the first code line becomes one code block**, blank rows included, until `_code_end()` finds where prose resumes. Then the rest goes back through `_text_blocks`, which calls itself. A code run ends at:
     - a `CODE_BREAK` line (`Step N:`, `Correct Answer`, `Inline Explanation`, optionally after `##`);
     - after a blank row, a column-0 `PROSE_RESUME` line (MCQ option `A) `, `A: `, `Why B …`, `Correct`, `Explanation`, an exam-style question ending in `?`);
     - after a blank row, a plain English sentence, but only once the run has shown `STRONG_CODE` (keywords, brackets, assignments). Markdown and YAML listings therefore stay whole.
     - after a blank row, a short capitalised label such as `Why others fail:`, `Problems:` or `Production impact:` (`PROSE_LABEL`, `_is_label`), once the run has shown real code. Not for ALL-CAPS prompt sections, not right after a markdown heading or list item (`MARKDOWN_ITEM`), and a bracketed note such as `[Retries after 1-2 second delay]` (`BRACKET_NOTE`) doesn't count as real code.

     Prose only resumes while no `"""`/`'''`/```` ``` ```` string, `/* */` comment or bracket is open, and no `"…"` string is left open across lines by an unpaired quote (a quoted agent message in an example transcript).
   - A false positive in `CODE_PATTERNS` turns prose into code. `NOT_CODE` is the escape hatch (MCQ options, answer rationales such as `Why B is correct:`). Box-drawing characters always count as code.
   - `CODE_PATTERNS[5]` (`key: value`) does not fire for a capitalised one-word label followed by text (`LABEL`: `Situation: …`, `File: …`, `BEFORE: …`), unless the value looks like code (`LABEL_CODE_VALUE`).
   - `NUMBERED_HEADING` (Case Study / Question / Step N, optionally `**`-wrapped) are headings up to 220 characters. Other headings are capped at 110.
4. `mine_meta(lead_lines(ws))` reads a serial, title, group, and sort key from the first lines of a sheet ("Scenario N: …" goes to Scenarios; "Task/Domain X.Y" goes to Task Statements, which the builder then splits into "Domain X · <name>" groups for the left menu). Title cleanup is regex-driven (`PREFIX`, `TRAIL`, `BAD_TITLE`, `DESC_SPLIT`).
5. `comment_spans(lines)` splits each code line into `(text, is_comment)` runs. The site colours comments blue (`.c`) and the PDF wraps them in a blue `<font>`, with code in white. It is language-aware (`_language`):
   - In Python, `//` is floor division, not a comment.
   - In JavaScript, `#` is a private field, not a comment.
   - A trailing `#` needs ` # `, so CSS colours stay code. `//` needs a space before it, so URLs stay code.
   - Strings and docstrings are never comments.
   - Joining a line's runs gives back the exact line.

Changes to these heuristics affect the site and the PDFs at the same time, and can change code-block boundaries (which makes annotations stale).

**`ccaf_content.py` and `content/`: hand-written teaching layers.**

- `content/annotations/<slug>.json` holds the explanations for every code block. Its shape is `{blocks: [{hash, first_line, summary, notes: [{from, to, text}]}]}`, with 1-based line ranges. Entries are keyed by `block_hash(lines)` (sha1 of the block's lines), so editing a workbook cell inside a code block makes that block's entry **stale** rather than misplaced.
  - `attach_notes()` adds `notes` to matching code-block dicts and counts coverage. Every line where `needs_note()` is true must fall inside some note's range; blank, comment-only, punctuation-only and box-drawing lines are exempt.
  - After editing code in a workbook, re-key or rewrite the affected entries until the build shows 0 stale and 0 missing.
  - A note whose text starts `Step n: ` (or `Steps n-m: `, `STEP_MARK`) marks where step n of the page's flow happens in the code. Mark each step once per page; the flow's step n links to the first such note. Don't start a note with "Step" for anything else (use "Item n", "First check", …), or it becomes a marker.
  - Annotation files differ in format (indent 1 or 2, with or without a trailing newline). When editing them with a script, keep each file's own format so the diff shows only changed text.
- `content/workflows.json` holds the explainers, one per page, in the style of the sister repo CCAF-2 (the course guide): `{workflows: {id: {title, pages: [slugs], problem, solution, lanes: [{label, steps: [text], loop}]}}}`.
  - `problem` is the concrete situation and what goes wrong; `solution` is shown as "How it's solved".
  - Steps are numbered 1..N across lanes in reading order by `load_workflows()`; never write numbers into step text. Keep to 1–4 lanes of up to 6 steps, steps ≤ 42 characters, labels ≤ 24 characters with no colon, and label every lane when there are several (`workflow_warnings()`). `loop: true` draws a return arrow from a lane's last step to its first.
  - Every content page has one explainer (assessment pages have none). `pipeline` has `pages: []` and is shown on the index page.
- `content/corrections.json` and `content/corrections.md` record every technical correction applied to the workbooks (on 2026-11-29, #393–#412 on 2026-12-09, then #413–#459 on 2026-12-12): what changed, why, and the doc source. That includes the sample-code bug fixes (`"group": "code-fix"`, with the exact before/after lines in `current`/`proposed`) and cells that repeated the exam guide's text, rewritten in own words (`"group": "guide-quote"`). They are a record only; no script reads them.
- `content/mcq-style.md` is how every MCQ is written: plausible wrong options in 10 patterns taken from the official exam guide's sample questions, matched lengths, no giveaway words, answer letters spread over A–D, and a reason under every option. Its "Multiple-response items" section covers questions that ask for several answers ("Select 2"). Follow it whenever you add or change a question.
  - The guide is `Claude_Certified_Architect_-_Foundations_Exam_Guide.pdf` in the repo root (committed on 2026-12-09; Pages publishes only `site/`, so it isn't on the public site). Its section 6 lists the task statements; section 9 has the 12 sample questions. Don't copy its text onto the public site, with two exceptions the owner chose: the 12 sample questions appear word for word on the practice assessments, labelled "Official sample · Exam Guide Q n" (`content/assessments/guide-samples.json`). And the live examples and exercises (`../ccaf-live`) show the text of the 6 scenarios and 4 exercises word for word, with the titles of the task statements they practise (`briefs.json`, `tasks.json`; guide v1.2).
- `content/mcq-rewrite.json` records the 2026-12-08 rewrite of all 142 MCQs: for each question, the letter change, the options and reasons before and after, and the pattern of each wrong option. It's a record only; no script reads it. The rewrite moved answers, so a note, table or explainer that names an option letter must be checked against the new lettering.
- `content/assessments/` holds five practice exams built like the real one (guide sections 3–5). They are the last nav group and index section ("Practice Assessments"), and the ←/→ pager runs on from Task 5.6 into them.
  - `scenarios.json`: the six exam scenarios (title, a short intro in our own words, the site page for each).
  - `guide-samples.json`: the 12 official sample questions, word for word (see the guide exception above). Each has its scenario, domain and task, a title in our own words, and the guide's explanation split by sentence under the options it names.
  - `assessment-1.json` … `assessment-5.json`: `{title, scenarios: [{id, items: [...]}]}`. Each form takes 4 of the 6 scenarios with 15 questions each, meets the domain quotas D1 16 · D2 11 · D3 12 · D4 12 · D5 9 (`ASSESS_QUOTA`), and has 4 multiple-response items. No question appears twice across the five: 148 site cards + 12 official samples + 140 written for the assessments = 300.
  - An item is one of:
    - `{"ref": "task-1-5#3", "domain", "task", "check"}`: card 3 of that site page as `find_mcqs()` reads it. `check` is the card's title, or the first 60 characters of its question.
    - `{"guide": n}`: official sample n.
    - a question written for the form: `{id, domain, task, title, setup, stem, select?, options: [{letter, text, why}], answers, why}`. A `setup` or `why` item is a line, `{"code": [...]}` or `{"table": [[...]]}`.
    - `{"todo": true, id, domain, task}`: a slot not written yet. A form with any slot left is "pending" and is not built.
  - New questions follow `content/mcq-style.md`, including its "Practice assessments" section.
  - `load_assessments()` in `ccaf_content.py` turns every item into the same MCQ dict `find_mcqs()` returns and checks the forms:
    - `_site_card` copies a shared case-study setup into the card itself, and drops `Difficulty: … | Domain: …` lines, which would name the topic before the reader answers.
    - `_synthetic` builds the official and new questions, each with its own blocks.
- `content/journeys.json` holds the five site-wide workflows (the "Workflows" nav group, after the practice assessments). Internally they are "journeys", to keep them apart from the per-page explainers in `workflows.json`.
  - Shape: `{journeys: [{n, title, summary, problem, solution, scenarios: [slugs], lanes: [{label, loop, steps: [{text, to}]}], choices: [ids] | "all"}], choices: {id: {domain, question, steps: [{ask, name, when, to, lang, code: [lines]}], otherwise?: {name, when, to, lang, code}, trap, note?}}}`. `to` is a content page slug; on a decision answer it may name a marked step (`task-1-5#step-3`).
  - Workflows 1–4 are flows: 1 the developer flow (repo setup → task → build → CI), 2 one request through an agent, 3 multi-agent, 4 reliable structured output. Workflow 5 has no lanes and `"choices": "all"`: every decision card, grouped by domain.
  - A decision answers "what to use, when" as a yes/no ladder (a "tree"): one question, then checks (`ask`) asked in order, where the first Yes wins and `otherwise` is the answer when every check says No; 2–4 answers in all. Each answer has when it fits, the page that teaches it and a short code example (`code`, ≤ 8 lines of ≤ 64 chars; `lang` is python, json, yaml, bash, markdown or text, shown as "Prompt"). Then the common trap. Each decision is written once and listed by the workflows whose path it belongs to; every one must be on at least one of workflows 1–4. `load_journeys()` turns `steps` + `otherwise` into `options` (each with `ask`, "" for the fallback, and `at`, the step part of `to`), so links and coverage treat every answer alike; the older `options` shape (no ladder, no code) still loads and renders as a plain card.
  - `load_journeys()` numbers the steps with the explainers' `_number_lanes()`. `journey_warnings()` applies the explainer limits to the lanes (≤ 4 lanes, ≤ 6 steps, step ≤ 42 chars, label ≤ 24) and checks the decisions (question ≤ 70 chars ending in `?`, each `ask` ≤ 90 ending in `?`, 2–4 answers, name ≤ 28, `when` ≤ 110, 2–8 code lines ≤ 64 chars, trap ≤ 140), every link (a `#step-n` must land on a marked step, checked after the pages render), and that every content page is linked from a step, an option or a `scenarios` list. Keep lanes to 5 steps where possible: the flow then runs left to right on a laptop with both rails.
  - Written in our own words from the pages they link to; never the exam guide's text, and never an MCQ option letter.
- `content/concepts.json` is the exam layer behind the cheat sheets and the Mindmap: `{about, guide: {"1.1": [k, s]}, domains: {"1": {summary, lastHour: [6–8 lines]}}, tasks: {slug: {concepts: [{ref, text, to}], antipatterns: [{mistake, why, fix, to}], exact: [{name, note}]}}}`.
  - One concept per Knowledge (`k`) and Skills (`s`) item in section 6 of the exam guide, keyed by its ref (`"1.1.k2"`, numbered in guide order), in our own words. Only the ref and the per-task counts (`guide`) are stored, never the guide's text. A concept's `to` is the page, the `#step-n` whose marked code shows it, or a file of a live project (`live-example5#/REVIEW.md`, `exercise2#/.claude/settings.json`), used for the 8 items that exam guide v1.2 added.
  - At least 2 anti-patterns per task (the tempting mistake, why it fails, the fix), and the exact names to memorise (fields, enum values, CLI flags, paths, frontmatter keys).
  - Written and adversarially checked against the pages on 2026-12-12. Keep every line true to the page it links to; when a page changes, check its concepts too. No run of 8 consecutive words may match the guide.
  - `load_concepts()` reads it; `concept_warnings()` checks that every guide item has exactly one concept, every task ≥ 2 anti-patterns, every link a real page or live project, and each domain a summary and 6–8 last-hour lines. The build adds a check that each `#step-n` lands on a marked step; the root `build.py` checks that a live project holds the linked file.
- Deliberate BEFORE / anti-pattern examples keep the mistake they teach. When fixing sample code, change only incidental bugs in them, and say in the annotation what the example is still meant to show.

**`build_site.py`: static site.**

- `collect()` → a list of page dicts, sorted with Scenarios first and then Tasks by major.minor. Each page's slug comes from its serial (`task-1-1`, `scenario-3`; `slugify` lives in `ccaf_content.py`). **Sheets that `mine_meta` can't identify are left out of the site**, but they still appear in the PDFs. Each page carries its code-block `notes` and its `workflows`; `PAGE_KEYS` lists what goes into the JSON.
- `site/data/index.json` and `site/data/pages/<slug>.json` are the canonical output. The HTML is rendered from the same dicts at build time, and each page also embeds its JSON as `<script type="application/json" id="ccaf-page">`, because browsers block `fetch()` of local JSON over `file://`.
- Every generated file under `site/` (index.html, the page folders, and `site/data/`) is deleted and rebuilt on every run. In edu, pages are published by the pattern in the repo root's `URLS.md` (`task-1-1` → `site/agentic-architecture-and-orchestration/agentic-loop-implementation/task1a.html`, served as `/CCAF/agentic-architecture-and-orchestration/agentic-loop-implementation/task1a`); the rules and the link rewriting live in `../sitekit.py`, and links have no `.html`, so preview with `python serve.py` from the repo root rather than from disk. **`site/assets/app.css` and `site/assets/app.js` are hand-written and are not generated.** Edit them directly, then rebuild: asset URLs carry a `?v=` content hash of those two files for cache-busting.
- `SHELL` is a `str.format` template, so literal `{`/`}` in it must be written as `{{`/`}}`. `AI_PANEL` and `AI_TOGGLE` are plain strings passed in as values, so their braces are not escaped. The page and index bodies (`main` in `page_html`/`index_html`) are f-strings.
- Prose blocks render as one `<p>`, with lines joined by `<br>`. Headings have `**` stripped for display only, so the PDF audit still compares against the raw text.
- "On this page" is a two-level index built in `render_blocks` and `render_toc`:
  - Level 1: `TOC_SECTION` (Case Study N, Scenario A:).
  - Level 2: inside a section, only `TOC_ITEM` (Question N, Step N).
  - Pages without sections get a flat list of their headings.
  - Left out: `TOC_SKIP` (answers, inline explanations, page-title restatements) and any heading repeated verbatim on the page. These headings are still rendered in the page.
- Code blocks with no leading indentation and no box-drawing characters get `code--soft` (they wrap instead of scrolling).
- `render_code()` builds each code block, styled like CCAF-2's samples:
  - A strip (`figcaption.code-label`) on top shows the file name and language from `code_label()`, then the Walk through, Notes and Copy buttons. `code_label()` is deliberately conservative: a first line naming a file (`# tools/agent.py`, `// File: src/a.ts (AFTER)`) gives the name and, by extension, the language; otherwise only valid JSON and unmistakable Python get a language, and everything else gets no label. A wrong label is worse than none.
  - Every source line is a block-level `<span class="ln" data-n="N">`.
  - Each explanation is a `<span class="note" data-from data-to style="--ind:K">` placed above the lines it covers, using the block's comment marker (`comment_marker()`: `#` or `//`). A `Step n:` prefix is bold (`note_html`), and the first note on the page for step n gets an empty `<span class="step-at" id="step-n">` before it.
  - The block summary is a `.note--sum` line at the top.
- `render_flow()` emits an explainer as in CCAF-2: a "How it works" title, Problem and "How it's solved" cards, and a `<figure class="flow">` of lanes of numbered steps (an `<ol>` per lane, so it works without JS). A step with a marked note gets an `a.flow-go` link to `#step-n`. `page_html` renders the body first so it knows which steps are linked.
- **MCQ cards.** Every multiple-choice question is drawn as an interactive card (`render_mcq`). This happens at render time only: `blocks`, `site/data`, the PDFs and the AI context still see the plain text. `find_mcqs()` in `ccaf_content.py` picks the blocks a card replaces. It anchors on the one-line answer marker (`MCQ_ANSWER`: `Correct Answer: B`, `ANSWER: B ✓`, `✓ Correct Answer: B`, `**Correct Answer: B**`), not on the question heading, because question headings come in about 15 forms.
  - **Multiple response.** A marker can name several letters (`Correct Answers: B, D`, `ANSWERS: C, D ✓`, `B and D`; letters after the first must be capitals). Each MCQ has `answers`, a list of letters, and `select`: the number its question or title says to pick (`MCQ_SELECT`: `Select 2`, `(Select two.)`, `Choose 2`), or None. The 6 multiple-response cards (task-1-5, task-2-2, task-3-1, task-4-5, task-5-2 and scenario-3, added 2026-12-09) are each "select 2 of 5".
  - `standard`: the block before the marker is prose and every line is `A) …` (`MCQ_OPTION`).
  - `code`: the question was swallowed into the tail of a code block (`## MCQ …` heading, `**Question:**`, `**A)** …`). `mcq_code_head()` renders the code up to `cut` above the card, and the card shows the rest with `` `code` `` spans (`inline_md`). Notes on the cut lines aren't shown; the build counts them. The block's hash and annotation entry are unaffected.
  - `verdict` (task-1-4): one-line option blocks, each followed by `✓ CORRECT. …` / `✗ Wrong. …`. The ✓ options are the answer, and each verdict becomes that option's reason.
  - The question stem is the prose block just before the options that ends with `?` (a trailing `(Select 2.)` is ignored, `MCQ_SELECT_TAIL`), is a 4+ word lead-in ending with `:`, or starts with `Question:` (`_stem`). If there's no such block, it's a title marker ending with `?`, or the last line of a setup code block that ends with `?` (`context_cut`).
  - Text after the marker (`(with B being a close second…)`) is shown as the hedge.
  - **Each card is the whole question.** `_extend()` widens every match to `range_start..range_end`:
    - **Back:** at most 10 blocks back, never into the previous card, and stopping at `MCQ_BACK_STOP` (implementation sections). It looks for the opening `MCQ_MARKER` line (`MCQ 1: Title`, `QUESTION 2:`, `Question 1.1.1: Title`, `MCQ Question 2.1`). An unnumbered `Question: …` line (`MCQ_QLABEL`) is question text, not a title, so the walk continues past it. The marker's text minus its numbering (`MCQ_TITLE_PREFIX`) becomes the title. A `Case Study N` marker (`MCQ_SECTION`) stays a page heading, because it is a TOC section. The blocks between the marker and the stem are the card's own setup.
    - **Case-study setup** (`_setup`): the scenario text before the question goes into the card's Scenario panel too.
      - It covers the blocks after the last `SETUP_SECTION` heading (`Case Study N`, `Scenario A:`) before the card.
      - For the first card on a page, it starts from the first `SETUP_START` label (`Scenario…`, `Context`, `Problem Statement`) after the page title, even above the first section heading (task-1-2).
      - Without a section, it covers the blocks after the previous card from the first `SETUP_START` label.
      - Only blocks after the last `SETUP_STOP` / `MCQ_BACK_STOP` block count, so a worked `Answer:` or a `Quick Reference` table isn't setup.
      - Label lines (`SETUP_LABEL`: `Scenario Context:`, `SCENARIO:`) are dropped and a `Scenario: ` prefix is stripped (`setup_lines`, also applied to the card's own setup).
      - Headings in the run that aren't labels (`MCQ Case Studies`, a section heading) render as page headings just before the card (`setup_out`).
      - Later cards in the same section, or on a page with a page-top scenario, get `setup_ref`: their Scenario panel links back ("Same scenario as Question k ↑", to `#mcq-k-scenario`) instead of repeating it.
      - A titled marker right above the setup (`MCQ Question 3: Title`, then the scenario, then a bare `MCQ Question 3`) becomes the title.
    - **Forward:** from the answer marker, stopping before `MCQ_EXPL_END` (`Implementation…`, `Developer…`, `Step N`, `BEFORE`, `File:`, `Code Example`, `Summary Table`, the next question or case study, `---`), a code/table block, or right after a `Key Principle:` line.
    - A code block or table is kept in the Why panel when a label or a line ending with `:` introduces it.
    - Explanation labels (`MCQ_LABEL`: `Inline Explanation:`, `Explanation (…):`, `Why others fail:`, `Why Wrong Options Fail:`, `Options:`) are replaced by the card's panels.
    - **Reasons go under the options** (`_place`), so every card reads the same way:
      - A line that names one option goes under it. These are the `MCQ_REASON` forms: `Why A fails: …`, `A (Incorrect): …`, `A) Incorrect — …`, `A - Wrong: …`, `B (scale instances): …` and `Option A …`. A line naming two options stays general.
      - General lines go under the **correct** option when they come before the first option's reason, or when no line names an option. On a multiple-response card they open the Why panel instead, so each correct option needs a reason line of its own (`Why B is correct: …`, `Option D is correct because …`, `C - Correct: …`).
      - General lines between two reasons continue the earlier one. So do lines after a reason that introduces a list (ends with `:`, or is only a label such as `**Why B succeeds:**`). A label-only reason is joined with the line after it, unless that line is a list item (`MCQ_LIST_ITEM`): then the label stays on its own line above the list.
      - The Why panel keeps only code and tables (with the line introducing them), `MCQ_WHY_EXTRA` lines (`Key Principle`, `Production Impact`, …) and what follows them, and general lines after the last reason.
      - With nothing left for Why, the panel says "The reason for each option is shown under it."
      - If the correct option has no reason but Why has content, the option says "Explained under Why, below."
      - Where the workbook gives no reason for a wrong option, it has none. The build line counts cards with a reason under every option.
  - `mcq_warnings()` reports markers with no options, answers that name no option (or one twice), MCQs with no explanation, MCQs with neither a title nor question text, and correct options with no explanation anywhere. For multiple response it also reports a question that doesn't say how many to select, a `Select N` that differs from the number of answers, fewer than N + 2 options, and a correct option without a reason of its own. The build line also counts option reasons, Why items, replaced labels, setups moved in and shared, and cards with a reason under every option.
  - `mcq_balance()` counts the tells that give an answer away: answer letters, the correct option being the longest, and the correct ÷ average-wrong length ratio. It also counts giveaway words in wrong options (`MCQ_GIVEAWAY`: discard, hide, ignore, just, always, never, …). It warns for a card over `MCQ_MAX_RATIO` (1.35, the official samples' maximum), a giveaway word, or a third card in a row on a page with the same answer. Multiple-response cards are counted apart (`stats["multi"]`): the ratio is the average correct over the average wrong option, "longest" means every correct option is longer than every wrong one, and the ratio warning uses the longest correct option.
  - `MCQ_LABEL` accepts a label wrapped in `**` (`**Inline Explanation:**`), so it doesn't show up as a reason.
  - **Card layout** (`render_mcq`), the same for every MCQ:
    - a top bar (`Multiple choice k of N`, or `Multiple response k of N` with "Pick 2 answers"; Reveal / Try again);
    - the title as an `<h2 class="doc-h mcq-title">` `Question k: Title`, which keeps the TOC and scroll-spy;
    - the step tracker (`MCQ_STEPS`: Scenario → Question → Your answer → Why);
    - then the panels:
      - Scenario: case-study setup or its `setup_ref` link, then the question's own setup. Only when there is one; otherwise the card gets `.no-scenario`.
      - Question.
      - Your answer: the options, each with its reasons, then one result line `p.mcq-result`. That line reads "Correct answer: B" plus the hedge; after a pick, app.js puts "✓ Correct: you picked B." or "✗ You picked C." in `.mcq-verdict`.
      - A multiple-response card (`.mcq--multi`, `data-answer="B,D"`, `data-select="2"`) says "Your answers" and has square letter chips. Every correct option carries `.is-correct`, and a `p.mcq-submit` row (a Check answers button and "0 of 2 picked") sits between the options and the result line, which reads "Correct answers: B and D" (`and_list`).
      - Why.
    - Each panel has the id `mcq-k-<key>`.
    - Setup and Why blocks render through `render_block`, so code keeps its notes, walk-through and copy.
    - Scenario, Question and Your answer share one look (`--surface`, the same border); Scenario text is in `--accent-text` (tables inside it stay `--text`). Only Why is green.
- **Practice assessments** (`assessment_pages`, `assessment_html`): one page per written form, slug `assessment-N`, group `ASSESS_GROUP`. The page has:
  - an intro with the exam format and a link to the official exam page (`EXAM_PAGE`), and the domain blueprint;
  - a sticky score bar (`#assessBar`);
  - each scenario as a TOC section (level 1) with its questions (level 2);
  - a results section (`#assess-result`) with tables per domain and per scenario.
  - Every question is drawn by `render_mcq(..., stats=ASSESS_STATS, extra=…)`. `extra` adds the "Official sample · Exam Guide Q n" badge in the top bar, a `.mcq-src` line under the result ("Domain 1 · Task 1.5 · Task 1.5, Question 3 ↗", linking to the card on its page), and `data-q/domain/task/scenario/kind` on the card. `ASSESS_STATS` keeps the site's own `mcq cards` line unchanged, and `mcq_balance` runs over each form's 60 in order (official samples exempt from the giveaway and length warnings, since they are verbatim).
  - The page JSON adds `items` (number, domain, task, scenario, source, answers). Its `blocks` hold the questions as plain text, so the assistant can read them.
- **Site-wide workflows** (`journey_pages`, `journey_html`, group `JOURNEY_GROUP` = "Workflows", slugs `workflow-1` … `workflow-5`, after the assessments, so the pager runs on from Assessment 5). `is_content(p)` tells workbook pages from assessments, workflows, cheat sheets and the Mindmap; use it wherever only the 36 content pages should count.
  - The flow is drawn by `render_flow()`. A step with `to` gets the id `wf-n`, a page chip (`.flow-ref`: "3.1", "S2", from `page_ref()`) and an `a.flow-go` to that page; the figure gets `.flow--pages` (lane labels above the lanes, a faster `--flow-step`). Steps without `to` render exactly as before.
  - `render_choice()` draws a decision. A tree goes to `render_tree()` (`figure.tree#d-<id>`): kicker, domain, Walk it and Replay; the question as an `h3.doc-h` (so the TOC and scroll-spy see it); then `ol.tree-rungs`, one rung per answer: the check (`.tree-check`, numbered, or "Otherwise") with a No line down to the next one (`.tree-no`, inside `.tree-left`), a Yes arrow (`.tree-yes`) and the answer (`.tree-ans`: name, when, the code via `render_snippet()`, the page chip with its step). Under 640px of container the answer drops under its check. An old-style card is `figure.choice`: a branch to the option boxes, then the trap.
  - The page JSON keeps each decision as plain blocks (`decision_blocks`): each check with its answer, the answer's code as a code block, the trap.
  - A workflow page has the flow, "Decisions on this path" and "Pages on this path"; Workflow 5 has a section per domain. Its JSON keeps the flow in `workflows` and the decisions as plain blocks, so the assistant reads both.
  - Every content page gets a "Where this fits" line under its source line (`render_fits`): the workflows and step numbers that link to it (`workflow-N.html#wf-n` as the builder writes it, published as `<page-name>/workflowN#wf-n`; ringed by `:target`) and its decisions on Workflow 5.
  - The home page lists them as a "Workflows" card group, with steps and decisions counted on each card.
- **Cheat sheets and the Mindmap** (`extra_pages`, after the workflows; empty without `content/concepts.json`):
  - `cheat_html`: one page per domain, slug `cheatsheet-N`, group `CHEAT_GROUP` = "Cheat Sheets". The last-hour review, then per task (`section.cs-task#t-1-5`, a TOC entry) the boxes Know (concepts with their k/s ref), Use when (each decision with an answer that opens this page, drawn as a compact yes/no tree: `render_tree(..., mini=True, here=slug, full=…)`, `.tree--mini`, no code and no id, this task's answers marked `.is-here` "This task", a "Full tree with code" link to Workflow 5, Walk it and Replay, and the decision's trap at the end), Anti-pattern → fix and Exact names. The mini tree's question is a `p.choice-q.tree-q`, not a `.doc-h`, so the TOC and scroll-spy ignore it. A Print button (`.cs-print`) and print CSS fit a domain on a few A4 pages.
  - `mindmap_html`: one page, slug `mindmap`, group `MINDMAP_GROUP`. A root, a spine to each domain (`section.mm-dom`, colour `--dom-N`), a card per task (`section.mm-task#m-1-5`) with its explainer lanes (`render_lanes(..., page=slug, anti=ANTI_LANE)`: a step whose code marks it opens `task-x-y.html#step-n` (published as `<page-name>/taskX<letter>#step-n`, see `URLS.md`); "Before" lanes are styled as the mistake), its concepts and anti-patterns, and chips to its decisions and cheat sheet. Then the case studies, each with its flow and chips for the tasks its assessment questions test (`SCENARIO_TASKS`). TOC: domains, then tasks.
  - `render_lanes()` is the lane markup factored out of `render_flow()` (explainers render byte for byte as before). `page_html` records each page's marked steps in `LINKED_STEPS` for the Mindmap and the link checks; content pages render first, so they are filled in time.
  - "Where this fits" on a task page also links to its cheat sheet block and Mindmap card.
  - The home hero links to the Mindmap ("See the whole map").
- **Live examples and Exercises** (`LIVE_EXAMPLES`, `EXERCISES`): the runnable code pages built by `../ccaf-live/build_live.py`, read here from its `pages.json` files for their titles and page counts. Each scenario gets a sub-link in the left menu (`live_nav`) and a button on its page (`live_button`); the exercises are a menu group and home-page cards right after the Scenarios (`exercises_nav`, `exercises_cards`, placed by `group_after`).
- **Guides** (`GUIDE_GROUP`, `GUIDE_LINKS`): two site pages outside this library, `/project-kickoff/` and `/ccaf-code/`, listed after the Cheat Sheets in the left menu (`guides_nav()`, added by `render_nav`) and as a card group on the home page (`guides_cards()`). They are not pages of this library (no slug, no JSON); their links are absolute and the strict build checks them. Both pages copy this library's fonts, colour tokens and type scale and share its theme key `localStorage['ccaf-theme']`. The project guide also wears this library's frame (top bar and left menu): the root `build.py` (`kickoff_page()`) copies the menu from the built `site/index.html`, so a change to `render_nav` shows there too; keep the `rail-left`/`rail-inner` markup it looks for.
- Fonts: Inter and JetBrains Mono load from Google Fonts through a `<link>` in `SHELL` (the site's only network dependency); offline, the `--sans`/`--mono` stacks fall back to system fonts. `font-size-adjust: 0.5` on `body` keeps the px sizes tuned for Segoe UI; change it, not the px sizes, to scale all text. Middle-pane text uses the type-scale tokens in `:root` of `app.css` (`--fs-read` 14px prose, `--fs-small` 13px secondary reading text, `--fs-meta` 12px buttons/chips, `--fs-label` 11.5px uppercase labels, `--fs-tiny` 11px numbers); use them for new screen rules rather than one-off px, and keep reading text at 13px or more. The `@media print` rules keep their own pt sizes. The AZ libraries' `app.css` share the same tokens. The inline head script adds `html.js`.

**`site/assets/app.js`: client-side code.** Nav filter (`/` to focus), theme (`localStorage['ccaf-theme']`), scroll-spy, copy buttons, explanations toggle (`localStorage['ccaf-notes']`), walk-through player, explainer flows, ←/→ for previous/next page, and an "Ask about this page" panel.

- **Copy** joins only the `.ln` lines, so the clipboard gets the original code without explanations.
- **Walk-through:**
  - It steps through a block's `.note[data-from]` ranges, lighting those lines and dimming the rest, with a sticky caption bar.
  - Its keydown handler is registered in the **capture** phase and calls `stopImmediatePropagation()`, so ←/→/Esc drive the player rather than the pager or drawers.
- **Explainer flows** (ported from CCAF-2):
  - Each flow plays once, the first time it is 35% visible or fills half the screen; Replay runs it again. The animation is CSS (`.is-armed` → `.is-playing`), off under `prefers-reduced-motion`.
  - `fitFlow()` (on load and through a `ResizeObserver`) adds `.is-stacked` when a step box would be narrower than ~110px, so lanes run top to bottom. On a laptop with both side panels, lanes of 5–6 steps stack. Without JS (`html:not(.js)`) every flow is stacked.
  - Clicking a linked step follows `#step-n`, switches explanations back on if they were off, and makes that note and its lines glow briefly (`.is-flash`). On the workflow pages a step links to another page and the browser just follows it.
  - Decision cards (`.choice`) and trees (`.tree`) share the flows' arm-and-play observer and Replay handler (`players`): on a tree the question lights, then each rung in turn (`--i`): the check, the Yes arrow and answer, the No line down; the trap comes last. Cheat-sheet blocks (`.cs-block`) and Mindmap cards (`.mm-block`) are players too: they fade in and draw their branch. `fitFlow()` ignores label widths on `.flow--pages` and `.mm-flow`, whose labels sit above the lanes.
  - **Walk it** on a tree (`.tree-walk-btn`, shown by JS) stops the animation and asks the first check (Yes/No buttons, `.tree-walk`): Yes lights that answer (`.is-chosen`) and dims the later rungs, No dims the answer and asks the next check; reaching the fallback chooses it. Pressing Walk it again, or Replay, ends the walk.
  - The scroll-spy measures headings with `getBoundingClientRect()`, so a `.doc-h` inside a positioned box (trees, the Mindmap) is placed correctly.
- **MCQ cards:**
  - Without JS (and in print), a card is static: every panel and reason shows, and the correct option is marked.
  - With JS, every card gets `.is-armed`, which dims the steps and hides the answer, the option reasons and the Why panel.
  - It gets `.is-in` when it scrolls into view (same trigger as flows). Steps 1–2 light up in turn, the panels and options stagger in (`--i`), and step 3 pulses.
  - A pick or Reveal adds `.is-revealed`. Wrong option buttons dim and strike through one by one (`--w`, `--mcq-beat`), and the correct one lights up after `--wrong` beats (`--mcq-after`). Then step 4 lights, the reasons and result fade in, and the Why panel opens. The pick is marked ✓/✗.
  - **Multiple response** (`data-select`): a click toggles an option (`.is-chosen`, `aria-pressed`), at most N at a time. At N the card gets `.is-full` and Check is enabled. Check reveals and grades the set, and only the exact set counts as right: "✓ Correct: you picked B and D." or "✗ You picked B and C (1 of 2 right)." followed by the correct letters. Correct options light up in turn (`--c`), and a correct option the reader missed gets a dashed edge. Reveal without Check clears the picks and grades nothing. Without JS the Check row is hidden and every correct option is marked.
  - Clicking a tracker step scrolls to its panel (Why goes to the options until the question is answered). Try again resets the card and replays the stagger.
  - All the timing is CSS ("mcq cards" in `app.css`, tokens `--correct-*` / `--wrong-*` in both themes). Under reduced motion the states change instantly.
  - This code sits above the `#ccaf-page` return.
- **Practice assessments** (above the `#ccaf-page` return too):
  - `mcqReveal` dispatches a bubbling `ccaf:mcq` event (`{letters, right}`) on every card; the controller listens on assessment pages only.
  - The first answer to each card is scored. Reveal without a pick counts as wrong, and Try again lets the reader retry without changing the score.
  - The score bar shows answered, correct and %, and elapsed time against 120:00. The results tables fill in per domain and per scenario, with "To review" links to the missed questions.
  - Progress is kept in `localStorage['ccaf-assess:<slug>']` as `{start, end, a: {q: {p, ok}}}` and replayed on load with the animations off (`.is-instant`). Reset asks first, then clears it and resets every card.
  - Without JS the score bar and results are hidden and every card is static.
- **Assistant:** the panel calls OpenAI, Anthropic, Groq, Gemini, or xAI **directly from the browser**, with the page text (`CCAF.text()`: the explainer first, then the blocks, cut to 12k characters) as the system context. Keys stay in memory, or in `localStorage['ccaf-ai']` if the user ticks "Remember". The key used is the in-memory one first, then the `localStorage` one, then the baked-in `#ccaf-config`.

- The file is one IIFE with early `return`s. It returns when there's no `#ccaf-page` (the index page) and when the AI panel elements are missing. Code below the page-data section therefore runs only on content pages; the ←/→ pager handler is there. Anything the index page needs, such as the notes toggle, the walk-through or the explainer flows, must stay above that line.
- The Claude provider defaults to `claude-sonnet-5-5` with `max_tokens: 8000`, because thinking tokens count toward `max_tokens`.

**`.env` key baking.** If `GEMINI_API_KEY` is set in `.env`, `build_site.py` writes it into every generated page as `<script id="ccaf-config">` and prints a warning. `GEMINI_MODEL` overrides the model (default `gemini-2.5-flash`). Any `site/` built with a key must stay private. Leave the variable empty for a site with no key.

**`xlsx_to_pdf.py`: PDFs.** Uses the same `parse_sheet` and renders with reportlab (multi-line prose blocks become one paragraph per line): code on a black background, tables with weighted column widths, one PDF outline entry per sheet. reportlab cuts codepoints to 16 bits, so emoji outside the Basic Multilingual Plane are drawn with Pillow as PNGs in a temp dir and placed inline. Other glyphs missing from the main font fall back to Segoe UI Symbol. `unmarkup()` reverses the markup for the round-trip audit.

- `code_with_notes()` returns two lists:
  - the lines to draw: source lines plus explanation lines from `note_markup()`, in the comment blue;
  - the source markup only, which is what the audit checks.
- Sheets the site knows also open with their explainer: "How it works: title", Problem, How it's solved, and the flow with one lane per line. Neither explanations nor explainers are audited.
- `build_assessments()` writes a third PDF, `CCAF Practice Assessments.pdf`, from the same data as the site's assessment pages (`build_site.collect()` + `load_assessments()`; forms still pending are left out). It prints `assessments: 5 forms, 300 questions`.
  - Per form (level-0 bookmark): the format line, then each scenario (level-1 bookmark, `S_SECTION`) with its intro and its questions, numbered 1–60 as on the site. Each question has a grey source line (domain, task, site card / official sample / written for the form), its setup (code without explanation lines, which could give the answer away), the stem with "(Select 2.)" where needed, and the options with no answer marked.
  - Then the form's answer key on a new page (level-1 bookmark): the answer letters, every option marked ✓/✗ with its reasons under it, and the Why items. `` `code` `` spans from in-code cards use the mono font (`md_markup`, like `inline_md`).
  - It isn't workbook text, so it isn't audited; `collect()` parses the sheets again, so `build_assessments()` restores `PARSE_STATS` to keep the audit counts honest.

**Duplicated logic.** Several things are defined in two places, so change both copies together:
- `BOOKS` and the empty-column pruning for tables are copied in `build_site.py` and `xlsx_to_pdf.py`.
- AI providers: `PROVIDERS` in `app.js` (endpoint, wire format, default model) and the `<option>` list in `AI_PANEL` in `build_site.py`.
- Code colours (CCAF-2's): white code, and comments and explanation lines in the same blue `#79B8FF`, are `--code-fg` / `--code-comment` in `app.css` and `CODE_FG` / `COMMENT_FG` / `NOTE_FG` in `xlsx_to_pdf.py`.
- The explainer and flow CSS/JS were ported from CCAF-2 (`manzill-surolia/CCAF-2`); its sample format is described in that repo's `samples/README.md`. When changing shared behaviour, consider porting the change there too.

## Deployment

- `.github/workflows/pages.yml` runs on every push to `main` (and on manual dispatch). It installs `requirements.txt` on Python 3.14, runs `build_site.py`, and deploys `site/` to GitHub Pages. The source repo is private, but the Pages site is public (the account is on GitHub Pro).
- Generated output (`site/index.html`, the section folders, `site/data/`) is gitignored because CI rebuilds it. In edu, CI is the repo root's `.github/workflows/pages.yml` (`python build.py --strict`), which publishes this library at https://edu.manzill.com/CCAF/. Commit changes to the workbooks, the scripts, `content/`, or `site/assets/`. `.backup/` (local snapshots taken before bulk edits) is gitignored. The three PDFs are committed but not published: Pages deploys only `site/`.
- **The public build is keyless.** CI has no `.env` and no secrets. A guard step fails the run if any page contains `id="ccaf-config"`. Don't add a `GEMINI_API_KEY` secret or env var to the workflow. Visitors paste their own key in the panel, which defaults to Gemini `gemini-2.5-flash`.
- Pushing: credentials aren't stored, so pass `GITHUB_PAT` for each push as an `http.extraheader`. Never put it in the remote URL.
