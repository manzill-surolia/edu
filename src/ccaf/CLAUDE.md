# CLAUDE.md: the CCAF library (`/CCAF/`)

Two workbooks of Claude Certified Architect — Foundations study material (`CCAF Cases.xlsx`, `CCAF Tasks.xlsx`) are the
only source of the study text; hand-written layers live in `content/`. `build_site.py` writes the library's own pages
into `site/`: the home page, the six practice assessments, the three for the Associate exam and the Final Cheat Sheet.
The scenarios and task statements have no page here: the menu opens their code pages, which
`../ccaf-live/build_live.py` writes. The root `build.py` runs both and copies them into `_site/CCAF/`; CI is the root `.github/workflows/pages.yml`.

## Commands (from the repo root)

- `python build.py --strict` builds everything; `python serve.py` previews (links have no `.html`, so not from disk).
- `python src/ccaf/xlsx_to_pdf.py` (needs `src/ccaf/requirements.txt`) is the parser audit: it renders the workbooks
  to PDF, inverts each fragment's markup (`unmarkup()`), compares it with the parsed text and exits 1 on a mismatch.
  It doesn't catch segmentation changes (prose ↔ code ↔ heading): diff `site/data` before and after instead. Missing
  content shows only as a gap between the "audited fragments" and "populated source cells" counts. The PDFs are local
  output, not committed; on Linux it falls back to DejaVu fonts.

## What the build prints, and the targets

- `pages: 36 + 6 practice assessments + 3 for the Associate exam`; `final cheat sheet: 172 exact names · 15 exam traps · 150 anti-patterns`.
- `explanations: N/428 code blocks annotated`: 0 missing, 0 stale, 0 uncovered lines after any workbook or parser
  change. `explainers: 37 specs` (`content/workflows.json`, drawn only in the PDFs).
- `mcq cards: 148 (standard 141, inside code 4, verdict 3; 6 multiple response)` and no `mcq warning:`. `mcq balance:`
  on the 142 single-answer cards: each letter 20–30%, correct option longest ≤ 40%, median correct ÷ wrong length
  ≤ 1.15, 0 giveaway words. Multiple response: correct options all longest in 0 cards, median ≤ 1.15.
- `assessments: 6 forms, 360 items written (148 site, 12 guide, 200 new), 0 still to write; repeats 0; unused 0`, and a
  line per form. A form: 60 items, all 30 tasks (1–3 each), all six scenarios (8–13 each), D1 16 · D2 11 · D3 12 ·
  D4 12 · D5 9, 4 multiple response, 14 of each letter, longest ≤ 22/56, median ≤ 1.15, giveaways 0, no neighbours
  on the same task or scenario, no `assessment warning:`. Adding or removing an MCQ in a workbook shifts the card
  numbers in that page's assessment `ref`s; the `check` warning catches it.
- `associate assessments: 3 forms, 210 items (3 guide, 207 new)` and a line per form: 70 items, 21 skills, D1 11 · D2 14 ·
  D3 10 · D4 13 · D5 10 · D6 12, 6–7 multiple response, 15 or 16 of each letter, longest ≤ 40%, no `associate warning:`.
- `concepts: 30 tasks, 248/248 guide items covered`, no `concept warning:`. `course: 136 lectures` unless the .docx changes.

## Parser (`ccaf_parse.py`, shared by the site and the PDFs)

Each sheet is a markdown-like document, one line per row; no cell holds a newline.

1. Rows are `blank`, `single` or `table` (2+ cells). `fmt_value` reproduces what Excel displays.
2. Two or more blank rows end a section; one blank row stays inside it.
3. Consecutive `table` rows form a table. Other lines are `heading` / `prose` until the first `is_code()` line;
   **from there everything is one code block** until `_code_end()` finds prose again: a `CODE_BREAK` line (`Step N:`,
   `Correct Answer`), or after a blank row a column-0 `PROSE_RESUME` line, a plain sentence once the run has shown
   `STRONG_CODE`, or a short capitalised label (`PROSE_LABEL`) — never while a string, comment or bracket is open.
   `NOT_CODE` is the escape hatch for false positives; `LABEL` stops `key: value` firing on `Situation: …`.
   `NUMBERED_HEADING` headings may run to 220 characters, others to 110.
