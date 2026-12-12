# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

This repo builds a static study site under `site/` from `CCA-F_Course_Content_Guide.docx`, the lecture index for the Claude Certified Architect — Foundations course. The Word document is the only source of truth for course content. Sample code for each lecture lives in `samples/` (see `samples/README.md`); a lecture with no sample shows a placeholder.

The site's navigation, layout and CSS are copied from the sister repo `manzill-surolia/CCAF` (the Case & Task Library, https://manzill-surolia.github.io/CCAF/). The source repo `manzill-surolia/CCAF-1` is private. The site is published at https://manzill-surolia.github.io/CCAF-1/.

There are no tests, no linter and no dependencies: the build uses only the Python standard library. `CCAF-Course-Structure.md` is a reference copy of the public Udemy outline. The build does not read it.

## Commands

```powershell
python build_site.py   # regenerate site/pages, site/data, site/index.html
```

- You need Python 3.12 or newer. CI uses 3.14. On Windows, if `python` opens the Microsoft Store alias, run `py build_site.py`.
- The site works from `file://`: open `site/index.html` directly. To serve it over HTTP instead (for a browser preview), run `py -m http.server 8000 --directory site`. `.claude/launch.json` holds that configuration and is gitignored.
- The build prints counts of pages, lectures, blocks, samples and explainers. It also lists the sampled lectures that don't have a Problem/Solution/Flow header yet. Expect `pages: 23` and `lectures: 136` unless the document changes.
- The build fails in three cases: the number of lectures parsed differs from the number of `L_*` bookmarks; a Heading 1 has a bookmark other than `OVERVIEW`, `SYLLABUS`, `INDEX` or `P*`; or an `L_` Heading 3 doesn't start with a lecture ref.

## Architecture

**`guide_parse.py` parses the .docx with `zipfile` and `xml.etree`.** The structure comes from the document's bookmarks, not from guessing at the text:

| Bookmark | What it is | Becomes on the site |
|---|---|---|
| `OVERVIEW` | Course & Exam Overview | a page |
| `P0`–`P6` | parts (Introduction, Domain 1–5, Practice Exams) | nav groups |
| `M_<code>` | modules (Heading 2) | a page each |
| `L_<code>_<nn>` | lectures (Heading 3) | sections of a module page |
| `SYLLABUS`, `S_D1`–`S_D5` | exam syllabus and its domains | a page, plus its headings |
| `INDEX` | A–Z lecture index | a page |

**Domain numbering differs between the parts and the syllabus.** Parts, module codes and `samples/` folders use the course's numbering. The syllabus (`S_D1`–`S_D5`) uses the exam blueprint's, which swaps domains 2–4:

- course Domain 2 (Tool Design & MCP) is exam D4;
- course Domain 3 (Claude Code) is exam D2;
- course Domain 4 (Prompt Engineering) is exam D3.

Both sides match their sources, so don't "fix" either one.

The parser classifies paragraphs with these rules, in this order. The first match wins:

1. **Lecture headings:** Heading 3 paragraphs with an `L_` bookmark, in the form `<ref>   <title><TAB><duration>`. A Heading 3 with no `L_` bookmark goes on to the rules below.
2. **Stats lines:** the first plain paragraph after a part or module heading becomes that part's or module's `meta`.
3. **Quiz and practice-exam lines:** paragraphs shaded `FBEFEA` that start with `QUIZ:` or `PRACTICE EXAM:`.
4. **"No description provided…":** becomes muted prose, not a note, even though it's italic in Word.
5. **List items:** paragraphs with `numPr` set.
6. **Sub-headings:** all-bold paragraphs.
7. **Notes:** all-italic paragraphs.
8. **Prose:** everything else.

So a bold list item stays a list item, and a bold-italic line becomes a sub-heading.

Other parsing rules:

- **Word-only text:** `WORD_ONLY` drops sentences that only make sense inside Word (Table of Contents, bookmarks, page numbers). `WORD_ONLY_COLUMNS` drops the index table's "Page" column.
- **Links:** table cells keep their hyperlink anchors. `build_site.py` turns them into links through the bookmark → `[slug, id]` map.
- **Ids:** lecture ids come from the bookmarks (`L_1A_01` → `l-1a-01`), so deep links such as `1a.html#l-1a-01` stay stable.
- **Slugs:** page slugs come from the serial (`1a`, `px`). `M_0` gets the serial `Intro` (`MODULE_SERIAL`), so its slug is `intro` and its sample folder is `samples/Intro/`. The index page's slug is `lecture-index`.

**`build_site.py` builds the static site.** It started as CCAF's `build_site.py` and keeps that file's conventions:

