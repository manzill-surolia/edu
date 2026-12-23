# AZ-700 Azure Networking Study Guide

A static study site for Microsoft exam **AZ-700: Designing and Implementing Microsoft Azure Networking Solutions**. All the content is hand-written JSON under `content/`. `build_site.py` renders it to `site/`, and GitHub Actions publishes it to GitHub Pages on every push to `main`.

Unofficial study notes, not affiliated with or endorsed by Microsoft. They follow the [Microsoft Learn path](https://learn.microsoft.com/en-us/training/paths/design-implement-microsoft-azure-networking-solutions-az-700/) and the exam's skills-measured list.

## What's on the site

- **16 skill pages** (`content/pages/task-1-1.json` … `task-5-3.json`), one per area of the skills-measured list. Each has:
  - a lead paragraph
  - an animated explainer flow (problem, how it's solved, numbered steps)
  - sections with comparison tables
  - Azure CLI, PowerShell, Bicep and KQL samples explained line by line, with a walk-through player
  - exam traps
  - five interactive questions
- **6 case studies** (`scenario-1` … `scenario-6`). Each has:
  - the situation and requirements
  - an architecture diagram
  - design decisions
  - code
  - five questions
- **5 practice exams** (`content/assessments/assessment-N.json`):
  - 50 questions each: ten under each of five case studies, at the domain weights
  - a score bar, a timer and results by domain
  - progress saved in the browser
- **5 workflows** (`content/journeys.json`): four end-to-end builds whose steps open the page that teaches them, plus every decision tree grouped by domain. A decision tree is a yes/no ladder with a code snippet per answer.
- **5 cheat sheets and a Mindmap**, built from `content/concepts.json` and `content/concepts/d1.json` … `d5.json`:
  - one concept per study-guide objective
  - anti-patterns with fixes
  - exact names to memorise
  - a last-hour review per domain
- **Ask about this page:** an optional panel that sends the page text to OpenAI, Claude, Groq, Gemini or Grok. The call goes straight from the browser, with a key the visitor pastes.

## Build

Python 3.12 or later, standard library only.

```bash
python3 build_site.py            # writes site/index.html, site/<section>/*.html, site/data/
python3 build_site.py --check    # renders everything and prints the report, writes nothing
python3 -m http.server 8765 --directory site   # then open http://localhost:8765/
```

Preview with `python serve.py` from the edu repo root: links have no `.html` (`/AZ-700/core-networking-infrastructure/ip-addressing-for-azure-resources/skill1a`, pattern in the repo root's `URLS.md`), so opening files from disk doesn't follow them.

The build prints a report. Keep it clean before pushing:

| Line | Target |
|---|---|
| `explanations:` | 0 missing, 0 uncovered lines, 0 bad notes (every code line has a note) |
| `explainers:` | every flow step that code performs is linked to its note; no `explainer warning:` |
| `mcq cards:` / `mcq balance:` | each answer letter 20–30%, correct option longest in ≤ 40%, median length ratio ≤ 1.15, 0 giveaway words, no `mcq warning:` |
| `assessments:` | 5 forms, repeats 0, unused 0; each form D1 14 · D2 12 · D3 9 · D4 6 · D5 9; no `assessment warning:` |
| `workflows:` | every content page covered; no `workflow warning:` |
| `concepts:` | every objective covered; no `concept warning:` |

## Content format

### Pages: `content/pages/<slug>.json`

```json
{
  "serial": "Skill 1.1", "title": "IP addressing for Azure resources", "domain": 1,
  "modules": ["introduction-to-azure-virtual-networks"],
  "objectives": ["1.1.s1", "..."],
  "intro": "One paragraph.",
  "flow": {"title": "...", "problem": "...", "solution": "...",
           "lanes": [{"label": "Plan", "steps": ["...", "..."]}]},
  "blocks": [
    {"h": "Heading"},
    {"p": ["A line.", "Another line."]},
    {"table": [["Header", "Header"], ["cell", "cell"]]},
    {"code": ["az network vnet create ..."], "lang": "bash", "file": "hub.sh",
     "summary": "What the sample does.",
     "notes": [{"from": 1, "to": 2, "text": "Step 3: explains lines 1-2 and marks flow step 3."}]},
    {"mcq": {"title": "...", "setup": ["..."], "stem": "...?",
             "options": [{"letter": "A", "text": "...", "why": "..."}],
             "answers": ["A"], "why": ["The rule to remember."]}}
  ]
}
```

- `lang` is one of `bash` (Azure CLI), `powershell`, `bicep`, `json`, `kql`, `yaml` or `text`. It sets the label and the comment colouring.
- A note's `from`/`to` are 1-based line numbers. Every line that isn't blank, a comment or punctuation must sit inside a note.
- A note that starts with `Step n:` (or `Steps n-m:`) marks where flow step n happens. The step in the flow then links to it.
- Flow limits:
  - 1–4 lanes, each with a label (≤ 24 characters, no colon) when there are several
  - 2–6 steps per lane, each step ≤ 42 characters
  - don't number the steps yourself
- Questions follow `content/mcq-style.md`:
  - **Single answer:** four options.
  - **Multiple response:** `"select": 2`, five options, and a stem ending in `(Select 2.)`.
  - **Every option:** has a reason.
  - **Case-study questions:** also carry `"domain"` and `"task"`.

### Practice exams: `content/assessments/`

- `scenarios.json`: the six case studies (title, intro, page).
- `assessment-N.json`: `{title, scenarios: [{id, items}]}`. An item is either a study-page card, `{"ref": "task-1-3#2", "domain", "task", "check"}`, or a full question written for the exam, in the page `mcq` shape plus `id`, `domain` and `task`.
- `new/`: the exam-only questions before they were placed in forms. The build still checks these files.
- **Page** (`assessment_html`): nothing comes between the title and Question 1 but the score bar: no intro, source line, "On this page" or scenario headings. Keep it that way. Each question has a tag (`details.mcq-scn`) that opens its scenario's intro and case-study link.

### Workflows, cheat sheets, Mindmap

- `content/journeys.json`: `{journeys: [...], choices: {...}}`.
  - Every step links (`to`) to a page.
  - A decision is a ladder of `steps` (`ask`, `name`, `when`, `to`, `lang`, `code`), plus an `otherwise` answer and a `trap`.
- `content/concepts.json`: `guide` holds the objective count per skill. `content/concepts/dN.json` holds the domain summary, the last-hour lines and, per skill, its `concepts`, `antipatterns` and `exact` names.

## Code layout

| File | Role |
|---|---|
| `build_site.py` | Renders every page type, writes `site/data/*.json` and a folder per page (`site/core-networking-infrastructure/ip-addressing-for-azure-resources/skill1a.html`, `site/contoso-hub-spoke-landing-zone/case-study1.html`, …, rules in `../sitekit.py` and `URLS.md`), prints the report |
| `az_content.py` | Loads and checks the content: pages, notes, flows, questions, assessments, workflows, concepts |
| `az_parse.py` | Comment colouring for code samples |
| `site/assets/app.css`, `app.js` | Hand-written styles and behaviour: themes, walk-through, flows, question cards, exam scoring, assistant panel |
| `.github/workflows/pages.yml` | Builds and deploys to GitHub Pages; refuses to publish a page with a baked-in API key |

## Deployment

- Every push to `main` runs the build and deploys `site/` to GitHub Pages.
- The generated `site/index.html`, section folders and `site/data/` are gitignored.
- The public build has no key in it. If a local `.env` sets `GEMINI_API_KEY`, the key is baked into the pages: keep such a build private. CI fails the deploy if a key appears.