4. `mine_meta(lead_lines(ws))` reads serial, title, group and sort key ("Scenario N: …", "Task X.Y"). Sheets it can't
   identify are left out of the site (the PDFs keep them).
5. `comment_spans()` splits code lines into code and comment runs, language-aware (`//` is floor division in Python,
   `#` a private field in JavaScript, strings are never comments); joining the runs gives back the exact line.

A change to these heuristics changes the site and the PDFs at once, and can move code-block boundaries (stale notes).

## Teaching layers (`ccaf_content.py`, `content/`)

- `annotations/<slug>.json`: `{blocks: [{hash, first_line, summary, notes: [{from, to, text}]}]}`, keyed by
  `block_hash(lines)`, so an edited code cell makes its entry stale, not misplaced. Every line where `needs_note()` is
  true must be inside a note. Keep each file's own format (indent, trailing newline) when editing by script.
- `mcq-style.md`: how every question is written. Follow it for any new or changed question.
- `assessments/`: `scenarios.json`, `guide-samples.json` (the guide's 12 sample questions, word for word, badged
  "Official sample · Exam Guide Q n") and `assessment-1..6.json`. An item is a site card `{"ref": "task-1-5#3",
  "domain", "task", "check"}`, `{"guide": n}`, a written question `{id, domain, task, title, setup, stem, select?,
  options: [{letter, text, why}], answers, why}`, or a `{"todo": true}` slot (the form is then not built). Every item
  has `scenario` (1–6): tag what the question is about. Form 6 is about the code pages and names its file in `source`.
  No question appears twice across the six.
- `associate/` (`associate.py`): the Associate exam (CCAO-F): `blueprint.json` (its guide's domains, weights and 21 skills,
  and a form's questions per domain), `guide-samples.json` (the guide's 3 samples, word for word) and
  `assessment-1..3.json`, whose questions have a `skill` ("2.3") in place of a task and a scenario.
- `concepts.json`: the Final Cheat Sheet's data (`final_sheet.py`): `{about, guide: {"1.1": [k, s]}, domains: {"1":
  {summary, lastHour}}, tasks: {slug: {concepts: [{ref, text, to}], antipatterns: [{mistake, why, fix, to}], exact:
  [{name, note}]}}}`. One concept per guide Knowledge/Skills item, in our own words (no 8-word run may match the
  guide); ≥ 2 anti-patterns per task; 6–8 last-hour lines per domain. `to` is a task or scenario slug (it leads to its
  code page) or a live-project file (`live-example5#/REVIEW.md`). Keep each line true to the code it links to.
- `course-map.json`: which task each course-guide lecture goes under (`course_merge.py`; the build fails on a lecture
  missing from it). `course/` holds the guide's .docx (no script makes it, so it can't be regenerated) and the lecture
  samples (`course/CLAUDE.md`).
- `workflows.json`: the explainers the PDFs draw, `{workflows: {id: {title, pages, problem, solution, lanes: [{label,
  steps, loop}]}}}`. Steps are numbered by `load_workflows()`: never write numbers into step text. 1–4 lanes of up to
  6 steps, steps ≤ 42 characters, labels ≤ 24 with no colon, every lane labelled when there are several.
- The exam guide's own text appears only where chosen: the 12 sample questions, the scenario and exercise texts
  (`../ccaf-live/briefs.json`) and the task statements' bullets (`../ccaf-live/tasks.json`). Never publish the PDF.
- Deliberate BEFORE / anti-pattern examples keep the mistake they teach; fix only incidental bugs in them.

## The pages (`build_site.py`)

