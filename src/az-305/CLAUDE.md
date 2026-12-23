# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

This repo is a static study site for **AZ-305: Designing Microsoft Azure Infrastructure Solutions**. It works like the CCAF site (`manzill-surolia/CCAF`), with one difference: there are no workbooks. All study text is hand-written JSON in `content/`. `build_site.py` renders that JSON into `site/`, and GitHub Actions publishes `site/` to GitHub Pages on every push to `main`. The repo is private; the Pages site is public.

The site covers both the AZ-305 prerequisites learning path (6 "Foundations" pages) and every skill group of the exam's skills outline (12 pages). It adds 6 case studies, practice questions, decision trees, site-wide workflows, cheat sheets, a mindmap and timed practice exams.

## Commands

Python 3.12+, standard library only (`requirements.txt` is empty on purpose).

```bash
python build_site.py              # build site/index.html, site/<section>/*.html, site/data and print the report
python build_site.py --strict     # same, but exit 1 on any warning (CI runs this)
python build_site.py --only=2.1,S3  # check just those pages; writes nothing
```

- Open `site/index.html` straight from disk (`file://`); no server is needed. `.claude/launch.json` serves `site/` on port 8766.
- The build report is the test suite. It must show:
  - every exam skill with a tagged section (`skills: 49/49`)
  - every code block annotated, with 0 uncovered lines
  - the `mcq balance` targets met
  - 0 `warning:` lines
  - workflow, concept and assessment checks clean

## Content (`content/`)

- `skills.json`: the exam outline, kept as objective names only. It fixes the domains (1–4), the skill-group ids (`1.1`…`4.4`), the skills each task page must cover and the six prerequisite modules (`F.1`…`F.6`). It also holds the exam's metadata: the pass mark of 700 and the 100-minute timer.
- `pages/<id>.json`: one page each.
  - **Ids and slugs:**
    - `F.n` → `found-n`, group "Foundations"
    - `d.n` → `task-d-n`, group "Domain d · …"
    - `Sn` → `scenario-n`, group "Case Studies"
  - **Format:** see `content/WRITING.md`, with `pages/1.1.json` as the reference page.
  - **Blocks:** `h` (with `skill` on task pages), `p`, `ul`/`ol`, `table`, `exam`/`tip`/`warn` callouts, `code` (with inline `notes`), and `mcq`.
  - The explainer (problem, solution, lanes) is inline in the page.
  - A code note starting `Step n:` anchors explainer step n (`#step-n`).
- `mcq-style.md`: how every question is written. Follow it for any new or changed MCQ.
- `journeys.json`: the site-wide workflows (`workflow-1`…) and the decision trees (`choices`):
  - Each tree is a set of yes/no checks (`steps`), plus an `otherwise` answer.
  - Each answer has `when`, `to` (a page slug) and a short code example.
  - The last workflow has `"choices": "all"`.
  - Every content page must be linked from a step, an answer or a workflow's `scenarios`.
  - Domain `0` means Foundations.
- `concepts.json`: the exam layer behind the cheat sheets and the Mindmap:
  - Per page: `concepts`, which needs one concept per exam skill (`2.1.s3`) or 3 or more for Foundations (`F.2.k1`); `antipatterns` (2 or more, each with `mistake`/`why`/`fix`/`to`); and `exact` names.
  - Links (`to`): a page slug, `slug#step-n` (a marked explainer step) or `slug#sN` (the heading tagged with skill N).
  - Per domain (`0`–`4`): a `summary` and 6–8 `lastHour` lines.
  - Cheat sheets draw each page's "Use when" as compact yes/no trees (`render_tree(..., mini=True, here=slug, full=…)`): no code, this page's answers marked, the trap at the end, and a link to the full tree on the last workflow.
- `assessments/assessment-N.json`: the practice exams.
  - **Form:** 50 items each, with domain quotas D1 14 · D2 11 · D3 9 · D4 16, two case-study sections of 7 items and 5 multiple-response items. No item repeats across forms.
  - **Items:**
    - `{"ref": "task-2-1#3"}`: the 3rd card on that page. Case-study cards carry their own `task`.
    - A new question, in `make_mcq`'s shape, with `task`.
    - `{"todo": true}`: a slot not yet written. A form with any open slot is pending and gets no page.
  - **Page** (`assessment_html`): nothing comes between the title and Question 1 but the score bar: no intro, source line, "On this page" or section headings. Keep it that way. Each case-study question has a tag (`details.mcq-scn`) that opens the case study's intro and link; general questions have none.

## Code

- `az_content.py`: loads and checks everything above.
  - `load_pages`, `make_mcq` (the authored MCQ → the dict `render_mcq` draws), `mcq_shape_warnings`, `mcq_balance`.
  - `load_journeys`/`journey_warnings`, `load_concepts`/`concept_warnings`, `load_assessments`.
  - `comment_spans(lines, lang)` splits code lines into code and comment runs, per language: `#` for bash, PowerShell and YAML; `//` for Bicep and KQL; none for JSON.
- `build_site.py`: renders the pages. It is forked from CCAF's renderer, so the markup matches `site/assets/app.css` and `app.js`. The parts:
  - blocks, `render_code` (notes, walk-through, step anchors) and `render_mcq` (cards)
  - `render_flow`/`render_lanes` (explainers) and `render_tree` (decisions)
  - assessment, workflow, cheat sheet and mindmap pages
  - `SHELL` and `AI_PANEL`
  - **`SHELL`** is a `str.format` template, so literal braces are doubled.
  - **Payload:** each page embeds its JSON as `#az-page`, with MCQs flattened to plain text so the AI panel can read them.
- `site/assets/app.css` and `app.js`: hand-written and ported from CCAF.
  - **CCAF names changed:**
    - localStorage keys: `ccaf-*` → `az305-*`
    - element ids: `#ccaf-page` → `#az-page`, `#ccaf-config` → `#az-config`
    - JS global: `window.CCAF` → `window.AZ`
    - event: `ccaf:mcq` → `az305:mcq`
  - **Added:** the AZ-305 rules at the end of `app.css` (lists, callouts, the objectives box, sources, the hero's domain weights).
  - **Duplicated:** the AI providers are listed in both `PROVIDERS` (app.js) and the `<option>` list in `AI_PANEL`. Change both together.

## Deployment

- `.github/workflows/pages.yml`: on a push to `main`, it runs `python build_site.py --strict`, checks that no page embeds an API key (`az-config`), then deploys `site/`.
- Generated output (`site/index.html`, the page folders, `site/data/`) is gitignored. In edu, pages are published by the pattern in the repo root's `URLS.md` (`task-1-1` → `/AZ-305/identity-governance-and-monitoring/logging-and-monitoring/domain1a`, `found-5` → `/AZ-305/foundations/microsoft-cloud-adoption-framework/foundation5`); the rules live in `../sitekit.py`.
- A local `.env` with `GEMINI_API_KEY` bakes a key into the pages. Never publish such a build.

## Rules for content

- **Our own words only.** Never copy Microsoft Learn prose. Facts, names and objective titles are fine. Every page links its Microsoft Learn sources.
- **Current names.** Use Microsoft Entra ID, Defender for Cloud, the Azure Monitor Agent and so on. Check limits and SKUs on learn.microsoft.com before you write them.
- **Invented company names in case studies.** Never Microsoft's sample names: Contoso, Fabrikam, Northwind and so on.