- `site/data/*.json` is the canonical output. The HTML is rendered from the same dicts. Each page embeds its JSON as `<script type="application/json" id="ccaf-page">`, because browsers block `fetch()` of local JSON over `file://`.
- `site/pages/` and `site/data/` are deleted and rebuilt on every run. **`site/assets/app.css` and `site/assets/app.js` are hand-written and are not generated.** Asset URLs carry a `?v=` content hash of those two files.
- `SHELL` and `AI_PANEL` are `str.format` templates, so literal `{`/`}` in them must be written as `{{`/`}}`.
- Block kinds are `heading`, `lecture`, `prose`, `note`, `list`, `table`, `assessment`, `explainer`, `code` and `placeholder`. Every block has `lines`, or `rows` for tables, because `CCAF.text()` in app.js builds the "Ask about this page" context from them.
- "On this page" lists the headings, lectures and assessments on the page.
- The nav filter's `data-search` includes the refs and titles of every lecture in the module.
- The home hero turns the cover's `•`-separated lines into stat tiles (`hero_stats()`), plus a sample-code progress tile. A cover with no such lines falls back to plain text.
- `attach_samples()` adds each lecture's explainer and sample files after its description, or a placeholder if there are none. Files match when their name starts with a lecture ref (`SAMPLE_NAME`), wherever they sit under `samples/`.
- **Explainers:**
  - `explainer()` reads the Problem / Solution / Flow header from the first file of a lecture's samples. The format is in `samples/README.md`.
  - It makes an `explainer` block: a problem / "How it's solved" card, plus a flow diagram of numbered steps in lanes (`render_explainer()`).
  - The header lives in the sample, so the code's `# Step n:` comments and the diagram come from the same file.
- **Comment colouring:**
  - `highlight()` wraps comments in `<span class="tok-c">` when a page is rendered. It handles Python (`tokenize`, docstrings included), `#` languages, Markdown `<!-- -->` and frontmatter `#` lines, and `//` and `/* */`. JSON has no comments, so it stays plain.
  - The JSON payload keeps plain `lines`, and Copy copies `textContent`.

**`site/assets/`:**

- `app.js` is CCAF's script. It provides the nav filter (`/` to focus), drawers on narrow screens, theme, scroll-spy, copy buttons, ←/→ paging, and the AI panel. The panel calls the provider directly from the browser.
  - It adds one marked "flow diagrams (course guide)" block, placed before the `ccaf-page` early return. That block plays each flow the first time it scrolls into view and powers the Replay button. The animation itself is CSS, and with no JS the diagram is static.
- `app.css` is CCAF's stylesheet plus a marked "course guide" section.
  - The section covers lecture headings, the sample label, the placeholder, assessments, notes and lists, comment colouring, the explainer card and the animated flow.
  - Code is `--code-fg` (white) and comments are `--code-comment` (blue) in both themes.
  - The flow honours `prefers-reduced-motion`, and it stacks vertically through a container query when the explainer is narrower than 600px.
- The `localStorage` keys `ccaf-theme` and `ccaf-ai` are the same as CCAF's on purpose. Both sites share the github.io origin, so the theme and a remembered key carry over between them.
- **Fonts:** Inter (text) and JetBrains Mono (code) load from Google Fonts through a `<link>` in `SHELL`. This is the site's only network dependency. The `--sans` and `--mono` stacks in app.css fall back to system fonts (Segoe UI and Cascadia Mono on Windows) when the site is offline.
  - `font-size-adjust: 0.5` on `body` sizes every font to Segoe UI's x-height, which is what the px sizes were tuned for. Inter renders about 8% smaller as a result.
  - It must come after the `font` shorthand, which resets it, and form controls inherit it through their own rule.
  - To make all text bigger or smaller, change this value rather than the individual px sizes.
- When changing shared behaviour, consider porting the change to the CCAF repo too. Comment colouring and the web fonts haven't been ported yet.

**`.env` key baking** works the same as in CCAF. If `GEMINI_API_KEY` is set in `.env`, the key is written into every generated page as `<script id="ccaf-config">`. `GEMINI_MODEL` overrides the model, which defaults to `gemini-2.5-flash`. Any `site/` built with a key must stay private.

## Deployment

- `.github/workflows/pages.yml` runs on every push to `main` (and on manual dispatch). It sets up Python 3.14, runs `build_site.py` and deploys `site/` to GitHub Pages. There is no pip step.
- Generated output (`site/index.html`, `site/pages/`, `site/data/`) is gitignored because CI rebuilds it. Commit the .docx, the scripts, `samples/` and `site/assets/`.
- **The public build is keyless.** A guard step fails the run if any page contains `id="ccaf-config"`. Don't add a `GEMINI_API_KEY` secret or env var to the workflow.
- Pushing: credentials aren't stored, so pass `GITHUB_PAT` for each push as an `http.extraheader`. Never put it in the remote URL.