- `collect()` parses both workbooks into page dicts (slug from serial: `task-1-1`, `scenario-3`). `main()` passes the
  scenarios and tasks to `Site` as `moved`, so links to them lead to their code pages (`code_href`).
- `site/data/index.json` and `site/data/pages/<slug>.json` (the assessments and the Final Cheat Sheet) are the
  canonical output; each page also embeds its JSON as `#ccaf-page`. Everything under `site/` but `site/assets/` is
  rebuilt every run. Addresses come from `../sitekit.py` (root `URLS.md`); a CCAF page has only its current address.
- `SHELL` is a `str.format` template (literal braces doubled); `AI_PANEL` / `AI_TOGGLE` are plain strings.
- **MCQ cards** (`find_mcqs()` in `ccaf_content.py`, `render_mcq`) anchor on the answer marker (`MCQ_ANSWER`), widen
  back to the question and its case-study setup (`_extend`, `_setup`) and forward over the explanation, and put each
  reason under its option (`_place`). A multiple-response marker names several letters and the question says how many
  to select (`MCQ_SELECT`). `mcq_warnings()` and `mcq_balance()` (`MCQ_MAX_RATIO` 1.35, `MCQ_GIVEAWAY`) feed the report.
  Card panels: Scenario, Question, Your answer, Why; ids `mcq-k-<key>`.
- **Practice assessments** (`assessment_pages`, `assessment_html`): title `ASSESS_TITLE`, so `/CCAF/full-syllabus/
  assessment<N>`. Nothing between the title and Question 1 but the score bar; each card has a scenario tag and a source
  line; a results section per domain and scenario with `EXAM_PAGE`. Keep it that way. The Associate's (`associate_pages`,
  `associate_html`, slug = address `associate/assessment<N>`) share `assessment_shell`, with no scenario tag and results
  by domain only. `BRAND` / `associate.BRAND` is the name in the top bar and the page title.
- **Menu:** Scenarios, Domain 1–5 (task statements), Exercises (`live_nav`), Practice Assessments · CCAF-Architect,
  Practice Assessments · CCAF-Associate, Final Cheat Sheet.
  Code pages' "← CCAF-Architect Library" returns to `/CCAF/#nav-<entry>`. `live_page()` / `href_of()` accept `live-example`,
  `exercise` and `live-domain` links (`live-domain1#/hooks/normalize.py`).

## Assets (`site/assets/app.css`, `app.js`, hand-written; `?v=` is their content hash)

- Inter and JetBrains Mono come from Google Fonts (the only network dependency). `font-size-adjust: 0.5` on `body`:
  change it, not the px sizes, to scale all text.
- Type scale tokens in `:root` (`--fs-read` 14px, `--fs-small` 13px, `--fs-meta` 12px, `--fs-label` 11.5px,
  `--fs-tiny` 11px); reading text ≥ 13px; the left menu's labels `--nav-label` at ≥ 7:1. `@media print` keeps its pt.
- `app.js` is one IIFE that returns early with no `#ccaf-page` (the home page): anything the home page needs stays
  above that line. MCQ cards are static without JS; with JS they arm, reveal and grade (multi-response: exact set).
  Assessments score the first answer per card into `localStorage['ccaf-assess:<slug>:<form>']`.
- The assistant calls the provider from the browser with the visitor's key (`PROVIDERS` in `app.js` and the `<option>`
  list in `AI_PANEL`: change both). A `GEMINI_API_KEY` in `src/ccaf/.env` is baked into pages as `#ccaf-config` for
  local use only; the root build fails on such a page, so CI stays keyless.
- Kept in step by hand: `BOOKS` in `build_site.py` and `xlsx_to_pdf.py`; code colours `--code-fg` / `--code-comment`
  (`#79B8FF`) in `app.css` and `CODE_FG` / `COMMENT_FG` / `NOTE_FG` in `xlsx_to_pdf.py`.
